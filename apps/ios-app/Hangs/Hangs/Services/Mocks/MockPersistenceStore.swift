//
//  MockPersistenceStore.swift
//  Hangs
//
//  Mock PersistenceStore for DEBUG builds (SwiftUI previews, UI-test mode).
//

import Foundation
import os

#if DEBUG
// @MainActor inherited from PersistenceStoreProtocol — all properties are safely main-thread-only
@MainActor
final class MockPersistenceStore: PersistenceStoreProtocol {
    // Device identity
    var deviceId: String = "dev_mock_test_1234"

    // Onboarding state
    var hasCompletedOnboarding: Bool = true

    func completeOnboarding() {
        hasCompletedOnboarding = true
    }

    // Session state
    var currentSessionId: String?

    // Settings state
    var savedSettings: QuizSettings?
    var saveSettingsCallCount: Int = 0

    // Question history state
    var askedQuestionIds: [String] = []
    /// #200: per-pack played ids, keyed by pack id.
    var playedPackQuestions: [String: [String]] = [:]

    // MARK: - Session

    func saveSession(id: String) {
        currentSessionId = id
    }

    func clearSession() {
        currentSessionId = nil
    }

    // MARK: - Settings

    func saveSettings(_ settings: QuizSettings) {
        savedSettings = settings
        saveSettingsCallCount += 1
    }

    func loadSettings() -> QuizSettings {
        savedSettings ?? QuizSettings.default
    }

    /// #231: nil = the language never follows the phone (UI tests seed theirs).
    var unchosenPhoneLanguage: String?

    func markLanguageChosen() {
        unchosenPhoneLanguage = nil
    }

    // MARK: - Question History

    func addQuestionId(_ id: String) {
        askedQuestionIds.removeAll { $0 == id }
        askedQuestionIds.append(id)
        if askedQuestionIds.count > PersistenceStore.historyWindow {
            askedQuestionIds.removeFirst(askedQuestionIds.count - PersistenceStore.historyWindow)
        }
    }

    func clearHistory() {
        askedQuestionIds.removeAll()
    }

    func getExclusionList() -> [String] {
        return askedQuestionIds
    }

    // MARK: - Extra categories (#242)

    var extraCategories: [ExtraCategory] = []

    func loadExtraCategories() -> [ExtraCategory] {
        extraCategories
    }

    func saveExtraCategories(_ categories: [ExtraCategory]) {
        extraCategories = categories
    }

    // MARK: - Family mode (#236)

    var familySettings = FamilySettings()

    func loadFamilySettings() -> FamilySettings {
        familySettings
    }

    func saveFamilySettings(_ settings: FamilySettings) {
        familySettings = settings
    }

    // MARK: - Pack progress (#200)

    func playedPackQuestionIds(packId: String) -> [String] {
        playedPackQuestions[packId] ?? []
    }

    func markPackQuestionPlayed(_ questionId: String, packId: String) {
        guard !playedPackQuestionIds(packId: packId).contains(questionId) else { return }
        playedPackQuestions[packId, default: []].append(questionId)
    }

    func clearPackProgress(packId: String) {
        playedPackQuestions[packId] = nil
    }

    // MARK: - Quiz Stats

    var stats = QuizStats.empty

    func loadStats() -> QuizStats {
        stats
    }

    func saveStats(_ stats: QuizStats) {
        self.stats = stats
    }

    // MARK: - Contextual sign-in prompt (#58 §9)

    var signInPromptShownCount: Int = 0

    func incrementSignInPromptShownCount() {
        signInPromptShownCount += 1
    }

    // MARK: - Voice allowance notice

    var voiceLimitNoticeMonth: String?

    func setVoiceLimitNoticeMonth(_ resetsAt: String) {
        voiceLimitNoticeMonth = resetsAt
    }

    var plusVoiceWarningMonth: String?

    func setPlusVoiceWarningMonth(_ resetsAt: String) {
        plusVoiceWarningMonth = resetsAt
    }

    // MARK: - No-answer offer (#243.4)

    var noAnswerOfferHeardCount: Int = 0

    func incrementNoAnswerOfferHeardCount() {
        noAnswerOfferHeardCount += 1
    }

    var homeTilesTouched = false

    func markHomeTilesTouched() {
        homeTilesTouched = true
    }
}

extension MockPersistenceStore {
    /// A store whose Home tiles were already touched: the tiles' attention
    /// breath never stops, so a pixel snapshot of Home would catch it mid-way.
    static func stillHome() -> MockPersistenceStore {
        let store = MockPersistenceStore()
        store.homeTilesTouched = true
        return store
    }
}
#endif
