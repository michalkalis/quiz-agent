#!/usr/bin/env bash
# Runs the two backends for real against a throwaway database, never production
# (#266). Used by the `verify` skills; works in a Claude cloud VM prepared by
# scripts/cloud-setup.sh (native Postgres/Redis) and on the Mac (own containers).
#
#   up        fresh DB + migrations + seed questions, start both APIs
#   play      play one quiz over HTTP and check the answers are graded
#   token     print a bearer token for a new anonymous player
#   contract  API compatibility with live iOS builds (as in CI)
#   test [quiz-agent|quiz-pack-api|shared]   the CI test suites (default: all)
#   run DIR [VAR=...] CMD   one command in the same clean environment (no .env, no keys)
#   db        psql into the throwaway database (SQL on stdin or after -c)
#   admin URL [curl options]   call an admin endpoint with the local admin key
#   logs      print the log paths
#   down      stop everything this checkout started (logs stay)
#
# Ports: AGENT_PORT (18002), PACK_PORT (18003).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ID="$(printf %s "$ROOT" | cksum | cut -d' ' -f1)"   # one stack per checkout
STATE="${TMPDIR:-/tmp}/trubbo-local-$ID"
AGENT_PORT="${AGENT_PORT:-18002}"
PACK_PORT="${PACK_PORT:-18003}"
ADMIN_KEY=local-admin   # exists only in the throwaway stack
die() { echo "ERROR: $*" >&2; exit 1; }

# Both apps read .env files next to them. The clean environment below cannot stop
# every reader, so a checkout that has one (it may point at production) is refused.
for f in "$ROOT/.env" "$ROOT/apps/quiz-agent/.env" "$ROOT/apps/quiz-pack-api/.env"; do
  [ ! -e "$f" ] || die "$f exists; run this from a git worktree, which has no .env"
done

find_python() {
  local venv="${TRUBBO_VENV:-/opt/trubbo-venv}"   # made by cloud-setup.sh
  if [ ! -x "$venv/bin/python" ]; then
    # On the Mac: this checkout's own .venv from uv.lock. The main checkout's one
    # may lag behind the lock and points at the main checkout's code.
    venv="$ROOT/.venv"
    if [ ! -e "$venv/.trubbo-lock" ] || ! cmp -s "$ROOT/uv.lock" "$venv/.trubbo-lock"; then
      command -v uv >/dev/null || die "uv missing; in the cloud run: bash scripts/cloud-setup.sh"
      echo "installing Python packages from uv.lock into $venv" >&2
      [ -x "$venv/bin/python" ] || uv venv -q --python 3.13 "$venv" >&2
      ( cd "$ROOT" && uv export -q --locked --all-packages --all-extras --no-hashes \
          --no-emit-package quiz-system -o "$STATE/requirements.txt" \
        && uv pip install -q --python "$venv/bin/python" -r "$STATE/requirements.txt" \
          pytest pytest-cov pytest-asyncio httpx ) >&2 || die "Python packages failed to install"
      cp "$ROOT/uv.lock" "$venv/.trubbo-lock"
    fi
  fi
  echo "$venv/bin"
}
mkdir -p "$STATE"
BIN="$(find_python)" || exit 1

start_services() {  # sets PG, REDIS (host:port) and PSQL
  if [ "$(uname -s)" = Linux ] && [ -d /etc/postgresql/16 ]; then
    service postgresql start >/dev/null
    service redis-server start >/dev/null
    PG=localhost:5432 REDIS=localhost:6379
    PSQL=(env PGPASSWORD=quiz psql -h localhost -U quiz)
  else
    command -v docker >/dev/null || die "need Docker (Mac) or scripts/cloud-setup.sh (cloud)"
    # --rm: `down` only stops the containers, their data goes with them.
    docker inspect "trubbo-pg-$ID" >/dev/null 2>&1 || docker run -d --rm --name "trubbo-pg-$ID" \
      -e POSTGRES_USER=quiz -e POSTGRES_PASSWORD=quiz -p 127.0.0.1::5432 pgvector/pgvector:pg16 >/dev/null
    docker inspect "trubbo-redis-$ID" >/dev/null 2>&1 || docker run -d --rm --name "trubbo-redis-$ID" \
      -p 127.0.0.1::6379 redis:7 >/dev/null
    PG="$(docker port "trubbo-pg-$ID" 5432 | head -1)"
    REDIS="$(docker port "trubbo-redis-$ID" 6379 | head -1)"
    PSQL=(docker exec -i "trubbo-pg-$ID" psql -h localhost -U quiz)
  fi
  for _ in $(seq 60); do "${PSQL[@]}" -d postgres -qtc 'select 1' >/dev/null 2>&1 && return; sleep 1; done
  die "Postgres did not become ready"
}

clean() {  # clean DIR [VAR=...] cmd: nothing from the caller's environment leaks in
  local dir="$1"; shift
  cd "$ROOT/$dir"
  exec env -i PATH="$BIN:$PATH" HOME="$HOME" USER="${USER:-root}" LANG=C.UTF-8 TMPDIR="${TMPDIR:-/tmp}" \
    PYTHONPATH="$ROOT/$dir:$ROOT/packages/shared" PYTHON_DOTENV_DISABLED=1 "$@"
}

fresh_db() {  # fresh_db NAME; always the local server started above
  "${PSQL[@]}" -d postgres -qv ON_ERROR_STOP=1 -c "SET client_min_messages=error" \
    -c "DROP DATABASE IF EXISTS $1 WITH (FORCE)" -c "CREATE DATABASE $1"
}

migrate() {  # migrate APP DATABASE_URL
  ( clean "apps/$1" DATABASE_URL="$2" alembic upgrade head ) >"$STATE/migrate-$1.log" 2>&1 \
    || { tail -20 "$STATE/migrate-$1.log" >&2; die "$1 migrations failed"; }
}

stop_apps() {
  local app pid
  for app in agent pack; do
    pid="$(cat "$STATE/$app.pid" 2>/dev/null || true)"
    # A recycled pid must not be killed: only our own uvicorn on this checkout.
    if [ -n "$pid" ] && ps -p "$pid" -o command= 2>/dev/null | grep -q "uvicorn app.main:app"; then
      kill "$pid"
      for _ in $(seq 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    fi
    : >"$STATE/$app.pid"
  done
}

wait_http() {  # wait_http NAME URL
  for _ in $(seq 90); do
    if curl -sf -o /dev/null "$2"; then echo "$1 ready: $2"; return; fi
    kill -0 "$(cat "$STATE/$1.pid")" 2>/dev/null || break
    sleep 1
  done
  tail -30 "$STATE/$1.log" >&2
  die "$1 did not start (log: $STATE/$1.log)"
}

cmd_up() {
  stop_apps
  local p
  for p in "$AGENT_PORT" "$PACK_PORT"; do
    if curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$p/"; then
      die "port $p is in use; set AGENT_PORT / PACK_PORT"
    fi
  done
  start_services
  fresh_db trubbo_local
  local url="postgresql+asyncpg://quiz:quiz@$PG/trubbo_local"
  migrate quiz-pack-api "$url"   # owns the questions table, so it goes first
  migrate quiz-agent "$url"
  "${PSQL[@]}" -d trubbo_local -qv ON_ERROR_STOP=1 <"$ROOT/scripts/backend_local_seed.sql"
  # Placeholder key as in CI: every paid provider call is refused, nothing is billed.
  local env=(DATABASE_URL="$url" REDIS_URL="redis://$REDIS/0" OPENAI_API_KEY=sk-test-key
    AUTH_JWT_SECRET=local-only-local-only-local-only-local-only-local-only-local-only-local-only
    ADMIN_API_KEY="$ADMIN_KEY" TTS_PREGENERATE=0)
  ( clean apps/quiz-agent "${env[@]}" uvicorn app.main:app --host 127.0.0.1 --port "$AGENT_PORT" ) >"$STATE/agent.log" 2>&1 &
  echo $! >"$STATE/agent.pid"
  ( clean apps/quiz-pack-api "${env[@]}" uvicorn app.main:app --host 127.0.0.1 --port "$PACK_PORT" ) >"$STATE/pack.log" 2>&1 &
  echo $! >"$STATE/pack.pid"
  wait_http agent "http://127.0.0.1:$AGENT_PORT/api/v1/health"
  wait_http pack "http://127.0.0.1:$PACK_PORT/health"
}

cmd_test() {
  local only="$1" db=quiz_pack_test rc=0
  case "$only" in all|quiz-agent|quiz-pack-api|shared) ;; *) die "unknown suite: $only" ;; esac
  start_services
  local url="postgresql://quiz:quiz@$PG/$db"
  if [ "$only" = all ] || [ "$only" = quiz-agent ]; then
    echo "== quiz-agent"
    fresh_db $db; migrate quiz-pack-api "$url"
    ( clean apps/quiz-agent OPENAI_API_KEY=sk-test-key REQUIRE_DB_TESTS=1 \
      TEST_DATABASE_URL="postgresql+asyncpg://quiz:quiz@$PG/$db" pytest tests/ -q ) || rc=1
  fi
  if [ "$only" = all ] || [ "$only" = shared ]; then
    echo "== shared"
    ( clean packages/shared pytest tests/ -q ) || rc=1
  fi
  if [ "$only" = all ] || [ "$only" = quiz-pack-api ]; then
    local env=(OPENAI_API_KEY=sk-test-placeholder DATABASE_URL="$url" TEST_DATABASE_URL="$url"
      REDIS_URL="redis://$REDIS/0")
    fresh_db $db; migrate quiz-pack-api "$url"
    echo "== quiz-pack-api unit"
    ( clean apps/quiz-pack-api "${env[@]}" pytest tests/ -q -m "not integration" ) || rc=1
    echo "== quiz-pack-api integration"
    ( clean apps/quiz-pack-api "${env[@]}" pytest tests/integration/ -q -m integration ) || rc=1
  fi
  [ $rc = 0 ] || die "TESTS FAILED"
  echo "TESTS PASSED ($only)"
}

cmd_contract() {
  command -v oasdiff >/dev/null || die "oasdiff missing (cloud: scripts/cloud-setup.sh; Mac: brew install oasdiff)"
  git -C "$ROOT" fetch -q --no-tags origin '+refs/tags/ios/*:refs/tags/ios/*'
  ( clean . OPENAI_API_KEY=sk-test-key python infra/ci/openapi_compat.py )
}

cmd_down() {
  stop_apps
  if command -v docker >/dev/null; then
    docker stop "trubbo-pg-$ID" "trubbo-redis-$ID" >/dev/null 2>&1 || true
  fi
  echo "stopped (logs: $STATE)"
}

case "${1:-}" in
  up) cmd_up ;;
  play) ( clean . python scripts/backend_local_play.py "http://127.0.0.1:$AGENT_PORT" "http://127.0.0.1:$PACK_PORT" ) ;;
  token) curl -sf -X POST "http://127.0.0.1:$AGENT_PORT/api/v1/auth/anon-bootstrap" \
    -H 'Content-Type: application/json' -d '{}' | "$BIN/python" -c 'import json,sys; print(json.load(sys.stdin)["access_token"])' ;;
  contract) cmd_contract ;;
  test) cmd_test "${2:-all}" ;;
  run) shift; ( clean "$@" ) ;;
  db) shift; start_services; "${PSQL[@]}" -d trubbo_local "$@" ;;
  admin) shift; curl -si -H "X-Admin-Key: $ADMIN_KEY" "$@" ;;
  logs) echo "$STATE/agent.log"; echo "$STATE/pack.log" ;;
  down) cmd_down ;;
  *) sed -n '2,17p' "$0"; exit 2 ;;
esac
