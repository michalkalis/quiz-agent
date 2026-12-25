#!/usr/bin/env bash
# Point this Mac's prod tools at the Hetzner server (#222 — moving the backend to
# Hetzner). Rewrites two lines of the repo-root .env, for example after a password
# change on the server:
#   PROD_DATABASE_URL  localhost:15432 form
#   PROD_REDIS_URL     localhost:16379 form
# Passwords go server -> file over stdin and are never printed or put on a
# command line.
#
# Usage: infra/hetzner/local-prod-env.sh [ssh-host]
# Afterwards restart the mba backup worker: session_worker_local.sh install-launchd
set -euo pipefail
HOST="${1:-trubbo-prod}"
ENV_FILE="${TRUBBO_ENV_FILE:-$(cd "$(dirname "$0")/../.." && pwd)/.env}"
[ -f "$ENV_FILE" ] || { echo "no $ENV_FILE" >&2; exit 1; }

# Two lines on stdin: Postgres password, Redis password.
ssh "$HOST" 'cd trubbo/repo/infra/hetzner/env && . ./postgres.env && . ./redis.env &&
  printf "%s\n%s\n" "$POSTGRES_PASSWORD" "$REDIS_PASSWORD"' | ENV_FILE="$ENV_FILE" python3 -c '
import os, re, sys
path = os.environ["ENV_FILE"]
lines = open(path).read().splitlines()
pg, redis = (sys.stdin.readline().strip(), sys.stdin.readline().strip())
if not pg or not redis:
    sys.exit("could not read the server passwords")
want = {
    "PROD_DATABASE_URL": f"postgres://postgres:{pg}@localhost:15432/quiz_pack",
    "PROD_REDIS_URL": f"redis://:{redis}@localhost:16379/0",
}
out, done = [], set()
for line in lines:
    m = re.match(r"([A-Z_]+)=", line)
    if m and m.group(1) in want:
        out.append(f"{m.group(1)}={want[m.group(1)]}")
        done.add(m.group(1))
    else:
        out.append(line)
out += [f"{k}={v}" for k, v in want.items() if k not in done]
tmp = path + ".tmp"
with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
    f.write("\n".join(out) + "\n")
os.replace(tmp, path)
print(".env now points at the server (" + ", ".join(sorted(want)) + ")")
'
