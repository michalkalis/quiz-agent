//
//  QuestionCountdownLineTests.swift
//  HangsTests
//
//  Founder 2026-12-10, "time belongs to the question": the answer time is a
//  thin line on the bottom edge of the question card that drains right to
//  left. Why these matter: the line is the only place the player reads their
//  time now (the voice buttons show none), so it must be full at the start,
//  empty at zero, stand still while paused, and absent when there is no time.
//

@testable import Hangs
import SwiftUI
import Testing

@Suite("Question countdown line")
struct QuestionCountdownLineTests {
    typealias Model = QuestionCountdownLine.Model

    @Test("full at the start of the window, half in the middle, empty at zero")
    func fractionFromRemainingAndTotal() {
        #expect(Model(seconds: 10, total: 10).restFraction == 1)
        #expect(Model(seconds: 5, total: 10).restFraction == 0.5)
        #expect(Model(seconds: 0, total: 10).restFraction == 0)
    }

    @Test("an untimed game has no line")
    func untimedIsAbsent() {
        #expect(Model(seconds: 0, total: 0).restFraction == nil)
        #expect(Model(seconds: 0, total: 0).targetFraction == nil)
    }

    @Test("a running line drains toward the next second, so it moves between ticks")
    func runningDrainsOverTheSecond() {
        let running = Model(seconds: 5, total: 10)
        #expect(running.targetFraction == 0.4)
        #expect(running.animation != nil)
        // the last second ends exactly empty, with the mic opening
        #expect(Model(seconds: 1, total: 10).targetFraction == 0)
    }

    @Test("paused: the line stands where the held seconds put it")
    func pausedFreezes() {
        let paused = Model(seconds: 5, total: 10, isFrozen: true)
        #expect(paused.targetFraction == paused.restFraction, "a frozen line must not keep draining")
        #expect(paused.animation == nil)
    }

    @Test("Reduce Motion: the line still shortens, once a second, without animating")
    func reduceMotionSteps() {
        let still = Model(seconds: 5, total: 10, reduceMotion: true)
        #expect(still.animation == nil)
        #expect(still.targetFraction == 0.5, "it steps with the seconds")
        #expect(Model(seconds: 4, total: 10, reduceMotion: true).targetFraction == 0.4, "and it is information, so it does shorten")
    }

    @Test("a window longer than expected never draws past the ends")
    func clamped() {
        #expect(Model(seconds: 12, total: 10).restFraction == 1)
        #expect(Model(seconds: -1, total: 10).restFraction == 0)
    }
}

@Suite("Answer time line on the question card")
@MainActor
struct AnswerTimeLineViewModelTests {
    private func makeVM() -> QuizViewModel {
        let vm = Fixtures.makeViewModel()
        vm.currentQuestion = Fixtures.makeQuestion()
        vm.currentSession = Fixtures.makeActiveSession()
        vm.quizState = .askingQuestion
        return vm
    }

    @Test("shown while a window runs, reserved while one is set, absent without a window")
    func showsOnlyWhenAWindowRuns() {
        let vm = makeVM()
        vm.settings.quickGame = true
        vm.settings.thinkingTime = 10
        #expect(!vm.showsAnswerTimeLine, "nothing runs yet (the question is read)")
        #expect(vm.reservesAnswerTimeLine, "the slot is kept so the text does not jump")
        vm.thinkingTimeCountdown = 7
        #expect(vm.showsAnswerTimeLine)

        vm.settings.quickGame = false // Not timed: an internal window still runs
        #expect(!vm.showsAnswerTimeLine && !vm.reservesAnswerTimeLine, "untimed game, no line, no gap")
    }

    @Test("paused or held for typing freezes the line")
    func frozenWhilePaused() {
        let vm = makeVM()
        vm.settings.thinkingTime = 10
        vm.thinkingTimeCountdown = 7
        #expect(!vm.isAnswerWindowFrozen)
        vm.quizTimersController.isPaused = true
        #expect(vm.isAnswerWindowFrozen)
    }
}
