#!/usr/bin/env bash
# UserPromptSubmit · no matcher
#
# Warns when the prompt cache has already expired, and blocks the prompt when the
# rebuild is expensive enough to be worth a decision.
#
# Why blocking: this hook runs before the request, but returning a message does
# not stop the request. A warning the user cannot act on is theatre — the cold
# turn goes out and the rebuild is paid. So above CACHE_WATCH_BLOCK_USD the prompt
# is refused once, the user runs /clear or resends deliberately, and the second
# attempt goes through.
#
# Expiry is deterministic: the entry lives for its TTL counted from the last
# request that used it, so `last turn + TTL` is arithmetic, not a heuristic.
set -uo pipefail

readonly DEFAULT_CONFIG_SUBPATH=".claude"
readonly STATE_REL="hooks/.state"
readonly SETTINGS_FILENAME="settings.json"
readonly CACHE_CONFIG_FILENAME="cache-watch.json"
readonly DEFAULT_PLAN="max"
readonly FALLBACK_TTL_SECONDS=3600
readonly SHORT_TTL_FALLBACK_SECONDS=300
readonly SHORT_TTL_THRESHOLD_FALLBACK=300
readonly SHORT_WRITE_PRICE_FALLBACK="2.50"
readonly LONG_WRITE_PRICE_FALLBACK="4.00"
readonly DEFAULT_OUT_PRICE="10.0"
readonly DEFAULT_BLOCK_USD="0.50"
readonly DEFAULT_TOKENS_PER_MILLION=1000000
readonly SECONDS_PER_MINUTE=60
readonly HOOK_EVENT_NAME="UserPromptSubmit"

payload=$(cat)
session=$(jq -r '.session_id // empty' <<<"$payload" 2>/dev/null)
[[ -n $session ]] || exit 0

cfg_dir=${CLAUDE_CONFIG_DIR:-$HOME/$DEFAULT_CONFIG_SUBPATH}
state="$cfg_dir/$STATE_REL"
file="$state/context-$session"
[[ -f $file ]] || exit 0

read -r context delta output stamp <"$file" || exit 0
[[ $context =~ ^[0-9]+$ && $stamp =~ ^[0-9]+$ ]] || exit 0
[[ ${output:-} =~ ^[0-9]+$ ]] || output=0

settings_file="$cfg_dir/$SETTINGS_FILENAME"
cfg_file="$cfg_dir/$CACHE_CONFIG_FILENAME"

cfg_value() {
  local expr=$1 fallback=$2
  if [[ -f $cfg_file ]]; then
    local val
    val=$(jq -r "$expr // empty" "$cfg_file" 2>/dev/null)
    if [[ -n $val ]]; then
      printf '%s\n' "$val"
      return
    fi
  fi
  printf '%s\n' "$fallback"
}

resolve_plan() {
  local plan=${CLAUDE_PLAN:-}
  if [[ -z $plan && -f $settings_file ]]; then
    plan=$(jq -r '.env.CLAUDE_PLAN // empty' "$settings_file" 2>/dev/null)
  fi
  if [[ -z $plan ]]; then
    plan=$(cfg_value '.default_plan' "$DEFAULT_PLAN")
  fi
  printf '%s\n' "${plan,,}"
}

resolve_ttl() {
  if [[ ${CACHE_TTL_SECONDS:-} =~ ^[0-9]+$ ]]; then
    echo "$CACHE_TTL_SECONDS"
    return
  fi

  local plan_override=${CLAUDE_PLAN:-}
  if [[ -z $plan_override && -f $settings_file ]]; then
    plan_override=$(jq -r '.env.CLAUDE_PLAN // empty' "$settings_file" 2>/dev/null)
  fi

  if [[ -n $plan_override ]]; then
    local p=${plan_override,,}
    if [[ -f $cfg_file ]]; then
      local plan_ttl
      plan_ttl=$(jq -r --arg p "$p" '.plans[$p].ttl_seconds // empty' "$cfg_file" 2>/dev/null)
      if [[ $plan_ttl =~ ^[0-9]+$ ]]; then
        echo "$plan_ttl"
        return
      fi
    fi
    case $p in
      pro|api) echo "$SHORT_TTL_FALLBACK_SECONDS"; return ;;
      max)     echo "$FALLBACK_TTL_SECONDS"; return ;;
    esac
  fi

  if [[ -f $settings_file ]]; then
    local raw_ttl
    raw_ttl=$(jq -r '.promptCacheTtl // empty' "$settings_file" 2>/dev/null)
    if [[ -n $raw_ttl && -f $cfg_file ]]; then
      local label_ttl
      label_ttl=$(jq -r --arg l "$raw_ttl" '.ttl_labels[$l].ttl_seconds // empty' "$cfg_file" 2>/dev/null)
      if [[ $label_ttl =~ ^[0-9]+$ ]]; then
        echo "$label_ttl"
        return
      fi
    fi
    case $raw_ttl in
      5m) echo "$SHORT_TTL_FALLBACK_SECONDS"; return ;;
      1h) echo "$FALLBACK_TTL_SECONDS"; return ;;
    esac
  fi

  local cfg_default
  cfg_default=$(cfg_value '.default_ttl_seconds' "$FALLBACK_TTL_SECONDS")
  [[ $cfg_default =~ ^[0-9]+$ ]] && echo "$cfg_default" || echo "$FALLBACK_TTL_SECONDS"
}

ttl=$(resolve_ttl)
short_threshold=$(cfg_value '.pricing.short_ttl_threshold_seconds' "$SHORT_TTL_THRESHOLD_FALLBACK")
short_write=$(cfg_value '.pricing.short_write_price_per_m' "$SHORT_WRITE_PRICE_FALLBACK")
long_write=$(cfg_value '.pricing.long_write_price_per_m' "$LONG_WRITE_PRICE_FALLBACK")
out_price_default=$(cfg_value '.pricing.output_price_per_m' "$DEFAULT_OUT_PRICE")
block_usd_default=$(cfg_value '.pricing.block_usd' "$DEFAULT_BLOCK_USD")
tokens_per_m=$(cfg_value '.pricing.tokens_per_million' "$DEFAULT_TOKENS_PER_MILLION")

default_write_price=$long_write
if (( ttl <= short_threshold )); then
  default_write_price=$short_write
fi

now=$(date +%s)
idle=$((now - stamp))
(( idle > ttl )) || exit 0

read -r rebuild < <(awk \
  -v c="$context" -v o="$output" \
  -v w="${CONTEXT_WRITE_PRICE:-$default_write_price}" \
  -v p="${CONTEXT_OUT_PRICE:-$out_price_default}" \
  -v m="$tokens_per_m" \
  'BEGIN { printf "%.2f", (c * w + o * p) / m }')

minutes=$((idle / SECONDS_PER_MINUTE))
ttl_minutes=$((ttl / SECONDS_PER_MINUTE))
message="Cache expired: ${minutes} min idle, TTL ${ttl_minutes} min. Sending this re-reads ${context} tokens and rewrites them: about \$${rebuild} once, then back to normal."

# Block once per idle episode, keyed on the timestamp of the last turn: the user
# gets one decision, and the resend goes through.
threshold=${CACHE_WATCH_BLOCK_USD:-$block_usd_default}
worth_it=$(awk -v r="$rebuild" -v t="$threshold" 'BEGIN { print (r >= t) ? "yes" : "no" }')

if [[ $worth_it == yes ]]; then
  episode="$state/cacheblock-$session-$stamp"
  if [[ ! -f $episode ]]; then
    : >"$episode"
    jq -n --arg msg "$message" '{
      decision: "block",
      reason: ($msg + " The prompt was not sent. Run /clear and resend to start clean, or resend to continue with this context and pay it.")
    }'
    exit 0
  fi
fi

jq -n --arg msg "$message" --arg event "$HOOK_EVENT_NAME" '{
  systemMessage: $msg,
  hookSpecificOutput: {
    hookEventName: $event,
    additionalContext: ($msg + " If the task is finished, say so instead of continuing.")
  }
}'
exit 0
