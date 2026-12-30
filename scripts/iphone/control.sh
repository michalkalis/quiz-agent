#!/bin/zsh
# Control of the spare iPhone X over USB (WebDriverAgent). Reachable only at 127.0.0.1:8100.
# Refuses any other device: never touches the founder's personal iPhone.
# Setup and limits: docs/setup/iphone-control.md
# Usage: control.sh udid | start | stop | status
MODEL=iPhone10,6
D=~/tools/wda-run; mkdir -p $D
target() {
  local u
  for u in $(idevice_id -l | sort -u); do   # -l = USB only, no Wi-Fi devices
    [ "$(ideviceinfo -s -u $u -k ProductType 2>/dev/null)" = "$MODEL" ] && { echo $u; return 0; }
  done
  echo "iPhone X ($MODEL) not found on USB" >&2; return 1
}
stop() { for p in wda proxy; do [ -f $D/$p.pid ] && kill $(cat $D/$p.pid) 2>/dev/null; rm -f $D/$p.pid; done }
case $1 in
udid) target ;;
start) U=$(target) || exit 1; stop
  export PYMOBILEDEVICE3_UDID=$U
  P=$HOME/tools/pmd3/bin/pymobiledevice3
  [ "$($P amfi developer-mode-status 2>/dev/null | tail -1)" = true ] || { echo "Developer Mode is off on the iPhone X"; exit 1; }
  $P mounter auto-mount > $D/mount.log 2>&1   # Apple developer image, gone after a phone restart
  nohup $P developer dvt xcuitest --env USE_IP=127.0.0.1 --env USE_PORT=8100 com.missinghue.wda.runner.xctrunner > $D/wda.log 2>&1 &
  echo $! > $D/wda.pid
  nohup iproxy -u "$U" -s 127.0.0.1 8100:8100 > $D/proxy.log 2>&1 &
  echo $! > $D/proxy.pid ;;
stop) stop ;;
status) curl -s -m 5 http://127.0.0.1:8100/status || echo "not running" ;;
esac
