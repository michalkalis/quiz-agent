//
//  ReadoutAutoScheduleTests.swift
//  HangsTests
//
//  #263 — beta feedback 2026-12-14, step 263.8 (founder 2026-12-15): the
//  read-out recorder switches itself on for the 3rd and 4th quiz of a build
//  that could really record. What is protected: (1) only quizzes on a route
//  the recorder can use count (not the iPhone speaker, not a silent quiz);
//  (2) exactly the 3rd and 4th record, a new build counts again; (3) nothing
//  happens without "Save answer recordings" or outside TestFlight/Debug, so
//  the cabin is never recorded on a phone that did not agree to send audio;
//  (4) the manual switch is never written and still records on its own;
//  (5) such a quiz says so before its first question and shows it in the bar.
//

import Clocks
import Foundation
@testable import Hangs
import Testing
import ViewInspector

@Suite("#263.8 read-out recording on its own for the 3rd and 4th car quiz")
@MainActor
struct ReadoutAutoScheduleTests {
    private static func freshDefaults() throws -> UserDefaults {
        try #require(UserDefaults(suiteName: "ReadoutAutoScheduleTests-\(UUID().uuidString)"))
    }

    private static func schedule(
        _ defaults: UserDefaults,
        build: String = "100",
        eligible: Bool = true,
        manual: Bool = false
    ) -> ReadoutAutoSchedule {
        ReadoutAutoSchedule(defaults: defaults, build: build, isEligible: { eligible }, isManualSwitchOn: { manual })
    }

    // MARK: - The schedule

    /// WHY: the founder asked for the 3rd quiz (and one more), not the first
    /// ones, and nothing automatic after that.
    @Test("the 3rd and 4th recordable quiz record; the 1st, 2nd and 5th do not")
    func thirdAndFourthOnly() throws {
        let schedule = try Self.schedule(Self.freshDefaults())
        let results = (1 ... 5).map { _ in schedule.startRecordableQuiz() }
        #expect(results == [nil, nil, 3, 4, nil])
    }

    /// WHY: every TestFlight build is a new thing to test in the car.
    @Test("a new build number starts the count again")
    func newBuildResets() throws {
        let defaults = try Self.freshDefaults()
        let old = Self.schedule(defaults, build: "100")
        for _ in 1 ... 5 {
            _ = old.startRecordableQuiz()
        }
        let new = Self.schedule(defaults, build: "101")
        #expect([new.startRecordableQuiz(), new.startRecordableQuiz(), new.startRecordableQuiz()] == [nil, nil, 3])
    }

    /// WHY: the clips leave the phone. A phone that does not send its answer
    /// recordings never records the cabin, and its quizzes are not counted.
    @Test("without \"Save answer recordings\" nothing records and nothing is counted")
    func notEligibleDoesNothing() throws {
        let defaults = try Self.freshDefaults()
        let off = Self.schedule(defaults, eligible: false)
        #expect((1 ... 4).compactMap { _ in off.startRecordableQuiz() }.isEmpty)
        #expect(!off.hasRecordedOnThisBuild())
        let on = Self.schedule(defaults)
        #expect([on.startRecordableQuiz(), on.startRecordableQuiz(), on.startRecordableQuiz()] == [nil, nil, 3],
                "the quizzes while off were counted")
    }

    /// WHY: the App Store variant reports no TestFlight channel; a stored
    /// "Save answer recordings" left on by a TestFlight install must not
    /// start the schedule there.
    @Test("the App Store channel never records, even with the answer recordings switch stored on")
    func appStoreChannelNeverRecords() throws {
        let key = VoicePipelineFlags.Key.saveAnswerRecordings
        let previous = UserDefaults.standard.object(forKey: key)
        UserDefaults.standard.set(true, forKey: key)
        defer { UserDefaults.standard.set(previous, forKey: key) }
        let defaults = try Self.freshDefaults()
        let store = ReadoutAutoSchedule(
            defaults: defaults, build: "100",
            isEligible: { VoicePipelineFlags.saveAnswerRecordings(channelAllows: false) },
            isManualSwitchOn: { false }
        )
        #expect((1 ... 4).compactMap { _ in store.startRecordableQuiz() }.isEmpty)
    }

    /// WHY: the manual switch already records every quiz; the schedule must
    /// neither write it nor add a second recording or announcement.
    @Test("with the manual switch on, no quiz is automatic and the switch is not written")
    func manualSwitchWins() throws {
        let defaults = try Self.freshDefaults()
        let schedule = Self.schedule(defaults, manual: true)
        #expect((1 ... 4).compactMap { _ in schedule.startRecordableQuiz() }.isEmpty)
        #expect(defaults.object(forKey: VoicePipelineFlags.Key.recordDuringReadout) == nil)
    }

    /// WHY: an upload from the car often fails; the uploader must keep
    /// sending what an automatic quiz kept after the quiz (and the app) ended.
    @Test("the read-out uploader stays on after an automatic quiz of this build, not before")
    func uploaderGate() throws {
        let defaults = try Self.freshDefaults()
        let schedule = Self.schedule(defaults)
        _ = schedule.startRecordableQuiz()
        _ = schedule.startRecordableQuiz()
        #expect(!schedule.hasRecordedOnThisBuild())
        _ = schedule.startRecordableQuiz()
        #expect(schedule.hasRecordedOnThisBuild())
        #expect(!Self.schedule(defaults, build: "101").hasRecordedOnThisBuild())
        #expect(!Self.schedule(defaults, eligible: false).hasRecordedOnThisBuild())
    }

    // MARK: - The quiz

    struct Rig {
        let vm: QuizViewModel
        let audio: MockAudioService
        let silence: MockSilenceDetectionService
        let analytics: MockAnalyticsClient
        let defaults: UserDefaults
    }

    private func makeRig(carRoute: Bool = true, quizzesBefore: Int = 2) throws -> Rig {
        let network = Fixtures.makeFullMockNetwork { mock in
            mock.mockResponse = QuizResponse(
                success: true,
                message: "",
                session: Fixtures.makeQuizSession(),
                currentQuestion: Fixtures.makeQuestion(id: "q_001"),
                evaluation: nil,
                feedbackReceived: [],
                audio: AudioInfo(feedbackUrl: nil, feedbackAudioBase64: nil, questionUrl: "https://example.com/q.mp3", format: "opus")
            )
        }
        network.mockAudioData = Data("question-bytes".utf8)
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        audio.micPermissionStatus = .granted
        let silence = MockSilenceDetectionService()
        silence.nextStartArmsVoiceProcessing = !carRoute
        let analytics = MockAnalyticsClient()
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: silence,
            clock: AnyClock(TestClock()),
            analytics: analytics
        )
        let defaults = try Self.freshDefaults()
        defaults.set("100", forKey: ReadoutAutoSchedule.Key.build)
        defaults.set(quizzesBefore, forKey: ReadoutAutoSchedule.Key.recordableQuizzes)
        vm.readoutAutoSchedule = Self.schedule(defaults)
        return Rig(vm: vm, audio: audio, silence: silence, analytics: analytics, defaults: defaults)
    }

    private func start(_ rig: Rig) async {
        await rig.vm.startNewQuiz()
        rig.vm.quizTimersController.cancelThinkingTime()
        rig.vm.taskBag.cancelAll()
    }

    private static var noticeClips: Set<Data> {
        Set(CommandLanguage.allCases.compactMap { PhasePrompt.readoutRecordingNotice.audio(language: $0) })
    }

    /// WHY: the whole point: the third car quiz records the read-out without
    /// the switch, says so first, and shows it for the whole quiz.
    @Test("the 3rd car quiz records, announces itself before the question and is counted in analytics")
    func thirdCarQuizRecords() async throws {
        let rig = try makeRig()
        await start(rig)

        #expect(rig.vm.recordsReadoutAutomatically)
        #expect(rig.vm.audioDeviceState.readoutRecorder?.isEnabled() == true, "the recorder stays off")
        #expect(!VoicePipelineFlags.recordDuringReadout(channelAllows: true, in: rig.defaults))
        let notice = try #require(rig.audio.playedData.firstIndex { Self.noticeClips.contains($0) }, "no announcement")
        let question = try #require(rig.audio.playedData.firstIndex(of: Data("question-bytes".utf8)), "no question read")
        #expect(notice < question, "the announcement must come before the first question")
        #expect(rig.analytics.events(named: "readout_auto_recording") == [.readoutAutoRecording(quiz: 3)])
    }

    /// WHY: on the iPhone speaker voice processing is on and the recorder
    /// never runs, so such a quiz must not use up one of the two slots.
    @Test("a quiz on the iPhone speaker neither records nor counts")
    func speakerQuizDoesNotCount() async throws {
        let rig = try makeRig(carRoute: false)
        await start(rig)

        #expect(!rig.vm.recordsReadoutAutomatically)
        #expect(rig.defaults.integer(forKey: ReadoutAutoSchedule.Key.recordableQuizzes) == 2)
        #expect(!rig.audio.playedData.contains { Self.noticeClips.contains($0) })
        #expect(rig.analytics.events(named: "readout_auto_recording").isEmpty)
    }

    /// WHY: a silent quiz reads nothing, so there is nothing to record.
    @Test("a silent quiz neither records nor counts")
    func silentQuizDoesNotCount() async throws {
        let rig = try makeRig()
        rig.vm.settings.silentMode = true
        await start(rig)

        #expect(!rig.vm.recordsReadoutAutomatically)
        #expect(rig.defaults.integer(forKey: ReadoutAutoSchedule.Key.recordableQuizzes) == 2)
    }

    /// WHY: from the 5th quiz on the phone is back to normal: no recording,
    /// no line, no sign.
    @Test("the 5th car quiz is ordinary again")
    func fifthQuizIsOrdinary() async throws {
        let rig = try makeRig(quizzesBefore: 4)
        await start(rig)

        #expect(!rig.vm.recordsReadoutAutomatically)
        #expect(rig.vm.audioDeviceState.readoutRecorder?.isEnabled() == false)
        #expect(!rig.audio.playedData.contains { Self.noticeClips.contains($0) })
    }

    /// WHY: the founder must see that this quiz records. The sign is what
    /// the quiz bar puts in its empty middle (`quizToolbar(recordsReadout:)`,
    /// fed by `recordsReadoutAutomatically`), so the screen under it does not
    /// move (#263 complaint about shifting lines). An optional toolbar item is
    /// not reachable for ViewInspector, so the sign itself is pinned here.
    @Test("the recording sign says Recording and carries its identifier")
    func recordingSign() async throws {
        let view = QuizReadoutRecordingSign()
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) { try tree.find(text: "Recording") }
            #expect(throws: Never.self) {
                try tree.find(viewWithAccessibilityIdentifier: "question.readoutRecordingSign")
            }
        }
    }
}
