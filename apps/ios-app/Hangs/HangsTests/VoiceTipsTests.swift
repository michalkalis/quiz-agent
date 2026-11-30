//
//  VoiceTipsTests.swift
//  HangsTests
//
//  #251 (founder 2026-11-30): spoken tips spread over the first quizzes,
//  each in its own quiz rhythm, and none of them takes the player's time.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("#251 spoken tips: when they come and that they take no time")
@MainActor
struct VoiceTipsTests {
    private func makeVM(clock: TestClock<Duration> = TestClock()) -> (QuizViewModel, MockAudioService, MockSilenceDetectionService) {
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let silence = MockSilenceDetectionService()
        let vm = QuizViewModel(
            networkService: Fixtures.makeFullMockNetwork(),
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: silence,
            clock: AnyClock(clock)
        )
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Fixtures.makeQuestion(id: "q_001")
        vm.settings.thinkingTime = 10
        vm.recordingCoordinator.speechStartWindow = 60
        vm.recordingCoordinator.deadAirCap = 60
        return (vm, audio, silence)
    }

    private func clip(_ prompt: PhasePrompt) -> Data? {
        prompt.audio(language: .english)
    }

    // MARK: - Schedules

    /// WHY: the founder's rhythm ("4. kvíz a môže byť napríklad 8, 15, 25,
    /// 35, 85"), off the 10/20/40 one so two tips do not meet in one quiz.
    @Test("the answer-early tip comes in quiz 4, 8, 15, 25, 35, 85, then each doubling")
    func answerEarlySchedule() {
        #expect((1 ... 400).filter(VoiceTips.isAnswerEarlyQuiz) == [4, 8, 15, 25, 35, 85, 170, 340])
        #expect((1 ... 100).filter(VoiceTips.isConfirmTipQuiz) == [1, 2, 3, 10, 20, 40, 80])
    }

    /// WHY: the tip is for a player who waits the time out. It comes right
    /// after the first time they did (question 3), else on question 5.
    @Test("the answer-early tip: question 4 after a run-out on 3, otherwise question 5")
    func answerEarlyMoment() {
        #expect(VoiceTips.answerEarlyDue(questionNumber: 4, ranOutOn: 3))
        #expect(!VoiceTips.answerEarlyDue(questionNumber: 4, ranOutOn: nil))
        #expect(!VoiceTips.answerEarlyDue(questionNumber: 3, ranOutOn: 2))
        #expect(VoiceTips.answerEarlyDue(questionNumber: 5, ranOutOn: nil))
    }

    // MARK: - Confirmation tip

    /// WHY (founder 2026-11-30): the read-back says what was heard; the tip
    /// says how to fix it, and the 5 s to confirm start only after it, so
    /// "znova" keeps its whole window.
    @Test("quiz 1: the first read-back is followed by the tip, then the countdown")
    func confirmTipBeforeCountdown() async throws {
        let (vm, audio, _) = makeVM()
        vm.thinkHintQuizOrdinal = 1
        let tip = try #require(clip(.confirmTip(autoConfirms: true)))
        var countdownDuringTip: Int?
        audio.onPlaybackStarted = { [weak vm, weak audio] in
            if audio?.lastPlayedData == tip { countdownDuringTip = vm?.autoConfirmCountdown }
        }
        vm.quizState = .processing
        vm.recordingCoordinator.presentVoiceTranscript("Paris")

        await pumpUntil({ vm.autoConfirmCountdown == Config.autoConfirmDelaySecs }, "the countdown never started")
        #expect(audio.playedData.count == 2, "read-back then tip")
        #expect(audio.playedData.last == tip)
        #expect(countdownDuringTip == 0, "the countdown ran during the tip")
    }

    @Test("the tip comes once per quiz")
    func confirmTipOncePerQuiz() async throws {
        let (vm, _, _) = makeVM()
        vm.thinkHintQuizOrdinal = 1
        await vm.playConfirmTipIfDue()
        #expect(vm.voiceTipProgress.confirmTipPlayed)
        let (vm2, audio2, _) = makeVM()
        vm2.thinkHintQuizOrdinal = 1
        vm2.voiceTipProgress.confirmTipPlayed = true
        await vm2.playConfirmTipIfDue()
        #expect(audio2.playedData.isEmpty, "a second tip in the same quiz")
    }

    /// WHY: "otherwise it confirms itself" is false with auto-confirm off.
    @Test("without auto-confirm the tip leaves out the self-confirm part")
    func confirmTipShortWithoutAutoConfirm() async {
        let (vm, audio, _) = makeVM()
        vm.thinkHintQuizOrdinal = 2
        vm.settings.autoConfirmEnabled = false
        await vm.playConfirmTipIfDue()
        #expect(audio.playedData == [clip(.confirmTip(autoConfirms: false))].compactMap(\.self))
    }

    /// WHY: a tip names a command; where it is not heard it must not be said.
    @Test("no tip off the schedule, muted, or with commands off", arguments: ["quiz4", "muted", "commandsOff"])
    func confirmTipSilenced(_ why: String) async {
        let (vm, audio, _) = makeVM()
        vm.thinkHintQuizOrdinal = why == "quiz4" ? 4 : 1
        if why == "muted" { vm.settings.isMuted = true }
        if why == "commandsOff" { vm.settings.voiceCommandsEnabled = false }
        await vm.playConfirmTipIfDue()
        #expect(audio.playedData.isEmpty)
        #expect(!vm.voiceTipProgress.confirmTipPlayed)
    }

    // MARK: - Answer-early tip

    /// WHY (founder 2026-11-30, "Tip zaberá čas na premýšľanie — to by práve
    /// nemalo"): the think window drains only after the line and the tip.
    @Test("quiz 4, question 5: 'Think.' then the tip, and the countdown stands until both end")
    func answerEarlyTipTakesNoThinkTime() async throws {
        let clock = TestClock()
        let (vm, audio, _) = makeVM(clock: clock)
        vm.thinkHintQuizOrdinal = 4
        vm.currentSession?.askedCount = 5
        vm.quizState = .askingQuestion
        let tip = try #require(clip(.answerEarlyTip))
        var countdownDuringTip: Int?
        audio.onPlaybackStarted = { [weak vm, weak audio] in
            if audio?.lastPlayedData == tip { countdownDuringTip = vm?.thinkingTimeCountdown }
        }

        vm.startRecordingOrTimer()
        await pumpUntil({ audio.playedData.contains(tip) }, "the tip never played")
        #expect(audio.playedData == [clip(.think(seconds: nil)), tip].compactMap(\.self))
        #expect(countdownDuringTip == 10, "the window drained during the tip")
        await clock.advance(by: .seconds(1))
        await pumpUntil({ vm.thinkingTimeCountdown == 9 }, "the window never drained after the tip")
        #expect(vm.voiceTipProgress.answerEarlyTipPlayed)
        vm.quizTimersController.cancelThinkingTime()
    }

    @Test("quiz 5 has no answer-early tip")
    func answerEarlyOffSchedule() async throws {
        let (vm, audio, _) = makeVM()
        vm.thinkHintQuizOrdinal = 5
        vm.currentSession?.askedCount = 5
        vm.quizState = .askingQuestion
        vm.startRecordingOrTimer()
        await pumpUntil({ vm.thinkingTimeCountdown == 10 && !audio.playedData.isEmpty }, "no think window")
        #expect(!audio.playedData.contains(clip(.answerEarlyTip) ?? Data()))
        vm.quizTimersController.cancelThinkingTime()
    }
}
