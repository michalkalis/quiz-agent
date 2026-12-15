//
//  PhasePrompt.swift
//  Hangs
//
//  #243.3 (founder 2026-11-24, decision 1): the quiz says which phase starts,
//  in one short line in the app voice, plus the quiet mic tone it already had.
//  The first question of a quiz (#248: was the first two) gets the longer think line with the
//  seconds ("Premýšľaj, máš desať sekúnd."), the rest only "Premýšľaj." and
//  "Odpovedaj.".
//
//  The lines are ElevenLabs clips in the app voice, generated once by
//  `scripts/generate_phase_prompts.py` and bundled under
//  `Resources/PhasePrompts`, so they play at once and without signal. Never
//  the iOS system voice (founder 2026-11-24). The texts live in that script.
//

import Foundation

enum PhasePrompt: Equatable, Sendable {
    /// The think window starts. `seconds` names the window in the longer
    /// line; `nil`, or a length without its own clip, says just "Think.".
    case think(seconds: Int?)
    /// The mic opens on its own for the answer.
    case answer
    /// A silent answer window (#243.4; the first one since #251): "I can't hear an answer. Say: repeat, and
    /// I'll read the question. Say: again, …" — the long line the first
    /// `longNoAnswerOfferPlays` times a player hears it, then `noAnswerOfferShort`.
    case noAnswerOffer
    /// "I can't hear an answer. Say: repeat. Again. Or next." (#243.4).
    case noAnswerOfferShort

    /// How many times the long offer plays before the short one (founder
    /// 2026-11-24), counted across quizzes.
    static let longNoAnswerOfferPlays = 2

    /// The offer for a player who has heard it `heardCount` times before.
    static func noAnswerOffer(heardCount: Int) -> PhasePrompt {
        heardCount < longNoAnswerOfferPlays ? .noAnswerOffer : .noAnswerOfferShort
    }

    /// #243.8: the result waits for "next" and says so.
    case sayNext
    /// #251: after the first answer read back in a teaching quiz. `autoConfirms`
    /// adds that the answer confirms itself; without auto-confirm it would not.
    case confirmTip(autoConfirms: Bool)
    /// #251: answering does not have to wait for the think time to end.
    case answerEarlyTip
    /// #263.8: before the first question of a quiz that records the read-out
    /// on its own (`ReadoutAutoSchedule`).
    case readoutRecordingNotice

    /// Think windows with a longer clip, the think-time presets (#243.8).
    static let spokenThinkSeconds: Set<Int> = [5, 10, 20, 30]

    /// The bundled file's name without language and extension.
    var resourceName: String {
        switch self {
        case let .think(seconds?) where Self.spokenThinkSeconds.contains(seconds): "think-\(seconds)"
        case .think: "think"
        case .answer: "answer"
        case .noAnswerOffer: "no-answer-offer"
        case .noAnswerOfferShort: "no-answer-offer-short"
        case .sayNext: "say-next"
        case .confirmTip(autoConfirms: true): "tip-confirm"
        case .confirmTip(autoConfirms: false): "tip-confirm-short"
        case .answerEarlyTip: "tip-answer-early"
        case .readoutRecordingNotice: "readout-recording"
        }
    }

    /// What the clip says — the lines the echo guard looks for in front of an
    /// answer (#243.4). Same texts as `scripts/generate_phase_prompts.py`
    /// (`SpokenLineEchoTests` compares them); the think lines are not needed.
    func text(language: CommandLanguage) -> String {
        switch (self, language) {
        case (.answer, .slovak): "Odpovedaj."
        case (.answer, .czech): "Odpovídej."
        case (.answer, .english): "Answer."
        case (.answer, .ukrainian): "Відповідай."
        case (.noAnswerOffer, .slovak):
            "Nepočujem odpoveď. Povedz: zopakuj, a prečítam otázku. Povedz: znova, a môžeš odpovedať. Alebo povedz: ďalšia."
        case (.noAnswerOffer, .czech):
            "Neslyším odpověď. Řekni: zopakuj, a přečtu otázku. Řekni: znovu, a můžeš odpovědět. Nebo řekni: další."
        case (.noAnswerOffer, .english):
            "I can't hear an answer. Say: repeat, and I'll read the question. Say: again, and you can answer. Or say: next."
        case (.noAnswerOffer, .ukrainian):
            "Не чую відповіді. Скажи: повтори, і я прочитаю питання. Скажи: ще раз, і зможеш відповісти. Або скажи: пропусти."
        case (.noAnswerOfferShort, .slovak): "Nepočujem odpoveď. Povedz: zopakuj. Znova. Alebo ďalšia."
        case (.noAnswerOfferShort, .czech): "Neslyším odpověď. Řekni: zopakuj. Znovu. Nebo další."
        case (.noAnswerOfferShort, .english): "I can't hear an answer. Say: repeat. Again. Or next."
        case (.noAnswerOfferShort, .ukrainian): "Не чую відповіді. Скажи: повтори. Ще раз. Або пропусти."
        case (.sayNext, .slovak): "Povedz: ďalšia."
        case (.sayNext, .czech): "Řekni: další."
        case (.sayNext, .english): "Say: next."
        case (.sayNext, .ukrainian): "Скажи: пропусти."
        case (.confirmTip(true), .slovak): "Ak to nesedí, povedz: znova. Inak sa odpoveď o chvíľu potvrdí sama."
        case (.confirmTip(true), .czech): "Jestli to nesedí, řekni: znovu. Jinak se odpověď za chvíli potvrdí sama."
        case (.confirmTip(true), .english): "If that's not right, say: again. Otherwise your answer is confirmed in a moment."
        case (.confirmTip(true), .ukrainian): "Якщо це не так, скажи: ще раз. Інакше відповідь за мить підтвердиться сама."
        case (.confirmTip(false), .slovak): "Ak to nesedí, povedz: znova."
        case (.confirmTip(false), .czech): "Jestli to nesedí, řekni: znovu."
        case (.confirmTip(false), .english): "If that's not right, say: again."
        case (.confirmTip(false), .ukrainian): "Якщо це не так, скажи: ще раз."
        case (.answerEarlyTip, .slovak): "Odpovedať môžeš aj skôr. Povedz: odpovedz."
        case (.answerEarlyTip, .czech): "Odpovědět můžeš i dřív. Řekni: odpověz."
        case (.answerEarlyTip, .english): "You can answer sooner. Say: answer."
        case (.answerEarlyTip, .ukrainian): "Відповісти можна й раніше. Скажи: відповідай."
        case (.readoutRecordingNotice, .slovak): "V tomto kvíze nahrávam mikrofón aj počas čítania. Skús povedať povel, kým čítam."
        case (.readoutRecordingNotice, .czech): "V tomhle kvízu nahrávám mikrofon i během čtení. Zkus říct povel, zatímco čtu."
        case (.readoutRecordingNotice, .english): "In this quiz I also record the microphone while I read. Try saying a command while I'm reading."
        case (.readoutRecordingNotice, .ukrainian): "У цьому квізі я записую мікрофон і під час читання. Спробуй сказати команду, поки я читаю."
        case (.think, _): ""
        }
    }

    /// The clip in `language`, or nil when the bundle lacks it (the phase
    /// then starts without a line rather than waiting on a network voice).
    func audio(language: CommandLanguage, bundle: Bundle = .main) -> Data? {
        guard let url = bundle.url(forResource: "\(resourceName).\(language.rawValue)", withExtension: "mp3") else {
            return nil
        }
        // A file the bundle lists but cannot read is a build defect
        // (`PhasePromptTests` reads every one); the phase then starts silent.
        return try? Data(contentsOf: url)
    }
}
