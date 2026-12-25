---
name: verify
description: Verify an iOS app change by building it, running it on the simulator, driving the changed flow and looking at a screenshot. Mac only; in a Linux cloud thread it says what to hand over.
---

# Verify the iOS app

**Mac only.** Xcode and the simulators exist only there. Conventions: `.claude/rules/ios.md`.

## In a cloud thread (Linux)

Only these run: `python3 scripts/lint-a11y-ids.py`, `lint-design-tokens.py`, `lint-interface-language.py`, `lint-carplay-isolation.py`, and `/verify-api`. Then push, open the PR and ask the project to run this skill in a **thread on the Mac**. Until that ran, or iOS CI at least passed on the PR, the change is **NOT VERIFIED**. CI covers tests, not the look.

## 1. Tests for what you touched

```bash
cd apps/ios-app/Hangs && xcodebuild test -scheme Hangs-Local \
  -destination 'platform=iOS Simulator,name=iPhone 18 Pro' -parallel-testing-enabled NO \
  -only-testing:HangsTests/<SuiteName> > /tmp/ios-test.log 2>&1; tail -20 /tmp/ios-test.log
```

Or the `ios-tester` agent. Default DerivedData, never a new `-derivedDataPath` per run. A snapshot difference is a bug or a deliberate re-record, never something to re-record until green.

## 2. Drive the changed flow

**Mute the Mac first** (`osascript -e "set volume output muted true"`): the app speaks. Playing sound out loud needs the founder's yes in this session.

Do not drive the simulator from this context; delegate to the `ios-ui-driver` agent and give it:
- the steps from Home to the changed screen, by accessibility identifier, and what must be on it;
- launch mode: `--ui-test` (mock services, speech simulated on `127.0.0.1:9999`, table in `docs/testing/regression-scenarios.md`). To see bad network use `--ui-test-network`;
- scheme `Hangs-Local`, configuration `Debug-Local`, simulator iPhone 18 Pro. Use existing simulators only, never create or clone one;
- "take a screenshot of the changed screen, judge it by `docs/testing/screenshot-verify-procedure.md`, save it, return the verdict and the path".

With the real local backend instead of mocks: `AGENT_PORT=8002 scripts/backend-local.sh up` (the port `Hangs-Local` calls), launch without `--ui-test`. AI grading and voices are not available there.

A flow frozen as a scenario: `scripts/run-rs-suite.sh`; one not frozen yet: `/regression RS-NN`.

## 3. Look at the screenshot yourself

Open the saved picture when layout, colour or text changed. Text change: check sk, cs and en for clipping. Also check the way out: what the player sees when the call is slow or fails.

## Verified means

Touched tests green with none skipped, the driver reached the changed screen and found the expected elements, the picture was looked at. Report the steps, the verdict and the picture path.

Cannot be verified on a simulator, so always list as **NOT verified** when touched: microphone and speech recognition quality, real purchases, CarPlay, push notifications, Bluetooth and calls interrupting audio. Those are for the founder's TestFlight test; do not start a TestFlight build yourself.
