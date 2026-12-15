//
//  QuickGameKidsTests.swift
//  HangsTests
//
//  #253 (founder 2026-12-02): a round with kids can be played "Timed" too,
//  the same quick game as for adults (countdown, no pause, the right answer
//  briefly, then the next question) with more time the younger the kids:
//  10–12 get 1.5×, 7–9 2×, 4–6 3× the adult limits. "Relaxed" with kids
//  stays exactly as before.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("#253 quick game with kids: longer limits per age")
@MainActor
struct QuickGameKidsTests {
    /// Every band with its silent limit for the chosen 10 s (rig default).
    static let bands: [(FamilyBand, Int)] = [
        (.kids10to12, 15),
        (.kids7to9, 20),
        (.kids4to6, 30),
    ]

    private func makeRig(
        band: FamilyBand?,
        quick: Bool = true,
        silent: Bool,
        question: Question = Fixtures.makeQuestion(id: "q_001")
    ) -> (vm: QuizViewModel, network: MockNetworkService, clock: TestClock<Duration>) {
        let clock = TestClock()
        let network = Fixtures.makeFullMockNetwork()
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(clock),
            analytics: MockAnalyticsClient()
        )
        vm.settings.quickGame = quick
        vm.settings.silentMode = silent
        vm.settings.thinkingTime = 10
        var session = Fixtures.makeActiveSession()
        session.ageBand = band?.rawValue
        vm.currentSession = session
        vm.currentQuestion = question
        vm.quizState = .askingQuestion
        return (vm, network, clock)
    }

    /// WHY: the chosen time times the band's factor, rounded up so a child
    /// never gets less than the multiplier promises (5 s × 1.5 = 8 s, not 7).
    @Test("the limits per band scale the chosen time: 1.5x, 2x, 3x; adults get it as chosen")
    func limitsPerBand() {
        for (band, seconds) in Self.bands {
            let rig = makeRig(band: band, silent: true)
            #expect(rig.vm.quickSeconds(rig.vm.timedThinkingSeconds) == seconds, "\(band)")
        }
        let adults = makeRig(band: nil, silent: true)
        #expect(adults.vm.quickSeconds(adults.vm.timedThinkingSeconds) == 10)
        #expect(adults.vm.quickSeconds(5) == 5)
        #expect(makeRig(band: .kids10to12, silent: true).vm.quickSeconds(5) == 8, "rounded up, never down")
    }

    /// WHY: the change itself. Before it a family round ignored "Timed":
    /// no countdown, nothing ever ran out. Now the multiple-choice question
    /// shows the band's countdown and ends exactly at it, not at the adult 5 s.
    @Test("silent multiple choice: the band's countdown, and the question ends at it", arguments: [0, 1, 2])
    func silentChoiceDeadlinePerBand(index: Int) async {
        let (band, seconds) = Self.bands[index]
        let rig = makeRig(band: band, silent: true, question: Question.previewMCQ)
        #expect(rig.vm.isQuickGame, "a family round on Timed is a quick game")

        rig.vm.startRecordingOrTimer(afterSilentRead: true)
        await pumpUntil({ rig.vm.answerWindowRemaining == seconds }, "no \(seconds) s countdown for \(band)")
        #expect(rig.vm.answerWindowTotal == seconds)

        await rig.clock.advance(by: .milliseconds(seconds * 1000 - 1))
        #expect(rig.network.submitTextInputCallCount == 0, "timed out early for \(band)")
        await rig.clock.advance(by: .milliseconds(2))
        await pumpUntil({ rig.network.submitTextInputCallCount == 1 }, "the time never ran out for \(band)")
        #expect(rig.network.capturedTextInputInput == "skip")
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: by voice the think window and the "time to start speaking" grow
    /// the same way, or the youngest would be cut off mid-thought.
    @Test("voice: the think window and the time to start speaking scale with the band", arguments: [0, 1, 2])
    func voiceWindowsPerBand(index: Int) async {
        let band = Self.bands[index].0
        let scale = QuizViewModel.quickTimeScale(for: band)
        let rig = makeRig(band: band, silent: false)
        rig.vm.recordingCoordinator.speechStartWindow = 5
        rig.vm.recordingCoordinator.deadAirCap = 5
        let think = Int((10 * scale).rounded(.up))

        rig.vm.startRecordingOrTimer()
        await pumpUntil({ rig.vm.thinkingTimeCountdown == think }, "no \(think) s think window for \(band)")
        #expect(rig.vm.answerWindowTotal == think)
        rig.vm.taskBag.cancelAll()

        rig.vm.quizState = .askingQuestion
        await rig.vm.toggleRecording()
        await pumpUntil({ rig.vm.quizTimersController.recordingCountdownTotal > 0 }, "no answer window for \(band)")
        #expect(rig.vm.quizTimersController.recordingCountdownTotal == Int((5 * scale).rounded()))
        rig.vm.taskBag.cancelAll()
    }

    /// WHY (#260): the answer limit after the first word grows with the band
    /// like every other voice window, or a slow young speaker is cut off.
    @Test("voice: the answer limit after the first word scales with the band", arguments: [0, 1, 2])
    func answerLimitPerBand(index: Int) async {
        let band = Self.bands[index].0
        let limitMs = Int((Config.answerAfterSpeechLimit * QuizViewModel.quickTimeScale(for: band) * 1000).rounded())
        let rig = makeRig(band: band, silent: false)
        rig.vm.quizState = .recording
        rig.vm.quizTimersController.startAutoStopRecordingTimer(duration: 60, hardCap: 60)
        rig.vm.recordingCoordinator.onSpeechStarted()

        await rig.clock.advance(by: .milliseconds(limitMs - 1))
        #expect(rig.vm.quizState == .recording, "cut before \(limitMs) ms for \(band)")
        await rig.clock.advance(by: .milliseconds(1))
        // #263.7 — beta feedback 2026-12-14: an answer that ended with nothing
        // captured now gets the quick game's one re-ask, so the mic may already
        // be open again for the same question; either way this answer ended.
        await pumpUntil({ rig.vm.quizState != .recording || rig.vm.recordingCoordinator.emptyAnswerRetryQuestionKey != nil },
                        "the limit never ended the answer for \(band)")
        rig.vm.taskBag.cancelAll()
    }

    /// WHY: the adult quick game has no pause (founder 2026-11-29); kids on
    /// Timed play the same game.
    @Test("a family round on Timed has no pause")
    func familyQuickHasNoPause() {
        let rig = makeRig(band: .kids7to9, silent: false)
        rig.vm.togglePause()
        #expect(!rig.vm.isPaused)
        #expect(!rig.vm.offersPause)
    }

    /// WHY: "Relaxed" with kids must stay exactly as before: no deadline,
    /// the pause offered, the think window unscaled.
    @Test("a family round on Relaxed is unchanged")
    func familyRelaxedUnchanged() async {
        let silent = makeRig(band: .kids4to6, quick: false, silent: true, question: Question.previewMCQ)
        silent.vm.startRecordingOrTimer(afterSilentRead: true)
        await silent.clock.advance(by: .seconds(120))
        #expect(silent.vm.answerWindowTotal == 0)
        #expect(silent.network.submitTextInputCallCount == 0)
        #expect(silent.vm.quizState == .askingQuestion)

        let voice = makeRig(band: .kids4to6, quick: false, silent: false)
        #expect(voice.vm.offersPause)
        #expect(voice.vm.thinkWindowSeconds == 10, "Relaxed keeps the player's own think time")
        #expect(voice.vm.quickVoiceWindow(5) == 5)
    }
}
