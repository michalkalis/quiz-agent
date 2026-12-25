//
//  RoomPartialPackTests.swift
//  HangsTests
//
//  #256.6b: a game together on a custom pack still being made. Why it
//  matters: the game can catch up with the pack, and then every phone must
//  show that it waits (never an empty question, never the final ranking),
//  everyone must still be able to leave, and only the host's phone may ask
//  for the next question again, without a wall clock, without spamming the
//  server while one ask is in flight, and without ever showing a question
//  twice. A refusal of the pack must say why and leave the picker usable.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("Game together on a pack still being made (#256.6b)")
@MainActor
struct RoomPartialPackTests {
    private let rooms = MockRoomService()
    private let network = MockNetworkService()
    private let clock = TestClock<Duration>()
    private let leaves = PendingRoomLeaveStore(defaults: UserDefaults(suiteName: "room-partial-leave-\(UUID().uuidString)")!)

    private func makeModel() -> RoomViewModel {
        network.mockSession = QuizResponse.previewStartQuiz.session
        network.mockResponse = .previewStartQuiz
        network.onStartQuiz = { [rooms] in rooms.beginGame() }
        rooms.conditions.networkClock = AnyClock(clock)
        let rules = MultiplayerSettingsStore(defaults: UserDefaults(suiteName: "room-partial-rules-\(UUID().uuidString)")!)
        rules.save(MultiplayerSettings(revealMode: .question, readsAloud: false))
        return RoomViewModel(
            rooms: rooms, network: network, audio: MockAudioService(), solo: .default, deviceId: "device",
            accountName: "Michal Kalis",
            names: PlayerNameStore(defaults: UserDefaults(suiteName: "room-partial-\(UUID().uuidString)")!),
            settingsStore: rules, clock: AnyClock(clock), languageCode: "sk", isOffCellular: { true },
            pendingLeaves: leaves
        )
    }

    /// The host answered question 1, tapped Next, and the pack has nothing more yet.
    private func hostWaiting() async -> RoomViewModel {
        rooms.awaitsAfterQuestion = 1
        let model = makeModel()
        await model.beginHosting()
        await model.startGame()
        await model.readTask?.value
        await model.submitOption(key: "b")
        await model.next()
        return model
    }

    /// One retry interval passes (and the tasks it wakes get to run).
    private func waitOneInterval() async {
        await clock.advance(by: RoomViewModel.awaitingRetryInterval)
        for _ in 0 ..< 10 {
            await Task.yield()
        }
    }

    // MARK: - Decoding

    /// WHY: an older server never sends the field; absent must mean today's game.
    @Test("awaiting_question decodes when present and is nil when absent")
    func decoding() throws {
        let waiting = #"{"room_id":"r","version":3,"changed":true,"status":"playing","awaiting_question":true}"#
        let normal = #"{"room_id":"r","version":3,"changed":true,"status":"playing"}"#
        let decoded = try JSONDecoder().decode(RoomState.self, from: Data(waiting.utf8))
        #expect(decoded.awaitingQuestion == true)
        #expect(decoded.round == nil)
        #expect(try JSONDecoder().decode(RoomState.self, from: Data(normal.utf8)).awaitingQuestion == nil)
    }

    // MARK: - Refusals

    /// WHY: each refusal tells the host what to do; the room and the picker stay
    /// as they were, so another pick (or the same one later) still works.
    @Test("each refusal shows its own message and the picker stays usable", arguments: [
        (422, "Only a finished pack can be played together"),
        (409, "The pack's first questions are not ready yet"),
        (409, "Everyone needs the latest app to play a pack that is still being made"),
    ])
    func refusal(status: Int, detail: String) async {
        let model = makeModel()
        await model.beginHosting()
        defer { model.stopAll() }
        rooms.createError = NetworkError.serverError(statusCode: status, message: detail)

        await model.play(.pack(id: "p1", title: "Bridges"))

        let message = RoomViewModel.contentMessage(for: NetworkError.serverError(statusCode: status, message: detail))
        #expect(model.errorMessage == message)
        #expect(message != RoomViewModel.genericMessage, "the refusal fell back to the generic error")
        #expect(model.content == .categories)
        #expect(model.canChangeContent, "the picker is no longer offered after the refusal")

        rooms.createError = nil
        model.errorMessage = nil
        await model.play(.pack(id: "p1", title: "Bridges"))
        #expect(model.content == .pack(id: "p1", title: "Bridges"), "a second pick after the refusal did not go through")
        #expect(model.errorMessage == nil)
    }

    /// WHY: the three refusals ask for three different things.
    @Test("the three refusal messages differ, and an old app is named in plain words")
    func refusalMessagesDiffer() {
        let messages = [
            (422, "Only a finished pack can be played together"),
            (409, "The pack's first questions are not ready yet"),
            (409, "Everyone needs the latest app to play a pack that is still being made"),
        ].map { RoomViewModel.contentMessage(for: NetworkError.serverError(statusCode: $0.0, message: $0.1)) }
        #expect(Set(messages).count == 3)
        #expect(messages[2].contains("latest version of Trubbo"))
    }

    /// WHY: a guest whose app is too old must be told to update, not that the game is full.
    @Test("a join refused for an old app says everyone needs the latest app")
    func joinRefusedForOldApp() async {
        rooms.joinError = NetworkError.serverError(statusCode: 409, message: "Everyone needs the latest app to play a pack that is still being made")
        let model = makeModel()
        await model.join(.token(MockRoomService.token))
        defer { model.stopAll() }
        #expect(model.errorMessage == RoomViewModel.oldBuildMessage)
        #expect(model.screen == .start)
    }

    // MARK: - Waiting

    /// WHY: the host must see the waiting slot (not an empty question or the
    /// end), and the screen must offer the way out.
    @Test("the host sees the waiting slot and can leave from it")
    func hostSeesWaiting() async throws {
        let model = await hostWaiting()
        #expect(model.screen == .awaitingQuestion)
        #expect(model.state?.status == .playing)
        _ = try RoomAwaitingQuestionView(viewModel: model).inspect().find(viewWithAccessibilityIdentifier: "room.awaitingQuestion")
        _ = try RoomFlowView(viewModel: model, onShowPlans: {}, onClose: {}).inspect().find(viewWithAccessibilityIdentifier: "room.close")

        await model.leave()
        let sent = rooms.nextRequests
        await waitOneInterval()
        await waitOneInterval()
        #expect(rooms.nextRequests == sent, "the host's phone kept asking after leaving")
    }

    /// WHY: guests follow the room; a guest's ask would run the host's quota
    /// check off the guest's request, so the guest never asks.
    @Test("a guest sees the waiting slot, never asks, follows the next question and can leave")
    func guestFollows() async throws {
        rooms.awaitsAfterQuestion = 1
        let model = makeModel()
        await model.join(.token(MockRoomService.token))
        rooms.hostStarts()
        await model.refresh()
        await model.submitOption(key: "b")
        rooms.hostMovesOn()
        await model.refresh()
        #expect(model.screen == .awaitingQuestion)
        _ = try RoomAwaitingQuestionView(viewModel: model).inspect().find(viewWithAccessibilityIdentifier: "room.awaitingQuestion")

        await waitOneInterval()
        await waitOneInterval()
        #expect(rooms.nextRequests == 0, "a guest's phone asked for the next question")

        rooms.packCatchesUp()
        rooms.hostResumes()
        await model.refresh()
        #expect(model.screen == .question)
        #expect(model.round?.number == 2)

        await model.leave()
        await pumpUntil({ rooms.removed == [MockRoomService.youId] }, "the server was never told the guest left")
    }

    // MARK: - The host's retries

    /// WHY: the retry runs on the injected clock: none before the interval,
    /// one per interval, nothing changes while the pack has nothing.
    @Test("the host asks again once per interval while the room waits")
    func retriesOnInterval() async {
        let model = await hostWaiting()
        defer { model.stopAll() }
        let first = rooms.nextRequests
        await clock.advance(by: RoomViewModel.awaitingRetryInterval - .milliseconds(1))
        for _ in 0 ..< 10 {
            await Task.yield()
        }
        #expect(rooms.nextRequests == first, "asked again before the interval")
        await clock.advance(by: .milliseconds(1))
        await pumpUntil { rooms.nextRequests == first + 1 }
        #expect(model.screen == .awaitingQuestion)
        #expect(model.errorMessage == nil)
    }

    /// WHY: a slow ask must not pile up more asks; a failed ask and a 409 from
    /// a simultaneous one must neither stop the retries nor show an error; and
    /// the question that finally comes is shown once.
    @Test("slow, failed and 409 asks keep the wait; the question then shows once")
    func retryUnderBadConditions() async {
        let model = await hostWaiting()
        defer { model.stopAll() }
        let start = rooms.nextRequests

        let hold = rooms.conditions.hold(.nextQuestion)
        await waitOneInterval()
        await pumpUntil { hold.heldCount == 1 }
        await waitOneInterval()
        await waitOneInterval()
        #expect(rooms.nextRequests == start + 1, "a second ask went out while one was in flight")
        hold.release()
        await pumpUntil { hold.heldCount == 0 }
        rooms.conditions.gates[.nextQuestion] = nil

        for condition in [NetworkCondition.offline, .serverError(statusCode: 409)] {
            rooms.conditions.setNetworkCondition(condition, for: [.nextQuestion])
            let before = rooms.nextRequests
            await waitOneInterval()
            await pumpUntil { rooms.nextRequests == before + 1 }
            #expect(model.screen == .awaitingQuestion, "\(condition) ended the wait")
            #expect(model.errorMessage == nil, "\(condition) showed an error over the waiting slot")
        }
        rooms.conditions.setNetworkCondition(nil, for: [.nextQuestion])

        rooms.packCatchesUp()
        await waitOneInterval()
        await pumpUntil { model.screen == .question }
        #expect(model.round?.number == 2)
        let served = rooms.nextRequests
        await waitOneInterval()
        await waitOneInterval()
        #expect(rooms.nextRequests == served, "the host kept asking after the question came")
        #expect(model.round?.number == 2, "the next question was served twice")
    }

    /// WHY: when the pack ended with nothing left the game finishes for everyone.
    @Test("the wait ends in the final ranking when the pack has nothing more")
    func packEnded() async {
        let model = await hostWaiting()
        defer { model.stopAll() }
        rooms.packEnded = true
        await waitOneInterval()
        await pumpUntil { model.screen == .finished }
        #expect(model.state?.finishedReason == "no_more_questions")
        let sent = rooms.nextRequests
        await waitOneInterval()
        #expect(rooms.nextRequests == sent)
    }

    /// WHY: a phone in the background must not keep asking; back in front it
    /// picks the wait up again by itself.
    @Test("the retries rest in the background and resume in front")
    func backgroundPausesRetries() async {
        let model = await hostWaiting()
        defer { model.stopAll() }
        model.appMovedToBackground()
        let sent = rooms.nextRequests
        await waitOneInterval()
        await waitOneInterval()
        #expect(rooms.nextRequests == sent, "asked while the app was in the background")

        model.appBecameActive()
        await waitOneInterval()
        await pumpUntil { rooms.nextRequests == sent + 1 }
    }
}
