//
//  NetworkService+Rooms.swift
//  Hangs
//
//  #212: the room endpoints on the shared request pipeline (bearer, 401
//  refresh, error mapping). A 404/409 surfaces as `NetworkError.serverError`.
//

import Foundation

extension NetworkService: RoomServiceProtocol {
    func createRoom(
        sessionId: String,
        hostName: String,
        revealMode: RoomState.RevealMode,
        thinkingSeconds: Int,
        readsAloud: Bool,
        movingRoomId: String?
    ) async throws -> RoomCreated {
        // `net_tickets` stays empty until the IPv4/IPv6 probe hostnames exist:
        // the server matches the Wi-Fi on the request's own address.
        var body: [String: Any] = [
            "session_id": sessionId,
            "host_name": hostName,
            "net_tickets": [String](),
            "reveal_mode": revealMode.rawValue,
            "thinking_seconds": thinkingSeconds,
            "reads_aloud": readsAloud,
        ]
        if let movingRoomId { body["room_id"] = movingRoomId }
        let data = try await roomRequest("POST", "/api/v1/rooms", endpoint: "/api/v1/rooms", body: body)
        return try JSONDecoder().decode(RoomCreated.self, from: data)
    }

    func nearbyRooms() async throws -> [NearbyRoom] {
        nonisolated struct Reply: Decodable { let rooms: [NearbyRoom] }
        let body: [String: Any] = ["net_tickets": [String]()]
        let data = try await roomRequest("POST", "/api/v1/rooms/nearby", endpoint: "/api/v1/rooms/nearby", body: body)
        return try JSONDecoder().decode(Reply.self, from: data).rooms
    }

    func joinRoom(_ invite: RoomInvite, displayName: String) async throws -> RoomState {
        var body: [String: Any] = ["display_name": displayName, "net_tickets": [String]()]
        switch invite {
        case let .nearby(room): body["room_id"] = room.roomId
        case let .token(token): body["join_token"] = token; body["via"] = "link"
        case let .qr(token): body["join_token"] = token; body["via"] = "qr"
        }
        let data = try await roomRequest("POST", "/api/v1/rooms/join", endpoint: "/api/v1/rooms/join", body: body)
        return try JSONDecoder().decode(RoomState.self, from: data)
    }

    func removePlayer(roomId: String, participantId: String) async throws {
        _ = try await roomRequest(
            "DELETE",
            "/api/v1/rooms/\(roomId)/players/\(participantId)",
            endpoint: "/api/v1/rooms/{id}/players/{pid}"
        )
    }

    func roomState(roomId: String, since: Int?) async throws -> RoomState {
        var query: [URLQueryItem] = []
        if let since { query.append(URLQueryItem(name: "since", value: String(since))) }
        let data = try await roomRequest(
            "GET",
            "/api/v1/rooms/\(roomId)/state",
            endpoint: "/api/v1/rooms/{id}/state",
            query: query,
            timeout: 5
        )
        return try JSONDecoder().decode(RoomState.self, from: data)
    }

    func openQuestion(roomId: String, questionId: String) async throws -> RoomState {
        let data = try await roomRequest(
            "POST",
            "/api/v1/rooms/\(roomId)/open",
            endpoint: "/api/v1/rooms/{id}/open",
            body: ["question_id": questionId]
        )
        return try JSONDecoder().decode(RoomState.self, from: data)
    }

    func updateSettings(roomId: String, revealMode: RoomState.RevealMode?, thinkingSeconds: Int?, readsAloud: Bool?) async throws -> RoomState {
        var body: [String: Any] = [:]
        if let revealMode { body["reveal_mode"] = revealMode.rawValue }
        if let thinkingSeconds { body["thinking_seconds"] = thinkingSeconds }
        if let readsAloud { body["reads_aloud"] = readsAloud }
        let data = try await roomRequest(
            "POST",
            "/api/v1/rooms/\(roomId)/settings",
            endpoint: "/api/v1/rooms/{id}/settings",
            body: body
        )
        return try JSONDecoder().decode(RoomState.self, from: data)
    }

    func answer(roomId: String, questionId: String, answer: String) async throws -> RoomState {
        let data = try await roomRequest(
            "POST",
            "/api/v1/rooms/\(roomId)/answer",
            endpoint: "/api/v1/rooms/{id}/answer",
            body: ["question_id": questionId, "answer": answer]
        )
        return try JSONDecoder().decode(RoomState.self, from: data)
    }

    func answerByVoice(roomId: String, questionId: String, audioWAV: Data) async throws -> RoomState {
        let path = "/api/v1/rooms/\(roomId)/answer/voice"
        let boundary = UUID().uuidString
        var request = URLRequest(url: baseURL.appendingPathComponent(path))
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        // The server holds the question for a recording in transcription up
        // to 30 s; past that a late reply would not count anyway.
        request.timeoutInterval = 30
        var body = Data()
        body.append(Data("--\(boundary)\r\n".utf8))
        body.append(Data("Content-Disposition: form-data; name=\"question_id\"\r\n\r\n".utf8))
        body.append(Data(questionId.utf8))
        body.append(Data("\r\n--\(boundary)\r\n".utf8))
        body.append(Data("Content-Disposition: form-data; name=\"audio\"; filename=\"answer.wav\"\r\n".utf8))
        body.append(Data("Content-Type: audio/wav\r\n\r\n".utf8))
        body.append(audioWAV)
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))
        request.httpBody = body
        let data = try await performRequestData(request, endpointPath: "/api/v1/rooms/{id}/answer/voice")
        return try JSONDecoder().decode(RoomState.self, from: data)
    }

    func reportAway(roomId: String, questionId: String) async throws {
        _ = try await roomRequest(
            "POST",
            "/api/v1/rooms/\(roomId)/away",
            endpoint: "/api/v1/rooms/{id}/away",
            body: ["question_id": questionId]
        )
    }

    func setPaused(roomId: String, paused: Bool) async throws -> RoomState {
        let data = try await roomRequest(
            "POST",
            "/api/v1/rooms/\(roomId)/pause",
            endpoint: "/api/v1/rooms/{id}/pause",
            body: ["paused": paused]
        )
        return try JSONDecoder().decode(RoomState.self, from: data)
    }

    func nextQuestion(roomId: String) async throws -> RoomState {
        let data = try await roomRequest("POST", "/api/v1/rooms/\(roomId)/next", endpoint: "/api/v1/rooms/{id}/next")
        return try JSONDecoder().decode(RoomState.self, from: data)
    }

    private func roomRequest(
        _ method: String,
        _ path: String,
        endpoint: String,
        body: [String: Any]? = nil,
        query: [URLQueryItem] = [],
        timeout: TimeInterval = 10
    ) async throws -> Data {
        guard var components = URLComponents(url: baseURL.appendingPathComponent(path), resolvingAgainstBaseURL: false) else {
            throw NetworkError.invalidURL
        }
        if !query.isEmpty { components.queryItems = query }
        guard let url = components.url else { throw NetworkError.invalidURL }
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.timeoutInterval = timeout
        if let body {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONSerialization.data(withJSONObject: body)
        }
        // The server allows kids topics in a beta room only for this header (as on the solo calls).
        if BuildChannel.debugSurfacesEnabled() {
            request.setValue("testflight", forHTTPHeaderField: "X-Build-Channel")
        }
        return try await performRequestData(request, endpointPath: endpoint)
    }
}
