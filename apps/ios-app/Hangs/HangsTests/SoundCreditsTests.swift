//
//  SoundCreditsTests.swift
//  HangsTests
//
//  #267 — sound questions: the list of sound authors in Settings. The licence
//  asks for the credit, so a list that cannot be loaded must say so and offer
//  another try, never look like "nobody to thank".
//

import Foundation
@testable import Hangs
import Testing

@Suite("Sound authors in Settings (#267)")
@MainActor
struct SoundCreditsTests {
    // WHY: on a slow network the screen must show that it is loading, not an
    // empty list, and then the authors.
    @Test("a slow answer shows loading, then every author")
    func slowAnswer() async {
        let network = MockNetworkService()
        let hold = network.hold(.soundCredits)
        let model = SoundCreditsViewModel(service: network)
        let load = Task { await model.start() }
        await pumpUntil { hold.heldCount == 1 }
        #expect(model.state == .loading)

        hold.release()
        await load.value
        #expect(model.state == .loaded(MediaCredit.previewList))
    }

    // WHY: a failure read as an empty list would hide the credit we owe.
    @Test("a failed load says so, and Retry brings the authors", arguments: [
        NetworkCondition.offline, .serverError(statusCode: 500), .malformed,
    ])
    func failedThenRetry(condition: NetworkCondition) async {
        let network = MockNetworkService()
        network.setNetworkCondition(condition, for: [.soundCredits])
        let model = SoundCreditsViewModel(service: network)
        await model.start()
        #expect(model.state == .failed)

        network.setNetworkCondition(nil, for: [.soundCredits])
        let hold = network.hold(.soundCredits)
        let retry = Task { await model.retry() }
        await pumpUntil { hold.heldCount == 1 }
        #expect(model.state == .loading, "a tap on Retry must show that something happens")
        hold.release()
        await retry.value
        #expect(model.state == .loaded(MediaCredit.previewList))
    }

    // WHY: going back before the answer cancels the load; the next visit must
    // load again instead of showing an error nobody caused.
    @Test("leaving before the answer is not a failure")
    func leavingCancels() async {
        let network = MockNetworkService()
        let hold = network.hold(.soundCredits)
        let model = SoundCreditsViewModel(service: network)
        let load = Task { await model.start() }
        await pumpUntil { hold.heldCount == 1 }
        load.cancel()
        await load.value
        #expect(model.state == .loading)
    }
}
