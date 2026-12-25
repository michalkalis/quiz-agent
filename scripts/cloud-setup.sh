#!/usr/bin/env bash
# Prepares a Claude cloud VM (Ubuntu 24.04, root) so both backend test suites run
# as in .github/workflows/backend-ci.yml (#266). Installs only: the environment
# cache keeps files, not processes, so `scripts/backend-local.sh` starts Postgres
# and Redis in each session. Safe to rerun. No secrets are needed or read.
# Setup guide: docs/setup/claude-projects.md
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${TRUBBO_VENV:-/opt/trubbo-venv}"   # outside the clone: a fresh clone must not lose it
UV_VERSION=0.12.24                        # keep in step with backend-ci.yml
RUFF_VERSION=0.15.22                      # keep in step with backend-ci.yml
PGVECTOR_VERSION=0.8.2                    # what production runs (infra/hetzner/postgres/Dockerfile)
PGVECTOR_SHA256=69f4019389af05dc1c9548deb8628e62878e6e207c03907f2b8af2016472cdaa
OASDIFF_VERSION=1.33.0                    # keep in step with backend-ci.yml
OASDIFF_SHA256_amd64=43a4e328e2d13ba1552d760aa68d2485c75c5621f309f6ff64ae895188345247

[ "$(uname -s)" = Linux ] || { echo "cloud-setup.sh is for the Linux cloud VM only" >&2; exit 1; }
[ "$(id -u)" = 0 ] || { echo "cloud-setup.sh must run as root" >&2; exit 1; }
SECONDS=0
step() { echo "==> [${SECONDS}s] $*"; }
WORK="$(mktemp -d)"   # downloads and logs; small, left in place

step "download tools"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq || echo "warning: apt-get update reported errors, continuing" >&2
apt-get install -y -qq --no-install-recommends ca-certificates curl git python3-pip >"$WORK/apt.log" 2>&1 \
  || { tail -30 "$WORK/apt.log" >&2; exit 1; }

install_system() {
  apt-get install -y -qq --no-install-recommends jq ffmpeg build-essential redis-server \
    postgresql-16 postgresql-server-dev-16
  install_pgvector   # needs the Postgres headers from above
}

install_pgvector() {
  local ctl=/usr/share/postgresql/16/extension/vector.control
  grep -qs "default_version = '$PGVECTOR_VERSION'" "$ctl" && return 0
  curl -fsSL --retry 3 -o "$WORK/pgvector.tgz" \
    "https://github.com/pgvector/pgvector/archive/refs/tags/v${PGVECTOR_VERSION}.tar.gz"
  echo "$PGVECTOR_SHA256  $WORK/pgvector.tgz" | sha256sum -c --quiet -
  tar -xzf "$WORK/pgvector.tgz" -C "$WORK"
  # OPTFLAGS="": no -march=native, the cached snapshot may boot on another CPU.
  make -C "$WORK/pgvector-$PGVECTOR_VERSION" -j"$(nproc)" OPTFLAGS="" \
    PG_CONFIG=/usr/lib/postgresql/16/bin/pg_config install
}

install_oasdiff() {  # only the API contract check needs it
  command -v oasdiff >/dev/null && return 0
  [ "$(dpkg --print-architecture)" = amd64 ] || { echo "oasdiff skipped: pinned for amd64 only"; return 0; }
  curl -fsSL --retry 3 -o "$WORK/oasdiff.tgz" \
    "https://github.com/oasdiff/oasdiff/releases/download/v${OASDIFF_VERSION}/oasdiff_${OASDIFF_VERSION}_linux_amd64.tar.gz"
  echo "$OASDIFF_SHA256_amd64  $WORK/oasdiff.tgz" | sha256sum -c --quiet -
  tar -xzf "$WORK/oasdiff.tgz" -C /usr/local/bin oasdiff
}

install_python() {
  # A private uv at CI's version, so the image's own uv version never matters.
  python3 -m pip install -q --break-system-packages --root-user-action=ignore \
    --target /opt/trubbo-uv --upgrade "uv==$UV_VERSION"
  local uv=/opt/trubbo-uv/bin/uv
  # Straight from GitHub: uv's own download host is not on the cloud allowlist.
  UV_PYTHON_INSTALL_MIRROR=https://github.com/astral-sh/python-build-standalone/releases/download \
    "$uv" python install -q 3.13
  [ -x "$VENV/bin/python" ] || "$uv" venv -q --python 3.13 "$VENV"
  cd "$ROOT"
  "$uv" export -q --locked --all-packages --all-extras --no-hashes \
    --no-emit-package quiz-system -o "$WORK/requirements.txt"
  "$uv" pip install -q --python "$VENV/bin/python" -r "$WORK/requirements.txt" \
    pytest pytest-cov pytest-asyncio httpx "ruff==$RUFF_VERSION"
}

# `set -e` is ignored inside a function used in an || list, so each job runs in
# its own `bash -e` subshell in the background and is judged by `wait`.
step "Postgres + pgvector, oasdiff and Python packages (in parallel)"
( set -e; install_system )  >"$WORK/system.log" 2>&1 & p1=$!
( set -e; install_oasdiff ) >"$WORK/oasdiff.log" 2>&1 & p2=$!
( set -e; install_python )  >"$WORK/python.log" 2>&1 & p3=$!
failed=""
wait "$p1" || failed="$failed system"
wait "$p2" || failed="$failed oasdiff"
wait "$p3" || failed="$failed python"
for job in $failed; do echo "FAILED: $job" >&2; tail -30 "$WORK/$job.log" >&2; done
[ -z "$failed" ] || exit 1

step "database role"
service postgresql start >/dev/null
for _ in $(seq 30); do pg_isready -q -h localhost && break; sleep 1; done
# Same throwaway login as CI; superuser because migrations create the extension.
runuser -u postgres -- psql -qv ON_ERROR_STOP=1 -c "DO \$\$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='quiz') THEN
    CREATE ROLE quiz LOGIN SUPERUSER PASSWORD 'quiz'; END IF; END \$\$"
service postgresql stop >/dev/null   # leave a clean data directory for the snapshot

step "done; next: scripts/backend-local.sh test"
