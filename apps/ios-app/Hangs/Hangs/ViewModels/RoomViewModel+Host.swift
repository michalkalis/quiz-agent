//
//  RoomViewModel+Host.swift
//  Hangs
//
//  #212: the host's phone runs the game: creates the room from its own
//  session, reads each question aloud, starts the answer time, moves on.
//

import Foundation
import os

extension RoomViewModel {
    static var genericMessage: String {
        String(localized: "Something went wrong. Try again.", bundle: .interface, locale: .interface, comment: "Hra spolu: an action failed, e.g. creating or answering")
    }

    static func joinMessage(for error: Error) -> String {
        switch error {
        case NetworkError.serverError(statusCode: 404, _):
            String(localized: "This game is no longer open.", bundle: .interface, locale: .interface, comment: "Hra spolu: joining failed, the game ended or the link is old")
        case NetworkError.serverError(statusCode: 409, "Everyone needs the latest app to play a pack that is still being made"):
            oldBuildMessage
        case NetworkError.serverError(statusCode: 409, _):
            String(localized: "This game is full or already over.", bundle: .interface, locale: .interface, comment: "Hra spolu: joining failed, 8 players or finished")
        default:
            genericMessage
        }
    }

    /// Why a room could not be created, in words the host can act on. Kids
    /// games are refused by a server or a guest's build that cannot run them;
    /// without a connection the host is told so rather than "went wrong".
    static func hostMessage(for error: Error, kids: Bool) -> String {
        switch error {
        case let NetworkError.serverError(statusCode, detail) where statusCode == 403 && (detail == "Family mode is not available" || (kids && detail == "HTTP 403")):
            // Session creation answers with a coded body the app cannot read ("HTTP 403"); room creation with the plain text.
            return String(localized: "Games with kids aren't available in this version of Trubbo.", bundle: .interface, locale: .interface, comment: "Hra spolu: the host tried to create a kids game, but the server has family mode off for this build")
        case NetworkError.serverError(statusCode: 409, "Everyone needs the latest app to play a pack that is still being made"):
            return kids
                ? String(localized: "This game needs the latest version of Trubbo. Update the app and try again.", bundle: .interface, locale: .interface, comment: "Hra spolu: creating a kids game failed because this app is too old for it")
                : oldBuildMessage
        case let NetworkError.serverError(_, detail) where detail == "Only a finished pack can be played together" || detail == "The pack's first questions are not ready yet":
            return contentMessage(for: error)
        case let urlError as URLError where [.notConnectedToInternet, .networkConnectionLost, .timedOut].contains(urlError.code):
            return String(localized: "No connection. Check your internet and try again.", bundle: .interface, locale: .interface, comment: "Hra spolu: the host's room could not be created because the phone is offline or the server did not answer")
        default:
            return genericMessage
        }
    }

    /// In the round-reveal mode there is nothing to look at between questions.
    static let roundModePauseSeconds = 3

    /// The host's name: the one typed before (in a game or the Profile), else
    /// the account's first name.
    var hostName: String? { names.chosenName ?? accountName }

    /// Starts hosting; without a name to show, asks for one first.
    func beginHosting() async {
        guard let name = hostName else {
            isAskingHostName = true
            return
        }
        await host(as: name)
    }

    func confirmHostName(_ name: String) async {
        guard let clean = PlayerNameStore.cleaned(name) else { return }
        isAskingHostName = false
        await rename(to: clean)
        await host(as: clean)
    }

    private func host(as name: String) async {
        stopNearbySearch()
        role = .host
        isWorking = true
        defer { isWorking = false }
        do {
            let room = try await createRoom(hostName: name)
            // Closed while the room was being made: end it at once (#235.2).
            guard !hasLeft else {
                try? await network.endSession(sessionId: room.sessionId)
                return
            }
            created = room
            await refresh()
            startPolling()
        } catch {
            guard !hasLeft else { return }
            Logger.network.error("Room create failed: \(error, privacy: .public)")
            role = nil
            created = nil
            errorMessage = Self.hostMessage(for: error, kids: content.kids != nil)
            startNearbySearch()
        }
    }

    /// A fresh session with the room's content, made a room. #240.9: with
    /// `moving`, the host's room moves onto it with everyone in it.
    func createRoom(hostName name: String, moving roomId: String? = nil) async throws -> RoomCreated {
        // #257.9: a kids topic is its own round; the server fixes its size.
        let kids = content.kids
        let session = try await network.createSession(
            maxQuestions: kids?.topic.roundSize ?? solo.numberOfQuestions,
            difficulty: solo.difficulty,
            language: Language.selectable(solo.language).id,
            categories: kids.map { [$0.topic.key] } ?? offeredCategories,
            userId: deviceId,
            includeImages: MultiplayerSettings.includeImageQuestions,
            // #267: a guest's phone may not be able to play the clip.
            includeSounds: false,
            skipLocalQuestions: !solo.includeLocalQuestions,
            packId: content.packId,
            ageBand: kids?.band.rawValue
        )
        return try await rooms.createRoom(
            sessionId: session.id,
            hostName: name,
            revealMode: settings.revealMode,
            thinkingSeconds: settings.thinkingSeconds,
            readsAloud: settings.readsAloud,
            movingRoomId: roomId
        )
    }

    func remove(_ player: RoomState.Player) async {
        guard isHost, !player.isHost, let roomId = created?.roomId else { return }
        do {
            try await rooms.removePlayer(roomId: roomId, participantId: player.participantId)
            await refresh()
        } catch {
            errorMessage = Self.genericMessage
        }
    }

    /// Starts the game for everyone, the first question like a solo start.
    func startGame() async {
        guard isHost, let created else { return }
        isWorking = true
        defer { isWorking = false }
        if settings.readsAloud { prepareReadAloudAudio() }
        do {
            // A pack plays its own questions; the solo history does not apply.
            // #240.9: a game after another one in this room skips its questions.
            let response = try await network.startQuiz(
                sessionId: created.sessionId,
                excludedQuestionIds: content.packId == nil ? excludedQuestionIds() + questionsById.keys.sorted() : []
            )
            questionAudioPath = response.audio?.questionUrl
            await refresh()
        } catch NetworkError.quotaLimitReached {
            quotaReached = true
        } catch {
            errorMessage = Self.genericMessage
        }
    }

    func prepareReadAloudAudio() {
        do { try audio.setupAudioSession(mode: audioMode) } catch {
            Logger.audio.warning("Room audio session setup failed: \(error, privacy: .public)")
        }
    }

    /// The next question for everyone, or the final ranking.
    func next() async {
        guard isHost, !isWorking else { return }
        advanceTask?.cancel()
        autoAdvanceLeft = nil
        await moveOn()
    }

    /// The request itself. The auto-advance calls it from its own task, so it
    /// must not cancel that task (a cancelled request never reaches the server).
    private func moveOn() async {
        guard let roomId = created?.roomId else { return }
        isWorking = true
        defer { isWorking = false }
        do {
            try apply(await rooms.nextQuestion(roomId: roomId))
        } catch NetworkError.serverError(statusCode: 409, _) {
            await refresh()
        } catch is CancellationError {
        } catch let error as URLError where error.code == .cancelled {
        } catch {
            errorMessage = Self.genericMessage
        }
    }

    /// Reads the question aloud again; the answer time keeps running.
    func readAgain() {
        guard isHost, settings.readsAloud, !isReadingAloud, !isPaused else { return }
        Task { await readAloud() }
    }

    func hostReact(to state: RoomState) {
        // #256.6b: waiting for a pack still being made; only the host's phone asks again.
        if state.status == .playing, state.awaitingQuestion == true {
            startAwaitingRetry()
            return
        }
        stopAwaitingRetry()
        guard state.status == .playing, let round = state.round else { return }
        // #249.4: a pause while reading stopped the clip; the resume reads it again.
        if round.phase == .reading, !round.isPaused, readQuestionId != round.questionId {
            readQuestionId = round.questionId
            readTask?.cancel()
            readTask = Task { await readAloudAndOpen(questionId: round.questionId) }
        }
        if round.phase == .revealed, advanceQuestionId != round.questionId {
            advanceQuestionId = round.questionId
            scheduleAutoAdvance(after: revealSeconds(for: state))
        }
    }

    private func revealSeconds(for state: RoomState?) -> Int {
        state?.revealMode == .round ? Self.roundModePauseSeconds : autoAdvanceSeconds
    }

    /// #249.4: the host's pause button in the top bar works while the
    /// question is read, while it is answered and on the reveal; not while the
    /// answers are being checked. A paused game always keeps its way back.
    var canTogglePause: Bool {
        guard isHost, let round, !isChangingPause, !isWorking else { return false }
        return round.isPaused || round.phase != .grading
    }

    /// #224.4: stay on this reveal (the countdown stops, guests are told) or
    /// let the game go on (the countdown starts over). "Next" still moves on.
    /// #249.4: an open question pauses too: the server stops its time for
    /// everyone; a clip being read stops and is read again on the resume.
    func togglePause() async {
        guard canTogglePause, let roomId = created?.roomId, let round else { return }
        let pause = !round.isPaused
        let revealed = round.phase == .revealed
        isChangingPause = true
        defer { isChangingPause = false }
        if pause, revealed {
            advanceTask?.cancel()
            autoAdvanceLeft = nil
        } else if pause {
            if round.phase == .reading {
                readTask?.cancel()
                readQuestionId = nil
            }
            if isReadingAloud { await audio.stopPlayback() }
        }
        do {
            try apply(await rooms.setPaused(roomId: roomId, paused: pause))
            if !pause, revealed { scheduleAutoAdvance(after: revealSeconds(for: state)) }
            analytics.track(.roomPauseChanged(paused: pause, question: round.number, phase: round.phase.rawValue))
        } catch {
            if pause, revealed { scheduleAutoAdvance(after: revealSeconds(for: state)) }
            await refresh()
            // A clip stopped for a pause that never landed is read again
            // (an unchanged poll would not get to `hostReact`).
            if let state { hostReact(to: state) }
            errorMessage = Self.genericMessage
        }
    }

    private func readAloudAndOpen(questionId: String) async {
        if settings.readsAloud { await readAloud() }
        guard !Task.isCancelled, let roomId = created?.roomId else { return }
        do {
            try apply(await rooms.openQuestion(roomId: roomId, questionId: questionId))
        } catch {
            // The server starts the time by itself after a while; the next poll shows it.
            Logger.network.warning("Room open failed: \(error, privacy: .public)")
        }
    }

    private func readAloud() async {
        guard let created else { return }
        let path = questionAudioPath ?? "/api/v1/sessions/\(created.sessionId)/question/audio"
        isReadingAloud = true
        defer { isReadingAloud = false }
        do {
            let data = try await network.downloadAudio(from: path)
            // Switched off while the audio was downloading (#224).
            guard settings.readsAloud else { return }
            _ = try await audio.playOpusAudio(data)
        } catch {
            Logger.audio.warning("Room read-aloud failed: \(error, privacy: .public)")
        }
    }

    private func scheduleAutoAdvance(after seconds: Int) {
        advanceTask?.cancel()
        advanceTask = Task { [weak self] in
            guard let self else { return }
            for left in stride(from: seconds, to: 0, by: -1) {
                autoAdvanceLeft = left
                do { try await clock.sleep(for: .seconds(1)) } catch { return }
            }
            autoAdvanceLeft = nil
            guard !isWorking else { return }
            await moveOn()
        }
    }
}
