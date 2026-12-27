//
//  AppScreen+Sound.swift
//  HangsTests
//
//  #267 — sound questions: the "Play sound" button on the question (open and
//  with options), the credit on the result, and the clip that did not load.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI

extension AppScreen {
    func makeSound() -> AnyView {
        switch self {
        case .questionSound: Self.soundQuestion(.previewSound)
        case .questionSoundMCQ: Self.soundQuestion(.previewSoundMCQ)
        case .questionSoundFailed: Self.soundQuestion(.previewSound) { $0.readAloudFailure = .sound }
        case .questionSoundReplaced: Self.soundQuestion(.preview) { $0.showsSoundReplacedNote = true }
        case .resultSound: Self.soundResult()
        case .resultSoundFailed: Self.soundResult { $0.readAloudFailure = .sound }
        default: preconditionFailure("\(self) is not a sound question screen")
        }
    }

    /// Already answered, so the baseline shows the settled screen.
    func makeSoundCredits() async -> AnyView {
        let network = MockNetworkService()
        if self == .soundCreditsFailed { network.setNetworkCondition(.offline, for: [.soundCredits]) }
        if self == .soundCreditsEmpty { network.stubbedSoundCredits = SoundCreditsResponse(credits: []) }
        let model = SoundCreditsViewModel(service: network)
        await model.start()
        return AnyView(SoundCreditsView(viewModel: model))
    }

    private static func soundQuestion(_ question: Question, _ change: (QuizViewModel) -> Void = { _ in }) -> AnyView {
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = question
        vm.quizState = .askingQuestion
        vm.settings.thinkingTime = 30
        vm.thinkingTimeCountdown = 27
        change(vm)
        return AnyView(QuestionView(viewModel: vm, showsProvenance: false))
    }

    private static func soundResult(_ change: (QuizViewModel) -> Void = { _ in }) -> AnyView {
        let vm = Fixtures.makeViewModel(clock: AnyClock(TestClock()))
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Question.previewSound
        vm.quizState = .showingResult(question: Question.previewSound, evaluation: Evaluation(
            userAnswer: "Jaguar", result: .correct, points: 1, correctAnswer: "Jaguar",
            questionId: Question.previewSound.id, explanation: Question.previewSound.explanation
        ))
        change(vm)
        return AnyView(ResultView(viewModel: vm, debugSurfaces: false))
    }
}
