//
//  Theme.swift
//  Hangs
//
//  The app's one set of design tokens (#188 — unified design system;
//  #194 — "Sklo nad kartami" palette and system type).
//  Code is the source of truth: the design catalog and Pencil variables are
//  generated from this file, never the other way round.
//
//  Two layers:
//  - `Palette` — raw base values (hex). File-private: views never pick a raw hue.
//  - `Colors`, `Category`, `Shadow`, `Spacing`, `Radius`, `Fonts` — semantic tokens views use.
//
//  `Theme.Hangs` is the internal namespace (the product is Trubbo, see CONTEXT.md).
//

import SwiftUI

enum Theme {
    enum Hangs {}
}

// MARK: - Palette (base values)

/// Base values only — reference them from the semantic tokens below, never from a view.
/// #194 B1: the "Sklo nad kartami" palette (claude.ai canvas, page "Finálny smer
/// vs. beta"): a grey page, white cards, ink type, one green for "listening".
private enum Palette {
    // Neutrals — light
    static let page = "#E8EAEE"
    static let white = "#FFFFFF"
    static let ink = "#111216"
    static let slate = "#4C505C" // secondary text, 7.4:1 on the page
    static let slateFaint = "#8A8E99"

    // Neutrals — dark
    static let night = "#0F1014" // page
    static let nightCard = "#1C1D23"
    static let nightInset = "#2A2C35"
    static let paper = "#F2F3F5" // dark-mode ink
    static let fog = "#A3A7B2"
    static let fogFaint = "#6B6F7A"

    // Live (listening) — the one status hue
    static let liveDeep = "#0A6B4C"
    static let liveBright = "#5EEBC0"
    static let liveFill = "#16B386"

    // Categories (founder rounds 2–4); cobalt doubles as geography-world
    static let mandarin = "#FF6B2C"
    static let mandarinDark = "#F0662C"
    static let mint = "#3FE0AE"
    static let mintDark = "#2FC99B"
    static let rose = "#E8317F"
    static let roseDark = "#D42A72"
    static let yellow = "#FFD23F"
    static let yellowDark = "#EBBF35"
    static let violet = "#7A5CFF"
    static let violetDark = "#7052F5"
    static let lime = "#A3E635"
    static let limeDark = "#8FCB2C"
    // #242: the free rotating extra categories, apart from the seven above.
    static let sky = "#4CC9F0"
    static let skyDark = "#3DB8DE"
    static let peach = "#FFB59E"
    static let peachDark = "#F0A38B"
    static let graphite = "#3B3F4B"
    static let graphiteDark = "#4A4E5B"

    // Links and the selected choice
    static let cobalt = "#2C45F5"
    static let cobaltDark = "#3A52FF"
    static let linkBlue = "#1A2FC4"
    static let linkBlueDark = "#8C9BFF"

    // Feedback
    static let red = "#D4243B"
    static let redDark = "#FF6B7D"
    static let amber = "#B45309"
    static let amberDark = "#F59E0B"
    static let wrongDark = "#5A5E6B"

    // #198: the canvas' miss pink (text on the page / white, 6.1:1) and the
    // deeper shades the error card's stripes use.
    static let missText = "#B8235F"
    static let missTextDark = "#FF7AAE"
    static let cobaltDeep = "#23379E"
    static let mandarinDeep = "#D9531C"
}

// MARK: - Semantic tokens

extension Theme.Hangs {
    enum Colors {
        // MARK: Surfaces (light / dark)

        static let bg = Color(light: Palette.page, dark: Palette.night) // page bg
        static let bgCard = Color(light: Palette.white, dark: Palette.nightCard) // white card
        /// #174 A1: modal sheet surface. MUST stay distinct from `bg` — a sheet
        /// painted in the page colour reads as part of the screen, which is the
        /// founder's 2026-09-08 report. White on the grey page in light mode, the
        /// raised card grey in dark mode (HIG: a sheet is an elevated plane).
        static let bgSheet = Color(light: Palette.white, dark: Palette.nightCard) // sheet surface
        /// #194 B1: a well inside a card (MCQ option key, inner chips).
        static let bgInset = Color(light: Palette.page, dark: Palette.nightInset)

        // MARK: Text

        static let ink = Color(light: Palette.ink, dark: Palette.paper) // primary text
        static let muted = Color(light: Palette.slate, dark: Palette.fog) // subtext
        static let mutedFaint = Color(light: Palette.slateFaint, dark: Palette.fogFaint) // struck-through answer text
        /// White text on a saturated fill that stays saturated in both modes
        /// (green badge, cobalt selection, dark category cards).
        static let textOnAccent = Color.white

        // MARK: Action — #194 B1: the main action is ink, not pink. Founder

        // rule "accent only for the main action" holds; the accent is now ink
        // (light) / paper (dark), so its text flips with it.
        static let action = Color(light: Color(hex: Palette.ink).opacity(0.92), dark: Color(hex: Palette.paper))
        static let textOnAction = Color(light: Palette.white, dark: Palette.ink)
        /// Text in the action role on a page or card (links like "Upgrade").
        static let actionText = ink
        static let actionSoft = ink.opacity(0.06)

        // MARK: Selection and links

        /// The chosen option (paywall plan, selected MCQ answer) — cobalt with white text.
        static let accentPrimary = Color(light: Palette.cobalt, dark: Palette.cobaltDark)
        static let accentPrimarySoft = Color(light: Palette.cobalt, dark: Palette.cobaltDark).opacity(0.12)
        /// Secondary accent: links, row values, "paused". Dark link blue in light
        /// mode keeps 17pt text above WCAG AA on white and on the page.
        static let blue = Color(light: Palette.linkBlue, dark: Palette.linkBlueDark)
        static let blueText = blue
        /// #198: pack credits on the plan meter, beside the cobalt free share.
        static let credits = Color(light: Palette.mint, dark: Palette.mintDark)

        // MARK: Live — listening, reading, thinking (#194 B1, was teal)

        /// Text and icons in the live state: 6.4:1 on the light page, 11:1 dark.
        static let live = Color(light: Palette.liveDeep, dark: Palette.liveBright)
        /// Dots, glows and progress fills in the live state (non-text).
        static let liveAccent = Color(hex: Palette.liveFill)
        static let liveSoft = Color(hex: Palette.liveFill).opacity(0.12)

        // MARK: Listening for an answer — #198 (canvas Bg-Question): the open

        // mic is pink, so it never reads as the green "listening for commands".
        /// Border and wash of the answer bar.
        static let listen = Color(light: Palette.rose, dark: Palette.roseDark)
        /// The Stop button's fill under white text: the deeper rose in both
        /// modes keeps white text at 4.8:1 (#E8317F would be 4.0:1).
        static let listenStrong = Color(hex: Palette.roseDark)
        /// Pink text and glyphs on the page or the bar's wash (6.1:1 / 7:1).
        static let listenText = Color(light: Palette.missText, dark: Palette.missTextDark)

        // MARK: Rows and groups (#188 G12). One colour per role on every

        // screen; the action colour stays reserved for the main action.
        /// Caps label above a group of rows (Settings, Home, sheets).
        static let sectionLabel = muted
        /// The current value of a row (language, difficulty, plan). #194 C8:
        /// secondary text, as in iOS Settings (canvas Bg-Settings) — blue read
        /// as a link on every row.
        static let rowValue = muted

        // MARK: Feedback

        static let greenCheck = Color(hex: Palette.liveFill) // correct fill (white glyph)
        static let greenCorrect = live // correct text/icon on a surface
        static let successText = live
        /// #194 B1: a wrong answer reads neutral (canvas: no red verdicts) —
        /// a dark fill that keeps a white glyph readable in both modes.
        static let wrong = Color(light: Palette.ink, dark: Palette.wrongDark)
        /// #198 (canvas Bg-Complete / Bg-Recap): a miss in a round summary —
        /// pink text, and its soft wash behind a glyph.
        static let missText = Color(light: Palette.missText, dark: Palette.missTextDark)
        static let missSoft = Color(hex: Palette.missText).opacity(0.14)
        /// #198 (canvas Bg-Recap): the correct wash behind a glyph.
        static let correctSoft = Color(hex: Palette.liveFill).opacity(0.16)
        static let error = Color(light: Palette.red, dark: Palette.redDark) // failures, not wrong answers
        static let warning = Color(light: Palette.amber, dark: Palette.amberDark)

        // MARK: Borders. Hairline outlines replace drop shadows (#194 B1).

        static let hairline = Color( // border-subtle
            light: Color(hex: Palette.ink).opacity(0.06),
            dark: Color(hex: Palette.white).opacity(0.08)
        )
        static let subtleBorder = Color( // border-standard
            light: Color(hex: Palette.ink).opacity(0.10),
            dark: Color(hex: Palette.white).opacity(0.14)
        )
        static let mutedBorder = ink.opacity(0.10) // derived, auto-adapts
        /// Unfilled segment of a progress track.
        static let track = ink.opacity(0.14)

        // MARK: Soft washes, translucent fills that read in both appearances

        static let greenSoft = liveSoft
        static let errorSoft = error.opacity(0.15)
        /// neutral-soft — the "no verdict either way" wash (skipped result
        /// band, neutral chips). Derived from ink so it adapts per mode.
        static let neutralSoft = ink.opacity(0.055)
    }

    /// #257.1 (founder 2026-12-08): the soft colour blends under the word of a
    /// voice button. Four colours per hue, drawn as blurred blobs inside the
    /// button only. The flash colour is the mint of a recognised command.
    enum VoiceOrb {
        static let green = [Palette.liveFill, Palette.mint, Palette.liveFill, Palette.cobalt].map { Color(hex: $0) }
        static let blue = [Palette.cobalt, "#5C7CFF", Palette.cobalt, Palette.mint].map { Color(hex: $0) }
        static let violet = [Palette.violet, "#A08CFF", Palette.violet, Palette.cobalt].map { Color(hex: $0) }
        /// Pink stays for recording the answer (visual-style rule 9).
        static let pink = ["#F0236F", "#FF4F94", "#D4005F", "#C23CE0"].map { Color(hex: $0) }
        static let recognized = Color(hex: Palette.mint)
        /// Word on the mint flash: fixed ink in both modes, mint is light in both.
        static let onRecognized = Color(hex: Palette.ink)
    }

    /// #213.5: the recap story's slides (canvas "Lišta a Profil", section 3).
    /// Light values in both modes: the last slide is shared as an image and
    /// reads the same on anyone's phone.
    enum Recap {
        private static let ink = Color(hex: Palette.ink)
        private static let white = Color(hex: Palette.white)

        static let intro = Category.Style(fill: ink, text: white)
        static let finale = Category.Style(fill: Color(hex: Palette.lime), text: ink)
        /// The card slides in between take these in turn.
        static let cards: [Category.Style] = [
            Category.Style(fill: Color(hex: Palette.cobalt), text: white),
            Category.Style(fill: Color(hex: Palette.yellow), text: ink),
            Category.Style(fill: Color(hex: Palette.mandarin), text: ink),
            Category.Style(fill: Color(hex: Palette.mint), text: ink),
            Category.Style(fill: Color(hex: Palette.violet), text: white),
            Category.Style(fill: Color(hex: Palette.rose), text: ink),
        ]
    }

    /// #249.6: the daily share card (link preview picture). Fixed in both
    /// modes: it is read in a chat on someone else's phone.
    enum ShareCard {
        static let background = Color(hex: Palette.cobalt)
        static let right = Color(hex: Palette.mint)
        static let wrong = Color(hex: Palette.mandarin)
        static let hook = Color(hex: Palette.yellow)
        static let glyph = Color(hex: Palette.ink)
        static let text = Color(hex: Palette.white)
    }

    /// #194 B1: category colours (founder rounds 2–4). Each card carries its
    /// category's fill with the text colour measured for it; dark mode takes
    /// slightly deeper fills so white text keeps its contrast.
    enum Category {
        struct Style {
            let fill: Color
            let text: Color
        }

        private static let inkText = Color(hex: Palette.ink)

        /// The category chip and plates on a card: ink on white in both modes,
        /// readable on every category fill.
        static let chipFill = Color(hex: Palette.white)
        static let chipText = inkText
        /// #267: a small action printed on a card (Play sound): white on ink in
        /// both modes.
        static let actionFill = inkText
        static let actionText = Color(hex: Palette.white)

        static func style(for id: String?) -> Style {
            switch id {
            case "geography-world": return Style(fill: Color(light: Palette.cobalt, dark: Palette.cobaltDark), text: .white)
            case "history": return Style(fill: Color(light: Palette.mandarin, dark: Palette.mandarinDark), text: inkText)
            case "science-nature": return Style(fill: Color(light: Palette.mint, dark: Palette.mintDark), text: inkText)
            case "movies-music": return Style(fill: Color(light: Palette.rose, dark: Palette.roseDark), text: Color(light: Palette.ink, dark: Palette.white))
            case "sports": return Style(fill: Color(light: Palette.yellow, dark: Palette.yellowDark), text: inkText)
            case "food-everyday": return Style(fill: Color(light: Palette.violet, dark: Palette.violetDark), text: .white)
            case "entertainment": return Style(fill: Color(light: Palette.lime, dark: Palette.limeDark), text: inkText)
            // #198: an unknown or missing category is cobalt, never ink — a
            // black card read as "broken" (founder, 2026-10-10).
            default: return Style(fill: Color(light: Palette.cobalt, dark: Palette.cobaltDark), text: .white)
            }
        }

        /// #242: the extra categories take these in turn, by their position in
        /// the served list, so neighbours in the deck never share a colour and
        /// none looks like one of the seven.
        static func extraStyle(position: Int) -> Style {
            let palette = [
                Style(fill: Color(light: Palette.sky, dark: Palette.skyDark), text: inkText),
                Style(fill: Color(light: Palette.peach, dark: Palette.peachDark), text: inkText),
                Style(fill: Color(light: Palette.graphite, dark: Palette.graphiteDark), text: .white),
            ]
            return palette[((position % palette.count) + palette.count) % palette.count]
        }

        /// #212: a player's colour in a game together. The server deals out
        /// the category palette (`rooms/service.py` COLORS) as hex; anything
        /// else gets the cobalt fallback.
        static func player(_ hex: String?) -> Style {
            switch hex?.lowercased() {
            case "#ff6b2c": style(for: "history")
            case "#7a5cff": style(for: "food-everyday")
            case "#a3e635": style(for: "entertainment")
            case "#3fe0ae": style(for: "science-nature")
            case "#e8317f": style(for: "movies-music")
            case "#ffc53d": style(for: "sports")
            case "#16b386": Style(fill: Color(hex: Palette.liveFill), text: inkText)
            default: style(for: "geography-world")
            }
        }

        /// #198.4: a custom pack takes one colour of the category palette,
        /// picked from its id so the same pack is the same colour on every
        /// screen and every launch (no backend field). nil → the fallback.
        static func style(forPack key: String?) -> Style {
            style(for: paletteId(forPack: key))
        }

        /// The taxonomy id whose colour a pack wears; nil → the fallback.
        static func paletteId(forPack key: String?) -> String? {
            key.map { taxonomy[stableIndex(of: $0, count: taxonomy.count)] }
        }

        /// FNV-1a over the UTF-8 bytes. `hashValue` is reseeded per launch,
        /// so it cannot pick a colour that must stay put.
        static func stableIndex(of key: String, count: Int) -> Int {
            var hash: UInt32 = 2_166_136_261
            for byte in key.utf8 {
                hash = (hash ^ UInt32(byte)) &* 16_777_619
            }
            return Int(hash % UInt32(count))
        }

        /// #198 (canvas Bg-Result): the card of a correct answer, whatever its category.
        static var correct: Style { style(for: correctId) }
        static let correctId = "science-nature"
        /// #198 round 2 (founder 2026-10-10): a card that is not a right answer
        /// is never mint, or a science miss would read as a hit. Such a card
        /// takes the canvas' miss colour instead (Bg-Wrong / R-Wrong / Dk-Wrong:
        /// yellow with ink text). Every other category keeps its own colour.
        static var notCorrect: Style { style(for: "sports") }

        /// #198 (canvas Bg-Offline): the error card — cobalt when offline,
        /// mandarin for anything else — with its deeper stripe shade.
        static let errorOffline = Style(fill: Color(hex: Palette.cobalt), text: .white)
        static let errorOfflineStripe = Color(hex: Palette.cobaltDeep)
        static let errorOther = Style(fill: Color(hex: Palette.mandarin), text: inkText)
        static let errorOtherStripe = Color(hex: Palette.mandarinDeep)

        /// Ids in display order — the multi-colour "all categories" strip.
        static let taxonomy = ["geography-world", "history", "science-nature", "movies-music", "sports", "food-everyday", "entertainment"]
    }

    enum Shadow {
        /// Hairline-plus-lift: the canvas `--shadow-border`; cards are outlined, not floated.
        static let card = ShadowSpec(color: Color(hex: Palette.ink).opacity(0.06), radius: 2, y: 1)
        /// Canvas `--shadow-raised`: the one lifted element (main action, deck card).
        static let cta = ShadowSpec(color: Color(hex: Palette.ink).opacity(0.18), radius: 16, y: 8)
        static let raised = cta
    }

    struct ShadowSpec {
        let color: Color
        let radius: CGFloat
        let y: CGFloat
    }

    enum Spacing {
        static let xxs: CGFloat = 4
        static let xs: CGFloat = 8
        static let sm: CGFloat = 12
        static let md: CGFloat = 16
        static let lg: CGFloat = 20
        static let xl: CGFloat = 24
        static let xxl: CGFloat = 32
    }

    /// Concentric corners (#194 B1): a 16pt inset inside a 24pt card leaves 8 + 16.
    enum Radius {
        static let card: CGFloat = 24
        static let cardInner: CGFloat = 16
        /// Question and result cards.
        static let deck: CGFloat = 32
        static let cta: CGFloat = 28
        static let ctaSmall: CGFloat = 24
        static let chip: CGFloat = 14
        static let navRound: CGFloat = 22
    }
}

// MARK: - Fonts

extension Theme.Hangs {
    /// #194: two families. Controls (buttons, labels, captions, overlines,
    /// chips) are SF via iOS text styles, so every label follows Dynamic Type —
    /// `Font.system(size:)` would freeze it. Content (`display`, `content`) is
    /// Rethink Sans on the canvas scale 22 / 28 / 40 / 52.
    enum Fonts {
        /// #194 (founder 2026-10-09): content type — question text, answers,
        /// verdicts, scores — is Rethink Sans; controls stay SF (`body`, `mono`).
        /// Static instances of the OFL variable font (600/700/800), bundled in
        /// `Fonts/`. `relativeTo:` keeps every size on Dynamic Type, heroes
        /// included; they stay one line and scale down to fit.
        static func display(_ size: CGFloat) -> Font {
            switch size {
            case ..<25: return content(22, weight: .bold, relativeTo: .title2)
            case ..<32: return content(28, weight: .bold, relativeTo: .title)
            case ..<48: return content(40, weight: .bold, relativeTo: .largeTitle)
            default: return content(52, weight: .bold, relativeTo: .largeTitle)
            }
        }

        /// Rethink Sans at a body size (MCQ options, recap answers).
        static func content(_ size: CGFloat, weight: Font.Weight = .semibold) -> Font {
            content(size, weight: weight, relativeTo: textStyle(for: size))
        }

        private static func content(_ size: CGFloat, weight: Font.Weight, relativeTo style: Font.TextStyle) -> Font {
            .custom(contentFaceName(for: weight, language: InterfaceLanguage.code), size: size, relativeTo: style)
        }

        /// The "trubbo" wordmark is a logo: Rethink Sans in every language.
        static func wordmark(_ size: CGFloat) -> Font {
            .custom(RethinkSans.name(for: .heavy), size: size, relativeTo: textStyle(for: size))
        }

        /// #231 (founder 2026-11-17): Rethink Sans has no Cyrillic, so a
        /// Ukrainian interface sets its content in Manrope (same weights), the
        /// whole text, so Cyrillic, Latin and digits never mix two faces. Every
        /// other language keeps Rethink Sans. Read when a view body runs, like
        /// code-built text in the interface language (`InterfaceLanguage`).
        nonisolated static func contentFaceName(for weight: Font.Weight, language: String) -> String {
            language == "uk" ? Manrope.name(for: weight) : RethinkSans.name(for: weight)
        }

        /// Manrope (OFL, Google Fonts) static 600/700/800 cuts for Ukrainian.
        nonisolated enum Manrope {
            static let all = ["Manrope-SemiBold", "Manrope-Bold", "Manrope-ExtraBold"]

            static func name(for weight: Font.Weight) -> String {
                switch weight {
                case .heavy, .black: return "Manrope-ExtraBold"
                case .bold: return "Manrope-Bold"
                default: return "Manrope-SemiBold"
                }
            }
        }

        /// PostScript names of the bundled cuts; any weight maps to the nearest.
        nonisolated enum RethinkSans {
            static let all = ["RethinkSans-SemiBold", "RethinkSans-Bold", "RethinkSans-ExtraBold"]

            static func name(for weight: Font.Weight) -> String {
                switch weight {
                case .heavy, .black: return "RethinkSans-ExtraBold"
                case .bold: return "RethinkSans-Bold"
                default: return "RethinkSans-SemiBold"
                }
            }
        }

        static func body(_ size: CGFloat, weight: Font.Weight = .regular) -> Font {
            .system(textStyle(for: size), weight: weight)
        }

        /// Former mono labels: caps captions and counters. Semibold system with
        /// tabular digits so "03 / 10" does not jitter.
        static func mono(_ size: CGFloat, weight: Font.Weight = .regular) -> Font {
            .system(textStyle(for: size), weight: weight == .regular ? .regular : .semibold).monospacedDigit()
        }

        /// Nearest iOS text style by its default point size.
        static func textStyle(for size: CGFloat) -> Font.TextStyle {
            switch size {
            case ..<11.5: return .caption2 // 11
            case ..<12.5: return .caption // 12
            case ..<14: return .footnote // 13
            case ..<15.5: return .subheadline // 15
            case ..<16.5: return .callout // 16
            case ..<18.5: return .body // 17
            case ..<21: return .title3 // 20
            case ..<25: return .title2 // 22
            case ..<31: return .title // 28
            default: return .largeTitle // 34
            }
        }
    }
}

extension Font {
    /// Display — large hero text, screen titles, score numbers.
    static func hangsDisplay(_ size: CGFloat, weight _: Font.Weight = .black) -> Font {
        Theme.Hangs.Fonts.display(size)
    }

    /// Caps label / counter — "GEOGRAPHY", "03 / 10".
    static func hangsMono(_ size: CGFloat, weight: Font.Weight = .medium) -> Font {
        Theme.Hangs.Fonts.mono(size, weight: weight)
    }

    /// Body / button copy — "Start Quiz", settings rows, descriptions.
    static func hangsBody(_ size: CGFloat, weight: Font.Weight = .regular) -> Font {
        Theme.Hangs.Fonts.body(size, weight: weight)
    }

    // Presets.
    static var hangsBlock: Font { .hangsDisplay(80) }
    static var hangsDisplayLG: Font { .hangsDisplay(72) }
    static var hangsDisplayMD: Font { .hangsDisplay(62) }
    static var hangsDisplaySM: Font { .hangsDisplay(40) }
    static var hangsQuestion: Font { .hangsDisplay(26) }
    static var hangsNumber: Font { .hangsDisplay(44) }
    static var hangsNumberLG: Font { .hangsDisplay(80) }
    static var hangsSubHero: Font { .hangsDisplay(22) }
    static var hangsMonoLabel: Font { .hangsMono(13, weight: .semibold) }
    static var hangsMonoMini: Font { .hangsMono(11, weight: .semibold) }
    static var hangsMonoValue: Font { .hangsMono(15, weight: .medium) }
    static var hangsBrand: Font { .hangsBody(17, weight: .semibold) }
    static var hangsButton: Font { .hangsBody(17, weight: .semibold) }
    static var hangsBody: Font { .hangsBody(15) }
    // #194 B1 — canvas type scale (caption 13 · body 17 · heading 22 · title 28 · display 40).
    static var hangsOverline: Font { .hangsMono(13, weight: .semibold) }
    static var hangsTitle: Font { .hangsDisplay(28) }
    // #194 C — the rest of the canvas scale for the app screens.
    static var hangsCaption: Font { .hangsBody(13) }
    static var hangsBodyLG: Font { .hangsBody(17) }
    static var hangsLabel: Font { .hangsBody(17, weight: .semibold) }
    static var hangsHeading: Font { .hangsDisplay(22) }
    // #194 — content at body size (Rethink Sans) and the "trubbo" wordmark.
    static var hangsContent: Font { Theme.Hangs.Fonts.content(17) }
    /// Long answers in the one-column MCQ list.
    static var hangsContentCompact: Font { Theme.Hangs.Fonts.content(16) }
    static var hangsWordmark: Font { Theme.Hangs.Fonts.wordmark(28) }
}

// MARK: - View helpers

extension View {
    /// Apply a HangsShadow spec as a SwiftUI shadow.
    func hangsShadow(_ spec: Theme.Hangs.ShadowSpec) -> some View {
        shadow(color: spec.color, radius: spec.radius, x: 0, y: spec.y)
    }
}
