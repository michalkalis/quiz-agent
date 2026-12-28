//
//  UITestSupport.swift
//  Hangs
//
//  Active only in DEBUG builds when launched with `--ui-test`.
//  Wires deterministic mock services and exposes a registry so the
//  hangs-test:// URL scheme handler can inject a spoken answer, a voice
//  command or an audio interruption without real audio input.
//

#if DEBUG

    import Clocks
    import Foundation
    import Network
    import os
    import UIKit

    @MainActor
    enum UITestSupport {
        /// True iff the app was launched with `--ui-test` in `CommandLine.arguments`.
        static var isUITesting: Bool {
            CommandLine.arguments.contains("--ui-test")
        }

        /// #264.2: `--ui-test-no-animations` switches UIKit/SwiftUI animations off,
        /// so a slow CI runner never taps a control that is still sliding in.
        /// Without the argument nothing changes.
        static func disableAnimationsIfRequested() {
            guard isUITesting, CommandLine.arguments.contains("--ui-test-no-animations") else { return }
            UIView.setAnimationsEnabled(false)
        }

        /// The live mocks registered by `makeMockServices()`. A spoken answer is
        /// injected through them (#208.8): the "mic" delivers a short clip and
        /// the end of speech, and the "server" hears the injected transcript.
        private static var mockNetwork: MockNetworkService?
        private static var mockRooms: MockRoomService?
        /// #235.5: calls held since launch (`--ui-test-network-hold`) or
        /// since `network/hold`.
        private static var launchHolds: [NetworkHold] = []
        /// #212: where a test's join link lands, as if the player opened it.
        weak static var roomInvites: RoomInviteInbox?
        /// #232: where `shared/open` delivers a quiz link.
        weak static var sharedQuizInbox: SharedQuizInbox?
        /// #213.8: the host's game-together rules, emptied once per launch so
        /// every RS run starts from the defaults (a test's change never leaks).
        static let roomSettingsDefaults: UserDefaults = {
            let name = "ui-test-room-settings"
            let defaults = UserDefaults(suiteName: name) ?? .standard
            defaults.removePersistentDomain(forName: name)
            return defaults
        }()

        private static var mockSilence: MockSilenceDetectionService?
        /// `/recording/interrupt` drives a phone call through it, along the
        /// same routing the real `AudioService` uses.
        private static var mockAudio: MockAudioService?

        /// Live command sink registered by `AppState.sharedQuizViewModel()` when
        /// `--ui-test` is active (issue #111 T3). Routes a transcript straight into
        /// `VoiceCommandCoordinator.handleCommandTranscript` — the real `handleRecognizedCommand`
        /// → `routeCommand` pipeline — so voice-driven navigation is UI-testable even
        /// though the recognizer under `--ui-test` is an `.unavailable` mock
        /// that never yields transcripts.
        private static var commandSink: (@MainActor (String) async -> Void)?

        /// Strong reference to the loopback HTTP listener (kept alive for the app lifetime).
        private static var listener: NWListener?

        /// Build a fully-mocked service graph pre-populated with default fixtures
        /// so a quiz can be started end-to-end without a backend or audio hardware.
        static func makeMockServices() -> (
            network: NetworkServiceProtocol,
            audio: AudioServiceProtocol,
            persistence: PersistenceStoreProtocol,
            silence: SilenceDetectionServiceProtocol,
            rooms: RoomServiceProtocol
        ) {
            let network = MockNetworkService()
            network.mockSession = QuizResponse.previewStartQuiz.session
            network.mockResponse = QuizResponse.previewStartQuiz
            network.tracksSessionScore = true
            // #117 RS-60: a pack's quiz opens with a question of its own, so a
            // scenario can tell it from an ordinary quiz.
            let plainStart = QuizResponse.previewStartQuiz
            network.mockPackResponse = QuizResponse(
                success: plainStart.success, message: plainStart.message, session: plainStart.session,
                currentQuestion: Question.previewHard, evaluation: nil,
                feedbackReceived: plainStart.feedbackReceived, audio: plainStart.audio
            )

            if CommandLine.arguments.contains("--ui-test-incorrect") {
                network.mockTextInputResponse = QuizResponse.previewAnswerIncorrect
            } else {
                network.mockTextInputResponse = QuizResponse.previewAnswerCorrect
            }
            // RS-58 (#267): the first question is about a sound.
            if CommandLine.arguments.contains("--ui-test-sound-question") {
                let start = QuizResponse.previewStartQuiz
                network.mockResponse = QuizResponse(
                    success: start.success, message: start.message, session: start.session,
                    currentQuestion: Question.previewSound, evaluation: nil,
                    feedbackReceived: start.feedbackReceived, audio: start.audio
                )
            }
            // RS-57: the question after an answer or skip is multiple choice, so
            // the quick-game note can be seen over answer tiles.
            if CommandLine.arguments.contains("--ui-test-mcq-after-answer"),
               let answer = network.mockTextInputResponse
            {
                network.mockTextInputResponse = QuizResponse(
                    success: answer.success,
                    message: answer.message,
                    session: answer.session,
                    currentQuestion: Question.previewMCQ,
                    evaluation: answer.evaluation,
                    feedbackReceived: answer.feedbackReceived,
                    audio: answer.audio
                )
            }

            SharedQuizFixtures.configure(network)
            FamilyModeFixtures.configure(network)
            FamilyModeFixtures.configureExtraCategories(network)

            if CommandLine.arguments.contains("--ui-test-paywall") {
                network.createSessionError = NetworkError.quotaLimitReached(QuotaLimitError(
                    error: "quota_limit_reached",
                    questionsUsed: 5,
                    questionsLimit: 5,
                    resetsAt: "2099-01-01T08:00:00.000Z",
                    upgradeAvailable: true
                ))
            }

            // #240.9 RS-45: the monthly limit reached on the first answer; the
            // server's 429 carries that answer's verdict.
            if CommandLine.arguments.contains("--ui-test-quota-mid-round") {
                let limit = NetworkError.quotaLimitReached(QuotaLimitError(
                    error: "quota_limit_reached",
                    questionsUsed: 5,
                    questionsLimit: 5,
                    resetsAt: "2099-01-01T08:00:00.000Z",
                    upgradeAvailable: true,
                    evaluation: Evaluation(
                        userAnswer: "Paris", result: .correct, points: 1,
                        correctAnswer: "Paris", questionId: nil, explanation: nil
                    )
                ))
                network.submitTextInputError = limit
            }

            // 2026-11-21 RS-47: the free voice answers are used up; every voice
            // upload meets the server's 429 `voice_limit_reached`.
            if CommandLine.arguments.contains("--ui-test-voice-limit") {
                network.submitVoiceAnswerError = NetworkError.voiceLimitReached(VoiceLimitError(
                    code: VoiceLimitError.reachedCode, voiceAnswersUsed: 30, voiceAnswersLimit: 30,
                    resetsAt: "2099-01-01T00:00:00+00:00"
                ))
            }

            // #256 RS-51: the voice-only limit with no voice answers left, so
            // the notice stands from the first question.
            if CommandLine.arguments.contains("--ui-test-voice-only-spent") {
                var usage = UsageInfo(
                    userId: "mock-subject", isPremium: false, questionsUsed: 40, questionsLimit: 150,
                    remaining: 110, resetsAt: "2099-01-01T00:00:00+00:00", subscriptionStatus: "none", creditBalance: 0
                )
                usage.voiceOnly = true
                usage.monthlyVoiceLimit = 100
                usage.monthlyVoiceUsed = 100
                usage.monthlyVoiceRemaining = 0
                network.stubbedUsage = usage
            }

            // #123 Track B: seed the Home entitlement card's key visuals for the
            // screenshot-verify sweep. /usage is mocked, so stub the payload (or
            // stall it) instead of hitting a backend. Combine with `--ui-test`.
            if CommandLine.arguments.contains("--ui-test-plan-free-credits") {
                // The money shot: 12 monthly free + 100 pack credits → "112"
                // combined total, two-tone blue+purple track.
                network.stubbedUsage = UsageInfo(
                    userId: "mock-subject", isPremium: false, questionsUsed: 18,
                    questionsLimit: 30, remaining: 12,
                    resetsAt: ISO8601DateFormatter().string(from: Date().addingTimeInterval(3 * 86400)),
                    subscriptionStatus: "none", creditBalance: 100
                )
            }
            if CommandLine.arguments.contains("--ui-test-plan-subscriber") {
                network.stubbedUsage = UsageInfo(
                    userId: "mock-subject", isPremium: false, questionsUsed: 130,
                    questionsLimit: 1000, remaining: 870,
                    resetsAt: ISO8601DateFormatter().string(from: Date().addingTimeInterval(30 * 86400)),
                    subscriptionStatus: "active", creditBalance: 0
                )
            }
            if CommandLine.arguments.contains("--ui-test-plan-loading") {
                // Never-resolving /usage → the card holds its loading placeholder
                // so the loading→loaded frame-stability can be verified.
                network.gates[.getUsage] = { try? await Task.sleep(for: .seconds(600)) }
            }

            // #205: the daily challenge flags (DailyChallengeFixtures).
            DailyChallengeFixtures.configure(network)
            // #235.1: a bad network (`--ui-test-network slow` etc., see
            // MockNetworkService+Conditions).
            network.applyLaunchNetworkCondition()
            // #235.5: `--ui-test-network-hold <name,name>` keeps those calls in
            // flight from launch until `/network/release`, however long the
            // test runner takes to reach the screen (a fixed delay can run out
            // while XCUITest waits for the app to idle).
            if let index = CommandLine.arguments.firstIndex(of: "--ui-test-network-hold"),
               index + 1 < CommandLine.arguments.count
            {
                launchHolds = CommandLine.arguments[index + 1].split(separator: ",").map { name in
                    guard let call = MockNetworkCall(rawValue: String(name)) else {
                        preconditionFailure("--ui-test-network-hold: unknown call \(name)")
                    }
                    return network.hold(call)
                }
            }

            let audio = MockAudioService()
            let persistence = MockPersistenceStore()
            // #257.4: a fresh install (nothing is asked yet, so turning Voice on
            // on Home shows the explanation), and a microphone that will be
            // refused when asked.
            if CommandLine.arguments.contains("--ui-test-first-run") {
                persistence.hasCompletedOnboarding = false
                UserDefaults.standard.removeObject(forKey: AIProcessingConsent.consentedAtKey)
                audio.micPermissionStatus = .undetermined
            }
            if CommandLine.arguments.contains("--ui-test-mic-refused") {
                audio.micPermissionResult = false
            }

            // #125: these were two independent `if` blocks where `--ui-test-long`
            // overwrote `--ui-test-mcq`, so the shape that actually broke in the
            // field — a long stem competing with four fixed-height option cards —
            // could not be seeded at all. Compose them instead.
            let wantsMCQ = CommandLine.arguments.contains("--ui-test-mcq")
            let wantsLong = CommandLine.arguments.contains("--ui-test-long")
            // #179 finding 10: the other MCQ overflow — an ordinary stem with
            // four multi-line OPTIONS. Its own flag, because it is the options
            // that must be long here, not the stem.
            if CommandLine.arguments.contains("--ui-test-mcq-long-options") {
                network.mockSession = QuizResponse.previewStartQuizMCQLongOptions.session
                network.mockResponse = QuizResponse.previewStartQuizMCQLongOptions
            } else {
                switch (wantsMCQ, wantsLong) {
                case (true, true):
                    network.mockSession = QuizResponse.previewStartQuizMCQLong.session
                    network.mockResponse = QuizResponse.previewStartQuizMCQLong
                case (true, false):
                    network.mockSession = QuizResponse.previewStartQuizMCQ.session
                    network.mockResponse = QuizResponse.previewStartQuizMCQ
                case (false, true):
                    network.mockSession = QuizResponse.previewStartQuizLong.session
                    network.mockResponse = QuizResponse.previewStartQuizLong
                case (false, false):
                    break
                }
            }

            var seededSettings = QuizSettings.default
            // Disable the 10s auto-confirm timer under UI test. Edit-flow scenarios
            // (RS-06/07/08) drive the confirmation sheet through accessibility-tree
            // taps and field typing; the timer fires before they can land.
            seededSettings.autoConfirmEnabled = false
            // #200: auto-record is always on, so the think window is what opens
            // the mic under UI test (recording is then driven by an injected
            // spoken answer). Voice scenarios keep the 30 s the retired answer timer
            // gave them — they tap Record well inside it.
            // MCQ: a short window so recording auto-starts within ~1s (no mic
            // button in redesigned UI). #125: the long-stem MCQ fixture needs an
            // observable PRE-reveal window (options + listening pill still hidden
            // while the countdown runs), so that combination gets a few seconds.
            seededSettings.thinkingTime = wantsMCQ ? (wantsLong ? 5 : 1) : 30
            // #243.8 made "right after the verdict" the default; the result
            // scenarios keep the 8 s pause they were written against.
            seededSettings.autoAdvanceDelay = 8
            // #264 RS-52: a slow CI runner can take longer than 8 s to land a
            // tap on the room's Next, so the reveal waits for the tap.
            if CommandLine.arguments.contains("--ui-test-room-long-reveal") {
                seededSettings.autoAdvanceDelay = 600
            }
            // #190: store-screenshot mode — listing-quality content in the quiz
            // language, calm frames (no ticking pills), populated Home.
            if StoreScreenshotFixtures.isActive {
                let language = StoreScreenshotFixtures.quizLanguage
                let content = StoreScreenshotFixtures.content(forQuizLanguage: language)
                let open = StoreScreenshotFixtures.openQuestion(content, language: language)
                let mcq = StoreScreenshotFixtures.mcqQuestion(content, language: language)
                let first = wantsMCQ ? mcq : open
                let start = StoreScreenshotFixtures.quizResponse(question: first)
                network.mockSession = start.session
                network.mockResponse = start
                network.mockTextInputResponse = StoreScreenshotFixtures.quizResponse(
                    question: mcq,
                    evaluation: StoreScreenshotFixtures.correctEvaluation(content, questionId: open.id),
                    answered: 1, correct: 1
                )
                network.stubbedUsage = StoreScreenshotFixtures.usage
                seededSettings.language = language
                // No ticking pills: thinking / auto-advance countdowns never
                // start — the scenes are seeded statically in AppState.
            }
            // #257.4: voice is set OFF explicitly here: these tests turn the Voice
            // tile on to exercise the permission flow (a real first launch has
            // voice on since 2026-12-20, its first Start asks instead).
            if CommandLine.arguments.contains("--ui-test-first-run") {
                seededSettings.silentMode = true
                seededSettings.quickGame = true
            }
            persistence.savedSettings = seededSettings
            // #200 RS-24: the Home pack (the mock's delivered one) already played
            // through on this phone, so its play control asks before starting over.
            if CommandLine.arguments.contains("--ui-test-pack-played-through"),
               let packId = OrderSnapshot.mockDelivered.packId
            {
                for index in 0 ..< OrderSnapshot.mockDelivered.targetCount {
                    persistence.markPackQuestionPlayed("played_\(index)", packId: packId)
                }
            }

            // Silence mock seeded `.unavailable`: keeps the command-listener hint
            // (and, before #179 D1, the ListenBar itself) hidden exactly as the
            // old `nil` service did — a default `.ready` mock would arm the
            // listener window across every `--ui-test` scenario.
            //
            // `--ui-test-commands-ready` opts a scenario INTO the armed listener.
            // Since #179 D1 the bar is always on screen and only its command
            // CHIPS depend on the listener being armed, so verifying the chips
            // needs a way to arm it without a real recognizer.
            let silence = MockSilenceDetectionService()
            if !CommandLine.arguments.contains("--ui-test-commands-ready") {
                silence.commandAvailability = .unavailable(reason: "UI-test mock")
            }
            // #257.4: a fresh install has not been asked for speech recognition either.
            if CommandLine.arguments.contains("--ui-test-first-run") {
                silence.commandAvailability = .permissionNeeded
            }

            // #212: a scripted room. The host's start goes through the mock
            // network; a guest's host is driven by `hangs-test://room/...`.
            let rooms = MockRoomService()
            network.onStartQuiz = { [rooms] in rooms.beginGame() }
            if CommandLine.arguments.contains("--ui-test-room-nearby") {
                rooms.nearby = [NearbyRoom(roomId: MockRoomService.roomId, hostName: "Michal", hostColor: "#ff6b2c", playerCount: 1)]
            }
            if CommandLine.arguments.contains("--ui-test-room-full") {
                rooms.extraGuests = ["Peťo", "Zuzka"]
                #if DEBUG
                    // Store screenshots: lobby names that read naturally in the app language.
                    switch StoreScreenshotFixtures.isActive ? StoreScreenshotFixtures.quizLanguage : "" {
                    case "en": (rooms.otherName, rooms.extraGuests) = ("Emma", ["Jack", "Mia"])
                    case "cs": rooms.extraGuests = ["Petr", "Zuzka"]
                    default: break
                    }
                #endif
            }
            if CommandLine.arguments.contains("--ui-test-room-round") {
                rooms.revealMode = .round
            }
            // #256.6b: the pack is still being made; the game waits after question 1.
            if CommandLine.arguments.contains("--ui-test-room-pack-making") {
                rooms.awaitsAfterQuestion = 1
            }
            // RS-54: the report detour (menu, sheet, thank-you) can outlast the
            // 20 s answer window on a slow CI runner; the mock never reveals at
            // time-out, so the question would sit on "Time's up" for good.
            if CommandLine.arguments.contains("--ui-test-room-long-answer") {
                rooms.answerWindowMs = 600_000
            }

            mockNetwork = network
            mockSilence = silence
            mockAudio = audio
            mockRooms = rooms

            Logger.quiz.info("🧪 UITestSupport: mock services wired (autoConfirmEnabled=false)")
            return (network, audio, persistence, silence, rooms)
        }

        /// #213.4: the Profile's stat cards: a seasoned player, or with
        /// `--ui-test-profile-new` one on the way to the first recap.
        static func makeMockPlayerStats() -> PlayerStatsServiceProtocol {
            let isNew = CommandLine.arguments.contains("--ui-test-profile-new")
            return MockPlayerStatsService(
                results: [.success(isNew ? .mockNewPlayer : .mockSeasoned)],
                recaps: [.success(isNew ? [] : [.mockOctober])]
            )
        }

        /// The player says `text` into the open answer recording (#208.8). The
        /// real batch path runs: the capture receives half a second of audio,
        /// the VAD reports the end of speech, the coordinator uploads the WAV,
        /// and the mock server hears `text` and grades it. Returns false —
        /// the seam fails loudly — when no answer recording is armed within
        /// `armWaitMs`. The default covers the few hops after the probe reads
        /// `recording`. A longer wait lets a test speak into a recording that a
        /// tap is about to open (RS-07): XCUITest can stall a minute per step,
        /// far longer than that recording waits for speech.
        @discardableResult
        static func injectSpokenAnswer(_ text: String, armWaitMs: Int = 3000) async -> Bool {
            guard let network = mockNetwork, let silence = mockSilence else {
                Logger.quiz.error("🧪 UITestSupport: injectSpokenAnswer called but no mocks are registered")
                return false
            }
            // The capture arms a few hops after the probe reads `recording`
            // (engine start, detector session): wait for it, bounded.
            var waitedMs = 0
            while !(silence.isAnswerCaptureActive && silence.isAnswerDetectionActive), waitedMs < armWaitMs {
                try? await Task.sleep(for: .milliseconds(50))
                waitedMs += 50
            }
            guard silence.isAnswerCaptureActive else {
                Logger.quiz.error("🧪 UITestSupport: injectSpokenAnswer found no armed answer recording")
                return false
            }
            network.nextVoiceTranscript = text
            silence.simulateSilenceEvent(.speechStarted)
            // 0.5 s of 16 kHz 16-bit silence: past the "nothing captured" floor.
            silence.simulateAnswerAudio(Data(count: Int(silence.answerAudioSampleRate)))
            silence.simulateSilenceEvent(.silenceAfterSpeech(duration: 1.0))
            return true
        }

        /// Register the live command sink. Called by `AppState.sharedQuizViewModel()`
        /// once the real `QuizViewModel` exists. A later registration replaces the
        /// former (idempotent).
        static func registerCommandSink(_ sink: @escaping @MainActor (String) async -> Void) {
            commandSink = sink
        }

        /// Route an arbitrary transcript to the registered command sink.
        /// Returns false if no sink has been registered (e.g., not in UI test mode).
        @discardableResult
        static func handleCommand(_ text: String) async -> Bool {
            guard let commandSink else {
                Logger.quiz.error("🧪 UITestSupport: handleCommand called but no command sink is registered")
                return false
            }
            await commandSink(text)
            return true
        }

        /// #235.5: the network changes mid-run, so a scenario can lose it and
        /// get it back. `profile` is a `--ui-test-network` profile (3 s for
        /// slow / dropped) or `clear`; `calls` names the mock calls it hits.
        /// Without `calls` it hits every call and the game together's polls,
        /// which fail with the error the profile throws (a poll cannot be
        /// slowed). An unknown name answers 404, as at launch.
        private static func changeNetworkCondition(profile: String, calls names: String?) async -> Bool {
            guard let mockNetwork, let mockRooms else { return false }
            var condition: NetworkCondition?
            if profile != "clear" {
                guard let parsed = NetworkCondition(profile: profile, delay: .seconds(3)) else { return false }
                condition = parsed
            }
            guard let names else {
                mockNetwork.setNetworkCondition(condition)
                do {
                    try await condition?.apply(clock: AnyClock(ImmediateClock()))
                    mockRooms.stateError = nil
                } catch {
                    mockRooms.stateError = error
                }
                return true
            }
            let calls = names.split(separator: ",").compactMap { MockNetworkCall(rawValue: String($0)) }
            guard calls.count == names.split(separator: ",").count else { return false }
            mockNetwork.setNetworkCondition(condition, for: calls)
            return true
        }

        /// Route a `hangs-test://` URL to the appropriate mock action.
        ///
        /// Supported URLs:
        /// - `hangs-test://stt/committed?text=foo` → the player answers "foo" into
        ///   the open recording (`injectSpokenAnswer`; the path name predates #208.8);
        ///   `&wait=<seconds>` waits that long for the recording to open (default 3)
        /// - `hangs-test://stt/connected`          → readiness ping, no effect
        /// - `hangs-test://recording/interrupt`    → an audio interruption (phone
        ///   call) hits the recording
        /// - `hangs-test://room/join?text=<token>` → the join link opens (#212)
        /// - `hangs-test://shared/open?text=<token>` → a friend's quiz link opens (#232)
        /// - `hangs-test://room/start`, `hangs-test://room/next` → a guest's host
        ///   starts the scripted game / moves on (#212)
        /// - `hangs-test://room/packReady` → the pack still being made stores its
        ///   next question; the host's phone picks it up on its next ask (#256.6b)
        /// - `hangs-test://network/condition?text=<profile>&calls=<name,name>` →
        ///   the network changes while the app runs (#235.5); `text=clear`
        ///   brings it back (`changeNetworkCondition`)
        /// - `hangs-test://network/hold?text=<name,name>` → those calls stay in
        ///   flight from now on, as with `--ui-test-network-hold` (RS-16)
        /// - `hangs-test://network/release` → the calls held since launch
        ///   (`--ui-test-network-hold`) answer (#235.5)
        /// - `hangs-test://command/send?text=next` → registered command sink("next"),
        ///   driving the real `handleCommandTranscript` → `routeCommand` pipeline
        ///   (issue #111 T3 — voice-command test seam).
        /// Returns `false` when the request was NOT actually handled (unknown
        /// route, or `/command/send` with no sink registered) so the HTTP
        /// listener can answer non-200 and the XCUITest client fails at the
        /// seam — not 15s later at some downstream UI assertion.
        @discardableResult
        static func handleTestURL(_ url: URL) async -> Bool {
            guard url.scheme == "hangs-test" else { return false }

            let host = url.host ?? ""
            let path = url.path
            let queryItems = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
            let text = queryItems.first(where: { $0.name == "text" })?.value ?? ""

            Logger.quiz.info("🧪 UITestSupport: handling URL host=\(host, privacy: .public) path=\(path, privacy: .public)")

            switch (host, path) {
            case ("stt", "/committed"):
                let waitSeconds = queryItems.first(where: { $0.name == "wait" })?.value.flatMap { Int($0) } ?? 3
                return await injectSpokenAnswer(text, armWaitMs: waitSeconds * 1000)
            case ("stt", "/connected"):
                return true
            case ("recording", "/interrupt"):
                guard let mockAudio else { return false }
                mockAudio.simulateInterruptionBegan()
                return true
            case ("command", "/send"):
                return await handleCommand(text)
            case ("room", "/join"):
                guard let roomInvites, let link = URL(string: "\(RoomInvite.joinPageURL())?t=\(text)") else { return false }
                return roomInvites.receive(link)
            case ("shared", "/open"):
                guard let sharedQuizInbox else { return false }
                return sharedQuizInbox.receive(SharedQuizLink.url(token: text))
            case ("room", "/start"):
                guard let mockRooms else { return false }
                mockRooms.hostStarts()
                return true
            case ("room", "/next"):
                guard let mockRooms else { return false }
                mockRooms.hostMovesOn()
                return true
            case ("room", "/packReady"):
                guard let mockRooms else { return false }
                mockRooms.packCatchesUp()
                return true
            case ("network", "/condition"):
                let calls = queryItems.first(where: { $0.name == "calls" })?.value
                return await changeNetworkCondition(profile: text, calls: calls)
            case ("network", "/hold"):
                let names = text.split(separator: ",")
                let calls = names.compactMap { MockNetworkCall(rawValue: String($0)) }
                guard let mockNetwork, !calls.isEmpty, calls.count == names.count else { return false }
                launchHolds += calls.map { mockNetwork.hold($0) }
                return true
            case ("network", "/release"):
                guard !launchHolds.isEmpty else { return false }
                launchHolds.forEach { $0.release() }
                return true
            default:
                Logger.quiz.error("🧪 UITestSupport: unrecognized URL \(url.absoluteString, privacy: .public)")
                return false
            }
        }

        /// Bind a tiny HTTP server on `127.0.0.1:9999` that translates incoming
        /// requests into the same mock actions as the `hangs-test://` URL
        /// scheme. Workaround for the iOS 26.3 simulator LaunchServices bug
        /// (`kLSApplicationNotFoundErr`) which drops custom URL scheme delivery.
        /// Idempotent — calling twice is a no-op.
        static func startTestListener() {
            guard listener == nil else { return }

            let endpoint = NWEndpoint.hostPort(
                host: NWEndpoint.Host("127.0.0.1"),
                port: NWEndpoint.Port(rawValue: 9999)!
            )
            let params = NWParameters.tcp
            params.requiredLocalEndpoint = endpoint
            params.allowLocalEndpointReuse = true

            do {
                let newListener = try NWListener(using: params)
                newListener.newConnectionHandler = { connection in
                    Self.handleConnection(connection)
                }
                newListener.start(queue: .global(qos: .userInitiated))
                listener = newListener
                Logger.quiz.info("🧪 UITestSupport: HTTP listener bound to 127.0.0.1:9999")
            } catch {
                Logger.quiz.error("🧪 UITestSupport: listener bind failed: \(error.localizedDescription, privacy: .public)")
            }
        }

        /// Read one HTTP request, log + dispatch it via `handleTestURL`, write a
        /// status response that reflects whether the request was actually
        /// handled (200 / 404 / 400), then close the connection. Runs on the
        /// listener's dispatch queue; hops to MainActor for the mock injection.
        private nonisolated static func handleConnection(_ connection: NWConnection) {
            connection.start(queue: .global(qos: .userInitiated))
            connection.receive(minimumIncompleteLength: 1, maximumLength: 4096) { data, _, _, _ in
                let respond: @Sendable (String) -> Void = { status in
                    let response = "HTTP/1.1 \(status)\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                    connection.send(content: Data(response.utf8), completion: .contentProcessed { _ in
                        connection.cancel()
                    })
                }

                guard
                    let data,
                    let requestText = String(data: data, encoding: .utf8),
                    let firstLine = requestText.split(separator: "\r\n", maxSplits: 1).first
                else {
                    respond("400 Bad Request")
                    return
                }

                let parts = firstLine.split(separator: " ", maxSplits: 2)
                guard parts.count >= 2 else {
                    respond("400 Bad Request")
                    return
                }
                let method = String(parts[0])
                let pathAndQuery = String(parts[1])
                guard pathAndQuery.hasPrefix("/") else {
                    respond("400 Bad Request")
                    return
                }

                // pathAndQuery is e.g. "/stt/committed?text=Paris" — drop the
                // leading "/" and prepend "hangs-test://" to reuse handleTestURL.
                let urlString = "hangs-test://" + pathAndQuery.dropFirst()
                guard let url = URL(string: urlString) else {
                    respond("400 Bad Request")
                    return
                }

                Logger.quiz.info("🧪 HTTP: \(method, privacy: .public) \(pathAndQuery, privacy: .public)")

                Task { @MainActor in
                    let handled = await UITestSupport.handleTestURL(url)
                    respond(handled ? "200 OK" : "404 Not Found")
                }
            }
        }
    }

#endif
