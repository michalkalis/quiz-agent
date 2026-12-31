//
//  SmallPhoneLayoutTests.swift
//  HangsTests
//
//  #240.3 (quality program): the smallest iPhone the app runs on is 375x667 pt
//  and no simulator has that size, so nobody sees these screens there. A pass
//  over every screen in four languages with the longest real texts found the
//  defects below. Each test measures the real view at that size and fails
//  without its fix. Layout only, no pixels: a handful of renders, no snapshots.
//  To look at it live: the app on the iPad mini simulator runs in an iPhone
//  window of exactly this size.
//

import Clocks
import Foundation
@testable import Hangs
import SwiftUI
import Testing
import UIKit

@MainActor
@Suite("#240.3 The smallest iPhone with long texts", .serialized)
struct SmallPhoneLayoutTests {
    private static let width: CGFloat = 375
    /// 667 minus the status bar; there is no home indicator on these phones.
    private static let height: CGFloat = 647
    /// The keyboard with its suggestion row on that phone.
    private static let keyboard: CGFloat = 260
    /// What a half-height sheet gives its content there.
    private static let mediumSheet = CGSize(width: 359, height: 324)

    /// Four options of real length (two and three lines each).
    private static let longOptions = question(
        "Podle čeho dostalo milánské derby Interu a AC přezdívku Derby della Madonnina?",
        options: [
            "a": "Podle zlaté sochy Panny Marie na vrcholu milánského dómu",
            "b": "Podle kapličky s Madonou přímo pod tribunou San Siro",
            "c": "Podle obrazu Madony, který visel v první klubové hospodě",
            "d": "Podle přezdívky italského rozhodčího, který pískal první derby",
        ]
    )

    private static func question(_ text: String, options: [String: String]?) -> Question {
        Question(
            id: "q_small_phone", question: text, type: options == nil ? .text : .textMultichoice,
            possibleAnswers: options, difficulty: "hard", topic: "Sport", category: "sports",
            sourceUrl: nil, sourceExcerpt: nil, mediaUrl: nil, imageSubtype: nil,
            explanation: nil, generatedBy: nil
        )
    }

    private func fittingHeight(_ view: some View, width: CGFloat, language: String = "en") -> CGFloat {
        let host = UIHostingController(rootView: view
            .environment(\.locale, Locale(identifier: language))
            .dynamicTypeSize(.large))
        return host.sizeThatFits(in: CGSize(width: width, height: 5000)).height
    }

    /// The height the view takes when it is offered exactly `size`: more than
    /// `size.height` means it does not fit and is drawn over its edges.
    private func takenHeight(_ view: some View, offered size: CGSize, language: String = "en") -> CGFloat {
        let host = UIHostingController(rootView: view
            .environment(\.locale, Locale(identifier: language))
            .dynamicTypeSize(.large))
        host.safeAreaRegions = []
        return host.sizeThatFits(in: size).height
    }

    private func room(_ question: Question) async -> (RoomViewModel, MockRoomService) {
        let rooms = MockRoomService()
        rooms.script = [.init(question: question, correctKey: "a", correctAnswer: "a", otherAnswer: "b"), rooms.script[1]]
        rooms.extraGuests = ["Peťo", "Zuzka"]
        let network = MockNetworkService()
        network.mockSession = QuizResponse.previewStartQuiz.session
        network.mockResponse = .previewStartQuiz
        network.onStartQuiz = { [rooms] in rooms.beginGame() }
        let suite = "small-phone-\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suite)!
        let names = PlayerNameStore(defaults: defaults)
        names.save("Michal")
        let store = MultiplayerSettingsStore(defaults: defaults)
        store.save(MultiplayerSettings(revealMode: .question))
        let model = RoomViewModel(
            rooms: rooms, network: network, audio: MockAudioService(), solo: .default,
            deviceId: "small-phone", accountName: nil, names: names, settingsStore: store,
            clock: AnyClock(TestClock()), languageCode: "en", isOffCellular: { true }
        )
        await model.beginHosting()
        await model.startGame()
        await model.readTask?.value
        return (model, rooms)
    }

    // WHY: the options pushed ✕ and pause off the top edge and squeezed each other.
    @Test("Game together: four long options leave the whole screen on the phone")
    func roomOptionsFit() async {
        let (model, _) = await room(Self.longOptions)
        defer { model.stopAll() }
        #expect(model.screen == .question)
        let flow = RoomFlowView(viewModel: model, onShowPlans: {}, onClose: {})
        let taken = takenHeight(flow, offered: CGSize(width: Self.width, height: Self.height))
        #expect(taken <= Self.height + 0.5, "the question screen needs \(taken) pt of \(Self.height)")
    }

    // WHY: with the keyboard open ✕, sound and pause were half off the top edge.
    @Test("Game together: typing an answer leaves the top bar on the phone", arguments: [false, true])
    func typingFits(paused: Bool) async {
        let (model, _) = await room(Self.question("What is the capital of Australia?", options: nil))
        defer { model.stopAll() }
        #expect(model.screen == .question)
        model.typedAnswer = "Canberra"
        if paused { await model.togglePause() }
        #expect(model.isPaused == paused)
        let free = Self.height - Self.keyboard
        let flow = RoomFlowView(viewModel: model, onShowPlans: {}, onClose: {})
        let taken = takenHeight(flow, offered: CGSize(width: Self.width, height: free))
        #expect(taken <= free + 0.5, "typing needs \(taken) pt of \(free)")
    }

    // WHY: scrolled answers slid over ✕, sound and pause of the game together.
    @Test("Game together: a scrolled reveal never covers the top bar")
    func revealStaysUnderTheBar() async throws {
        let (model, _) = await room(Self.longOptions)
        await model.submitOption(key: "d")
        model.stopAll()
        try #require(model.screen == .reveal)
        let window = try window(RoomFlowView(viewModel: model, onShowPlans: {}, onClose: {}))
        defer { window.isHidden = true }
        try await Task.sleep(for: .milliseconds(400))

        let scroll = try #require(views(UIScrollView.self, in: window).max { $0.contentSize.height < $1.contentSize.height })
        let overflow = scroll.contentSize.height - scroll.bounds.height
        try #require(overflow > 40, "nothing to scroll, the test proves nothing")
        // The empty strip between the progress row and the answers: anything drawn
        // there has left the scroll area. No glass and no countdown in it.
        let edge = scroll.convert(scroll.bounds, to: window).minY
        let strip = CGRect(x: 0, y: edge - 10, width: Self.width, height: 6)
        let before = pixels(of: window, in: strip)
        try #require(!before.isEmpty)
        scroll.setContentOffset(CGPoint(x: 0, y: overflow), animated: false)
        try await Task.sleep(for: .milliseconds(200))
        let changed = zip(before, pixels(of: window, in: strip)).count { abs(Int($0) - Int($1)) > 8 }
        #expect(changed == 0, "the scrolled answers are drawn over the top bar")
    }

    // WHY: a typed answer of two lines touched the lines between the players.
    @Test("Game together: a two-line typed answer keeps clear of the row's edges")
    func longTypedAnswerHasAir() {
        func rows(_ answer: String) -> CGFloat {
            fittingHeight(RoomAnswerRows(rows: [
                .init(id: "p1", name: "Jana", color: nil, answer: answer, isCorrect: false, points: 0, isYou: false),
            ]), width: 343)
        }
        let short = rows("Sydney")
        #expect(short == 52, "a one-line row must not grow")
        let lineHeight = UIFont.systemFont(ofSize: 13).lineHeight
        let long = rows("Každá epizóda je jedna hodina v reálnom čase a séria je jedna zmena")
        #expect(long >= 40 + lineHeight + 6, "two lines of answer have no space around them (\(long) pt)")
    }

    // WHY: the picture was cut and "Not now", the way to refuse, was off the sheet.
    @Test("Voice explanation: both buttons stay on a half-height sheet", arguments: ["sk", "cs", "en", "uk"])
    func voiceExplanationFits(language: String) {
        let taken = takenHeight(VoiceExplanationSheet(onContinue: {}, onNotNow: {}), offered: Self.mediumSheet, language: language)
        #expect(taken <= Self.mediumSheet.height + 0.5, "\(language): the sheet needs \(taken) pt of \(Self.mediumSheet.height)")
    }

    // WHY: "Show question" was cut to "Show…" beside "Verified · source".
    @Test("Result card: the source moves to its own line instead of cutting \"Show question\"")
    func resultRowDoesNotCutTheChip() {
        // Ukrainian has the longest pair of captions; 295 pt is the card's inside.
        let row = ResultMetaRow(sourceDomain: "nasa.gov", sourceVerified: true, onShowQuestion: {}, onOpenSource: {})
        let wide = fittingHeight(row, width: 600, language: "uk")
        #expect(fittingHeight(row, width: 295, language: "uk") > wide, "both captions were squeezed on one line")
        #expect(fittingHeight(row, width: 295, language: "sk") == wide, "Slovak fits on one line and must stay there")
    }

    // WHY: the sheet's title read "Познач пита…" between its two word buttons.
    @Test("Report sheet: the title is never cut by the system", arguments: ["sk", "cs", "en", "uk"])
    func reportTitleIsWhole(language: String) async throws {
        let model = QuestionReportViewModel(
            sessionId: "s1", questionId: "q1", questionText: "What is the capital of Australia?",
            screen: .question, networkService: nil, onSend: { _ in }
        )
        let window = try window(QuestionReportSheet(viewModel: model).environment(\.locale, Locale(identifier: language)))
        defer { window.isHidden = true }
        try await Task.sleep(for: .milliseconds(300))
        let bar = try #require(views(UINavigationBar.self, in: window).first)
        let cut = views(UILabel.self, in: bar).filter { $0.intrinsicContentSize.width > $0.bounds.width + 1 }
        #expect(cut.isEmpty, "\(language): cut in the bar: \(cut.compactMap(\.text))")
    }

    // WHY: on the smallest iPhone the button that buys was cut off by the bottom
    // edge, so the screen asked for money with no visible way to pay.
    @Test("Trubbo Plus: the buy button is whole on the phone, at every text size", arguments: [DynamicTypeSize.large, .accessibility3])
    func paywallButtonIsVisible(size: DynamicTypeSize) async throws {
        let purchases = MockPurchaseService()
        purchases.stubbedOfferings = PurchasableOfferings(
            monthly: PurchasableProduct(id: StoreProduct.monthlySubId, displayPrice: "€4.99", displayName: "Trubbo Plus"),
            pack: PurchasableProduct(id: StoreProduct.packId, displayPrice: "€2.99", displayName: "100 Question Pack")
        )
        let store = StoreManager(purchaseService: purchases)
        await store.loadOfferings()
        let view = PaywallView(storeManager: store, limitError: nil, voiceOnly: true, onDismiss: {})
        #expect(try await inkButtonHeight(in: view, size: size) >= 50)
    }

    @Test("Custom pack: the pay button is whole on the phone, at every text size", arguments: [DynamicTypeSize.large, .accessibility3])
    func packPayButtonIsVisible(size: DynamicTypeSize) async throws {
        let model = OrderPackViewModel(service: MockPackOrderService())
        model.prompt = "Slovak mountains, castles and the stories people tell about them on long winter evenings"
        model.selectDifficulty(.hard)
        model.advanceToSummary()
        try #require(model.state == .confirming)
        let view = OrderPackFlowView(viewModel: model, onPlayPack: { _ in }, onClose: {})
        #expect(try await inkButtonHeight(in: view, size: size) >= 50)
    }

    // MARK: - Helpers

    /// The tallest run of rows filled with the ink of a main button, i.e.
    /// how much of the button the player really sees.
    private func inkButtonHeight(in view: some View, size: DynamicTypeSize) async throws -> Int {
        let window = try window(view.dynamicTypeSize(size).environment(\.colorScheme, .light))
        defer { window.isHidden = true }
        try await Task.sleep(for: .milliseconds(400))
        let bytes = pixels(of: window, in: window.bounds)
        let height = Int(window.bounds.height)
        let rowBytes = bytes.count / height
        try #require(rowBytes >= Int(Self.width) * 4)
        var run = 0, best = 0
        for row in 0 ..< height {
            // Between the capsule's round ends.
            let dark = (50 ..< Int(Self.width) - 50).count { x in
                bytes[(row * rowBytes + x * 4) ..< (row * rowBytes + x * 4 + 3)].allSatisfy { $0 < 70 }
            }
            // A third is enough: the white title covers the rest of its rows.
            run = dark > (Int(Self.width) - 100) / 3 ? run + 1 : 0
            best = max(best, run)
        }
        return best
    }

    private func window(_ view: some View) throws -> UIWindow {
        let scene = try #require(UIApplication.shared.connectedScenes.first as? UIWindowScene)
        let window = UIWindow(windowScene: scene)
        window.frame = CGRect(x: 0, y: 0, width: Self.width, height: 667)
        window.rootViewController = UIHostingController(rootView: view.dynamicTypeSize(.large))
        window.windowLevel = .alert + 1
        window.isHidden = false
        return window
    }

    private func views<V: UIView>(_ type: V.Type, in view: UIView) -> [V] {
        [view as? V].compactMap(\.self) + view.subviews.flatMap { views(type, in: $0) }
    }

    /// The raw colour bytes at 1x.
    private func pixels(of window: UIWindow, in rect: CGRect) -> [UInt8] {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        format.preferredRange = .standard
        let image = UIGraphicsImageRenderer(bounds: rect, format: format).image { _ in
            window.drawHierarchy(in: window.bounds, afterScreenUpdates: true)
        }
        return image.cgImage?.dataProvider?.data.map { [UInt8]($0 as Data) } ?? []
    }
}
