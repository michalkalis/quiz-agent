//
//  RoomHostErrorTests.swift
//  HangsTests
//
//  Founder 2026-12-10: when a game together cannot be created, the host sees
//  WHY, not "Something went wrong". Each refusal the host can act on (kids
//  games off, an app too old for the content, no connection) has its own line;
//  anything else stays generic. Whatever the reason the host is back on the
//  start screen, not stuck working, and can try again.
//

import Clocks
import Foundation
@testable import Hangs
import Testing

@Suite("Game together: why creating a room failed")
@MainActor
struct RoomHostErrorTests {
    private let rooms = MockRoomService()
    private let network = MockNetworkService()
    private let clock = TestClock<Duration>()
    private let dinosaurs = FamilyTopic(key: "family-dinosaurs", name: "Dinosaury", roundSize: 6)

    private func makeModel(kids: Bool) -> RoomViewModel {
        network.mockSession = QuizResponse.previewStartQuiz.session
        network.mockResponse = .previewStartQuiz
        rooms.conditions.networkClock = AnyClock(clock)
        let homeKids: RoomContent? = kids ? .kids(band: .kids4to6, topic: dinosaurs) : nil
        return RoomViewModel(
            rooms: rooms, network: network, audio: MockAudioService(), solo: .default, deviceId: "device",
            accountName: "Michal",
            names: PlayerNameStore(defaults: UserDefaults(suiteName: "room-host-error-names-\(UUID().uuidString)")!),
            settingsStore: MultiplayerSettingsStore(defaults: UserDefaults(suiteName: "room-host-error-\(UUID().uuidString)")!),
            clock: AnyClock(clock), languageCode: "sk",
            isOffCellular: { true }, packsEnabled: { true },
            kidsCatalog: { FamilyModeFixtures.topics.topicsByBand }, homeKids: { homeKids },
            pendingLeaves: PendingRoomLeaveStore(defaults: UserDefaults(suiteName: "room-host-error-leave-\(UUID().uuidString)")!)
        )
    }

    /// Hosts with `error` from the room service and checks the host is free to
    /// try again (start screen, nothing created, not working) and to leave.
    private func hostFailing(with error: Error, kids: Bool) async -> String? {
        let model = makeModel(kids: kids)
        defer { model.stopAll() }
        rooms.createError = error
        await model.beginHosting()

        #expect(model.role == nil, "a failed create left the host in a room that does not exist")
        #expect(model.created == nil)
        #expect(!model.isWorking, "the host is stuck on a spinner")
        #expect(model.screen == .start)
        await model.leave()
        #expect(model.hasLeft, "the host can always leave after a failed create")
        return model.errorMessage
    }

    // WHY: a server with family mode off must not look like a glitch the host
    // can fix by retrying.
    @Test("kids games switched off say so", arguments: ["Family mode is not available", "HTTP 403"])
    func familyUnavailable(detail: String) async {
        let message = await hostFailing(with: NetworkError.serverError(statusCode: 403, message: detail), kids: true)
        #expect(message != nil && message != RoomViewModel.genericMessage, "the host got no reason")
        #expect(message == RoomViewModel.hostMessage(for: NetworkError.serverError(statusCode: 403, message: "Family mode is not available"), kids: true))
    }

    // WHY: an unreadable refusal outside a kids game says nothing about kids.
    @Test("an unreadable refusal of an ordinary game stays generic")
    func unreadableRefusalWithoutKids() async {
        let message = await hostFailing(with: NetworkError.serverError(statusCode: 403, message: "HTTP 403"), kids: false)
        #expect(message == RoomViewModel.genericMessage)
    }

    // WHY: for a kids game the host must be sent to update, not told about packs.
    @Test("an app too old for a kids game asks to update")
    func oldBuildKids() async {
        let error = NetworkError.serverError(statusCode: 409, message: "Everyone needs the latest app to play a pack that is still being made")
        let message = await hostFailing(with: error, kids: true)
        #expect(message != nil && message != RoomViewModel.genericMessage && message != RoomViewModel.oldBuildMessage, "a kids game must get the update line, not the pack line")
    }

    // WHY: outside kids games the existing pack wording is the right one.
    @Test("an app too old for a pack keeps the pack wording")
    func oldBuildPack() async {
        let error = NetworkError.serverError(statusCode: 409, message: "Everyone needs the latest app to play a pack that is still being made")
        let message = await hostFailing(with: error, kids: false)
        #expect(message == RoomViewModel.oldBuildMessage)
        let kidsMessage = await hostFailing(with: error, kids: true)
        #expect(message != kidsMessage, "the pack and kids lines must differ")
    }

    // WHY: an unfinished pack is something the host can fix, so the pack lines apply.
    @Test("a pack that is not ready says so")
    func packNotReady() async {
        let error = NetworkError.serverError(statusCode: 409, message: "The pack's first questions are not ready yet")
        let message = await hostFailing(with: error, kids: false)
        #expect(message == RoomViewModel.contentMessage(for: error))
        #expect(message != RoomViewModel.genericMessage)
    }

    // WHY: with no network the host should check the connection, not wonder what broke.
    @Test("no connection or no answer says to check the internet", arguments: [URLError.Code.notConnectedToInternet, .timedOut, .networkConnectionLost])
    func offline(code: URLError.Code) async {
        let message = await hostFailing(with: URLError(code), kids: false)
        #expect(message != nil && message != RoomViewModel.genericMessage, "offline looked like a generic failure")
        #expect(message == RoomViewModel.hostMessage(for: URLError(.notConnectedToInternet), kids: false))
    }

    // WHY: three different reasons must not collapse into one line (the test
    // process runs in the simulator's language, so compare, not spell out).
    @Test("family off, offline and an old kids build are three different lines")
    func distinctLines() {
        let family = RoomViewModel.hostMessage(for: NetworkError.serverError(statusCode: 403, message: "Family mode is not available"), kids: true)
        let old = RoomViewModel.hostMessage(for: NetworkError.serverError(statusCode: 409, message: "Everyone needs the latest app to play a pack that is still being made"), kids: true)
        let offline = RoomViewModel.hostMessage(for: URLError(.notConnectedToInternet), kids: true)
        #expect(Set([family, old, offline, RoomViewModel.genericMessage]).count == 4)
    }

    // WHY: a reason we do not know stays honest and generic.
    @Test("any other failure stays generic")
    func unknown() async {
        for error in [NetworkError.serverError(statusCode: 500, message: "boom"), NetworkError.invalidResponse] {
            let message = await hostFailing(with: error, kids: false)
            #expect(message == RoomViewModel.genericMessage)
        }
    }
}
