//
//  ConfirmationAgainLenientTests.swift
//  HangsTests
//
//  #260 (tester feedback 2026-12-13): the answer confirmation sheet waits one
//  second, so a half-heard "again" must still work there ("znov", "zno va",
//  "agai", «ще ра»). The other side of the same coin: the sheet's one command
//  must not fire on an ordinary answer, because a false "again" throws away
//  an answer the player gave correctly and makes them say it all over.
//  Both sides are pinned here, for every quiz language, on finals and volatiles.
//

@testable import Hangs
import Testing

@Suite("#260 forgiving \"again\" on the confirmation sheet")
struct ConfirmationAgainLenientTests {
    private func fires(_ text: String, final: Bool, _ language: CommandLanguage, on screen: VoiceCommandScreen = .confirmation) -> Bool {
        VoiceCommandMatcher.match(transcript: text, on: screen, isFinal: final, language: language) == .again
    }

    // MARK: - near-misses must fire

    nonisolated static let nearMisses: [(String, CommandLanguage)] = [
        ("znov", .slovak), ("zno va", .slovak), ("znovu", .slovak), ("znova", .slovak), ("zno", .slovak),
        ("znov", .czech), ("zno va", .czech),
        ("agai", .english), ("aga in", .english), ("again", .english),
        ("ще ра", .ukrainian), ("зно ву", .ukrainian), ("знов", .ukrainian),
    ]

    /// WHY: the player has only a few seconds; a command the app half-heard must not
    /// cost them a second try, in a final or a still-growing hypothesis.
    @Test("a half-heard \"again\" fires on the sheet", arguments: nearMisses)
    func nearMissFires(_ text: String, _ language: CommandLanguage) {
        let ok = fires(text, final: true, language) || fires(text, final: false, language)
        #expect(ok, "\"\(text)\" (\(language)) did not fire again")
    }

    // MARK: - ordinary answers must not fire

    // Left out on purpose: words that already fire on EVERY screen with the
    // field-tuned floors (sk/cs "Genova", "Znak", "Odra"; en "Against", "Agra",
    // "Gain"; uk «Зноб», «Знову»). The floors were not lowered for the sheet
    // because that added "Novák", "Agate", "Gaia", "Agana" and a volatile
    // "Genova" to the list.

    private static let answers: [CommandLanguage: [String]] = [
        .slovak: ["Nitra", "Zvolen", "Znojmo", "Nová Zem", "Nevada", "Zvolenská", "Trnava", "Žilina", "Dunaj",
                  "Zlín", "Jaguár", "Oslo", "Nórsko", "Nil", "Nový Zéland", "Zrno", "Novák", "Novara", "Zvonko"],
        .czech: ["Znojmo", "Zlín", "Nevada", "Brno", "Ostrava", "Plzeň", "Zvonek", "Nový Zéland", "Zrno",
                 "Novák", "Norsko", "Vltava", "Karlovy Vary", "Zeman", "Zimnov", "Nuuk", "Olomouc", "Praha", "Opava"],
        .english: ["Nevada", "Agate", "Oregon", "Nevis", "Zagreb", "Madrid",
                   "Gaia", "Agana", "Ghana", "Gabon", "Angola", "Chicago", "Naples", "Stockholm", "Normandy", "Paris", "Berlin"],
        .ukrainian: ["Київ", "Львів", "Знам'янка", "Нова Земля", "Одеса", "Харків", "Збараж", "Збруч", "Дніпро",
                     "Ірпінь", "Щербань", "Щебень", "Щедрий", "Нью-Йорк", "Невада", "Генуя", "Щастя", "Чернігів"],
    ]

    /// WHY: the split-word rule is only acceptable
    /// while a correct spoken answer is never mistaken for "again".
    @Test("plausible answers never fire again on the sheet",
          arguments: [CommandLanguage.slovak, .czech, .english, .ukrainian])
    func answersDoNotFire(_ language: CommandLanguage) {
        var fired: [String] = []
        for answer in Self.answers[language] ?? [] {
            if fires(answer, final: true, language) { fired.append("final \(answer)") }
            if fires(answer, final: false, language) { fired.append("volatile \(answer)") }
        }
        #expect(fired == [], "answers that fired again in \(language)")
    }

    // MARK: - other screens unchanged

    /// WHY: the lenient rules are the sheet's only. The error screen retries a
    /// whole quiz and the question screen replays - a split "zno va" must not leak there.
    @Test("the split-word rule stays on the confirmation sheet")
    func otherScreensKeepStrictness() {
        #expect(!fires("zno va", final: true, .slovak, on: .error))
        #expect(!fires("zno va", final: false, .slovak, on: .question))
    }
}
