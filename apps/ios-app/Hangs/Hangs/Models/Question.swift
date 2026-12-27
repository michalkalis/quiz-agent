//
//  Question.swift
//  Hangs
//
//  Quiz question model matching backend API
//

import Foundation

/// Represents a quiz question
/// nonisolated: pure Sendable data model — must stay constructible off the main
/// actor (Swift Testing @Test(arguments:) evaluates in a nonisolated context).
nonisolated struct Question: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let question: String
    let type: QuestionType
    let possibleAnswers: [String: String]?
    let difficulty: String
    let topic: String
    let category: String
    let sourceUrl: String?
    let sourceExcerpt: String?
    let mediaUrl: String?
    let imageSubtype: String?
    let explanation: String?
    // No `headlineAnswer`: the answer gist reaches the client only after the
    // answer, on `Evaluation.headlineAnswer` (#133 V8). The backend's
    // PublicQuestion has no such field, so it can never arrive here again.
    let generatedBy: String?
    let ageAppropriate: String?
    let language: String?
    let packId: String?
    let promptSeed: String?
    let embeddingModel: String?
    let embeddingDim: Int?
    let costCents: Int?
    // ── TestFlight-only review surface (#176) ──────────────────────────────
    // How this exact text was vouched for: the English question's review state
    // combined with the gate verdict on its translation. The backend stamps
    // these three keys ONLY for a TestFlight session, and omits them (never
    // null) otherwise, so an App Store build decodes nil here by construction.
    /// Raw badge state, e.g. `translation_flagged`. Kept a `String`, not an
    /// enum: an unknown value from a newer backend must render (muted), not
    /// break the decode of the whole question.
    let reviewBadge: String?
    /// Language the served text is actually in ("sk"), which can differ from
    /// the language the session asked for (EN fallback).
    let translationLanguage: String?
    /// One line naming what the gate objected to — only ever sent for the
    /// flagged/critical states.
    let reviewNote: String?
    /// #185 track G: the label the client shows (and the server's question audio
    /// reads) for each MCQ option key — "1".."4", or "A".."D" when an option is
    /// itself a number. Stamped by the server on every MCQ payload; nil on open
    /// questions and on anything decoded from before the field existed, which
    /// then keeps the legacy letter labels (`optionLabel(for:)`).
    let optionLabels: [String: String]?
    /// #256.2: true only when the server holds a record that this question
    /// passed the web fact-check. Absent otherwise, and sent to every build
    /// (unlike `reviewBadge`). Drives "Verified · source" on the result card.
    let factChecked: Bool?
    /// #267: author and licence of a sound question's clip; absent for our own
    /// sounds. Shown with the result only, it could give the answer away.
    let mediaCredit: MediaCredit?

    /// #267: a sound question whose clip can be played on its own.
    var hasSound: Bool {
        type == .audio && mediaUrl != nil
    }

    /// Whether this question has an associated image
    var hasImage: Bool {
        type == .image && mediaUrl != nil
    }

    /// Whether this is a multiple-choice question with options. A sound
    /// question (#267) may have them too.
    var isMultipleChoice: Bool {
        (type == .textMultichoice || type == .audio) && possibleAnswers?.isEmpty == false
    }

    /// Sorted answer options for consistent A/B/C/D display order
    var sortedAnswerOptions: [(key: String, value: String)] {
        guard let answers = possibleAnswers else { return [] }
        return answers.sorted { $0.key < $1.key }
    }

    enum CodingKeys: String, CodingKey {
        case id
        case question
        case type
        case possibleAnswers = "possible_answers"
        case difficulty
        case topic
        case category
        case sourceUrl = "source_url"
        case sourceExcerpt = "source_excerpt"
        case mediaUrl = "media_url"
        case imageSubtype = "image_subtype"
        case explanation
        case generatedBy = "generated_by"
        case ageAppropriate = "age_appropriate"
        case language
        case packId = "pack_id"
        case promptSeed = "prompt_seed"
        case embeddingModel = "embedding_model"
        case embeddingDim = "embedding_dim"
        case costCents = "cost_cents"
        case reviewBadge = "review_badge"
        case translationLanguage = "translation_language"
        case reviewNote = "review_note"
        case optionLabels = "option_labels"
        case factChecked = "fact_checked"
        case mediaCredit = "media_credit"
    }

    /// Backward-compatible decoder — `ageAppropriate` is optional so existing
    /// questions without the field still decode without errors.
    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        id = try container.decode(String.self, forKey: .id)
        question = try container.decode(String.self, forKey: .question)
        type = try container.decodeIfPresent(QuestionType.self, forKey: .type) ?? .text
        possibleAnswers = try container.decodeIfPresent([String: String].self, forKey: .possibleAnswers)
        difficulty = try container.decode(String.self, forKey: .difficulty)
        topic = try container.decode(String.self, forKey: .topic)
        category = try container.decode(String.self, forKey: .category)
        sourceUrl = try container.decodeIfPresent(String.self, forKey: .sourceUrl)
        sourceExcerpt = try container.decodeIfPresent(String.self, forKey: .sourceExcerpt)
        mediaUrl = try container.decodeIfPresent(String.self, forKey: .mediaUrl)
        imageSubtype = try container.decodeIfPresent(String.self, forKey: .imageSubtype)
        explanation = try container.decodeIfPresent(String.self, forKey: .explanation)
        generatedBy = try container.decodeIfPresent(String.self, forKey: .generatedBy)
        ageAppropriate = try container.decodeIfPresent(String.self, forKey: .ageAppropriate)
        language = try container.decodeIfPresent(String.self, forKey: .language)
        packId = try container.decodeIfPresent(String.self, forKey: .packId)
        promptSeed = try container.decodeIfPresent(String.self, forKey: .promptSeed)
        embeddingModel = try container.decodeIfPresent(String.self, forKey: .embeddingModel)
        embeddingDim = try container.decodeIfPresent(Int.self, forKey: .embeddingDim)
        costCents = try container.decodeIfPresent(Int.self, forKey: .costCents)
        reviewBadge = try container.decodeIfPresent(String.self, forKey: .reviewBadge)
        translationLanguage = try container.decodeIfPresent(String.self, forKey: .translationLanguage)
        reviewNote = try container.decodeIfPresent(String.self, forKey: .reviewNote)
        optionLabels = try container.decodeIfPresent([String: String].self, forKey: .optionLabels)
        factChecked = try container.decodeIfPresent(Bool.self, forKey: .factChecked)
        mediaCredit = try container.decodeIfPresent(MediaCredit.self, forKey: .mediaCredit)
    }

    init(
        id: String,
        question: String,
        type: QuestionType,
        possibleAnswers: [String: String]?,
        difficulty: String,
        topic: String,
        category: String,
        sourceUrl: String?,
        sourceExcerpt: String?,
        mediaUrl: String?,
        imageSubtype: String?,
        explanation: String?,
        generatedBy: String?,
        ageAppropriate: String? = nil,
        language: String? = nil,
        packId: String? = nil,
        promptSeed: String? = nil,
        embeddingModel: String? = nil,
        embeddingDim: Int? = nil,
        costCents: Int? = nil,
        reviewBadge: String? = nil,
        translationLanguage: String? = nil,
        reviewNote: String? = nil,
        optionLabels: [String: String]? = nil,
        factChecked: Bool? = nil,
        mediaCredit: MediaCredit? = nil
    ) {
        self.id = id
        self.question = question
        self.type = type
        self.possibleAnswers = possibleAnswers
        self.difficulty = difficulty
        self.topic = topic
        self.category = category
        self.sourceUrl = sourceUrl
        self.sourceExcerpt = sourceExcerpt
        self.mediaUrl = mediaUrl
        self.imageSubtype = imageSubtype
        self.explanation = explanation
        self.generatedBy = generatedBy
        self.ageAppropriate = ageAppropriate
        self.language = language
        self.packId = packId
        self.promptSeed = promptSeed
        self.embeddingModel = embeddingModel
        self.embeddingDim = embeddingDim
        self.costCents = costCents
        self.reviewBadge = reviewBadge
        self.translationLanguage = translationLanguage
        self.reviewNote = reviewNote
        self.optionLabels = optionLabels
        self.factChecked = factChecked
        self.mediaCredit = mediaCredit
    }
}

/// Question types
extension Question {
    enum QuestionType: String, Codable, Sendable {
        case text
        case textMultichoice = "text_multichoice"
        case image
        /// #267: the question is about a sound (`mediaUrl`).
        case audio

        /// Safe decoder — maps unknown type values to .text so old app versions
        /// don't crash when the backend introduces new question types.
        init(from decoder: Decoder) throws {
            let container = try decoder.singleValueContainer()
            let rawValue = try container.decode(String.self)
            self = QuestionType(rawValue: rawValue) ?? .text
        }
    }

    enum Difficulty: String, Codable, Sendable {
        case easy
        case medium
        case hard
        case random
    }

    var difficultyEnum: Difficulty? {
        Difficulty(rawValue: difficulty)
    }
}

// MARK: - Preview Helpers

#if DEBUG
    nonisolated extension Question {
        static let preview = Question(
            id: "q_preview_123",
            question: "What is the capital of France?",
            type: .text,
            possibleAnswers: nil,
            difficulty: "easy",
            topic: "Geography",
            category: "geography-world",
            sourceUrl: "https://en.wikipedia.org/wiki/Paris",
            sourceExcerpt: "Paris is the capital and largest city of France, situated on the Seine River.",
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: "Paris has been the capital of France since the 10th century.",
            generatedBy: "claude-opus-4.6"
        )

        /// `preview` with a stored fact-check record (#256.2): the result card
        /// reads "Verified · source".
        static let previewFactChecked = Question(
            id: preview.id, question: preview.question, type: preview.type,
            possibleAnswers: nil, difficulty: preview.difficulty, topic: preview.topic,
            category: preview.category, sourceUrl: preview.sourceUrl,
            sourceExcerpt: preview.sourceExcerpt, mediaUrl: nil, imageSubtype: nil,
            explanation: preview.explanation, generatedBy: preview.generatedBy,
            factChecked: true
        )

        /// Long Slovak question exercising every caron in Latin Extended-A
        /// (č š ž ľ ť) — used by `--ui-test-voice-sk` to screenshot-verify that
        /// the bundled full-Unicode fonts render diacritics in-face (step 7).
        static let previewSlovak = Question(
            id: "q_preview_sk_001",
            question: "Ktoré slovenské mesto leží na sútoku riek Váh a Dunaj a má najťažšie čitateľný erb so žltým žrebcom?",
            type: .text,
            possibleAnswers: nil,
            difficulty: "medium",
            topic: "Geografia",
            category: "geography-world",
            sourceUrl: nil,
            sourceExcerpt: nil,
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: nil,
            generatedBy: "session:opus",
            reviewBadge: "translation_flagged",
            translationLanguage: "sk",
            reviewNote: "regionálny výraz v odpovedi"
        )

        static let previewHard = Question(
            id: "q_preview_456",
            question: "What is the chemical formula for sulfuric acid?",
            type: .text,
            possibleAnswers: nil,
            difficulty: "hard",
            topic: "Chemistry",
            category: "science-nature",
            sourceUrl: nil,
            sourceExcerpt: nil,
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: nil,
            generatedBy: nil
        )

        /// Very long voice question (~230 chars) — used by `--ui-test-long` to
        /// guard against the question text pushing Record/Skip off-screen (54.2).
        static let previewLong = Question(
            id: "q_preview_long_001",
            question: "Which European capital city, founded as a Roman settlement on the banks of a major river, later became the seat of a dual monarchy, and is today famous for its thermal baths, its grand parliament building on the riverbank, and a castle district listed as a UNESCO World Heritage Site?",
            type: .text,
            possibleAnswers: nil,
            difficulty: "hard",
            topic: "Geography",
            category: "history",
            sourceUrl: nil,
            sourceExcerpt: nil,
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: nil,
            generatedBy: nil
        )

        static let previewImage = Question(
            id: "q_preview_img_001",
            question: "Which Mediterranean country has this distinctive shape that resembles a high-heeled boot kicking a ball?",
            type: .image,
            possibleAnswers: nil,
            difficulty: "easy",
            topic: "Geography",
            category: "geography-world",
            sourceUrl: nil,
            sourceExcerpt: nil,
            mediaUrl: "https://example.com/silhouettes/italy.png",
            imageSubtype: "silhouette",
            explanation: nil,
            generatedBy: nil
        )

        /// #127: a wrong-answer result fixture with a long explanation, used by
        /// `--ui-test-result-incorrect` to force the answer panel's internal
        /// explanation scroll (the founder modification — chrome never scrolls).
        static let previewResultLong = Question(
            id: "q_preview_result_long_001",
            question: "Which planet rotates on its side?",
            type: .text,
            possibleAnswers: nil,
            difficulty: "medium",
            topic: "Astronomy",
            category: "science-nature",
            sourceUrl: "https://www.nasa.gov/solar-system/planets/uranus/",
            sourceExcerpt: nil,
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: "Uranus is tipped about 98 degrees, almost certainly knocked over by a giant impact early in the solar system's history, so it rolls around the Sun on its side instead of spinning upright like every other planet. This extreme axial tilt gives Uranus the most bizarre seasons in the solar system: each pole spends roughly 42 Earth years in continuous sunlight, followed by 42 years of darkness. Voyager 2, the only spacecraft to visit, flew past in 1986 and found a strangely featureless blue-green world whose magnetic field is also tilted and offset from the planet's centre.",
            generatedBy: "claude-opus-4.6",
            reviewBadge: "translation_critical",
            translationLanguage: "sk",
            reviewNote: "answerability: flip, odpoveď je prezradená v otázke"
        )

        static let previewMCQ = Question(
            id: "q_preview_mcq_001",
            question: "What is the largest planet in our solar system?",
            type: .textMultichoice,
            possibleAnswers: ["a": "Mars", "b": "Jupiter", "c": "Saturn", "d": "Neptune"],
            difficulty: "easy",
            topic: "Science",
            category: "science-nature",
            sourceUrl: nil,
            sourceExcerpt: nil,
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: "Jupiter is by far the largest planet, with a mass more than twice that of all other planets combined.",
            generatedBy: "gpt-4.1",
            optionLabels: ["a": "1", "b": "2", "c": "3", "d": "4"]
        )

        /// Long-stem MCQ (~300 chars) — used by `--ui-test-mcq --ui-test-long`
        /// together (#125). This is the shape the founder hit in the field: a
        /// multi-line question competing with four fixed-height option cards for
        /// the same screen. `previewLong` is a *voice* question, so before #125 no
        /// fixture could reproduce the MCQ clipping at all.
        static let previewMCQLong = Question(
            id: "q_preview_mcq_long_001",
            question: "Which European capital city, founded as a Roman settlement on the banks of a major river, later became the seat of a dual monarchy, and is today famous for its thermal baths, its grand parliament building on the riverbank, and a castle district listed as a UNESCO World Heritage Site?",
            type: .textMultichoice,
            possibleAnswers: ["a": "Vienna", "b": "Budapest", "c": "Prague", "d": "Bratislava"],
            difficulty: "hard",
            topic: "Geography",
            category: "history",
            sourceUrl: nil,
            sourceExcerpt: nil,
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: nil,
            generatedBy: nil,
            optionLabels: ["a": "1", "b": "2", "c": "3", "d": "4"]
        )

        /// Four LONG options (each well past `MCQOptionPicker.gridMaxOptionLength`,
        /// so they render as full-width rows of 2–3 lines) under an ordinary
        /// stem — used by `--ui-test-mcq-long-options` (#179 finding 10). This is
        /// the shape that pushed "Skip question" off the bottom of the screen:
        /// `previewMCQLong` stresses the STEM, this one stresses the OPTIONS.
        static let previewMCQLongOptions = Question(
            id: "q_preview_mcq_long_options_001",
            question: "Which statement about how the human body grows is correct?",
            type: .textMultichoice,
            possibleAnswers: [
                "a": "Hair on the head grows roughly 1.25 centimetres every month, a little faster in summer",
                "b": "Fingernails grow about four times faster than toenails, and faster on the dominant hand",
                "c": "Children grow measurably faster in spring than they do in any other season of the year",
                "d": "Toenails grow about four times faster than fingernails, mostly while you are asleep",
            ],
            difficulty: "hard",
            topic: "Science",
            category: "science-nature",
            sourceUrl: nil,
            sourceExcerpt: nil,
            mediaUrl: nil,
            imageSubtype: nil,
            explanation: nil,
            generatedBy: nil,
            // "1.25 centimetres" is a number, so the server labels these A–D.
            optionLabels: ["a": "A", "b": "B", "c": "C", "d": "D"]
        )
    }
#endif
