//
//  UITestClient.swift
//  HangsUITests
//
//  Typed wrapper around the HTTP test listener bound on 127.0.0.1:9999.
//  Workaround for the iOS 26.3 simulator bug where custom URL scheme delivery
//  is silently dropped by LaunchServices (kLSApplicationNotFoundErr).
//
//  Usage:
//    let client = UITestClient()
//    try await client.sendSpokenAnswer("Paris")
//

import Foundation
import XCTest

struct UITestClient {
    private let base = URL(string: "http://127.0.0.1:9999")!

    /// The player says `text` into the open answer recording (#208.8): the
    /// app's real batch path uploads it and the mock server hears `text`.
    /// Requires `.recording`; the listener answers 404 when no recording is armed.
    func sendSpokenAnswer(_ text: String) async throws {
        try await post(path: "/stt/committed", text: text)
    }

    /// The player says `text` as soon as the next answer recording opens, at
    /// most `seconds` from now — for a recording a tap is about to open, when
    /// the tap itself may outlast that recording's wait for speech (RS-07).
    func sendSpokenAnswer(_ text: String, whenMicOpensWithin seconds: Int) async throws {
        try await post(path: "/stt/committed", text: text, wait: seconds)
    }

    /// An audio interruption (phone call) hits the recording.
    func interruptRecording() async throws {
        try await post(path: "/recording/interrupt", text: nil)
    }

    /// #212: the join link of the scripted room opens on this phone.
    func openRoomLink(token: String) async throws {
        try await post(path: "/room/join", text: token)
    }

    /// #232: a shared quiz link opens on this phone (tapped in a message).
    func openSharedQuizLink(token: String) async throws {
        try await post(path: "/shared/open", text: token)
    }

    /// #212: the scripted room's host (another phone) starts the game.
    func roomHostStarts() async throws {
        try await post(path: "/room/start", text: nil)
    }

    /// #212: the scripted room's host moves on after a reveal.
    func roomHostMovesOn() async throws {
        try await post(path: "/room/next", text: nil)
    }

    /// #256.6b: the pack still being made stores its next question.
    func roomPackReady() async throws {
        try await post(path: "/room/packReady", text: nil)
    }

    /// #235.5: the network changes while the app runs. `profile` is a
    /// `--ui-test-network` profile or "clear" (the network is back); `calls`
    /// limits it to those mock calls, nil means every call and the game
    /// together's polls.
    func setNetwork(_ profile: String, calls: [String]? = nil) async throws {
        try await post(path: "/network/condition", text: profile, calls: calls)
    }

    /// RS-16: `calls` (mock call names) stay in flight until `releaseNetwork()`.
    func holdNetwork(_ calls: [String]) async throws {
        try await post(path: "/network/hold", text: calls.joined(separator: ","))
    }

    /// #235.5: the calls held since launch (`--ui-test-network-hold`) answer.
    func releaseNetwork() async throws {
        try await post(path: "/network/release", text: nil)
    }

    private func post(path: String, text: String?, calls: [String]? = nil, wait: Int? = nil) async throws {
        var components = URLComponents(url: base.appendingPathComponent(path), resolvingAgainstBaseURL: false)!
        if let text {
            components.queryItems = [URLQueryItem(name: "text", value: text)]
        }
        if let calls {
            components.queryItems = (components.queryItems ?? []) + [URLQueryItem(name: "calls", value: calls.joined(separator: ","))]
        }
        if let wait {
            components.queryItems = (components.queryItems ?? []) + [URLQueryItem(name: "wait", value: String(wait))]
        }
        guard let url = components.url else {
            XCTFail("UITestClient: could not build URL for path \(path)")
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.timeoutInterval = TimeInterval((wait ?? 0) + 5)
        let (_, response) = try await URLSession.shared.data(for: request)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        XCTAssertEqual(status, 200, "UITestClient: unexpected HTTP status \(status) for \(path)")
    }

    /// POST a synthetic voice-command transcript to the in-app HTTP listener,
    /// driving the real `handleCommandTranscript` → `handleRecognizedCommand` →
    /// `routeCommand` pipeline (issue #111 T3). Lets a UI test fire e.g. "next"
    /// even though the on-device recognizer is `nil` under `--ui-test`.
    func sendCommand(_ text: String) async throws {
        var components = URLComponents(url: base.appendingPathComponent("/command/send"), resolvingAgainstBaseURL: false)!
        components.queryItems = [URLQueryItem(name: "text", value: text)]
        guard let url = components.url else {
            XCTFail("UITestClient: could not build URL for command \(text)")
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.timeoutInterval = 5
        let (_, response) = try await URLSession.shared.data(for: request)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        XCTAssertEqual(status, 200, "UITestClient: unexpected HTTP status \(status) for command \(text)")
    }
}
