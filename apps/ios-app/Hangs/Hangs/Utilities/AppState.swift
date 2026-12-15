//
//  AppState.swift
//  Hangs
//
//  Dependency injection container for app-wide services
//

import Combine
import Foundation
import os
import SwiftUI

/// App-wide state and dependency container
@MainActor
final class AppState: ObservableObject {
    let networkService: NetworkServiceProtocol
    let audioService: AudioServiceProtocol
    let persistenceStore: PersistenceStoreProtocol
    let silenceDetectionService: SilenceDetectionServiceProtocol
    let storeManager: StoreManager
    /// The auth service, exposed so SettingsView can drive Apple sign-in, sign-out, and account actions.
    let authService: AuthService
    /// Custom-pack ordering client (issue #95), targeting the quiz-pack-api host.
    let packOrderService: PackOrderServiceProtocol
    /// StoreKit purchase of the custom-pack product (issue #140).
    let packPurchaseService: PackPurchaseServiceProtocol
    /// In-app question ratings (#155), targeting the quiz-pack-api host.
    let questionRatingService: QuestionRatingServiceProtocol
    /// Product analytics (#51): live in the app, a no-op in UI tests and tests.
    let analytics: AnalyticsClient
    /// Server-side switches: forced update, orders on/off, Home notice (#193 task 193.9).
    let appConfig = AppConfigStore()
    /// #255: question reports waiting to be sent (the live NetworkService).
    /// Lazy: built on first use, after `networkService` is set in either init.
    private(set) lazy var questionReportOutbox: QuestionReportOutbox = {
        #if DEBUG
            if UITestSupport.isUITesting {
                // The thank-you fades after 2.5 s on the wall clock; a busy CI runner
                // can need longer than that just to look for it. Report scenarios
                // keep it up for the whole test instead.
                let noticeStays = CommandLine.arguments.contains("--ui-test-report-notice-stays")
                return QuestionReportOutbox(
                    network: networkService,
                    defaults: UITestSupport.roomSettingsDefaults,
                    noticeDuration: noticeStays ? .seconds(600) : QuestionReportNotice.duration
                )
            }
        #endif
        return QuestionReportOutbox(network: networkService)
    }()

    /// #212: the same-room multiplayer endpoints (the live NetworkService).
    let roomService: RoomServiceProtocol
    /// #212: a join link that arrived, held until Home opens the game.
    let roomInvites = RoomInviteInbox()
    /// #213: the player's stat cards (the live NetworkService).
    let playerStatsService: PlayerStatsServiceProtocol
    /// #197: car answer recordings → backend (production only; nil in UI tests).
    private var answerRecordingUploader: AnswerRecordingUploader?
    private var readoutRecordingUploader: AnswerRecordingUploader?

    /// The interface language's locale, set on the app root (founder
    /// 2026-10-30: the whole app speaks the quiz language).
    @Published private(set) var interfaceLocale = InterfaceLanguage.locale
    private var quizLanguageSubscription: AnyCancellable?
    private var followQuizLanguage: (String) -> Void = InterfaceLanguage.follow

    /// The `app_opened` launch kind still to report: cold until the first
    /// activation, then foreground after every trip to the background.
    private var pendingAppOpen: AppLaunchKind? = .cold

    /// The custom-pack order flow's view model (#146). Owned HERE, not in
    /// `SettingsView`'s `@State`: Settings is a pushed route that quiz-start
    /// teardown empties (`NavigationModel.clearAll`), so a view-scoped owner
    /// takes a live, PAID order down with it the moment the user starts a quiz.
    /// Lazy — it costs nothing until the user opens the pack flow.
    private(set) lazy var orderPackViewModel = OrderPackViewModel(
        service: packOrderService,
        purchaseService: packPurchaseService,
        analytics: analytics
    )

    /// The custom-pack list Home and My packs show (#208.5). Owned HERE, not
    /// by either view: ContentView swaps Home out for every quiz, and a
    /// view-owned model came back empty ("Loading your packs…") after each
    /// round. Long-lived, the list stays on screen while it refreshes. Reset
    /// when the account changes (sign-out, deletion).
    private(set) lazy var myPacksViewModel = MyPacksViewModel(
        service: packOrderService,
        playedCount: { [weak self] in self?.quizViewModel?.playedQuestionCount(inPack: $0) ?? 0 }
    )

    /// #232: a friend's quiz link (tapped or pasted), held until Home starts it.
    /// Lazy so it is built at the first launch's start, before onboarding ends.
    private(set) lazy var sharedQuizInbox = SharedQuizInbox(
        isFirstLaunch: SharedQuizInbox.claimFirstLaunch(hasCompletedOnboarding: persistenceStore.hasCompletedOnboarding),
        analytics: analytics
    )

    /// #213.4: the Profile tab, long-lived like the packs list so its cards
    /// stay while a quiz runs and while they refresh.
    private(set) lazy var profileViewModel = ProfileViewModel(service: playerStatsService, analytics: analytics)

    /// The app's one QuizViewModel, created by `sharedQuizViewModel()` and
    /// owned here for the app's lifetime (#97 — CarPlay support): the phone
    /// window and the CarPlay scene drive the same quiz, and CarPlay can connect
    /// while the phone is locked, before any phone view exists. Nil until first
    /// asked for. HangsApp routes scene-phase changes through it so the mic
    /// input is torn down in the background.
    private(set) var quizViewModel: QuizViewModel?

    init() {
        #if DEBUG
            if UITestSupport.isUITesting {
                let mocks = UITestSupport.makeMockServices()
                self.networkService = mocks.network
                roomService = mocks.rooms
                playerStatsService = UITestSupport.makeMockPlayerStats()
                audioService = mocks.audio
                persistenceStore = mocks.persistence
                silenceDetectionService = mocks.silence
                analytics = NoopAnalyticsClient()
                let purchaseMock = MockPurchaseService()
                // `--ui-test-purchase-stall` (#129): suspend purchase/restore so
                // the paywall's in-flight states stay on screen long enough to
                // screenshot. Without it the mock resolves instantly and the
                // in-flight window is never visible.
                if CommandLine.arguments.contains("--ui-test-purchase-stall") {
                    let stall: () async -> Void = { try? await Task.sleep(for: .seconds(600)) }
                    purchaseMock.purchaseGate = stall
                    purchaseMock.restoreGate = stall
                }
                // #179: no offerings → the PouwN offline variant, whose ✕ is now
                // its ONLY exit ("Maybe tomorrow" is gone). Seedable so that exit
                // can be screenshot-verified.
                if CommandLine.arguments.contains("--ui-test-paywall-offline") {
                    purchaseMock.stubbedOfferings = nil
                }
                // #235.5: the store reports a failure, or the player closes the
                // store sheet without buying (RS-39, RS-40).
                if CommandLine.arguments.contains("--ui-test-purchase-fail") {
                    purchaseMock.stubbedPurchaseError = URLError(.notConnectedToInternet)
                }
                if CommandLine.arguments.contains("--ui-test-purchase-cancel") {
                    purchaseMock.stubbedPurchaseOutcome = .userCancelled
                }
                self.storeManager = StoreManager(purchaseService: purchaseMock)
                self.authService = AuthService(baseURL: Config.apiBaseURL)
                if StoreScreenshotFixtures.isActive {
                    // #190: one ready custom pack on Home (the topic preset for the
                    // order form is applied in `sharedQuizViewModel`).
                    let language = StoreScreenshotFixtures.quizLanguage
                    let content = StoreScreenshotFixtures.content(forQuizLanguage: language)
                    packOrderService = MockPackOrderService(
                        listResult: .success([StoreScreenshotFixtures.readyPack(content, language: language)])
                    )
                } else {
                    packOrderService = MockPackOrderService()
                }
                packPurchaseService = MockPackPurchaseService()
                questionRatingService = MockQuestionRatingService()
                storeManager.onPurchaseSuccess = { [weak self] in
                    await self?.quizViewModel?.notifyPremiumPurchased()
                }
                // Issue #111 T3 (#140 update): the packs entries are ungated now,
                // but the seeded key keeps UI-test order flows on the deterministic
                // Debug admin path (no StoreKit payment step). Seed ONLY when the
                // Keychain slot is empty: the store is the sim's persistent
                // Keychain, and an unconditional save would silently clobber a
                // real admin key pasted for manual #95 order testing on the same
                // simulator.
                if AdminKeyStore().load() == nil {
                    AdminKeyStore().save("ui-test")
                }
                UITestSupport.startTestListener()
                Logger.quiz.info("🧪 AppState initialized in UI-test mode")
                return
            }
        #endif

        // RevenueCat (#93): configure once, as early as possible, with whatever
        // durable account id is already on-device (nil on first-ever launch —
        // RC then mints its own anon id; a later sign-in re-aliases it via
        // StoreManager.logIn, see AuthService.completeAppleSignIn call sites).
        LivePurchaseService.configure(appUserID: KeychainTokenStore().load()?.anonId)

        // Production dependencies — NetworkService carries the server-trusted
        // anonymous bearer minted by AuthService (#60/#61); first launch bootstraps
        // an identity into the Keychain, and a 401 triggers a single-flight
        // refresh transparently.
        let authService = AuthService(baseURL: Config.apiBaseURL, attestor: AppAttestor())
        self.authService = authService
        let networkService = NetworkService(baseURL: Config.apiBaseURL, authService: authService)
        self.networkService = networkService
        roomService = networkService
        playerStatsService = networkService
        // #197: recordings a previous run could not send go out now.
        let uploader = AnswerRecordingUploader(transport: networkService)
        answerRecordingUploader = uploader
        uploader.requestUpload()
        // #263.8: read-out clips (diagnostic) a previous run could not send.
        let readoutUploader = AnswerRecordingUploader(
            transport: ReadoutSampleTransport(network: networkService),
            directory: ReadoutRecordingStore.directory(),
            isEnabled: { VoicePipelineFlags.recordDuringReadout || ReadoutAutoSchedule().hasRecordedOnThisBuild() }
        )
        readoutRecordingUploader = readoutUploader
        readoutUploader.requestUpload()
        let analytics = LiveAnalyticsClient(networkService: networkService)
        self.analytics = analytics
        ShareSheetPresenter.analytics = analytics
        audioService = AudioService()
        let persistence = PersistenceStore()
        persistenceStore = persistence
        self.storeManager = StoreManager(analytics: analytics)
        packOrderService = PackOrderService(authService: authService)
        packPurchaseService = StoreKitPackPurchaseService()
        questionRatingService = QuestionRatingService(authService: authService)

        // Silence detection / barge-in (iOS 26 SpeechDetector; min target is 26.0).
        let resolved: SilenceDetectionServiceProtocol
        #if DEBUG
            // `--ui-test-voice-ready`: inject a ready mock recognizer so the on-screen
            // "LISTENING FOR COMMANDS" indicator (#96 P2) can be screenshot-verified on
            // the Simulator, where the real SpeechAnalyzer has no installed locales and
            // reports `.unavailable` (which correctly suppresses the cue).
            if CommandLine.arguments.contains("--ui-test-voice-ready") {
                resolved = MockSilenceDetectionService()
            } else {
                // #175: the command recognizer starts in the persisted quiz
                // language; `AudioDeviceState` re-resolves it per window.
                let silenceService = SilenceDetectionService(
                    selection: .forQuizLanguage(persistence.loadSettings().language)
                )
                // One-time launch readiness (#77 device fix): if speech recognition
                // is already allowed, check/download the on-device model assets —
                // without them the command transcriber never yields a result on a
                // real device. #237: NEVER the permission prompt here; it waits
                // until the player turns commands on (onboarding, listen bar).
                // Non-blocking; any failure flips `commandAvailability` (fail loud).
                Task { await silenceService.prepareCommandsIfAuthorized() }
                resolved = silenceService
            }
        #else
            let silenceService = SilenceDetectionService(
                selection: .forQuizLanguage(persistence.loadSettings().language)
            )
            // One-time launch readiness, no prompt (#77 / #237) — see DEBUG branch.
            Task { await silenceService.prepareCommandsIfAuthorized() }
            resolved = silenceService
        #endif
        silenceDetectionService = resolved

        // #136: NO audio-session activation at launch — the eager
        // setupAudioSession here paused external audio (Spotify) the moment the
        // app opened. Home command listening arms its own QUIET mixable session
        // (VoiceCommandCoordinator.syncCommandListenerWindow); the full quiz
        // session (with ducking) activates only in startNewQuiz.

        // Check Apple credential state and register revocation observer (#61 task 61.6).
        // Runs asynchronously so it does not block app launch; a revoked credential
        // drops to a fresh anon identity transparently.
        Task {
            await authService.setupAppleCredentialObservation()
        }

        // RevenueCat account linking (issue #93 Session E must-do, widened in
        // #96 P1): alias RC's identity to the durable account id on EVERY
        // identity mint — anon bootstrap and refresh-failure re-mints, not
        // just Apple sign-in — then re-sync the server-side subscription
        // mirror. Without the bootstrap leg, a purchase on a fresh install
        // lands under an unmappable $RCAnonymousID.
        let storeManager = self.storeManager
        Task {
            await authService.setAccountLinkedHandler { accountId in
                await storeManager.logIn(accountId: accountId)
                try? await networkService.syncEntitlements()
            }
            // The mirror image (founder 2026-07-31): an explicit sign-out
            // releases the RC identity instead of moving it onto the fresh anon
            // id, so the subscription stays with the signed-out account and the
            // new anon user sees no leftover premium.
            await authService.setSignedOutHandler {
                await storeManager.logOut()
            }
        }

        // Post-purchase continuation (#96 P1): entitlement sync + usage
        // refresh on ANY successful purchase or restore attempt — keyed on
        // the purchase *outcome*, not the subscription entitlement state, so
        // consumable packs complete too. Returns whether the server mirror
        // now shows an active entitlement (subscription or pack credits) —
        // `StoreManager.restorePurchases()` needs this to detect a pack-only
        // recovery, since `isPurchased` never reflects packs (#102 finding 3).
        storeManager.onPurchaseSuccess = { [weak self] in
            guard let self else { return false }
            if let viewModel = self.quizViewModel {
                return await viewModel.notifyPremiumPurchased()
            } else {
                guard (try? await self.networkService.syncEntitlements()) != nil,
                      let usage = try? await self.networkService.getUsage() else { return nil }
                return usage.isPlus || usage.creditBalance > 0
            }
        }

        // Before the first frame, so the app never opens in the phone's language.
        followQuizLanguage(persistenceStore.loadSettings().language)
        interfaceLocale = InterfaceLanguage.locale

        // #235 F5: a leave from a game together the last run could not send.
        Task { [pendingRoomLeaves, roomService, networkService] in
            await pendingRoomLeaves.resend(rooms: roomService, network: networkService)
        }

        // #255: reports left on the phone go out when the network comes back
        // (the window's activation flushes them on every app open too).
        questionReportOutbox.startWatchingNetwork()

        Logger.quiz.info("🚀 AppState initialized")
        Logger.quiz.info("📍 API Base URL: \(Config.apiBaseURL, privacy: .public)")
        Logger.quiz.info("🔇 Silence detection: available")
    }

    #if DEBUG
        // For testing (its default room and stats services are Debug-only mocks)
        init(
            networkService: NetworkServiceProtocol,
            audioService: AudioServiceProtocol,
            persistenceStore: PersistenceStoreProtocol,
            silenceDetectionService: SilenceDetectionServiceProtocol = SilenceDetectionService(),
            storeManager: StoreManager? = nil,
            authService: AuthService? = nil,
            packOrderService: PackOrderServiceProtocol = MockPackOrderService(),
            packPurchaseService: PackPurchaseServiceProtocol = MockPackPurchaseService(),
            questionRatingService: QuestionRatingServiceProtocol = MockQuestionRatingService(),
            analytics: AnalyticsClient = NoopAnalyticsClient(),
            roomService: RoomServiceProtocol = MockRoomService(),
            playerStatsService: PlayerStatsServiceProtocol = MockPlayerStatsService(),
            followQuizLanguage: @escaping (String) -> Void = { _ in }
        ) {
            self.followQuizLanguage = followQuizLanguage
            self.networkService = networkService
            self.roomService = roomService
            self.playerStatsService = playerStatsService
            self.audioService = audioService
            self.persistenceStore = persistenceStore
            self.silenceDetectionService = silenceDetectionService
            self.storeManager = storeManager ?? StoreManager()
            self.authService = authService ?? AuthService(baseURL: Config.apiBaseURL)
            self.packOrderService = packOrderService
            self.packPurchaseService = packPurchaseService
            self.questionRatingService = questionRatingService
            self.analytics = analytics
        }
    #endif

    /// #168 DD14: the servable language lists, fetched once per launch so the
    /// pickers offer exactly what the backend accepts. Best-effort: a failure
    /// leaves the cached/compiled lists. #231: then a player who has not picked
    /// a language yet gets the phone's language from the fresh list.
    func refreshLanguages(
        refresh: () async -> Void = { await LanguageAvailability.shared.refresh() },
        offered: () -> [Language] = { Language.selectableLanguages }
    ) async {
        await refresh()
        quizViewModel?.followPhoneLanguage(offered: offered())
    }

    /// The account changed (sign-out, deletion): the packs and the stats on
    /// screen belonged to the previous one.
    func identityChanged() {
        myPacksViewModel.reset()
        profileViewModel.reset()
    }

    /// #217.4: signing in from the purchase prompt moved this phone's packs,
    /// question credit and stats onto the account. Play and Profile are
    /// already on screen behind the sheet, so they load them again now.
    func reloadAfterSignIn() async {
        profileViewModel.reset()
        await profileViewModel.refresh().value
        await myPacksViewModel.refresh()
        await quizViewModel?.refreshUsage()
    }

    /// #51: `app_opened` on the first activation and on every return from the
    /// background (an inactive blip — Control Center, a call banner — is not a
    /// new open); queued events go out as the app leaves the foreground.
    func trackScenePhase(_ phase: ScenePhase) {
        switch phase {
        case .active:
            guard let launch = pendingAppOpen else { return }
            pendingAppOpen = nil
            analytics.track(.appOpened(launch: launch, language: quizViewModel?.settings.language))
        case .background:
            // A background phase before the first activation (launch order
            // varies) must not turn the cold open into a foreground one.
            if pendingAppOpen == nil { pendingAppOpen = .foreground }
            analytics.flush()
        default:
            break
        }
    }

    #if DEBUG
        /// `--store-screenshots` scenes (#190): listening | confirm | result | mcq.
        /// Home (no scene) needs no seeding; the pack summary is reached via the UI.
        private func seedStoreScreenshotScene(on viewModel: QuizViewModel) {
            let language = StoreScreenshotFixtures.quizLanguage
            let content = StoreScreenshotFixtures.content(forQuizLanguage: language)
            let open = StoreScreenshotFixtures.openQuestion(content, language: language)
            let mcq = StoreScreenshotFixtures.mcqQuestion(content, language: language)
            orderPackViewModel.prompt = content.packTopic
            switch StoreScreenshotFixtures.scene {
            case "listening":
                viewModel.currentQuestion = open
                viewModel.currentSession = StoreScreenshotFixtures.session(answered: 2, correct: 2)
                viewModel.quizState = .recording
            case "confirm":
                viewModel.currentQuestion = open
                viewModel.currentSession = StoreScreenshotFixtures.session(answered: 2, correct: 2)
                viewModel.quizState = .processing
                viewModel.transcribedAnswer = content.openAnswer
                viewModel.showAnswerConfirmation = true
            case "result":
                let evaluation = StoreScreenshotFixtures.correctEvaluation(content, questionId: open.id)
                viewModel.currentQuestion = open
                viewModel.currentSession = StoreScreenshotFixtures.session(answered: 3, correct: 3)
                viewModel.quizState = .showingResult(question: open, evaluation: evaluation)
            case "mcq":
                viewModel.currentQuestion = mcq
                viewModel.currentSession = StoreScreenshotFixtures.session(answered: 3, correct: 3)
                viewModel.quizState = .recording
            default:
                break
            }
        }
    #endif

    /// #212: a game together, with the host's solo settings and services.
    func makeRoomViewModel(for quiz: QuizViewModel) -> RoomViewModel {
        RoomViewModel(
            rooms: roomService,
            network: networkService,
            audio: audioService,
            audioMode: quiz.selectedAudioMode,
            solo: quiz.settings,
            deviceId: persistenceStore.deviceId,
            accountName: KeychainTokenStore().load()?.accountName,
            excludedQuestionIds: { [persistenceStore] in persistenceStore.getExclusionList() },
            settingsStore: roomSettingsStore,
            analytics: analytics,
            packsEnabled: { [appConfig] in appConfig.sharedQuizEnabled },
            extraCategories: { [quiz] in quiz.extraCatalog },
            kidsCatalog: { [quiz] in
                Dictionary(uniqueKeysWithValues: quiz.familyBands.map { ($0, quiz.familyTopics(for: $0)) })
            },
            homeKids: { quiz.kidsContentFromHome },
            pendingLeaves: pendingRoomLeaves,
            silence: silenceDetectionService,
            usesVoiceOnlyLimit: { [quiz] in quiz.usesVoiceOnlyLimit }
        )
    }

    /// #235 F5: a UI test starts without a leave from an earlier launch.
    private var pendingRoomLeaves: PendingRoomLeaveStore {
        #if DEBUG
            if UITestSupport.isUITesting { return PendingRoomLeaveStore(defaults: UITestSupport.roomSettingsDefaults) }
        #endif
        return PendingRoomLeaveStore()
    }

    /// #213.8: the host's rules; a UI test starts from the defaults every launch.
    private var roomSettingsStore: MultiplayerSettingsStore {
        #if DEBUG
            if UITestSupport.isUITesting { return MultiplayerSettingsStore(defaults: UITestSupport.roomSettingsDefaults) }
        #endif
        return MultiplayerSettingsStore()
    }

    /// The app's QuizViewModel, created with injected dependencies on first use.
    func sharedQuizViewModel() -> QuizViewModel {
        if let quizViewModel { return quizViewModel }
        // #102 finding 1: lets the paywall's pre-429 reconciliation check RC's
        // local entitlement cache without QuizViewModel depending on the
        // concrete StoreManager type.
        let storeManager = self.storeManager
        let viewModel = QuizViewModel(
            networkService: networkService,
            audioService: audioService,
            persistenceStore: persistenceStore,
            silenceDetectionService: silenceDetectionService,
            isLocallyEntitled: { storeManager.isPurchased },
            analytics: analytics,
            answerRecordingUploader: answerRecordingUploader,
            readoutRecordingUploader: readoutRecordingUploader,
            voiceExperimentConfig: { [appConfig] in appConfig.voiceExperiment },
            sharedQuizEnabled: { [appConfig] in appConfig.sharedQuizEnabled }
        )

        #if DEBUG
            // `--ui-test-park-speech-window` (#185 track B, RS-09): the 5 s "time
            // to start speaking" window gets the dead-air cap's length. RS-09 opens
            // the mic and then spends several slow XCUITest queries before it
            // injects the transcript; on a loaded CI runner the 5 s window closed
            // first, and the mock's forced commit ("Paris") reached the sheet
            // instead of the injected answer. The cap still ends the recording.
            // (#208.8: the batch path has no forced commit — an expired window
            // now lands on the empty sheet instead, so the reason stands.)
            if CommandLine.arguments.contains("--ui-test-park-speech-window") {
                viewModel.recordingCoordinator.speechStartWindow = viewModel.recordingCoordinator.deadAirCap
            }
            // `--ui-test-error`: land directly on a voice QuestionView with the
            // recording-error banner shown, so the error state can be screenshot-
            // verified without driving the full record→interruption flow.
            if CommandLine.arguments.contains("--ui-test-error") {
                viewModel.currentQuestion = Question.preview
                viewModel.quizState = .askingQuestion
                viewModel.errorMessage = "Connection lost. Tap Answer to try again."
            }
            // `--ui-test-voice`: land on a voice QuestionView in the resting (Ready)
            // state so the rewritten voiceBody layout can be screenshot-verified.
            if CommandLine.arguments.contains("--ui-test-voice") {
                viewModel.currentQuestion = Question.preview
                viewModel.quizState = .askingQuestion
            }
            // `--ui-test-voice-sk`: voice QuestionView (Ready) seeded with a long
            // Slovak question covering every caron (č š ž ľ ť), to verify the
            // full-Unicode fonts render diacritics in-face (step 7 diacritics pass).
            if CommandLine.arguments.contains("--ui-test-voice-sk") {
                viewModel.currentQuestion = Question.previewSlovak
                viewModel.quizState = .askingQuestion
            }
            // `--ui-test-countdown` (#171 Track C): the footer with a countdown
            // pinned at 23 s — the founder's TestFlight screenshot, where the
            // Slovak "Nahrávať" + the seconds pill did not fit. Run it with
            // `-AppleLanguages (sk)` to reproduce that exact row.
            if CommandLine.arguments.contains("--ui-test-countdown") {
                viewModel.currentQuestion = Question.preview
                viewModel.quizState = .askingQuestion
                viewModel.settings.thinkingTime = 30
                viewModel.thinkingTimeCountdown = 23
            }
            // `--ui-test-processing` (#171 Track E): the evaluating overlay over a
            // dimmed question, with the submitted answer echoed back.
            if CommandLine.arguments.contains("--ui-test-processing") {
                viewModel.currentQuestion = Question.preview
                viewModel.transcribedAnswer = "Jupiter"
                viewModel.quizState = .processing
            }
            // `--ui-test-recording`: voice QuestionView mid-recording with a live
            // transcript, to verify the transcript card pins above the action row.
            if CommandLine.arguments.contains("--ui-test-recording") {
                viewModel.currentQuestion = Question.preview
                viewModel.quizState = .recording
            }
            // `--ui-test-glow-matched` / `--ui-test-glow-unmatched` (#122): voice
            // QuestionView with the ambient-glow feedback phase pinned, so the
            // Variant C wash/sweep/bar states can be screenshot-verified — the
            // real trigger (SpeechTranscriber) cannot run on the Simulator at
            // all. Direct assignment schedules no clear timer, so the phase is
            // sticky for the screenshot.
            if CommandLine.arguments.contains("--ui-test-glow-matched") {
                viewModel.currentQuestion = Question.preview
                viewModel.quizState = .askingQuestion
                viewModel.voiceCommandCoordinator.voiceFeedbackPhase = .matched
            }
            if CommandLine.arguments.contains("--ui-test-glow-unmatched") {
                viewModel.currentQuestion = Question.preview
                viewModel.quizState = .askingQuestion
                viewModel.voiceCommandCoordinator.voiceFeedbackPhase = .unmatched
            }
            // `--ui-test-result-correct` / `--ui-test-result-incorrect` (#127):
            // land directly on the redesigned Result screen (Variant C) so the
            // verdict field, answer panel and footer can be screenshot-verified.
            // The countdown is pinned so the CTA chip + STAY pill render (no timer
            // runs, so it's static). The incorrect seed carries a deliberately long
            // explanation to force the founder-modification internal scroll.
            if CommandLine.arguments.contains("--ui-test-result-correct") {
                viewModel.currentQuestion = Question.preview
                viewModel.currentSession = QuizSession.preview(score: 3.0, answered: 3, correct: 3)
                viewModel.quizState = .showingResult(
                    question: Question.preview,
                    evaluation: Evaluation.previewCorrect
                )
                viewModel.autoAdvanceCountdown = 5
                viewModel.settings.autoAdvanceDelay = 8
            }
            if CommandLine.arguments.contains("--ui-test-result-incorrect") {
                viewModel.currentQuestion = Question.previewResultLong
                viewModel.currentSession = QuizSession.preview(score: 2.0, answered: 3, correct: 2)
                viewModel.quizState = .showingResult(
                    question: Question.previewResultLong,
                    evaluation: Evaluation(
                        userAnswer: "Saturn",
                        result: .incorrect,
                        points: 0.0,
                        correctAnswer: "Uranus",
                        questionId: Question.previewResultLong.id,
                        explanation: nil
                    )
                )
                viewModel.autoAdvanceCountdown = 5
                viewModel.settings.autoAdvanceDelay = 8
            }
            // `--ui-test-result-skipped` (#131 Track D): a skip must render the
            // neutral "SKIPPED." verdict, never "MISSED IT." — lands directly on
            // the skipped result so the chip/headline/dropped you-said row can be
            // screenshot-verified.
            if CommandLine.arguments.contains("--ui-test-result-skipped") {
                viewModel.currentQuestion = Question.preview
                viewModel.currentSession = QuizSession.preview(score: 2.0, answered: 3, correct: 2)
                viewModel.quizState = .showingResult(
                    question: Question.preview,
                    evaluation: Evaluation(
                        userAnswer: "",
                        result: .skipped,
                        points: 0.0,
                        correctAnswer: "Uranus",
                        questionId: Question.preview.id,
                        explanation: nil
                    )
                )
                viewModel.autoAdvanceCountdown = 5
                viewModel.settings.autoAdvanceDelay = 8
            }
            // `--ui-test-confirmation` (#171 Track D): land directly on the
            // answer confirmation sheet with a pinned window, so the pause
            // pill / PAUSED badge can be driven without recording anything. The
            // countdown is a static value (no timer runs) — tapping Pause zeroes
            // it, tapping Continue arms the REAL window.
            if CommandLine.arguments.contains("--ui-test-confirmation") {
                viewModel.currentQuestion = Question.preview
                viewModel.currentSession = QuizSession.preview(score: 2.0, answered: 2, correct: 2)
                viewModel.quizState = .processing
                viewModel.transcribedAnswer = "Bratislava"
                viewModel.settings.autoConfirmEnabled = true
                viewModel.autoConfirmCountdown = Config.autoConfirmDelaySecs
                viewModel.showAnswerConfirmation = true
            }
            // `--ui-test-result-nil-evaluation` (#127 req. 6/7): a genuinely nil
            // evaluation cannot route to ResultView (ContentView shows it only for
            // .showingResult, whose payload always carries an evaluation), so this
            // seeds the IDENTICAL recap fallback via an empty-answer evaluation:
            // the empty canonical answer trips `isRecap`, so the question stem
            // becomes the dominant text instead of a blank 46pt row. Plain footer
            // (no countdown) matches the defined nil-path rendering.
            if CommandLine.arguments.contains("--ui-test-result-nil-evaluation") {
                viewModel.currentQuestion = Question.preview
                viewModel.currentSession = QuizSession.preview(score: 3.0, answered: 3, correct: 3)
                viewModel.quizState = .showingResult(
                    question: Question.preview,
                    evaluation: Evaluation(
                        userAnswer: "",
                        result: .incorrect,
                        points: 0.0,
                        correctAnswer: "",
                        questionId: Question.preview.id,
                        explanation: nil
                    )
                )
            }
            // #205: `--ui-test-daily-*` lands on a daily result or round end.
            if UITestSupport.isUITesting {
                DailyChallengeFixtures.seed(viewModel)
            }
            // #190 store-screenshot mode: seed the named static scene (no timers
            // run, so no ticking pills) and preset the custom-pack topic.
            if StoreScreenshotFixtures.isActive {
                seedStoreScreenshotScene(on: viewModel)
            }
        #endif

        quizLanguageSubscription = viewModel.$settings
            .map(\.language)
            .removeDuplicates()
            .sink { [weak self] language in
                self?.followQuizLanguage(language)
                // The first value arrives while the root view is being built:
                // publish only a real change.
                let locale = InterfaceLanguage.locale
                if self?.interfaceLocale != locale { self?.interfaceLocale = locale }
            }
        quizViewModel = viewModel

        #if DEBUG
            // Issue #111 T3: register the live command sink so the `:9999` HTTP
            // listener can drive real voice commands (e.g. "start") through the
            // actual `handleRecognizedCommand` → `routeCommand` pipeline — the
            // recognizer under `--ui-test` is an `.unavailable` mock that never
            // yields transcripts, so this is otherwise
            // undrivable in UI tests.
            if UITestSupport.isUITesting {
                UITestSupport.registerCommandSink { [weak self] text in
                    // An injected utterance is a COMPLETED one (#119): the UI
                    // test types a whole command, never a mid-speech hypothesis.
                    await self?.quizViewModel?.voiceCommandCoordinator
                        .handleCommandTranscript(CommandTranscript(text: text, isFinal: true))
                }
            }
        #endif

        return viewModel
    }
}
