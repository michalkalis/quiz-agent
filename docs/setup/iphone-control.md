# Controlling the spare iPhone from the agent Mac

The agent Mac drives a spare **iPhone X (iOS 16.7)** over the cable: taps, swipes, screenshots, saving a video to Photos. First used 2026-12-30 (#210 — social marketing on networks).

## Limits (founder, 2026-12-30)

- **Only the iPhone X.** The founder's personal iPhone is off limits, over Wi-Fi too. `control.sh` picks a device by model, on USB only, and refuses anything else.
- **Nothing goes public without the founder's yes to that finished post.** No automatic likes, follows or comments. A captcha or a security notice: stop.
- **Sound** only in the daytime and quiet.
- Do not read messages, notifications or other people's photos. Delete screenshots that show private content.
- Trubbo itself needs iOS 26, so it does not run on this phone. The website, TikTok and Instagram do.

## Use

```sh
scripts/iphone/control.sh start      # port 8100, on 127.0.0.1 only; the phone goes to its home screen
scripts/iphone/control.sh status
python3 scripts/iphone/touch.py "open com.zhiliaoapp.musically ; sleep 2 ; shot /tmp/a.png"
python3 scripts/iphone/touch.py "tap 338 751 ; sleep 2 ; shot /tmp/b.png"
scripts/iphone/control.sh stop       # always, so the phone can be used by hand
```

- Positions are points on a 375 x 812 screen; `shot` saves at that size. Look at a shot before every tap on a new screen: pop-ups appear without warning.
- `touch.py` stops when an app outside `ALLOWED` is in front.
- TikTok's elements are never read: that hangs for as long as a video plays.
- After a phone restart: unlock it, then `start` again.

## A video into Photos

Copying a file over the cable does not show up in Photos, and Safari's share menu on a plain mp4 has no "Save Video". What works:

1. Upload the mp4 and `scripts/iphone/save-video.html` (as `save.html`) next to each other in the public R2 bucket, outside any week folder.
2. `touch.py "url https://<bucket>/<folder>/save.html?v=<file>.mp4"`; the button shows the size in bytes once the file is loaded.
3. Tap the button, then **Save Video**. The saved file is byte for byte the original.

## Setup on a new Mac

Xcode 27 drives only iOS 17 and newer, so the phone runs a ready-made WebDriverAgent started by pymobiledevice3.

1. `brew install libimobiledevice libusbmuxd`; `uv venv ~/tools/pmd3 && uv pip install --python ~/tools/pmd3/bin/python pymobiledevice3` (11.84.0 works).
2. Download `WebDriverAgentRunner-Runner.zip` of release v16.15.3 from `appium/WebDriverAgent`. Set the bundle id to `com.missinghue.wda.runner.xctrunner` (the inner `.xctest`: without `.xctrunner`), add a development profile that lists the phone, sign the `.xctest` first and the app second.
3. `pymobiledevice3 apps install Runner.app` with `PYMOBILEDEVICE3_UDID` set to the output of `control.sh udid`.
4. On the phone: Trust this computer, Settings > Privacy & Security > Developer Mode (restarts), Auto-Lock > Never. The passcode is typed only by the founder.

## Publishing on TikTok (done once by hand-driven steps, 2026-12-31)

Publishing needs the founder's own yes for that video. Steps that worked: profile (check the account) → + → pick the video → Next → description → More → Post. It took about 8 minutes, no passcode, no captcha.

- TikTok adds music by itself: remove it on the edit screen.
- Type the caption with the `type` step, then pick the last hashtag from the suggestions and tap the grey area to close the keyboard.
- "AI-generated content" is under More; check it again right before Post.
- The app offers no scheduling on the post screen.
- Tap Post once. If the result is unclear, look at the profile and drafts, never tap again.
- A message banner can slide under a tap near the top of the screen and open another app. Turn on Do Not Disturb on the phone before a run.
- Verify from outside without login: `uvx yt-dlp --flat-playlist --playlist-items 1:1 --print "%(url)s %(duration)s" https://www.tiktok.com/@trubboskcz`. The video appears within about a minute.
- On tall phones TikTok fills the height and cuts the sides of a 9:16 video, and its buttons cover the right edge: keep text further from the edges.
