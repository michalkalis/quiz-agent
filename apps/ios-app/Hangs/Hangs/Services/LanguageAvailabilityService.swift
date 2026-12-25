//
//  LanguageAvailabilityService.swift
//  Hangs
//
//  #168 — batch translation pipeline SK/CS (DD14/DD15): which languages the
//  app may currently OFFER. `Language.supportedLanguages` stays the full
//  display catalogue (names + native names); this decides which of them the
//  three pickers actually list.
//
//  The list is server-owned (`GET /api/v1/languages` on the pack-api host) so
//  bringing a language back once its translated corpus is approved is an env
//  flip on a running deploy, not a code change and a TestFlight build. Fetched
//  once at launch, cached in UserDefaults so a cold offline launch still shows
//  the last known menu, and falling back to the compiled `en,sk,cs` when there
//  is neither.
//

import Foundation
import os

// MARK: - Wire model

/// `GET /api/v1/languages` → `{"quiz": [...], "pack_order": [...]}`.
/// Mirrors `LanguagesResponse` in `apps/quiz-pack-api/app/api/v1/languages.py`.
/// Two lists because they can differ: quiz sessions serve any language with an
/// approved corpus, while custom packs are offered only in the languages pack
/// generation writes natively (#192: en, sk, cs).
nonisolated struct ServableLanguages: Codable, Sendable, Equatable {
    let quiz: [String]
    let packOrder: [String]

    enum CodingKeys: String, CodingKey {
        case quiz
        case packOrder = "pack_order"
    }
}

// MARK: - Store

/// Cache + accessor for the servable language lists.
///
/// `nonisolated` + `@unchecked Sendable`: it holds nothing but a `UserDefaults`
/// handle, which is documented thread-safe but not annotated `Sendable`, so the
/// pickers (MainActor) and the launch fetch can both reach it without hopping
/// isolation. No mutable state of its own — nothing left to protect.
nonisolated final class LanguageAvailability: @unchecked Sendable {
    /// The process-wide instance the pickers read.
    ///
    /// Under unit tests it reads an empty store of its own, never the phone's:
    /// a simulator the app had already run on carried a cached server list
    /// (with Ukrainian), and tests that expect the compiled fallback failed
    /// there (PhoneLanguageFollowTests on our own Mac, 2026-12-17).
    static let shared: LanguageAvailability = {
        guard ProcessInfo.processInfo.environment["XCTestConfigurationFilePath"] != nil,
              let isolated = UserDefaults(suiteName: "LanguageAvailability.tests.\(UUID().uuidString)")
        else { return LanguageAvailability() }
        return LanguageAvailability(defaults: isolated)
    }()

    /// Compiled fallback, used until the first successful fetch lands (fresh
    /// install, offline first launch). Must mirror the server defaults in
    /// `quiz_shared/languages.py`: the launch fetch hits quiz-pack-api, which is
    /// often cold, so this list is what most first launches actually see. A
    /// stale `["en"]` here coerced a Slovak quiz language to an English pack
    /// order long after #192 made packs natively sk/cs.
    static let fallbackQuizCodes = ["en", "sk", "cs"]
    static let fallbackPackOrderCodes = ["en", "sk", "cs"]

    private static let quizKey = "servableQuizLanguages"
    private static let packOrderKey = "servablePackOrderLanguages"

    /// Languages the App Store variant never offers, whatever the server lists.
    /// Founder 2026-11-27: Ukrainian stays in the TestFlight beta but is not yet
    /// good enough for the store. The server list is global (it cannot tell the
    /// two apps apart), so the store binary drops these itself; the build also
    /// strips their `.lproj` so the store listing does not name the language.
    static let storeHiddenCodes: Set<String> = ["uk"]

    private let defaults: UserDefaults
    private let hiddenCodes: Set<String>

    init(
        defaults: UserDefaults = .standard,
        hiddenCodes: Set<String> = BuildChannel.isAppStoreBuild ? LanguageAvailability.storeHiddenCodes : []
    ) {
        self.defaults = defaults
        self.hiddenCodes = hiddenCodes
    }

    /// Codes the quiz picker may offer (Home + Settings).
    var quizCodes: [String] {
        offered(cached(Self.quizKey) ?? Self.fallbackQuizCodes)
    }

    /// Codes the custom-pack order form may offer.
    var packOrderCodes: [String] {
        offered(cached(Self.packOrderKey) ?? Self.fallbackPackOrderCodes)
    }

    private func offered(_ codes: [String]) -> [String] {
        codes.filter { !hiddenCodes.contains($0) }
    }

    private func cached(_ key: String) -> [String]? {
        guard let stored = defaults.stringArray(forKey: key), !stored.isEmpty else { return nil }
        return stored
    }

    /// Persist a fetched response. An empty list is ignored rather than stored:
    /// a picker with no options is worse than a stale one.
    func store(_ languages: ServableLanguages) {
        if !languages.quiz.isEmpty {
            defaults.set(languages.quiz, forKey: Self.quizKey)
        }
        if !languages.packOrder.isEmpty {
            defaults.set(languages.packOrder, forKey: Self.packOrderKey)
        }
    }

    /// Fetch the current lists and cache them. Best-effort by design — a
    /// failure (offline, cold machine) leaves the cached/compiled lists in
    /// place, so the pickers always have something to show.
    func refresh(
        session: URLSession = .shared,
        baseURL: String = Config.packApiBaseURL
    ) async {
        guard let url = URL(string: baseURL + "/api/v1/languages") else { return }
        var request = URLRequest(url: url)
        request.timeoutInterval = 15
        do {
            let (data, response) = try await session.data(for: request)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else { return }
            store(try JSONDecoder().decode(ServableLanguages.self, from: data))
        } catch {
            Logger.quiz.info("languages fetch skipped: \(error.localizedDescription, privacy: .public)")
        }
    }
}
