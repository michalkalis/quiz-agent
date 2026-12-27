//
//  MediaCredit.swift
//  Hangs
//
//  #267 — sound questions: who made the clip and under which licence.
//

import Foundation

/// The credit the licence of a sound question's clip asks for.
nonisolated struct MediaCredit: Codable, Equatable, Sendable {
    let author: String?
    let license: String?
    let licenseUrl: String?
    let sourcePage: String?
    /// What was done to the original, in English; its presence is what is shown.
    let changes: String?

    enum CodingKeys: String, CodingKey {
        case author
        case license
        case licenseUrl = "license_url"
        case sourcePage = "source_page"
        case changes
    }
}

/// `GET /api/v1/sound-credits`: the credits of every clip made by someone else.
nonisolated struct SoundCreditsResponse: Codable, Equatable, Sendable {
    let credits: [MediaCredit]
}
