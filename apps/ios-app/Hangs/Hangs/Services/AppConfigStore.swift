//
//  AppConfigStore.swift
//  Hangs
//
//  Server-side switches for shipped builds (#193 task 193.9 — beta hardening):
//  a forced update below a minimum version, pausing custom-pack orders, and a
//  short notice on Home, all changed with a backend env update instead of an
//  app release. #214 adds an optional update nudge on Home and a full-screen
//  maintenance message.
//
//  Fails open by design: until a fetch succeeds the app runs on the config it
//  fetched last time (kept on the phone, remote config 2026-11-26), else on
//  `RemoteAppConfig.permissive`, and a failed fetch keeps whatever was last
//  known. This endpoint must never be the reason someone cannot play.
//

import Combine
import Foundation
import os
import StoreKit

@MainActor
final class AppConfigStore: ObservableObject {
    typealias Fetch = () async throws -> RemoteAppConfig
    /// #236: the App Store country (alpha-3, "USA"); nil when StoreKit cannot tell.
    typealias StorefrontLookup = () async -> String?

    @Published private(set) var config: RemoteAppConfig = .permissive
    @Published private var dismissedNotice: String?
    @Published private var dismissedRecommendedVersion: String?
    /// #236: read only while the server hides family mode somewhere.
    @Published private var storefrontCountry: String?

    private static let dismissedNoticeKey = "dismissedAppNotice"
    private static let dismissedRecommendedVersionKey = "dismissedRecommendedVersion"
    private static let lastConfigKey = "lastAppConfig"

    /// What the paywall names while no server has sent the Plus allowance.
    static let defaultPlusMonthlyQuestions = 1000
    /// #256 voice-only limit: the Trubbo Plus voice answers a month the
    /// paywall names. `/app-config` does not send this number; it is the
    /// server's `PLUS_MONTHLY_VOICE_LIMIT` default.
    static let plusMonthlyVoiceAnswers = 1000

    private let fetch: Fetch
    private let storefront: StorefrontLookup
    private let defaults: UserDefaults
    /// Off for UI tests and seeded debug launches, whose fake configs must
    /// not outlive the run.
    private let remembersConfig: Bool
    private let appVersion: String
    private let interfaceLanguage: () -> String
    private var languageCode: String { interfaceLanguage() }

    /// The channel decides which minimum applies and where "update" leads.
    let isTestFlight: Bool
    private let isAppStoreBuild: Bool
    /// #236: the build announces itself as TestFlight to the server
    /// (`X-Build-Channel`, a TestFlight install or a development build): the
    /// same test the server makes for family mode.
    private let sendsTestFlightChannel: Bool

    var updateRequired: Bool {
        let minimum = isTestFlight ? config.minVersionTestflight : config.minVersionAppStore
        guard let minimum else { return false }
        return AppVersion.isOlder(appVersion, than: minimum)
    }

    /// #214: a newer version is recommended and the player has not dismissed
    /// the card for that version. Never alongside the forced update.
    var updateRecommended: Bool {
        guard !updateRequired, let recommended = recommendedVersion else { return false }
        return recommended != dismissedRecommendedVersion && AppVersion.isOlder(appVersion, than: recommended)
    }

    /// #214: the full-screen maintenance message is up. The forced update wins,
    /// it is the only way out for a build the server no longer supports.
    var maintenance: Bool { config.maintenanceEnabled && !updateRequired }

    /// The server's maintenance text in the UI language; nil = default copy.
    var maintenanceMessage: String? { config.maintenanceMessage?.text(for: languageCode) }

    var ordersEnabled: Bool { config.ordersEnabled }

    var plusMonthlyQuestions: Int { config.plusMonthlyQuestions ?? Self.defaultPlusMonthlyQuestions }

    /// #212: the Together button on Home. #217: in the App Store build it also
    /// needs its own switch, so the feature can stay hidden from the public
    /// until the founder and close friends have tested it.
    var multiplayerEnabled: Bool { config.multiplayerEnabled && !multiplayerHiddenByChannel }

    /// #217: this is the App Store build and Together is not switched on for
    /// it. Join links are dropped too, so a link cannot open the hidden feature.
    var multiplayerHiddenByChannel: Bool { isAppStoreBuild && !config.multiplayerEnabledAppStore }

    /// #204.9: the voice-settings experiment, read when a quiz round starts.
    var voiceExperiment: VoiceExperimentConfig? { config.voiceExperiment }

    /// #232: share a quiz by link; every surface of it hides while off.
    var sharedQuizEnabled: Bool { config.sharedQuizEnabled }

    /// #242: the free rotating extra categories may show on Home.
    var extraCategoriesEnabled: Bool { config.extraCategoriesEnabled }

    /// #236: family mode „S deťmi“ may show on Home: on for this build's
    /// channel (the server's own test, `family/rounds.py` family_mode_on) and
    /// not hidden in this App Store country. With a country list set and the
    /// country not known yet, it stays hidden: the list is the legal lever.
    /// The topics list is the last gate: no topics, no mode.
    var familyModeEnabled: Bool {
        guard config.familyModeEnabled,
              sendsTestFlightChannel || config.familyModeEnabledAppStore
        else { return false }
        let hidden = config.familyModeHiddenStorefronts
        guard !hidden.isEmpty else { return true }
        guard let storefrontCountry else { return false }
        return !hidden.contains { $0.uppercased() == storefrontCountry.uppercased() }
    }

    /// The notice to show on Home, nil once the player dismissed this text.
    /// A new text from the server shows again.
    var notice: String? {
        guard let text = config.notice?.text(for: languageCode), text != dismissedNotice else { return nil }
        return text
    }

    init(
        fetch: @escaping Fetch = AppConfigStore.liveFetch,
        defaults: UserDefaults = .standard,
        appVersion: String = AppVersion.current,
        isTestFlight: Bool = BuildChannel.isTestFlight(),
        isAppStoreBuild: Bool = BuildChannel.isAppStoreBuild,
        sendsTestFlightChannel: Bool = BuildChannel.debugSurfacesEnabled(),
        storefront: @escaping StorefrontLookup = AppConfigStore.liveStorefront,
        remembersConfig: Bool = AppConfigStore.remembersConfigByDefault,
        languageCode: @autoclosure @escaping () -> String = InterfaceLanguage.code
    ) {
        self.fetch = fetch
        self.remembersConfig = remembersConfig
        self.storefront = storefront
        self.sendsTestFlightChannel = sendsTestFlightChannel
        self.defaults = defaults
        self.appVersion = appVersion
        self.isTestFlight = isTestFlight
        self.isAppStoreBuild = isAppStoreBuild
        interfaceLanguage = languageCode
        #if DEBUG
            // UI tests run on a long-lived simulator: a notice dismissed in one
            // run must not hide it from the next.
            if UITestSupport.isUITesting {
                defaults.removeObject(forKey: Self.dismissedNoticeKey)
                defaults.removeObject(forKey: Self.dismissedRecommendedVersionKey)
            }
        #endif
        dismissedNotice = defaults.string(forKey: Self.dismissedNoticeKey)
        dismissedRecommendedVersion = defaults.string(forKey: Self.dismissedRecommendedVersionKey)
        if remembersConfig, let remembered = Self.remembered(in: defaults) {
            config = remembered
        }
    }

    /// The last config the server sent, so a launch without signal (tunnel,
    /// flight) shows the switched-on features instead of hiding them until
    /// the fetch lands. Maintenance is never restored: an old maintenance
    /// flag must not block a player the server would let in.
    private static func remembered(in defaults: UserDefaults) -> RemoteAppConfig? {
        guard let data = defaults.data(forKey: lastConfigKey),
              let config = try? JSONDecoder().decode(RemoteAppConfig.self, from: data)
        else { return nil }
        return config.withoutMaintenance
    }

    private func remember(_ config: RemoteAppConfig) {
        guard remembersConfig else { return }
        // A config that cannot be encoded is simply not remembered: the next
        // launch falls back to the defaults, exactly the behaviour before.
        guard let data = try? JSONEncoder().encode(config) else { return }
        defaults.set(data, forKey: Self.lastConfigKey)
    }

    static var remembersConfigByDefault: Bool {
        #if DEBUG
            // Unit tests opt in per store: a config one test fetched must not
            // reach the next test's AppState through `.standard`.
            if UITestSupport.isUITesting
                || ProcessInfo.processInfo.environment["XCTestConfigurationFilePath"] != nil
                || debugSeed(arguments: CommandLine.arguments) != nil
            {
                return false
            }
        #endif
        return true
    }

    /// Best-effort fetch at launch and on every return to the foreground.
    func refresh() async {
        do {
            let fetched = try await fetch()
            config = fetched
            remember(fetched)
        } catch {
            Logger.network.info("app-config fetch skipped: \(error.localizedDescription, privacy: .public)")
        }
        // #236: StoreKit is asked only when a country list needs the answer.
        if !config.familyModeHiddenStorefronts.isEmpty, storefrontCountry == nil {
            storefrontCountry = await storefront()
        }
    }

    /// #214: while the maintenance screen is up, check the server again every
    /// `interval` so the app continues on its own (the player may be driving
    /// and cannot tap). Returns once maintenance is off or the caller cancels.
    func recheckUntilMaintenanceEnds(every interval: Duration = .seconds(30)) async {
        while maintenance, !Task.isCancelled {
            try? await Task.sleep(for: interval)
            guard !Task.isCancelled else { return }
            await refresh()
        }
    }

    func dismissNotice() {
        guard let text = config.notice?.text(for: languageCode) else { return }
        dismissedNotice = text
        defaults.set(text, forKey: Self.dismissedNoticeKey)
    }

    /// Hides the update card until the server recommends a newer version.
    func dismissUpdate() {
        guard let recommended = recommendedVersion else { return }
        dismissedRecommendedVersion = recommended
        defaults.set(recommended, forKey: Self.dismissedRecommendedVersionKey)
    }

    private var recommendedVersion: String? {
        isTestFlight ? config.recommendedVersionTestflight : config.recommendedVersionAppStore
    }

    static func liveStorefront() async -> String? {
        await Storefront.current?.countryCode
    }

    /// Short timeout: this runs at launch and must never hold anything up.
    static func liveFetch() async throws -> RemoteAppConfig {
        #if DEBUG
            if let seeded = debugSeed(arguments: CommandLine.arguments) { return seeded }
            if UITestSupport.isUITesting { return .permissive }
        #endif
        guard let url = URL(string: Config.apiBaseURLWithVersion + "/app-config") else {
            throw URLError(.badURL)
        }
        var request = URLRequest(url: url)
        request.timeoutInterval = 5
        let (data, response) = try await URLSession.shared.data(for: request)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else {
            throw URLError(.badServerResponse)
        }
        return try JSONDecoder().decode(RemoteAppConfig.self, from: data)
    }

    #if DEBUG
        /// Launch arguments that show each state on the simulator without a
        /// backend: `--app-config-update-required`, `--app-config-orders-off`,
        /// `--app-config-notice`, `--app-config-update-recommended`,
        /// `--app-config-maintenance` (#214), `--app-config-multiplayer` (#212),
        /// `--app-config-family` (#236), `--app-config-extra-categories` (#242); any `--ui-test-daily-*` flag
        /// turns the #205 daily challenge on.
        static func debugSeed(arguments: [String]) -> RemoteAppConfig? {
            let update = arguments.contains("--app-config-update-required")
            let ordersOff = arguments.contains("--app-config-orders-off")
            let notice = arguments.contains("--app-config-notice")
            let recommended = arguments.contains("--app-config-update-recommended")
            let maintenance = arguments.contains("--app-config-maintenance")
            let daily = DailyChallengeFixtures.isActive(arguments)
            let multiplayer = arguments.contains("--app-config-multiplayer")
            let sharedQuiz = arguments.contains("--app-config-shared-quiz")
            let family = arguments.contains("--app-config-family")
            let extraCategories = arguments.contains("--app-config-extra-categories")
            guard update || ordersOff || notice || recommended || maintenance || daily || multiplayer || sharedQuiz || family || extraCategories else { return nil }
            return RemoteAppConfig(
                minVersionAppStore: update ? "999" : nil,
                minVersionTestflight: update ? "999" : nil,
                ordersEnabled: !ordersOff,
                notice: notice ? RemoteAppConfig.Notice(
                    sk: "Dnes od 22:00 prebieha údržba. Kvíz môže byť krátko nedostupný.",
                    cs: "Dnes od 22:00 probíhá údržba. Kvíz může být krátce nedostupný.",
                    en: "Maintenance tonight from 22:00. Quizzes may be briefly unavailable.",
                    uk: "Сьогодні з 22:00 технічні роботи. Вікторина може бути недоступна недовго."
                ) : nil,
                dailyChallengeEnabled: daily,
                recommendedVersionAppStore: recommended ? "999" : nil,
                recommendedVersionTestflight: recommended ? "999" : nil,
                maintenanceEnabled: maintenance,
                multiplayerEnabled: multiplayer,
                sharedQuizEnabled: sharedQuiz,
                familyModeEnabled: family,
                familyModeEnabledAppStore: family,
                extraCategoriesEnabled: extraCategories
            )
        }
    #endif
}
