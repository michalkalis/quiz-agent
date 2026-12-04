//
//  RoomContentSheetPartialPackTests.swift
//  HangsTests
//
//  #256.6b: "What we play" offers a custom pack still being made once its
//  first questions are ready. Why it matters: a group should not wait for the
//  whole pack before playing it together, but a pack with nothing ready, or a
//  failed one, has nothing to play; a finished pack must stay as it was.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("Together picker: a pack still being made (#256.6b)")
@MainActor
struct RoomContentSheetPartialPackTests {
    private let rooms = MockRoomService()
    private let network = MockNetworkService()

    /// A pack still being made with `ready` questions stored, under its own
    /// pack id (so a checkmark never lands on the finished fixture too).
    private static func generating(ready: Int) -> OrderSnapshot {
        let base = OrderSnapshot.mockGenerating
        return OrderSnapshot(
            orderId: "gen-order-\(ready)", status: base.status, productId: base.productId, targetCount: base.targetCount,
            language: base.language, category: base.category, theme: base.theme, createdAt: base.createdAt,
            deliveredAt: nil, packId: "gen-pack", llmCostUsd: nil, searchCostCents: 0, job: base.job,
            actualCount: ready, packGenerationStatus: "generating"
        )
    }

    private static let generating = generating(ready: 5)

    private func sheet(_ orders: [OrderSnapshot]) async -> (RoomContentSheet, RoomViewModel) {
        let packs = MyPacksViewModel(service: MockPackOrderService(listResult: .success(orders)), playedCount: { _ in 0 })
        await packs.refresh()
        network.mockSession = QuizResponse.previewStartQuiz.session
        let room = RoomViewModel(
            rooms: rooms, network: network, audio: MockAudioService(), solo: .default, deviceId: "device",
            accountName: "Michal Kalis",
            names: PlayerNameStore(defaults: UserDefaults(suiteName: "room-partial-sheet-\(UUID().uuidString)")!),
            settingsStore: MultiplayerSettingsStore(defaults: UserDefaults(suiteName: "room-partial-sheet-rules-\(UUID().uuidString)")!),
            clock: AnyClock(TestClock()), isOffCellular: { true }, packsEnabled: { true }
        )
        return (RoomContentSheet(viewModel: room, packs: packs), room)
    }

    private func row(_ sheet: RoomContentSheet, _ order: OrderSnapshot) throws -> InspectableView<ViewType.Button> {
        try sheet.inspect().find(viewWithAccessibilityIdentifier: "room.content.pack.\(order.id)").button()
    }

    /// WHY: the group can start as soon as the first questions exist; the row
    /// still says how far the pack is.
    @Test("a pack still being made with ready questions can be picked and shows how far it is")
    func generatingIsSelectable() async throws {
        let (sheet, _) = await sheet([Self.generating])
        // A tap's @State pick cannot be read back out of a hosted view; the
        // enabled row is what makes it pickable (`RoomPartialPackTests` plays it).
        #expect(try !row(sheet, Self.generating).isDisabled())
        _ = try sheet.inspect().find(text: "5 of 30 ready")
    }

    /// WHY: with nothing ready there is nothing to play; the row only reports progress.
    @Test("a pack with no ready question yet cannot be picked")
    func nothingReadyIsNotSelectable() async throws {
        let empty = Self.generating(ready: 0)
        let (sheet, _) = await sheet([empty, .mockPending])
        #expect(try row(sheet, empty).isDisabled())
        #expect(try row(sheet, .mockPending).isDisabled())
    }

    /// WHY: a finished pack plays as before; a failed order is never offered.
    @Test("a finished pack stays selectable and a failed one stays out")
    func finishedAndFailedUnchanged() async throws {
        let (sheet, _) = await sheet([.mockDelivered, .mockFailed])
        #expect(try !row(sheet, .mockDelivered).isDisabled())
        #expect(throws: (any Error).self) { try row(sheet, .mockFailed) }
    }
}
