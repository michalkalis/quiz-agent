"""Tiny client for control.sh (iPhone X). Touches go by screen position (points, 375x812);
TikTok's elements are never read, because reading them hangs while a video plays.
Steps separated by ' ; ': open <bundle> | tap x y | swipe x1 y1 x2 y2 | shot <png> | sleep s | home | url <address> | type <text>
Every touch and typing first checks that only an app from ALLOWED is in front, otherwise it stops."""

import base64
import json
import os
import subprocess
import sys
import time
import urllib.request as r
from pathlib import Path

B = "http://127.0.0.1:8100"


def c(m, p, b=None, t=15):
    q = r.Request(
        B + p,
        method=m,
        data=json.dumps(b).encode() if b is not None else None,
        headers={"Content-Type": "application/json"},
    )
    try:
        return json.load(r.urlopen(q, timeout=t))
    except r.HTTPError as e:
        return json.load(e)


S = c("GET", "/status").get("sessionId")
if not S:
    S = c(
        "POST",
        "/session",
        {"capabilities": {"alwaysMatch": {"shouldWaitForQuiescence": False}}},
    )["sessionId"]
c(
    "POST",
    f"/session/{S}/appium/settings",
    {
        "settings": {
            "defaultActiveApplication": "com.apple.springboard",
            "respectSystemAlerts": False,
            "waitForIdleTimeout": 0,
            "animationCoolOffTimeout": 0,
        }
    },
)
ALLOWED = {
    "com.apple.mobilesafari",
    "com.zhiliaoapp.musically",
    "com.apple.Preferences",
    "com.apple.mobileslideshow",
}


def check_front():
    U = subprocess.run(
        [
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "control.sh"),
            "udid",
        ],
        capture_output=True,
        check=False,
        text=True,
    ).stdout.strip()
    o = subprocess.run(
        [
            os.path.expanduser("~/tools/pmd3/bin/pymobiledevice3"),
            "developer",
            "dvt",
            "proclist",
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=20,
        env={**os.environ, "PYMOBILEDEVICE3_UDID": U},
    ).stdout
    f = {
        d.get("bundleIdentifier")
        for d in json.loads(o)
        if d.get("isApplication")
        and d.get("foregroundRunning")
        and d.get("bundleIdentifier")
    }
    if not f & ALLOWED or f - ALLOWED:
        sys.exit(f"STOP: {f} in front, not only an allowed app")


def touch(pts, ms):
    check_front()
    a = [
        {"type": "pointerMove", "duration": 0, "x": pts[0], "y": pts[1]},
        {"type": "pointerDown"},
        {"type": "pause", "duration": 60},
    ]
    if len(pts) == 4:
        a.append({"type": "pointerMove", "duration": ms, "x": pts[2], "y": pts[3]})
    a.append({"type": "pointerUp"})
    v = c(
        "POST",
        f"/session/{S}/actions",
        {
            "actions": [
                {
                    "type": "pointer",
                    "id": "f",
                    "parameters": {"pointerType": "touch"},
                    "actions": a,
                }
            ]
        },
    ).get("value")
    if v:
        print(v.get("error"), v.get("message", "")[:200])


for step in " ".join(sys.argv[1:]).split(" ; "):
    k, *v = step.split()
    t = time.time()
    if k == "open":
        c("POST", "/wda/apps/launchUnattached", {"bundleId": v[0]})
    elif k == "tap":
        touch([int(x) for x in v], 0)
    elif k == "swipe":
        touch([int(x) for x in v], 350)
    elif k == "shot":
        Path(v[0]).write_bytes(base64.b64decode(c("GET", "/screenshot")["value"]))
        subprocess.run(["sips", "-Z", "812", v[0]], capture_output=True, check=False)
    elif k == "sleep":
        time.sleep(float(v[0]))
    elif k == "url":
        print(c("POST", f"/session/{S}/url", {"url": v[0]}).get("value"))
    elif k == "type":  # into the field that has the cursor
        check_front()
        typed = c(
            "POST",
            f"/session/{S}/wda/keys",
            {"value": list(" ".join(v)), "frequency": 10},
            40,
        )
        if typed.get("value"):
            sys.exit(f"typing failed: {str(typed['value'])[:200]}")
    elif k == "home":
        c("POST", "/wda/homescreen", {})
    print(k, round(time.time() - t, 1), "s")
