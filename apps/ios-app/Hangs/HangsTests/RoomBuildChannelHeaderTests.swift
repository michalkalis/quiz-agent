//
//  RoomBuildChannelHeaderTests.swift
//  HangsTests
//
//  #257 — Home as game setup and living voice buttons (257.9 multiplayer with kids).
//

import Foundation
@testable import Hangs
import os
import Testing

// Own stub (own handler): suites run in parallel and must not share one static handler.
final class RoomHeaderStubURLProtocol: URLProtocol, @unchecked Sendable {
    nonisolated static let seen = OSAllocatedUnfairLock<[String: String]>(initialState: [:])

    override nonisolated init(
        request: URLRequest,
        cachedResponse: CachedURLResponse?,
        client: (any URLProtocolClient)?
    ) {
        super.init(request: request, cachedResponse: cachedResponse, client: client)
    }

    override nonisolated class func canInit(with _: URLRequest) -> Bool { true }
    override nonisolated class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override nonisolated func startLoading() {
        let headers = request.allHTTPHeaderFields ?? [:]
        RoomHeaderStubURLProtocol.seen.withLock { $0 = headers }
        let response = HTTPURLResponse(url: request.url!, statusCode: 500, httpVersion: nil, headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data("{}".utf8))
        client?.urlProtocolDidFinishLoading(self)
    }

    override nonisolated func stopLoading() {}
}

@Suite("Room calls carry the build channel (#257 kids room in the beta)")
@MainActor
struct RoomBuildChannelHeaderTests {
    // WHY: the server allows kids topics for a non-App-Store build only when the request says it
    // is a TestFlight build. Without the header every beta kids room got a 403.
    @Test("creating a room sends X-Build-Channel: testflight on a debug/beta build")
    func createRoomSendsHeader() async {
        #expect(BuildChannel.debugSurfacesEnabled(), "the test build must count as a debug build")
        let cfg = URLSessionConfiguration.ephemeral
        cfg.protocolClasses = [RoomHeaderStubURLProtocol.self]
        let service = NetworkService(baseURL: "http://localhost:8002", session: URLSession(configuration: cfg))
        _ = try? await service.createRoom(
            sessionId: "s1", hostName: "Host", revealMode: .question,
            thinkingSeconds: 10, readsAloud: false, movingRoomId: nil
        )
        let headers = RoomHeaderStubURLProtocol.seen.withLock { $0 }
        #expect(headers["X-Build-Channel"] == "testflight")
    }
}
