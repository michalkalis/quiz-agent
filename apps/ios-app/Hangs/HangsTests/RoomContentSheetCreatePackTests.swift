//
//  RoomContentSheetCreatePackTests.swift
//  HangsTests
//
//  #256.6a: "Custom topic for this group" in the together picker. A custom pack
//  is most valuable for a group occasion, so the host can order one right from
//  "What we play" instead of leaving the game first.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@Suite("Together picker: custom topic row (#256.6a)")
@MainActor
struct RoomContentSheetCreatePackTests {
    private let rowId = "room.content.createPack"

    private struct Fixture {
        let sheet: RoomContentSheet
        let service: MockPackOrderService
        let analytics: MockAnalyticsClient
        let packs: MyPacksViewModel
    }

    private func appConfig(ordersEnabled: Bool) async -> AppConfigStore {
        let store = AppConfigStore(
            fetch: { RemoteAppConfig(minVersionAppStore: nil, minVersionTestflight: nil, ordersEnabled: ordersEnabled, notice: nil) },
            defaults: UserDefaults(suiteName: "room-content-create-pack-\(ordersEnabled)")!
        )
        await store.refresh()
        return store
    }

    private func makeFixture(
        orders: [OrderSnapshot] = [],
        ordersEnabled: Bool = true,
        packsEnabled: Bool = true,
        withCreatePack: Bool = true,
        orderFlowOpen: Bool = false
    ) async -> Fixture {
        let service = MockPackOrderService(listResult: .success(orders))
        let packs = MyPacksViewModel(service: service, playedCount: { _ in 0 })
        await packs.refresh()
        let analytics = MockAnalyticsClient()
        let room = RoomViewModel(
            rooms: MockRoomService(),
            network: MockNetworkService(),
            audio: MockAudioService(),
            solo: .default,
            deviceId: "device",
            analytics: analytics,
            clock: AnyClock(TestClock()),
            packsEnabled: { packsEnabled }
        )
        let create: MyPacksCreatePack? = withCreatePack
            ? MyPacksCreatePack(
                orderViewModel: OrderPackViewModel(service: service),
                appConfig: await appConfig(ordersEnabled: ordersEnabled),
                defaultLanguage: "en"
            )
            : nil
        return Fixture(sheet: RoomContentSheet(viewModel: room, packs: packs, createPack: create, orderFlowOpen: orderFlowOpen), service: service, analytics: analytics, packs: packs)
    }

    /// WHY: a group with no packs yet is exactly who needs to order one.
    @Test("the row shows with ordering on and packs on, with and without existing packs")
    func rowShows() async throws {
        for orders in [[OrderSnapshot](), [.mockDelivered, .mockGenerating]] {
            let f = await makeFixture(orders: orders)
            let tree = try f.sheet.inspect()
            _ = try tree.find(viewWithAccessibilityIdentifier: rowId)
            _ = try tree.find(text: "My packs")
        }
    }

    /// WHY: when the player cannot order, the picker must look as it did before.
    @Test("no row when ordering is off, packs are off, or the order flow is not wired")
    func rowAbsent() async throws {
        for f in [
            await makeFixture(ordersEnabled: false),
            await makeFixture(packsEnabled: false),
            await makeFixture(withCreatePack: false),
        ] {
            let tree = try f.sheet.inspect()
            #expect(throws: (any Error).self) { try tree.find(viewWithAccessibilityIdentifier: rowId) }
            #expect(throws: (any Error).self) { try tree.find(text: "My packs") }
        }
    }

    /// WHY: an action row, not a choice: the tap reports where the order came from.
    @Test("tapping the row counts one event with the together-picker source")
    func tapCountsOneEvent() async throws {
        let f = await makeFixture()
        try await ViewHosting.host(f.sheet) {
            try f.sheet.inspect().find(viewWithAccessibilityIdentifier: rowId).button().tap()
        }
        #expect(f.analytics.events == [.packOrderOpened(source: .roomContent)])
    }

    /// WHY: the host orders without leaving the game: the order flow is a sheet
    /// of the picker, and none is up before the tap.
    @Test("the order flow is the picker's own sheet")
    func orderFlowIsASheet() async throws {
        let closed = await makeFixture()
        #expect(throws: (any Error).self) { try closed.sheet.inspect().find(ViewType.VStack.self).sheet() }
        let open = await makeFixture(orderFlowOpen: true)
        _ = try open.sheet.inspect().find(ViewType.VStack.self).sheet().find(OrderPackFlowView.self)
    }

    /// WHY: the order made in the sheet must show up as "N of M ready" when the
    /// host comes back, without leaving the picker.
    @Test("closing the order flow reloads the pack list")
    func dismissRefreshes() async throws {
        let f = await makeFixture(orderFlowOpen: true)
        let before = f.service.listOrdersCallCount
        try await ViewHosting.host(f.sheet) {
            try f.sheet.inspect().find(ViewType.VStack.self).sheet().dismiss()
            await pumpUntil { f.service.listOrdersCallCount > before }
        }
        #expect(f.service.listOrdersCallCount > before)
    }
}
