//
//  VoiceExplanationPage.swift
//  HangsUITests
//
//  Page Object for the explanation shown when Voice is turned on at Home
//  (#257.4), and the line under the tiles that follows it.
//

import XCTest

struct VoiceExplanationPage {
    let app: XCUIApplication

    var root: XCUIElement { app.descendants(matching: .any)["voiceExplanation.root"] }
    var continueButton: XCUIElement { app.buttons["voiceExplanation.continue"] }
    var notNowButton: XCUIElement { app.buttons["voiceExplanation.notNow"] }
    /// The calm line under the tiles after Voice stayed off.
    var notice: XCUIElement { app.staticTexts["home.voice.notice"] }
    var openSettings: XCUIElement { app.buttons["home.voice.openSettings"] }
    /// The AI services note under Start (a new player's consent, #257.6).
    var aiDisclosure: XCUIElement { app.staticTexts["home.aiDisclosure"] }
}
