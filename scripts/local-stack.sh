#!/usr/bin/env bash
# Run the whole application without containers, on the demo data, for manual or browser checks.
# Used by `make local-up` and `make local-down` (CONTRIBUTING.md, "Without containers").
#
#   scripts/local-stack.sh up      fresh state: empties the database, imports the demo, starts all
#   scripts/local-stack.sh down    stops what `up` started (the database server keeps running)
#
# Needs: `make setup`, a local PostgreSQL with PostGIS, `psql` and Mailpit (sign-in e-mails).
# LOCAL_DATABASE_URL must be on this machine, be named "uat" or end in "_uat", and its user must be
# allowed to create databases and the postgis extension. `up` DELETES and recreates that database.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
state="$root/.local-stack"
db="${LOCAL_DATABASE_URL:-postgresql://solidaritynode:ci-only@127.0.0.1:5432/uat}"
api_port="${LOCAL_BACKEND_PORT:-8000}"
web_port="${LOCAL_FRONTEND_PORT:-5173}"
mail_port="${LOCAL_MAILPIT_PORT:-8025}"
smtp_port="${LOCAL_SMTP_PORT:-1025}"
mailpit="${MAILPIT_BIN:-mailpit}"

fail() { echo "local-stack: $*" >&2; exit 1; }

down() {
  [ -f "$state/pids" ] || { echo "Nothing to stop."; return 0; }
  # Every service runs in its own process group (setsid), named by its first process.
  local pid service
  while read -r pid service; do
    if ps -o args= -p "$pid" 2>/dev/null | grep -qF -- "$service"; then
      kill -TERM -- "-$pid" 2>/dev/null || true
      for _ in $(seq 40); do # its port must be free before a restart
        kill -0 "$pid" 2>/dev/null || break
        [ "$(ps -o stat= -p "$pid" | cut -c1)" != Z ] || break
        sleep 0.25
      done
    fi
  done < "$state/pids"
  rm -f "$state/pids"
  echo "Stopped."
}

start() { # name-in-command, log file, directory, command...
  local name="$1" log="$2" dir="$3"
  shift 3
  (cd "$dir" && exec setsid "$@" > "$state/$log.log" 2>&1 < /dev/null) &
  echo "$! $name" >> "$state/pids"
}

wait_for() { # url, log file
  for _ in $(seq 60); do
    curl -sf --noproxy '*' -o /dev/null "$1" && return 0
    sleep 0.5
  done
  tail -n 20 "$state/$2.log" >&2
  down >&2
  fail "$1 did not answer; the end of $state/$2.log is above"
}

up() {
  [[ "$db" =~ ^postgresql://[^@/]+@(127\.0\.0\.1|localhost)(:[0-9]+)?/([A-Za-z0-9_]+)$ ]] ||
    fail "LOCAL_DATABASE_URL must be postgresql://user:password@127.0.0.1:port/name"
  local -r database="${BASH_REMATCH[3]}"
  [[ "$database" == uat || "$database" == *_uat ]] ||
    fail "refusing to empty the database \"$database\": the name must be uat or end in _uat"
  command -v psql > /dev/null || fail "psql not found"
  command -v "$mailpit" > /dev/null || fail "Mailpit not found: install it or set MAILPIT_BIN"
  [ -d "$root/frontend/node_modules" ] || fail "run make setup first"
  [ ! -f "$state/pids" ] || down
  for port in "$api_port" "$web_port" "$mail_port" "$smtp_port"; do
    ! (exec 3<> "/dev/tcp/127.0.0.1/$port") 2> /dev/null || fail "port $port is in use"
  done

  rm -rf "$state"
  mkdir -p "$state/results" "$state/hub"
  psql -q "${db%/*}/postgres" -v ON_ERROR_STOP=1 \
    -c "DROP DATABASE IF EXISTS \"$database\" WITH (FORCE)" -c "CREATE DATABASE \"$database\""
  psql -q "$db" -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS postgis"

  export APP_ENV=development DEPLOYMENT_MODE=municipality
  export SOLIDARITYNODE_DATABASE_URL="postgresql+psycopg://${db#postgresql://}"
  export SOLIDARITYNODE_BASEMAP=blank
  export SOLIDARITYNODE_RESULTS_DIR="$state/results"
  export SOLIDARITYNODE_HUB_STORAGE_DIR="$state/hub"
  export SOLIDARITYNODE_PACKAGES_DIR="$root/data/synthetic/packages"
  export SOLIDARITYNODE_DIAGNOSTIC_STEP_DELAY_S=0
  export SOLIDARITYNODE_PUBLIC_URL="http://127.0.0.1:$web_port"
  export SOLIDARITYNODE_SMTP_HOST=127.0.0.1 SOLIDARITYNODE_SMTP_PORT="$smtp_port"
  export SOLIDARITYNODE_SMTP_SECURITY=none
  # Checks sign in often; the limits themselves are tested in backend/tests.
  export SOLIDARITYNODE_SIGN_IN_RESEND_SECONDS=1 SOLIDARITYNODE_SIGN_IN_MAX_PER_HOUR=1000
  export SOLIDARITYNODE_SIGN_IN_MAX_REQUESTS_ADDRESS=1000
  export SOLIDARITYNODE_BACKEND_URL="http://127.0.0.1:$api_port"
  GIT_COMMIT="${GIT_COMMIT:-$(git -C "$root" rev-parse --short=12 HEAD)}"
  export GIT_COMMIT

  local py="$root/backend/.venv/bin/python"
  [ -x "$py" ] || fail "run make setup first"
  (cd "$root/backend" && "$py" -m alembic upgrade head > "$state/migrations.log" 2>&1) || {
    tail -n 20 "$state/migrations.log" >&2; fail "migrations failed"; }
  start mailpit mail "$root" "$mailpit" --listen "127.0.0.1:$mail_port" --smtp "127.0.0.1:$smtp_port"
  start uvicorn api "$root/backend" "$py" -m uvicorn solidaritynode_backend.main:app \
    --host 127.0.0.1 --port "$api_port" --no-proxy-headers
  start solidaritynode_backend.worker worker "$root/backend" "$py" -m solidaritynode_backend.worker
  start vite web "$root/frontend" node node_modules/vite/bin/vite.js --host 127.0.0.1 \
    --port "$web_port" --strictPort
  wait_for "http://127.0.0.1:$mail_port/api/v1/info" mail
  wait_for "http://127.0.0.1:$api_port/health/ready" api
  wait_for "http://127.0.0.1:$web_port/" web

  local cli=("$py" -m solidaritynode_backend.cli)
  (cd "$root/backend" &&
    "${cli[@]}" import-package "$root/data/synthetic/packages/demo-1.0.0" --yes &&
    "${cli[@]}" seed-demo-users && "${cli[@]}" wait-runs --timeout 180) > "$state/seed.log" 2>&1 || {
    tail -n 20 "$state/seed.log" >&2; down >&2; fail "importing the demo data failed"; }

  echo "Application ready (build $GIT_COMMIT): http://127.0.0.1:$web_port"
  echo "E-mails: http://127.0.0.1:$mail_port  Logs: $state  Stop: make local-down"
}

case "${1:-}" in
  up) up ;;
  down) down ;;
  *) echo "usage: $0 up|down" >&2; exit 2 ;;
esac
