//
//  SoundQuestionTests.swift
//  HangsTests
//
//  #267 — sound questions (founder 2026-12-26): asked for only while the app
//  reads aloud; the clip can be played again on its own; a clip that cannot be
//  loaded never leaves the player with a question nobody can answer.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("Sound questions (#267)")
@MainActor
struct SoundQuestionTests {
    private struct Rig {
        let vm: QuizViewModel
        let network: MockNetworkService
        let audio: MockAudioService
        let silence: MockSilenceDetectionService
        let clock: TestClock<Duration>
        let analytics: MockAnalyticsClient
    }

    private static let clip = "/api/v1/sounds/clip-04.mp3"
    private static let read = "https://example.com/q.mp3"

    private func makeRig(question: Question = .previewSound, state: QuizState = .askingQuestion) -> Rig {
        let clock = TestClock()
        let network = Fixtures.makeFullMockNetwork()
        network.networkClock = AnyClock(clock)
        network.mockAudioData = Data("clip".utf8)
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        let silence = MockSilenceDetectionService()
        let analytics = MockAnalyticsClient()
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: silence,
            clock: AnyClock(clock),
            analytics: analytics
        )
        vm.settleClock = AnyClock(ImmediateClock())
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = question
        vm.quizState = state
        return Rig(vm: vm, network: network, audio: audio, silence: silence, clock: clock, analytics: analytics)
    }

    private func tapWithHeldClip(_ rig: Rig) async -> (Task<Void, Never>, NetworkHold) {
        let hold = rig.network.hold(.downloadAudio)
        let tap = Task { await rig.vm.playQuestionSound() }
        await pumpUntil({ hold.heldCount == 1 }, "the clip was never asked for")
        return (tap, hold)
    }

    private static func result(_ question: Question = .previewSound) -> QuizState {
        .showingResult(question: question, evaluation: Evaluation(
            userAnswer: "chainsaw", result: .incorrect, points: 0,
            correctAnswer: "Jaguar", questionId: question.id, explanation: question.explanation
        ))
    }

    /// The server's answer to the skip that replaces an unplayable question.
    private func answerSkip(_ rig: Rig, next: Question?) {
        rig.network.mockTextInputResponse = QuizResponse(
            success: true, message: "Skipped", session: Fixtures.makeActiveSession(),
            currentQuestion: next,
            evaluation: Evaluation(
                userAnswer: "", result: .skipped, points: 0,
                correctAnswer: "Jaguar", questionId: Question.previewSound.id, explanation: nil
            ),
            feedbackReceived: [], audio: nil
        )
    }

    // MARK: - When sound questions are asked for

    // WHY: founder 2026-12-26, "A iba ak je zapnutý režim s hlasom": a player
    // who hears nothing must never get a question about a sound.
    @Test("a mixed quiz read aloud asks for sound questions; a silent, muted or unread one does not")
    func askedForOnlyWhenReadAloud() async {
        let cases: [(String, (inout QuizSettings) -> Void, Bool)] = [
            ("read aloud", { _ in }, true),
            ("no sound", { $0.silentMode = true }, false),
            ("muted", { $0.isMuted = true }, false),
            ("one category", { $0.categories = ["history"] }, false),
        ]
        for (name, change, expected) in cases {
            let rig = makeRig(state: .idle)
            rig.vm.settings.silentMode = false
            rig.vm.settings.isMuted = false
            rig.vm.settings.categories = []
            change(&rig.vm.settings)
            await rig.vm.beginQuizStart().value
            #expect(rig.network.capturedIncludeSounds == expected, "\(name)")
        }
    }

    // MARK: - The clip on the question

    // WHY: "mala by byť možnosť pustiť nahrávku znova separatne od otázky":
    // the button plays the clip, not the whole question again, and leaves the
    // think window alone.
    @Test("the button plays only the clip and does not restart the thinking countdown")
    func playsOnlyTheClip() async {
        let rig = makeRig()
        rig.vm.recordingCoordinator.currentQuestionAudioUrl = Self.read
        rig.vm.thinkingTimeCountdown = 7

        await rig.vm.playQuestionSound()

        #expect(rig.network.downloadedAudioPaths == [Self.clip])
        #expect(rig.audio.playOpusCallCount == 1)
        #expect(rig.vm.thinkingTimeCountdown == 7)
        #expect(rig.vm.quizState == .askingQuestion)
        #expect(rig.vm.soundClipPhase == .idle)
        #expect(rig.silence.isListening, "voice commands did not come back after the clip")
        #expect(rig.analytics.events(named: "sound_clip_played") == [.soundClipPlayed(screen: .question)])
    }

    // WHY: a tap is explicit, so it plays in a quiz muted half way, where the
    // question can otherwise not be heard at all.
    @Test("a tap plays the clip in a muted quiz")
    func playsWhenMuted() async {
        let rig = makeRig()
        rig.vm.settings.isMuted = true
        await rig.vm.playQuestionSound()
        #expect(rig.audio.playOpusCallCount == 1)
    }

    // WHY: on a slow network the player must see that the tap was taken, and
    // more impatient taps must not queue more clips.
    @Test("a slow clip shows loading, ignores more taps, then plays once")
    func slowClip() async {
        let rig = makeRig()
        rig.network.setNetworkCondition(.slow(.seconds(5)), for: [.downloadAudio])
        let tap = Task { await rig.vm.playQuestionSound() }
        await pumpUntil { rig.network.downloadedAudioPaths.count == 1 }
        #expect(rig.vm.soundClipPhase == .loading)

        await rig.vm.playQuestionSound()
        #expect(rig.network.downloadedAudioPaths.count == 1)
        await rig.clock.advance(by: .seconds(5))
        await tap.value

        #expect(rig.audio.playOpusCallCount == 1)
        #expect(rig.vm.soundClipPhase == .idle)
    }

    // WHY: silent nothing after a tap is the worst answer. The player is told,
    // and can still answer, skip or try again.
    @Test("a clip that cannot be loaded says so and leaves the question open", arguments: [
        NetworkCondition.offline, .serverError(statusCode: 500), .dropped(after: .seconds(1)),
    ])
    func failedClip(condition: NetworkCondition) async {
        let rig = makeRig()
        rig.network.setNetworkCondition(condition, for: [.downloadAudio])
        let tap = Task { await rig.vm.playQuestionSound() }
        await pumpUntil { rig.network.downloadedAudioPaths.count == 1 }
        await rig.clock.advance(by: .seconds(1))
        await tap.value

        #expect(rig.vm.readAloudFailure == .sound)
        #expect(rig.vm.soundClipPhase == .idle)
        #expect(rig.vm.quizState == .askingQuestion)
        #expect(!rig.vm.isPlayingQuestionTTS)
        #expect(rig.silence.isListening)
        #expect(rig.analytics.events(named: "sound_clip_played").isEmpty)
        #expect(rig.analytics.events(named: "read_aloud_failed") == [.readAloudFailed(target: .sound)])

        rig.network.setNetworkCondition(nil, for: [.downloadAudio])
        await rig.vm.playQuestionSound()
        #expect(rig.vm.readAloudFailure == nil, "the note outlived a clip that played")
        #expect(rig.audio.playOpusCallCount == 1)
    }

    // WHY: a clip played into the open microphone would be recorded as the
    // player's answer.
    @Test("a clip that arrives after the player started to answer never plays into the open microphone")
    func lateClipAfterRecording() async {
        let rig = makeRig()
        let (tap, hold) = await tapWithHeldClip(rig)
        await rig.vm.toggleRecording()
        #expect(rig.vm.quizState == .recording)
        hold.release()
        await tap.value

        #expect(rig.audio.playOpusCallCount == 0)
        #expect(rig.vm.quizState == .recording)
        #expect(rig.vm.soundClipPhase == .idle)
        #expect(rig.vm.readAloudFailure == nil, "a clip the player left behind is no failure")
    }

    @Test("no clip starts while an answer is recorded or graded", arguments: [QuizState.recording, .processing, .skipping])
    func noClipDuringAnswer(state: QuizState) async {
        let rig = makeRig(state: state)
        await rig.vm.playQuestionSound()
        #expect(rig.network.downloadedAudioPaths.isEmpty)
        #expect(!rig.vm.canPlayQuestionSound)
    }

    // WHY: the late clip belongs to the question the player left.
    @Test("a clip that arrives after an option was tapped stays silent")
    func lateClipAfterOption() async {
        let rig = makeRig(question: .previewSoundMCQ)
        let (tap, hold) = await tapWithHeldClip(rig)
        await rig.vm.submitMCQAnswer(key: "a", value: "Jaguar")
        hold.release()
        await tap.value
        // The result speaks for itself; only the clip must stay silent.
        #expect(!rig.audio.playedData.contains(Data("clip".utf8)))
        #expect(rig.analytics.events(named: "sound_clip_played").isEmpty)
        #expect(rig.vm.quizState.isShowingResult)
    }

    @Test("a clip that arrives during a pause stays silent")
    func lateClipDuringPause() async {
        let rig = makeRig()
        let (tap, hold) = await tapWithHeldClip(rig)
        rig.vm.togglePause()
        #expect(rig.vm.isPaused)
        hold.release()
        await tap.value
        #expect(rig.audio.playOpusCallCount == 0, "the clip spoke through the pause")
    }

    // WHY: the button works over the first read too; two voices at once would
    // make both useless, and a read that arrives late must not cut the clip.
    @Test("the clip takes over a question read still downloading, which then stays silent")
    func clipSupersedesRead() async {
        let rig = makeRig()
        let hold = rig.network.hold(.downloadAudio)
        let read = Task { await rig.vm.audioDeviceState.playQuestionAudio(from: Self.read) }
        await pumpUntil { hold.heldCount == 1 }
        let tap = Task { await rig.vm.playQuestionSound() }
        await pumpUntil { hold.heldCount == 2 }
        hold.release()
        await tap.value
        await read.value

        #expect(rig.audio.playOpusCallCount == 1, "the read and the clip both played")
        #expect(rig.vm.quizState == .askingQuestion)
    }

    // MARK: - A question nobody could hear

    // WHY: without its sound the question cannot be answered. It must go
    // without a wrong answer, and the player must learn why it changed.
    @Test("question audio that never loads brings the next question, a note and no wrong answer", arguments: [
        NetworkCondition.offline, .serverError(statusCode: 500), .malformed,
    ])
    func unheardQuestionIsReplaced(condition: NetworkCondition) async {
        let rig = makeRig()
        let next = Fixtures.makeQuestion(id: "q_next")
        answerSkip(rig, next: next)
        rig.network.setNetworkCondition(condition, for: [.downloadAudio])

        await rig.vm.audioDeviceState.playQuestionAudio(from: Self.read)

        await pumpUntil({ rig.vm.currentQuestion?.id == next.id }, turns: 5000, "the player stayed on a question without its sound")
        #expect(rig.network.capturedTextInputInput == "skip")
        #expect(rig.vm.showsSoundReplacedNote)
        #expect(rig.analytics.events(named: "sound_question_replaced").count == 1)
        #expect(rig.analytics.events(named: "question_skipped").isEmpty, "the player did not skip")
        await rig.clock.advance(by: .milliseconds(3999))
        #expect(rig.vm.showsSoundReplacedNote)
        await rig.clock.advance(by: .milliseconds(1))
        await pumpUntil({ !rig.vm.showsSoundReplacedNote }, "the note never went away")
    }

    // WHY: the way out is itself a network call, most likely on the same bad
    // connection. It must end in the usual error screen, not in a dead one.
    @Test("a replacement that fails too ends on the error screen")
    func replacementFails() async {
        let rig = makeRig()
        rig.network.setNetworkCondition(.timeout, for: [.submitTextInput])
        let leave = Task { await rig.vm.replaceUnheardSoundQuestion() }
        await pumpUntil({ rig.vm.quizState == .skipping }, "the skip never started")
        await rig.clock.advance(by: .seconds(120))
        _ = await leave.value
        #expect(rig.vm.quizState.isError)
    }

    // WHY: a player who heard the sound can answer; a later failure of the
    // read must not take the question away.
    @Test("a sound question that was heard stays when a later read fails")
    func heardQuestionStays() async {
        let rig = makeRig()
        await rig.vm.playQuestionSound()
        rig.network.setNetworkCondition(.offline, for: [.downloadAudio])
        await rig.vm.audioDeviceState.playQuestionAudio(from: Self.read)
        #expect(rig.vm.quizState == .askingQuestion)
        #expect(rig.network.submitTextInputCallCount == 0)
    }

    @Test("an ordinary question whose audio fails is still asked: it can be read on screen")
    func ordinaryQuestionStays() async {
        let rig = makeRig(question: Fixtures.makeQuestion(id: "q_001"))
        rig.network.setNetworkCondition(.offline, for: [.downloadAudio])
        await rig.vm.audioDeviceState.playQuestionAudio(from: Self.read)
        #expect(rig.vm.quizState == .askingQuestion)
        #expect(rig.network.submitTextInputCallCount == 0)
    }

    // MARK: - On the result

    // WHY: the result plays the clip only on a tap, and the next question must
    // not come while the player listens.
    @Test("the result's button plays the clip once and holds the next question")
    func resultClip() async {
        let rig = makeRig(state: Self.result())
        #expect(rig.audio.playOpusCallCount == 0, "the clip started by itself")

        rig.vm.playResultSound()
        await pumpUntil { rig.audio.playOpusCallCount == 1 && rig.vm.soundClipPhase == .idle }

        #expect(rig.network.downloadedAudioPaths == [Self.clip])
        #expect(rig.vm.isPaused, "the countdown to the next question ran on")
        #expect(rig.vm.quizState.isShowingResult)
        #expect(rig.analytics.events(named: "sound_clip_played") == [.soundClipPlayed(screen: .result)])
    }

    @Test("a result clip that cannot be loaded says so")
    func resultClipFails() async {
        let rig = makeRig(state: Self.result())
        rig.network.setNetworkCondition(.dropped(after: .seconds(1)), for: [.downloadAudio])
        rig.vm.playResultSound()
        await pumpUntil { rig.network.downloadedAudioPaths.count == 1 }
        #expect(rig.vm.soundClipPhase == .loading)
        await rig.clock.advance(by: .seconds(1))
        await pumpUntil({ rig.vm.readAloudFailure == .sound }, "the failed clip stayed silent")
        #expect(rig.vm.soundClipPhase == .idle)
        #expect(rig.vm.quizState.isShowingResult)
    }

    @Test("a result clip that arrives after the player went on stays silent")
    func lateResultClip() async {
        let rig = makeRig(state: Self.result())
        let hold = rig.network.hold(.downloadAudio)
        rig.vm.playResultSound()
        await pumpUntil { hold.heldCount == 1 }
        rig.vm.quizState = .askingQuestion
        hold.release()
        for _ in 0 ..< 50 {
            await Task.yield()
        }
        #expect(rig.audio.playOpusCallCount == 0)
        #expect(rig.vm.soundClipPhase == .idle)
    }

    @Test("a silent quiz never plays a clip on the result")
    func silentResult() {
        let rig = makeRig(state: Self.result())
        rig.vm.settings.silentMode = true
        rig.vm.playResultSound()
        #expect(rig.vm.soundClipPhase == .idle)
        #expect(rig.network.downloadedAudioPaths.isEmpty)
    }

    // MARK: - The server's shape

    // WHY: the licences oblige us to name the author; a credit lost in
    // decoding is a licence breach nobody sees.
    @Test("a sound question decodes its clip, credit and options")
    func decodes() throws {
        let json = #"""
        {"id":"q1","question":"Which animal is it?","type":"audio","possible_answers":{"a":"Jaguar","b":"Macaw"},
         "difficulty":"easy","topic":"Animals","category":"general","media_url":"/api/v1/sounds/clip-04.mp3",
         "media_credit":{"author":"About Zoos","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/",
                         "source_page":"https://commons.wikimedia.org/wiki/File:X.flac","changes":"repeated"}}
        """#
        let question = try JSONDecoder().decode(Question.self, from: Data(json.utf8))
        #expect(question.hasSound)
        #expect(question.isMultipleChoice)
        #expect(question.mediaCredit?.author == "About Zoos")
        #expect(question.mediaCredit?.license == "CC BY 4.0")
        #expect(question.mediaCredit?.sourcePage == "https://commons.wikimedia.org/wiki/File:X.flac")
        #expect(question.mediaCredit?.changes == "repeated")
    }

    @Test("a sound question without options is answered by voice, and one without a credit still decodes")
    func decodesMinimal() throws {
        let json = #"{"id":"q1","question":"What is it?","type":"audio","difficulty":"easy","topic":"T","category":"general","media_url":"/x.mp3"}"#
        let question = try JSONDecoder().decode(Question.self, from: Data(json.utf8))
        #expect(question.hasSound)
        #expect(!question.isMultipleChoice)
        #expect(question.mediaCredit == nil)
    }
}
