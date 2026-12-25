//
//  OrderPackFactCheckTests.swift
//  HangsTests
//
//  #256.3: a custom pack costs money while an assistant writes a quiz for
//  free, so the finished-pack screen shows the work the buyer paid for: how
//  many questions the source check covered and how many it threw out. These
//  tests pin that the line shows ONLY when it is true and complete: a pack
//  still growing or an older order (no numbers) must stay silent, never a
//  made-up "checked 0".
//

import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

@MainActor
@Suite("Order ready screen — checked and dropped counts (#256.3)")
struct OrderPackFactCheckTests {
    private static let lineId = "orderPack.factCheck"

    private func hasLine(_ snapshot: OrderSnapshot) throws -> Bool {
        let view = OrderPackReadyStep(
            packId: snapshot.packId,
            isStillGenerating: snapshot.isStillGenerating,
            readyCount: snapshot.readyCount,
            targetCount: snapshot.targetCount,
            factCheck: snapshot.factCheckSummary,
            onPlayPack: { _ in },
            onClose: {}
        )
        return (try? view.inspect().find(viewWithAccessibilityIdentifier: Self.lineId)) != nil
    }

    @Test("complete pack with drops: checked = kept + dropped, line shown")
    func completeWithDrops() throws {
        let order = OrderSnapshot.mockDelivered.withFactCheck(passed: 23, dropped: 7)
        #expect(order.factCheckSummary == FactCheckSummary(checked: 30, dropped: 7))
        #expect(try hasLine(order))
    }

    @Test("complete pack without drops: line shown, summary says nothing was dropped")
    func completeWithoutDrops() throws {
        let order = OrderSnapshot.mockDelivered.withFactCheck(passed: 30, dropped: 0)
        #expect(order.factCheckSummary == FactCheckSummary(checked: 30, dropped: 0))
        #expect(try hasLine(order))
    }

    @Test("still generating: no line, even when the server already sent numbers")
    func stillGenerating() throws {
        let order = OrderSnapshot.mockGenerating.withFactCheck(passed: 5, dropped: 2)
        #expect(order.factCheckSummary == nil)
        #expect(try hasLine(order) == false)
    }

    @Test("numbers missing (older order) or only half present: no line")
    func numbersMissing() throws {
        for order in [
            OrderSnapshot.mockDelivered,
            OrderSnapshot.mockDelivered.withFactCheck(passed: 20, dropped: nil),
            OrderSnapshot.mockDelivered.withFactCheck(passed: nil, dropped: 3),
            OrderSnapshot.mockDelivered.withFactCheck(passed: 0, dropped: 0),
        ] {
            #expect(order.factCheckSummary == nil)
            #expect(try hasLine(order) == false)
        }
    }

    @Test("the server's snake_case fields decode, and a payload without them still decodes")
    func decodesOptionalFields() throws {
        func decode(_ extra: String) throws -> OrderSnapshot {
            let json = """
            {"order_id":"1","status":"delivered","product_id":"pack_30","target_count":30,
             "language":"en","category":null,"theme":null,"created_at":"2026-07-13T10:00:00Z",
             "delivered_at":null,"pack_id":"2","llm_cost_usd":null,"search_cost_cents":0,
             "job":null,"actual_count":30,"pack_generation_status":"complete"\(extra)}
            """
            return try JSONDecoder().decode(OrderSnapshot.self, from: Data(json.utf8))
        }
        let withCounts = try decode(#","factcheck_passed_count":23,"factcheck_dropped_count":7"#)
        #expect(withCounts.factcheckPassedCount == 23)
        #expect(withCounts.factcheckDroppedCount == 7)
        let old = try decode("")
        #expect(old.factcheckPassedCount == nil)
        #expect(old.factCheckSummary == nil)
    }
}
