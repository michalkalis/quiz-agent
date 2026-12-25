//
//  AppScreen+Home.swift
//  HangsTests
//
//  #194 C1: Home in the plan-card states the hero suite does not freeze
//  (credits, subscriber, grace, expired), the packs section and the category
//  picker sheet.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI

extension AppScreen {
    func makeHome() async -> AnyView {
        switch self {
        case .homeCredits: Self.home(Self.usage(status: "none", credits: 100))
        case .homeSubscriber: Self.home(Self.usage(premium: true, status: "active", credits: 100))
        case .homeGrace: Self.home(Self.usage(premium: true, status: "grace"))
        case .homeExpired: Self.home(Self.usage(remaining: 30, status: "expired"))
        case .homePacks: await Self.packs()
        case .homePacksLongTitle: await Self.packs(longTitle: true)
        case .homeCategories: Self.categories()
        default: preconditionFailure("\(self) is not a Home screen")
        }
    }

    /// #257.8: Multiplayer beside Start, one game nearby above it.
    func makeHomeMultiplayer() async -> AnyView {
        let rooms = MockRoomService()
        rooms.nearby = [NearbyRoom(roomId: "r1", hostName: "Host", hostColor: nil, playerCount: 1)]
        let vm = QuizViewModel(
            networkService: MockNetworkService(),
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore.stillHome(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(TestClock())
        )
        let entry = TogetherEntry {
            RoomViewModel(
                rooms: rooms, network: MockNetworkService(), audio: MockAudioService(), solo: .default,
                deviceId: "snapshot", clock: AnyClock(TestClock()), isOffCellular: { true }
            )
        }
        entry.syncSearch(offered: true, homeShowing: false)
        await entry.room?.searchNearby()
        return AnyView(HomeView(viewModel: vm, together: entry))
    }

    private static func home(_ usage: UsageInfo) -> AnyView {
        let network = MockNetworkService()
        network.stubbedUsage = usage
        let vm = QuizViewModel(
            networkService: network,
            audioService: MockAudioService(),
            persistenceStore: MockPersistenceStore.stillHome(),
            silenceDetectionService: MockSilenceDetectionService(),
            clock: AnyClock(TestClock())
        )
        vm.usageInfo = usage
        return AnyView(HomeView(viewModel: vm))
    }

    /// The section on its own: inside Home its list loads in `.task`, which a
    /// snapshot does not wait for.
    private static func packs(longTitle: Bool = false) async -> AnyView {
        var delivered = OrderSnapshot.mockDelivered
        if longTitle {
            // Founder 2026-12-07: a long title wraps to two lines, the card grows.
            delivered.prompt = "Slovenské filmy a rozprávky deväťdesiatych rokov pre celú rodinu"
        }
        let orders: [OrderSnapshot] = [delivered, .mockGenerating, .mockPending]
        // #200: the pack is part played, so the delivered card shows "4 / 30".
        let vm = MyPacksViewModel(
            service: MockPackOrderService(listResult: .success(orders)),
            playedCount: { _ in 4 }
        )
        await vm.refresh()
        // No NavigationStack: its bar height differs per device and would tie
        // the baseline to the simulator model.
        return AnyView(
            VStack {
                HomePacksSection(
                    viewModel: vm,
                    createPack: .init(appConfig: AppConfigStore(fetch: { .permissive }), action: {}),
                    onPlayPack: { _ in }
                )
                Spacer()
            }
            .padding(.horizontal, Theme.Hangs.Spacing.md)
            .padding(.top, Theme.Hangs.Spacing.xl)
            .background(Theme.Hangs.Colors.bg)
        )
    }

    private static func categories() -> AnyView {
        AnyView(HomeCategoryPicker(
            categories: .constant(["geography-world", "history", "entertainment"]),
            includeLocalQuestions: .constant(true),
            extras: [ExtraCategory(key: "extra-decades", name: "Decades and music", until: "2026-12-22")]
        ))
    }

    private static func usage(
        premium: Bool = false,
        remaining: Int = 18,
        status: String,
        credits: Int = 0
    ) -> UsageInfo {
        UsageInfo(
            userId: "snapshot-subject",
            isPremium: premium,
            questionsUsed: 12,
            questionsLimit: premium ? 1000 : 30,
            remaining: premium ? 870 : remaining,
            // 12½ days out, so the countdown reads the same on every run.
            resetsAt: ISO8601DateFormatter().string(from: Date().addingTimeInterval(12 * 86400 + 12 * 3600)),
            subscriptionStatus: status,
            creditBalance: credits
        )
    }
}
