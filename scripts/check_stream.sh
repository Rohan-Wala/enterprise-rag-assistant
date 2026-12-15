#!/usr/bin/env bash
# Finds the hop that buffers the chat stream.
# Sends the same prompt to Ollama, FastAPI and Next.js and records when each line arrives.
# A healthy hop spreads its lines over seconds. A buffering hop delivers them all at once.
#
# Usage: bash scripts/check_stream.sh
set -u
cd "$(dirname "$0")/.."

env_get() { grep -s "^$1=" .env | head -1 | cut -d= -f2-; }
TOKEN=$(env_get AI_SERVICE_TOKEN)
AI_PORT=$(env_get AI_PORT);         AI_PORT=${AI_PORT:-8000}
OLLAMA_PORT=$(env_get OLLAMA_PORT); OLLAMA_PORT=${OLLAMA_PORT:-11434}
MODEL=$(env_get OLLAMA_MODEL);      MODEL=${MODEL:-llama3.2:1b}
WEB_URL=${WEB_URL:-http://localhost:3000}

if [ -z "$TOKEN" ]; then echo "AI_SERVICE_TOKEN not found in .env. Run: make init" >&2; exit 1; fi

PROMPT="Write about 150 words on why the sky is blue."
CHAT_BODY="{\"messages\":[{\"role\":\"user\",\"content\":\"$PROMPT\"}],\"max_tokens\":120}"
OLLAMA_BODY="{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"$PROMPT\"}],\"stream\":true,\"options\":{\"num_predict\":120}}"

RESULTS=()

# probe <label> <curl args...>   records: label|lines|first_ms|last_ms|verdict
probe() {
  local label=$1; shift
  local start now first="" last=0 n=0 line
  start=$(date +%s%3N)
  while IFS= read -r line; do
    [ -z "$line" ] && continue
    now=$(date +%s%3N)
    [ -z "$first" ] && first=$((now - start))
    last=$((now - start)); n=$((n + 1))
  done < <(curl -N -sS --max-time 300 "$@" 2>/dev/null)

  local verdict
  if [ "$n" -eq 0 ]; then verdict="NO DATA"
  elif [ "$n" -lt 8 ]; then verdict="TOO SHORT TO JUDGE"
  elif [ $((last - first)) -lt 400 ]; then verdict="BUFFERED"
  else verdict="streams"; fi
  RESULTS+=("$label|$n|${first:--}|$last|$verdict")
  printf '  %-34s %5s lines, first at %6s ms, last at %6s ms  ->  %s\n' \
    "$label" "$n" "${first:--}" "$last" "$verdict"
}

echo "Prompt: \"$PROMPT\" (model $MODEL)"
echo "The first line is slow on CPU while the model loads. What matters is the gap between first and last."
echo
probe "1 Ollama directly"          "http://localhost:$OLLAMA_PORT/api/chat" -d "$OLLAMA_BODY"
probe "2 FastAPI directly"         "http://localhost:$AI_PORT/v1/chat" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d "$CHAT_BODY"
probe "3 Next.js /api/chat"        "$WEB_URL/api/chat" -H "Content-Type: application/json" -d "$CHAT_BODY"
probe "4 Next.js, browser-like gzip" --compressed "$WEB_URL/api/chat" -H "Content-Type: application/json" -d "$CHAT_BODY"

verdict_of() { local r; for r in "${RESULTS[@]}"; do [ "${r%%|*}" = "$1" ] && echo "${r##*|}"; done; }
v1=$(verdict_of "1 Ollama directly"); v2=$(verdict_of "2 FastAPI directly")
v3=$(verdict_of "3 Next.js /api/chat"); v4=$(verdict_of "4 Next.js, browser-like gzip")

echo
echo "Reading the result:"
if [ "$v1" = "NO DATA" ] || [ "$v2" = "NO DATA" ] || [ "$v3" = "NO DATA" ]; then
  echo "  A hop returned nothing. Check 'make ps', that 'make web-dev' is running, and that the model is installed."
elif [ "$v1" = "BUFFERED" ]; then
  echo "  Ollama itself delivers in one burst. The problem is below our code (Ollama or the machine)."
elif [ "$v2" = "BUFFERED" ]; then
  echo "  Ollama streams but FastAPI does not: the buffering is in the AI service."
elif [ "$v3" = "BUFFERED" ]; then
  echo "  FastAPI streams but Next.js does not: the buffering is in the Next.js proxy route."
elif [ "$v4" = "BUFFERED" ]; then
  echo "  Only the gzip request buffers: Next.js compression is holding the stream back."
elif [ "$v3" = "TOO SHORT TO JUDGE" ] || [ "$v2" = "TOO SHORT TO JUDGE" ]; then
  echo "  The reply was too short to judge. Run it again, or increase max_tokens."
else
  echo "  Every server hop streams. If the page still shows one block, the cause is in the browser."
fi