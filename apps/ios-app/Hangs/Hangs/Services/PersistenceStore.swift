//
//  PersistenceStore.swift
//  Hangs
//
//  Unified UserDefaults persistence for session management and question history.
//

import Foundation
import os

/// Protocol for unified persistence (session + settings + question history).
/// @MainActor because all callers (QuizViewModel, AppState) are @MainActor.
@MainActor
protocol PersistenceStoreProtocol: Sendable {
    // MARK: - Device Identity

    /// Stable device identifier for usage tracking (persists across sessions)
    var deviceId: String { get }

    // MARK: - Onboarding

    /// Whether the user has completed the onboarding flow
    var hasCompletedOnboarding: Bool { get }

    /// Mark onboarding as completed
    func completeOnboarding()

    // MARK: - Session

    /// Get the currently stored session ID
    var currentSessionId: String? { get }

    /// Save a session ID for later resumption
    func saveSession(id: String)

    /// Clear the stored session ID
    func clearSession()

    // MARK: - Settings

    /// Save comprehensive quiz settings
    func saveSettings(_ settings: QuizSettings)

    /// Load saved quiz settings (returns default if not found)
    func loadSettings() -> QuizSettings

    /// #231: the phone's language while the quiz language still follows it —
    /// from a fresh install until the player picks a language. Nil once they
    /// have, and on an install from before this build (it may have picked one).
    var unchosenPhoneLanguage: String? { get }

    /// The player picked a quiz language: the phone's language never overrides it again.
    func markLanguageChosen()

    // MARK: - Question History

    /// Library question IDs already served, oldest first. Packs keep their own
    /// ledger (`playedPackQuestionIds`) and never land here (#200).
    var askedQuestionIds: [String] { get }

    /// Remember a served library question. Keeps only the newest
    /// `PersistenceStore.historyWindow` ids: the oldest drop off silently,
    /// because no cap may ever block playing (#200). A question played again
    /// moves to the end (#236): the list is ordered by LAST play, which is
    /// what a family round repeats by (oldest first).
    func addQuestionId(_ id: String)

    /// Clear all question history
    func clearHistory()

    /// Get list of question IDs for exclusion (alias for askedQuestionIds)
    /// - Returns: Array of question IDs to exclude
    func getExclusionList() -> [String]

    // MARK: - Family mode (#236)

    /// The family mode as last left; defaults when nothing (readable) is saved.
    func loadExtraCategories() -> [ExtraCategory]
    func saveExtraCategories(_ categories: [ExtraCategory])
    func loadFamilySettings() -> FamilySettings

    func saveFamilySettings(_ settings: FamilySettings)

    // MARK: - Pack progress (#200)

    /// The questions of custom pack `packId` already shown on this phone, in
    /// the order they were shown. Resetting the question history leaves them.
    func playedPackQuestionIds(packId: String) -> [String]

    /// Count one pack question as played. Called when it is on screen, never
    /// at prefetch, so a set left early does not burn the question it held back.
    func markPackQuestionPlayed(_ questionId: String, packId: String)

    /// Forget what was played of `packId`: the pack starts over from the top.
    func clearPackProgress(packId: String)

    // MARK: - Quiz Stats

    /// Load saved quiz statistics
    func loadStats() -> QuizStats

    /// Save quiz statistics
    func saveStats(_ stats: QuizStats)

    // MARK: - Contextual sign-in prompt (#58 §9)

    /// How many times the post-purchase sign-in sheet has been presented.
    /// Capped by SignInPromptGate (once at purchase + one reminder).
    var signInPromptShownCount: Int { get }

    /// Record one more presentation of the post-purchase sign-in sheet
    func incrementSignInPromptShownCount()

    // MARK: - Voice allowance notice (free tier split, 2026-11-21)

    /// The `resets_at` of the month whose "voice answers used up" notice was
    /// shown: the notice comes once a month, also across launches.
    var voiceLimitNoticeMonth: String? { get }

    func setVoiceLimitNoticeMonth(_ resetsAt: String)

    /// #256: the `resets_at` of the month whose "Plus voice answers used up,
    /// now the Voice pack" warning was shown (once a month).
    var plusVoiceWarningMonth: String? { get }

    func setPlusVoiceWarningMonth(_ resetsAt: String)

    // MARK: - No-answer offer (#243.4)

    /// How many times the player has heard the spoken no-answer offer, across
    /// quizzes: the long line the first times, the short one after.
    var noAnswerOfferHeardCount: Int { get }

    func incrementNoAnswerOfferHeardCount()

    // MARK: - Start setup (#253)

    /// When the player last finished the start setup; nil = never.
    var startSetupCompletedAt: Date? { get }

    func setStartSetupCompletedAt(_ date: Date)

    /// Whether it still comes by itself, and the streaks that decide it.
    var startSetupMemory: StartSetupMemory { get }

    func setStartSetupMemory(_ memory: StartSetupMemory)

    // MARK: - Home tiles (#257.3)

    /// Whether the player has touched a Home tile (Voice, Timed) yet; until
    /// then the tiles draw attention to themselves.
    var homeTilesTouched: Bool { get }

    func markHomeTilesTouched()
}

/// Unified UserDefaults-based persistence storage.
/// @MainActor ensures all UserDefaults access is on the main thread,
/// eliminating the need for nonisolated(unsafe) on the userDefaults property.
/// All callers (QuizViewModel, AppState) are @MainActor, so no async hop is needed.
@MainActor
final class PersistenceStore: PersistenceStoreProtocol {
    private let userDefaults: UserDefaults

    // Keys
    private let deviceIdKey = "device_id"
    private let onboardingKey = "has_completed_onboarding"
    private let sessionIdKey = "current_session_id"
    private let settingsKey = "quiz_settings"
    private let legacyMuteClearedKey = "mute_preference_cleared_173"
    private let difficultyDefaultMovedKey = "difficulty_default_random_216"
    private let historyKey = "asked_question_history"
    private let packProgressKey = "pack_played_question_ids"
    private let statsKey = "quiz_stats"
    private let signInPromptCountKey = "sign_in_prompt_shown_count"
    private let familySettingsKey = "family_settings"
    /// true: the quiz language follows the phone; false: the player chose one;
    /// absent: an install from before #231, never switched.
    private let languageFollowsPhoneKey = "quiz_language_follows_phone_231"
    private let extraCategoriesKey = "extra_categories"
    private let voiceLimitNoticeKey = "voice_limit_notice_month"
    private let plusVoiceWarningKey = "plus_voice_warning_month"
    private let noAnswerOfferCountKey = "no_answer_offer_heard_count"
    private let startSetupCompletedKey = "start_setup_completed_at"
    private let startSetupMemoryKey = "start_setup_memory"
    private let homeTilesTouchedKey = "home_tiles_touched_257"

    /// How many library question ids the history keeps (#200, founder
    /// 2026-10-12). Only an exclusion list: older ids may come back, which is
    /// fine, while a full list must never stop a quiz from starting.
    static let historyWindow = 5000

    /// The phone's language among the app's own (en/sk/cs): what a first
    /// launch starts the quiz in.
    private let phoneLanguage: String?

    init(userDefaults: UserDefaults = .standard, phoneLanguage: String? = Bundle.main.preferredLocalizations.first) {
        self.userDefaults = userDefaults
        self.phoneLanguage = phoneLanguage
    }

    // MARK: - Device Identity

    var deviceId: String {
        if let existing = userDefaults.string(forKey: deviceIdKey) {
            return existing
        }
        let newId = "dev_\(UUID().uuidString.lowercased().replacingOccurrences(of: "-", with: "").prefix(16))"
        userDefaults.set(newId, forKey: deviceIdKey)
        return newId
    }

    // MARK: - Onboarding

    var hasCompletedOnboarding: Bool {
        userDefaults.bool(forKey: onboardingKey)
    }

    func completeOnboarding() {
        userDefaults.set(true, forKey: onboardingKey)
    }

    // MARK: - Session

    var currentSessionId: String? {
        userDefaults.string(forKey: sessionIdKey)
    }

    func saveSession(id: String) {
        userDefaults.set(id, forKey: sessionIdKey)

        Logger.persistence.debug("📦 PersistenceStore: Saved session ID: \(id, privacy: .public)")
    }

    func clearSession() {
        userDefaults.removeObject(forKey: sessionIdKey)

        Logger.persistence.debug("📦 PersistenceStore: Cleared session ID")
    }

    // MARK: - Settings

    func saveSettings(_ settings: QuizSettings) {
        do {
            let encoder = JSONEncoder()
            let data = try encoder.encode(settings)
            userDefaults.set(data, forKey: settingsKey)

            Logger.persistence.debug("📦 PersistenceStore: Saved settings: \(String(describing: settings), privacy: .public)")
        } catch {
            Logger.persistence.error("❌ PersistenceStore: Failed to encode settings: \(error, privacy: .public)")
        }
    }

    func loadSettings() -> QuizSettings {
        // #173: the one-time legacy-mute cleanup is spent on the FIRST load of
        // this build, whatever that load finds. A device with no (or an
        // unreadable) settings blob has nothing legacy to clean — but it must
        // still burn the marker here, or the user's first deliberate Settings
        // mute would be wiped as "legacy" on the next launch.
        let legacyMutePending = !userDefaults.bool(forKey: legacyMuteClearedKey)
        userDefaults.set(true, forKey: legacyMuteClearedKey)
        // #216: spent on the first load like the #173 marker, for the same reason.
        let difficultyMovePending = !userDefaults.bool(forKey: difficultyDefaultMovedKey)
        userDefaults.set(true, forKey: difficultyDefaultMovedKey)

        // Try to load saved settings
        guard let data = userDefaults.data(forKey: settingsKey) else {
            Logger.persistence.debug("📦 PersistenceStore: No saved settings found, using default")
            if userDefaults.object(forKey: languageFollowsPhoneKey) == nil {
                userDefaults.set(true, forKey: languageFollowsPhoneKey)
            }
            return QuizSettings.firstLaunch(phoneLanguage: phoneLanguage)
        }

        do {
            let decoder = JSONDecoder()
            let settings = try decoder.decode(QuizSettings.self, from: data)

            Logger.persistence.debug("📦 PersistenceStore: Loaded settings: \(String(describing: settings), privacy: .public)")

            let cleaned = legacyMutePending ? clearingLegacyMute(settings) : settings
            return difficultyMovePending ? movingOffOldDefaultDifficulty(cleaned) : cleaned
        } catch {
            Logger.persistence.error("❌ PersistenceStore: Failed to decode settings: \(error, privacy: .public), using default")
            return QuizSettings.default
        }
    }

    var unchosenPhoneLanguage: String? {
        userDefaults.bool(forKey: languageFollowsPhoneKey) ? phoneLanguage : nil
    }

    func markLanguageChosen() {
        userDefaults.set(false, forKey: languageFollowsPhoneKey)
    }

    /// #216 (founder 2026-10-30): the default moved from Medium to Random. A
    /// saved Medium is almost always the old default written back by the
    /// auto-persist sink, and nothing on disk tells it apart from a deliberate
    /// pick, so it moves to the new default exactly once.
    private func movingOffOldDefaultDifficulty(_ settings: QuizSettings) -> QuizSettings {
        guard settings.difficulty == "medium" else { return settings }
        var moved = settings
        moved.difficulty = Config.defaultDifficulty
        // Written back like the #173 mute cleanup: the marker is spent on this
        // read, and launch reads settings twice (AppState for the speech
        // recognizer's language, then the quiz view model).
        saveSettings(moved)
        return moved
    }

    /// One-time cleanup of a persisted mute that was never a preference (#173).
    /// Until this build the in-quiz mute button and the Settings "Sound" toggle
    /// wrote the SAME persisted flag, so a mute tapped mid-drive survived the
    /// app and silenced the first question of the next quiz (the founder's TF
    /// screenshot). The polluted value was already on disk and nothing could
    /// tell it apart from a deliberate Settings choice, so it is dropped exactly
    /// once, on the first load of a #173 build. #208 (founder 2026-10-16) makes
    /// the button write the persisted preference again on purpose: the marker
    /// is spent by then, so this never wipes such a mute.
    private func clearingLegacyMute(_ settings: QuizSettings) -> QuizSettings {
        guard settings.isMuted else { return settings }

        var cleaned = settings
        cleaned.isMuted = false
        saveSettings(cleaned)
        Logger.persistence.info("📦 PersistenceStore: dropped a legacy persisted mute (#173)")
        return cleaned
    }

    // MARK: - Question History

    var askedQuestionIds: [String] {
        userDefaults.stringArray(forKey: historyKey) ?? []
    }

    func addQuestionId(_ id: String) {
        var history = askedQuestionIds
        if let index = history.firstIndex(of: id) {
            guard index != history.count - 1 else { return }
            history.remove(at: index)
        }

        history.append(id)
        if history.count > Self.historyWindow {
            history.removeFirst(history.count - Self.historyWindow)
        }
        userDefaults.set(history, forKey: historyKey)

        Logger.persistence.debug("📦 PersistenceStore: Saved question \(id, privacy: .public) (total: \(history.count, privacy: .public))")
    }

    func clearHistory() {
        userDefaults.removeObject(forKey: historyKey)

        Logger.persistence.info("📦 PersistenceStore: Cleared all history")
    }

    func getExclusionList() -> [String] {
        let history = askedQuestionIds
        Logger.persistence.debug("📦 PersistenceStore: Retrieved \(history.count, privacy: .public) excluded question IDs")
        return history
    }

    // MARK: - Extra categories (#242)

    /// The last list the server answered: names for a saved pick before the
    /// next fetch arrives.
    func loadExtraCategories() -> [ExtraCategory] {
        guard let data = userDefaults.data(forKey: extraCategoriesKey),
              let categories = try? JSONDecoder().decode([ExtraCategory].self, from: data)
        else { return [] }
        return categories
    }

    func saveExtraCategories(_ categories: [ExtraCategory]) {
        guard let data = try? JSONEncoder().encode(categories) else { return }
        userDefaults.set(data, forKey: extraCategoriesKey)
    }

    // MARK: - Family mode (#236)

    func loadFamilySettings() -> FamilySettings {
        guard let data = userDefaults.data(forKey: familySettingsKey),
              let settings = try? JSONDecoder().decode(FamilySettings.self, from: data)
        else { return FamilySettings() }
        return settings
    }

    func saveFamilySettings(_ settings: FamilySettings) {
        guard let data = try? JSONEncoder().encode(settings) else { return }
        userDefaults.set(data, forKey: familySettingsKey)
    }

    // MARK: - Pack progress (#200)

    /// Every pack's played ids, keyed by pack id.
    private var packProgress: [String: [String]] {
        userDefaults.dictionary(forKey: packProgressKey) as? [String: [String]] ?? [:]
    }

    func playedPackQuestionIds(packId: String) -> [String] {
        packProgress[packId] ?? []
    }

    func markPackQuestionPlayed(_ questionId: String, packId: String) {
        var progress = packProgress
        var played = progress[packId] ?? []
        guard !played.contains(questionId) else { return }
        played.append(questionId)
        progress[packId] = played
        userDefaults.set(progress, forKey: packProgressKey)
    }

    func clearPackProgress(packId: String) {
        var progress = packProgress
        progress[packId] = nil
        userDefaults.set(progress, forKey: packProgressKey)

        Logger.persistence.info("📦 PersistenceStore: Cleared progress of pack \(packId, privacy: .public)")
    }

    // MARK: - Quiz Stats

    func loadStats() -> QuizStats {
        guard let data = userDefaults.data(forKey: statsKey) else {
            return QuizStats.empty
        }
        do {
            return try JSONDecoder().decode(QuizStats.self, from: data)
        } catch {
            Logger.persistence.error("❌ PersistenceStore: Failed to decode stats: \(error, privacy: .public), using empty")
            return QuizStats.empty
        }
    }

    func saveStats(_ stats: QuizStats) {
        do {
            let data = try JSONEncoder().encode(stats)
            userDefaults.set(data, forKey: statsKey)
        } catch {
            Logger.persistence.error("❌ PersistenceStore: Failed to encode stats: \(error, privacy: .public)")
        }
    }

    // MARK: - Contextual sign-in prompt (#58 §9)

    var signInPromptShownCount: Int {
        userDefaults.integer(forKey: signInPromptCountKey)
    }

    func incrementSignInPromptShownCount() {
        userDefaults.set(signInPromptShownCount + 1, forKey: signInPromptCountKey)
    }

    // MARK: - Voice allowance notice

    var voiceLimitNoticeMonth: String? {
        userDefaults.string(forKey: voiceLimitNoticeKey)
    }

    func setVoiceLimitNoticeMonth(_ resetsAt: String) {
        userDefaults.set(resetsAt, forKey: voiceLimitNoticeKey)
    }

    var plusVoiceWarningMonth: String? {
        userDefaults.string(forKey: plusVoiceWarningKey)
    }

    func setPlusVoiceWarningMonth(_ resetsAt: String) {
        userDefaults.set(resetsAt, forKey: plusVoiceWarningKey)
    }

    // MARK: - No-answer offer (#243.4)

    var noAnswerOfferHeardCount: Int {
        userDefaults.integer(forKey: noAnswerOfferCountKey)
    }

    func incrementNoAnswerOfferHeardCount() {
        userDefaults.set(noAnswerOfferHeardCount + 1, forKey: noAnswerOfferCountKey)
    }

    // MARK: - Start setup (#253)

    var startSetupCompletedAt: Date? {
        userDefaults.object(forKey: startSetupCompletedKey) as? Date
    }

    func setStartSetupCompletedAt(_ date: Date) {
        userDefaults.set(date, forKey: startSetupCompletedKey)
    }

    var startSetupMemory: StartSetupMemory {
        guard let data = userDefaults.data(forKey: startSetupMemoryKey),
              let memory = try? JSONDecoder().decode(StartSetupMemory.self, from: data)
        else { return StartSetupMemory() }
        return memory
    }

    func setStartSetupMemory(_ memory: StartSetupMemory) {
        // A struct of plain values always encodes.
        userDefaults.set(try? JSONEncoder().encode(memory), forKey: startSetupMemoryKey)
    }

    // MARK: - Home tiles (#257.3)

    var homeTilesTouched: Bool { userDefaults.bool(forKey: homeTilesTouchedKey) }

    func markHomeTilesTouched() {
        userDefaults.set(true, forKey: homeTilesTouchedKey)
    }
}
