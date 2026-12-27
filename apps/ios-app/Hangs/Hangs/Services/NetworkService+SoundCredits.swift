//
//  NetworkService+SoundCredits.swift
//  Hangs
//
//  #267 — sound questions: the authors of the borrowed clips, for Settings.
//

import Foundation

extension NetworkService {
    func soundCredits() async throws -> SoundCreditsResponse {
        var request = URLRequest(url: baseURL.appendingPathComponent("/api/v1/sound-credits"))
        request.httpMethod = "GET"
        request.timeoutInterval = 15
        let data = try await performRequestData(request, endpointPath: "/api/v1/sound-credits")
        return try JSONDecoder().decode(SoundCreditsResponse.self, from: data)
    }
}
