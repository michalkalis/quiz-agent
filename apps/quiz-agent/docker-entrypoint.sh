#!/bin/sh
# #207 task 207.24: the app runs as the unprivileged `app` user. A volume
# mounted at /data can be owned by root, so while still root, hand anything
# under /data not owned by `app` over to it, then drop privileges for the real
# command (uvicorn, or the deploy's `alembic upgrade head`).
set -e
if [ "$(id -u)" = "0" ]; then
    if [ -d /data ]; then
        find /data -xdev ! -user app -exec chown app:app {} +
    fi
    export HOME=/home/app
    exec setpriv --reuid=app --regid=app --init-groups -- "$@"
fi
exec "$@"
