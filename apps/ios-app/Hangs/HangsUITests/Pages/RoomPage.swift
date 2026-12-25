//
//  RoomPage.swift
//  HangsUITests
//
//  Page Object for a game together (#212): start, lobby, question, reveal
//  and the final ranking; the host's rules (#213.8).
//

import XCTest

struct RoomPage {
    let app: XCUIApplication

    /// #257.8: Home's Multiplayer button beside Start (the Together tab is gone).
    var togetherButton: XCUIElement { app.buttons["home.multiplayer"] }
    var hostButton: XCUIElement { app.buttons["room.host"] }
    var nameField: XCUIElement { app.textFields["room.name.field"] }
    var nameSave: XCUIElement { app.buttons["room.name.save"] }
    var qrCode: XCUIElement { app.images["room.qr"] }
    var startButton: XCUIElement { app.buttons["room.start"] }
    var renameCard: XCUIElement { app.buttons["room.lobby.rename"] }
    var questionText: XCUIElement { app.descendants(matching: .any)["question.text"] }
    /// #249.5: a typed-answer question shows solo's Answer (voice) and Type;
    /// the field appears once Type is tapped.
    var typeButton: XCUIElement { app.buttons["room.answer.type"] }
    var answerField: XCUIElement { app.textFields["room.answer.field"] }
    var sendButton: XCUIElement { app.buttons["room.answer.send"] }
    /// The reveal's "Correct: n/m" line: on every reveal, A–D and typed (#224.4).
    var revealAnswer: XCUIElement { app.descendants(matching: .any)["room.reveal.count"] }
    var waitingForHost: XCUIElement { app.descendants(matching: .any)["room.waitingForHost"] }
    var nextButton: XCUIElement { app.buttons["room.next"] }
    var winner: XCUIElement { app.descendants(matching: .any)["room.final.winner"] }
    var awayNote: XCUIElement { app.descendants(matching: .any)["room.final.away"] }
    var doneButton: XCUIElement { app.buttons["room.done"] }
    /// #240.9: the host's "Play again", the ranking picture and the awards.
    var playAgainButton: XCUIElement { app.buttons["room.playAgain"] }
    var shareButton: XCUIElement { app.buttons["room.final.share"] }
    func award(_ kind: String) -> XCUIElement { app.descendants(matching: .any)["room.final.award.\(kind)"] }
    /// #224: the lobby's one-line rules row; it opens the rules sheet.
    var lobbyRules: XCUIElement { app.buttons["room.lobby.rules"] }
    var rulesReveal: XCUIElement { app.buttons["room.rules.sheet.reveal"] }
    var rulesTime: XCUIElement { app.segmentedControls["room.rules.sheet.time"] }
    var rulesReadsAloud: XCUIElement { app.descendants(matching: .any)["room.rules.sheet.readsAloud"] }
    var rulesDone: XCUIElement { app.buttons["room.rules.done"] }
    var guestRules: XCUIElement { app.descendants(matching: .any)["room.rules.guest"] }
    var rulesOpen: XCUIElement { app.buttons["room.rules.open"] }
    /// #255: the ⋯ in the game bar (host and guests).
    var moreMenu: XCUIElement { app.buttons["room.moreMenu"] }
    /// #256.6a: the lobby's "What we play" row, the picker's "Custom topic for
    /// this group" row, and the order sheet it opens (the Settings entry's ids).
    var contentRow: XCUIElement { app.buttons["room.lobby.content"] }
    var createPackRow: XCUIElement { app.buttons["room.content.createPack"] }
    var contentCancel: XCUIElement { app.buttons["room.content.cancel"] }
    var orderPrompt: XCUIElement { app.descendants(matching: .any)["orderPack.prompt"] }
    var orderClose: XCUIElement { app.buttons["orderPack.close"] }
    /// #256.6b: the game waits for the next question of a pack still being made.
    var awaitingQuestion: XCUIElement { app.descendants(matching: .any)["room.awaitingQuestion"] }
    /// ✕ in the top bar: a guest leaves, a host ends the game.
    var closeButton: XCUIElement { app.buttons["room.close"] }
    /// #235.5: "Connection is slow…" after a few failed polls in a row.
    var connectionBanner: XCUIElement { app.descendants(matching: .any)["room.connection"] }

    func revealOption(_ mode: String) -> XCUIElement {
        app.buttons["room.rules.sheet.reveal.\(mode)"]
    }

    /// A segment of the sheet's answer time picker (segments carry no identifier).
    func timeOption(_ seconds: Int) -> XCUIElement {
        rulesTime.buttons["\(seconds) s"] // a11y-id: segment label, UI pinned to English
    }

    /// What a rules row shows: its label and value as VoiceOver reads them.
    func spoken(_ element: XCUIElement) -> String {
        "\(element.label) \(element.value as? String ?? "")"
    }

    func player(_ id: String) -> XCUIElement {
        app.descendants(matching: .any)["room.player.\(id)"]
    }

    func nearbyGame(_ roomId: String) -> XCUIElement {
        app.buttons["room.nearby.\(roomId)"]
    }

    func option(_ key: String) -> XCUIElement {
        app.buttons["mcq.option.\(key)"]
    }

    func typeAnswer(_ text: String) {
        if !answerField.exists { typeButton.waitAndTap() }
        XCTAssertTrue(answerField.waitForExistence(timeout: 5), "the typed field did not open")
        answerField.waitAndTap()
        answerField.typeText(text)
        sendButton.waitAndTap()
    }

    /// No account in UI tests: after "Host a game" the host is asked for a name
    /// once. Wait for either the name field or the lobby (10 s), so a slow
    /// runner never skips the name step silently.
    func enterHostNameIfAsked(scenario: String) {
        let nameField = nameField
        let lobbyRules = lobbyRules
        let landed = XCTNSPredicateExpectation(
            predicate: NSPredicate { _, _ in nameField.exists || lobbyRules.exists },
            object: nil
        )
        XCTAssertEqual(
            XCTWaiter.wait(for: [landed], timeout: 10), .completed,
            "\(scenario): neither the name field nor the host lobby showed after Host a game"
        )
        guard nameField.exists else { return }
        nameField.waitAndTap()
        nameField.typeText("Michal")
        nameSave.waitAndTap()
    }
}
