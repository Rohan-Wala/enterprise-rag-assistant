#!/usr/bin/env bash
# Read-only environment check. Safe to run any time.
set -u
FAILED=0
ok()   { printf '  [ok]   %s\n' "$1"; }
warn() { printf '  [warn] %s\n' "$1"; }
fail() { printf '  [fail] %s\n' "$1"; FAILED=1; }

echo "System"
echo "  OS:   $( (. /etc/os-release 2>/dev/null && echo "$PRETTY_NAME") || uname -sr )"
if [ -r /proc/cpuinfo ]; then
  echo "  CPU:  $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs) ($(nproc) threads)"
fi
if [ -r /proc/meminfo ]; then
  total=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
  avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
  swap=$(awk '/SwapTotal/ {print int($2/1024)}' /proc/meminfo)
  echo "  RAM:  ${total} MB total, ${avail} MB available, swap ${swap} MB"
  [ "$total" -lt 7000 ] && warn "Under 8 GB RAM: use llama3.2:1b only." || ok "RAM is enough for llama3.2:3b with care"
  [ "$avail" -lt 3500 ] && warn "Only ${avail} MB free right now. Close browser tabs and IDEs before loading a 3B model."
fi
echo "  Disk: $(df -h --output=avail . | tail -1 | xargs) free here"
free_mb=$(df -m --output=avail . | tail -1 | xargs)
[ "$free_mb" -lt 10000 ] && warn "Under 10 GB free disk: Docker images + models need roughly 6-8 GB." || ok "Disk space is fine"

echo; echo "Tools"
if command -v docker >/dev/null; then
  if docker compose version >/dev/null 2>&1; then ok "docker + compose plugin"; else fail "docker compose plugin missing"; fi
  docker info >/dev/null 2>&1 && ok "docker daemon reachable" || fail "cannot talk to docker daemon (is it running? are you in the docker group?)"
else
  fail "docker not found"
fi
if command -v node >/dev/null; then
  major=$(node -v | sed 's/^v//' | cut -d. -f1)
  [ "$major" -ge 20 ] && ok "node $(node -v)" || fail "node $(node -v) found; Next.js 15 needs Node 20+"
else
  fail "node not found (needed for apps/web)"
fi
command -v npm >/dev/null && ok "npm $(npm -v)" || fail "npm not found"
if command -v python3 >/dev/null; then
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' && ok "$(python3 -V)" || warn "$(python3 -V): 3.10+ recommended for 'make test-ai'"
else
  warn "python3 not found (only needed for 'make test-ai' and 'make health')"
fi
command -v curl >/dev/null && ok "curl" || warn "curl not found (needed for 'make health')"
command -v openssl >/dev/null && ok "openssl" || warn "openssl not found (needed for 'make init')"

echo; echo "Ports"
for p in 3000 8000 5432 11434; do
  if command -v ss >/dev/null && [ "$(ss -ltn "sport = :$p" | wc -l)" -gt 1 ]; then
    warn "port $p is in use (expected if the stack is already running)"
  else
    ok "port $p free"
  fi
done

echo
[ "$FAILED" -eq 0 ] && echo "Ready to go." || echo "Fix the [fail] items above first."
exit "$FAILED"
