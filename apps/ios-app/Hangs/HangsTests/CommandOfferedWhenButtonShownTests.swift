//
//  CommandOfferedWhenButtonShownTests.swift
//  HangsTests
//
//  #257 (founder 2026-12-10): a spoken command is live only while its button is
//  on screen. A screen's lexicon lists every command it can ever route; the
//  layout decides which of them exist. WHY it matters: a word that does nothing
//  visible (but beeps, buzzes and acts) is a command the player cannot see.
//

import Clocks
import ConcurrencyExtras
import Foundation
@testable import Hangs
import Testing

@MainActor
private func makeVM(sharedQuiz: Bool = false) -> QuizViewModel {
    let vm = QuizViewModel(
        networkService: MockNetworkService(),
        audioService: MockAudioService(),
        persistenceStore: MockPersistenceStore(),
        silenceDetectionService: MockSilenceDetectionService(),
        clock: AnyClock(TestClock()),
        sharedQuizEnabled: { sharedQuiz }
    )
    vm.currentSession = Fixtures.makeActiveSession()
    vm.currentQuestion = Fixtures.makeQuestion()
    return vm
}

@MainActor
private func mcqQuestion() -> Question {
    Question(
        id: "q_mcq", question: "Largest planet?", type: .textMultichoice,
        possibleAnswers: ["a": "Mars", "b": "Jupiter", "c": "Venus", "d": "Saturn"],
        difficulty: "medium", topic: "Astronomy", category: "science", sourceUrl: nil,
        sourceExcerpt: nil, mediaUrl: nil, imageSubtype: nil, explanation: nil, generatedBy: nil
    )
}

@Suite("#257 a command is live only while its button is shown")
@MainActor
struct CommandOfferedWhenButtonShownTests {
    @Test("a multiple-choice question shows Answer + Next since 2026-12-11, so 'answer' is live with Repeat and Next")
    func mcqOffersAnswerCommand() {
        let vm = makeVM()
        vm.currentQuestion = mcqQuestion()
        #expect(vm.offersCommand(.answer, on: .question))
        #expect(vm.offersCommand(.repeatQuestion, on: .question))
        #expect(vm.offersCommand(.next, on: .question))
    }

    @Test("a silent multiple-choice quiz has no Answer button, so no 'answer' command either")
    func silentMCQHasNoAnswerCommand() {
        let vm = makeVM()
        vm.currentQuestion = mcqQuestion()
        vm.settings.silentMode = true
        #expect(!vm.offersCommand(.answer, on: .question))
        #expect(vm.offersCommand(.next, on: .question))
    }

    @Test("an open question offers Answer; a silent quiz does not")
    func openQuestionOffersAnswer() {
        let vm = makeVM()
        #expect(vm.offersCommand(.answer, on: .question))
        vm.settings.silentMode = true
        #expect(!vm.offersCommand(.answer, on: .question))
    }

    @Test("a friend's round end shows 'Send to a friend', so 'next' is not live there; 'home' is")
    func friendsRoundEndHasNoNext() {
        let vm = makeVM(sharedQuiz: true)
        #expect(vm.offersCommand(.next, on: .setEnd))
        vm.activeShare = SharedQuizPlay(token: "tok")
        #expect(!vm.offersCommand(.next, on: .setEnd))
        #expect(vm.offersCommand(.home, on: .setEnd))
    }

    @Test("with the share switch off a played round still offers Next quiz")
    func switchOffKeepsNext() {
        let vm = makeVM(sharedQuiz: false)
        vm.activeShare = SharedQuizPlay(token: "tok")
        #expect(vm.offersCommand(.next, on: .setEnd))
    }

    @Test("a spoken 'answer' on a multiple-choice question opens the recording like on an open one")
    func spokenAnswerOnMCQFires() async {
        await withMainSerialExecutor {
            let vm = makeVM()
            vm.currentQuestion = mcqQuestion()
            vm.quizState = .askingQuestion
            let coordinator = vm.voiceCommandCoordinator
            var recognized: [VoiceCommand] = []
            coordinator.onCommandRecognized = { recognized.append($0) }

            await coordinator.handleCommandTranscript(CommandTranscript(text: "answer", isFinal: true))

            #expect(recognized == [.answer], "the Answer button is on screen, so its word must work")
        }
    }

    @Test("a silent multiple-choice quiz ignores the spoken 'answer': no button, no command")
    func spokenAnswerOnSilentMCQIsIgnored() async {
        await withMainSerialExecutor {
            let vm = makeVM()
            vm.currentQuestion = mcqQuestion()
            vm.settings.silentMode = true
            vm.quizState = .askingQuestion
            let coordinator = vm.voiceCommandCoordinator
            var recognized: [VoiceCommand] = []
            coordinator.onCommandRecognized = { recognized.append($0) }

            await coordinator.handleCommandTranscript(CommandTranscript(text: "answer", isFinal: true))

            #expect(recognized.isEmpty, "'answer' fired with no Answer button on screen")
        }
    }

    @Test("the same word on an open question still fires")
    func spokenAnswerOnOpenQuestionFires() async {
        await withMainSerialExecutor {
            let vm = makeVM()
            vm.quizState = .askingQuestion
            let coordinator = vm.voiceCommandCoordinator
            var recognized: [VoiceCommand] = []
            coordinator.onCommandRecognized = { recognized.append($0) }

            await coordinator.handleCommandTranscript(CommandTranscript(text: "answer", isFinal: true))

            #expect(recognized == [.answer])
        }
    }

    @Test("an end-screen button is lit only for a command its layout offers")
    func endScreenButtonStates() {
        let vm = makeVM(sharedQuiz: true)
        vm.activeShare = SharedQuizPlay(token: "tok")
        // Not listening in a test: both plain. The friend's Next must never be armed.
        #expect(vm.endScreenButtonState(for: .next, on: .setEnd) == .idle)
        #expect(vm.endScreenButtonState(for: .home, on: .setEnd) == .idle)
    }
}
