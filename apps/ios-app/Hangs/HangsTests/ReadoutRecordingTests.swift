//
//  ReadoutRecordingTests.swift
//  HangsTests
//
//  #263 — beta feedback 2026-12-14, step 263.8: "Record during read-out", a
//  TestFlight diagnostic that keeps the raw mic while the app reads aloud on
//  a car route, so commands said over the app's own voice can be tested
//  offline. What is protected: (1) off, which is the default, the read is
//  exactly as before: no capture object, no tee, the listener comes down;
//  (2) on, on a route without voice processing, a played clip yields a WAV
//  plus the sidecar the offline test needs to line it up; (3) on a
//  voice-processing route nothing is held or started under the clip (the
//  session would switch to `.voiceChat` and the clip change loudness);
//  (4) a slow or failing upload never holds the quiz.
//

import Clocks
import CryptoKit
import Foundation
@testable import Hangs
import Testing

/// A server that records each call and, when gated, holds it until released.
private actor FakeReadoutServer: VoiceSampleUploading {
    var received: [String] = []
    private var gated: Bool
    private let failing: Bool
    private var waiters: [CheckedContinuation<Void, Never>] = []

    init(gated: Bool = false, failing: Bool = false) {
        self.gated = gated
        self.failing = failing
    }

    func release() {
        gated = false
        waiters.forEach { $0.resume() }
        waiters = []
    }

    func uploadVoiceSample(stamp: String, wav _: Data, sidecarJSON _: Data) async throws {
        received.append(stamp)
        if gated { await withCheckedContinuation { waiters.append($0) } }
        if failing { throw URLError(.notConnectedToInternet) }
    }
}

@Suite("#263.8 record during read-out")
@MainActor
struct ReadoutRecordingTests {
    static let questionURL = "/audio/q_001.opus"
    static let clipBytes = Data([0x4F, 0x67, 0x67, 0x53])
    static let carRoute = ReadoutRoute(
        inputPort: "MicrophoneBuiltIn", outputPort: "BluetoothA2DPOutput",
        outputVolume: 0.6, outputLatencyMs: 180, inputLatencyMs: 5
    )

    struct Rig {
        let vm: QuizViewModel
        let audio: MockAudioService
        let silence: MockSilenceDetectionService
        let recorder: ReadoutRecorder
        let directory: URL
    }

    private func makeRig(
        enabled: @escaping @MainActor () -> Bool = { true },
        carRoute: Bool = true,
        transport: VoiceSampleUploading = FakeReadoutServer()
    ) -> Rig {
        let audio = MockAudioService()
        audio.playbackDurationNs = 0
        audio.micPermissionStatus = .granted
        audio.holdsPlaybackUntilStopped = true
        let silence = MockSilenceDetectionService()
        silence.nextStartArmsVoiceProcessing = !carRoute
        silence.voiceProcessingOnStart = carRoute
            ? VoiceProcessingStatus(mode: .offOutput, armed: false, outputPort: "BluetoothA2DPOutput")
            : VoiceProcessingStatus(mode: .on, armed: true, outputPort: "Speaker")
        let network = Fixtures.makeFullMockNetwork()
        network.mockAudioData = Self.clipBytes
        let vm = QuizViewModel(
            networkService: network,
            audioService: audio,
            persistenceStore: MockPersistenceStore(),
            silenceDetectionService: silence,
            clock: AnyClock(TestClock())
        )
        vm.currentSession = Fixtures.makeActiveSession()
        vm.currentQuestion = Fixtures.makeQuestion(id: "q_001")
        vm.quizState = .askingQuestion
        let directory = FileManager.default.temporaryDirectory
            .appendingPathComponent("ReadoutRecordingTests-\(UUID().uuidString)", isDirectory: true)
        let recorder = ReadoutRecorder(
            isEnabled: enabled,
            directory: directory,
            uploader: AnswerRecordingUploader(transport: transport, directory: directory, isEnabled: { true }),
            context: {
                ReadoutContext(language: "sk", sessionId: "s1", questionId: "q_001", questionText: "Ktorá planéta?", options: nil)
            },
            route: { Self.carRoute },
            hostTimeSeconds: { 100.5 },
            now: { Date(timeIntervalSince1970: 1_765_800_000) }
        )
        vm.audioDeviceState.readoutRecorder = recorder
        return Rig(vm: vm, audio: audio, silence: silence, recorder: recorder, directory: directory)
    }

    /// The question read, held at its first sample until `finishHeldClip`.
    private func startQuestionRead(_ rig: Rig) async -> Task<Void, Never> {
        let read = Task { await rig.vm.audioDeviceState.playQuestionAudio(from: Self.questionURL) }
        await pumpUntil({ rig.audio.isPlaying }, "the question never started playing")
        return read
    }

    private func finishRead(_ rig: Rig, _ read: Task<Void, Never>) async {
        rig.audio.finishHeldClip()
        await read.value
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - Off

    /// WHY: the diagnostic records the cabin. Off must mean the read is
    /// untouched: no capture, no tee, the listener torn down as before. This
    /// uses the real default (an untouched defaults store) on a car route, so
    /// it fails the moment the default flips to on.
    @Test("default off: a read on a car route creates no capture and keeps the old teardown")
    func defaultOffCreatesNothing() async throws {
        let suite = try #require(UserDefaults(suiteName: "ReadoutRecordingTests-\(UUID().uuidString)"))
        #expect(VoicePipelineFlags.recordDuringReadout(channelAllows: true, in: suite) == false)
        let rig = makeRig(enabled: { VoicePipelineFlags.recordDuringReadout(channelAllows: true, in: suite) })
        let read = await startQuestionRead(rig)

        #expect(rig.recorder.capturesCreated == 0)
        #expect(rig.silence.readoutSinkSetCount == 0)
        #expect(!rig.silence.isListening && !rig.silence.isHeldForPrompt, "the engine must stay down under the read")
        #expect(rig.silence.startListeningCallCount == 0, "an engine started under the read")

        await finishRead(rig, read)
        #expect(rig.recorder.capturesCreated == 0)
        #expect(!FileManager.default.fileExists(atPath: rig.directory.path), "a clip was written with the switch off")
    }

    @Test("never on in an App Store build, even with the stored switch on")
    func appStoreBuildNeverRecords() throws {
        let suite = try #require(UserDefaults(suiteName: "ReadoutRecordingTests-\(UUID().uuidString)"))
        suite.set(true, forKey: VoicePipelineFlags.Key.recordDuringReadout)
        #expect(VoicePipelineFlags.recordDuringReadout(channelAllows: false, in: suite) == false)
        #expect(VoicePipelineFlags.recordDuringReadout(channelAllows: true, in: suite) == true)
    }

    // MARK: - On, car route

    /// WHY: the offline test cross-correlates the played clip with the mic.
    /// It needs the raw audio at its own rate and, per clip, what played,
    /// when it was asked to play relative to the first mic sample, the route,
    /// the voice-processing state, the volume and the question.
    @Test("on, car route: the read runs over a held engine and leaves a clip with its sidecar")
    func carRouteRecordsClipWithSidecar() async throws {
        let server = FakeReadoutServer()
        let rig = makeRig(transport: server)
        defer { try? FileManager.default.removeItem(at: rig.directory) }
        let read = await startQuestionRead(rig)
        await pumpUntil({ rig.silence.isListening }, "no engine came up under the read")
        #expect(rig.silence.isHeldForPrompt, "the engine ran unheld: the transcriber would hear the app")
        #expect(rig.silence.isReadoutCaptureActive)

        // 100 ms at 48 kHz, its first sample 500 ms before the play request.
        rig.silence.simulateReadoutAudio(ReadoutAudioChunk(pcm16: Data(count: 9600), sampleRate: 48000, hostTimeSeconds: 100.0))
        await finishRead(rig, read)

        #expect(!rig.silence.isReadoutCaptureActive && !rig.silence.isHeldForPrompt)
        let stamp = try #require(AnswerRecordingStore.completeStamps(directory: rig.directory).first)
        let sidecar = try #require(ReadoutRecordingStore.sidecar(stamp: stamp, directory: rig.directory))
        #expect(sidecar.kind == "readout")
        #expect(sidecar.clipRole == .question)
        #expect(sidecar.clipURL == Self.questionURL)
        #expect(sidecar.sampleRate == 48000 && sidecar.durationMs == 100)
        #expect(sidecar.recordingStartHostTimeSeconds == 100.0)
        let playback = try #require(sidecar.playbacks.first)
        #expect(sidecar.playbacks.count == 1)
        #expect(playback.requestedOffsetMs == 500)
        #expect(playback.audioBytes == Self.clipBytes.count)
        #expect(playback.audioSha256 == SHA256.hash(data: Self.clipBytes).map { String(format: "%02x", $0) }.joined())
        #expect(sidecar.outputPort == "BluetoothA2DPOutput" && !sidecar.voiceProcessing)
        #expect(sidecar.voiceProcessingMode == VoiceProcessingMode.offOutput.rawValue)
        #expect(sidecar.outputVolume == 0.6 && sidecar.outputLatencyMs == 180)
        #expect(sidecar.language == "sk" && sidecar.questionId == "q_001")
        let wav = try Data(contentsOf: rig.directory.appendingPathComponent("\(stamp).wav"))
        #expect(wav.count == WAVEncoder.headerSize + 9600)
        for _ in 0 ..< 200 where await server.received.isEmpty {
            await Task.yield()
        }
        #expect(await server.received == [stamp], "the clip was never kicked to the upload")
    }

    /// WHY: "again" is said over the verdict; the result clips are recorded
    /// the same way, filed as `result`.
    @Test("on, car route: the verdict is recorded as a result clip")
    func verdictIsRecordedAsResult() async throws {
        let rig = makeRig()
        defer { try? FileManager.default.removeItem(at: rig.directory) }
        let play = Task { _ = await rig.vm.audioDeviceState.playFeedbackAudio(from: "/audio/correct.opus", rearmListener: false) }
        await pumpUntil({ rig.audio.isPlaying && rig.silence.isListening }, "the verdict never played over a held engine")
        rig.silence.simulateReadoutAudio(ReadoutAudioChunk(pcm16: Data(count: 960), sampleRate: 48000, hostTimeSeconds: 100.0))
        rig.audio.finishHeldClip()
        await play.value
        #expect(!rig.silence.isListening, "the verdict's tail must find the listener down, as before")
        let stamp = try #require(AnswerRecordingStore.completeStamps(directory: rig.directory).first)
        let sidecar = try #require(ReadoutRecordingStore.sidecar(stamp: stamp, directory: rig.directory))
        #expect(sidecar.clipRole == .result && sidecar.clipURL == "/audio/correct.opus")
    }

    /// WHY: a tap on Answer during the read adopts the running engine as the
    /// answer recorder. Ending the clip must not tear it down under the answer.
    @Test("a recording that took the engine during the read keeps it when the clip ends")
    func answerKeepsTheEngine() async {
        let rig = makeRig()
        defer { try? FileManager.default.removeItem(at: rig.directory) }
        let read = await startQuestionRead(rig)
        await pumpUntil({ rig.silence.isListening }, "no engine came up under the read")
        let stops = rig.silence.stopListeningCallCount
        rig.vm.quizState = .recording
        rig.audio.finishHeldClip()
        await read.value
        #expect(rig.silence.isListening && rig.silence.stopListeningCallCount == stops, "the answer's engine was stopped")
        #expect(!rig.silence.isReadoutCaptureActive)
        rig.vm.taskBag.cancelAll()
    }

    // MARK: - On, voice-processing route

    /// WHY: on the iPhone speaker an engine arms voice processing, which puts
    /// the session in `.voiceChat`: the question would play at call volume.
    @Test("on, voice-processing route: nothing is held, started or recorded under the read")
    func voiceProcessingRouteRecordsNothing() async {
        let rig = makeRig(carRoute: false)
        let read = await startQuestionRead(rig)
        #expect(rig.recorder.capturesCreated == 0)
        #expect(rig.silence.readoutSinkSetCount == 0)
        #expect(!rig.silence.isListening && rig.silence.startListeningCallCount == 0)
        await finishRead(rig, read)
        #expect(!FileManager.default.fileExists(atPath: rig.directory.path))
    }

    // MARK: - Upload never holds the quiz

    /// WHY: in the car the upload runs on a flaky link. The read's tail (the
    /// think window) must run while the upload is still in flight.
    @Test("a held upload does not hold the read's tail")
    func heldUploadDoesNotHoldTheQuiz() async throws {
        let server = FakeReadoutServer(gated: true)
        let rig = makeRig(transport: server)
        defer { try? FileManager.default.removeItem(at: rig.directory) }
        let read = await startQuestionRead(rig)
        rig.silence.simulateReadoutAudio(ReadoutAudioChunk(pcm16: Data(count: 960), sampleRate: 48000, hostTimeSeconds: 100.0))
        rig.audio.finishHeldClip()
        await read.value // returns although the upload below is still held
        for _ in 0 ..< 200 where await server.received.isEmpty {
            await Task.yield()
        }
        #expect(await server.received.count == 1, "precondition: the upload is in flight")
        #expect(rig.vm.quizState == .askingQuestion)
        #expect(rig.vm.errorMessage == nil)
        #expect(AnswerRecordingStore.completeStamps(directory: rig.directory).count == 1, "deleted before the server had it")
        rig.vm.taskBag.cancelAll()
        await server.release()
    }

    @Test("a failed upload keeps the clip for the next kick and shows the player nothing")
    func failedUploadIsSilent() async throws {
        let server = FakeReadoutServer(failing: true)
        let rig = makeRig(transport: server)
        defer { try? FileManager.default.removeItem(at: rig.directory) }
        let read = await startQuestionRead(rig)
        rig.silence.simulateReadoutAudio(ReadoutAudioChunk(pcm16: Data(count: 960), sampleRate: 48000, hostTimeSeconds: 100.0))
        await finishRead(rig, read)
        for _ in 0 ..< 200 where await server.received.isEmpty {
            await Task.yield()
        }
        #expect(await server.received.count == 1)
        #expect(rig.vm.errorMessage == nil)
        #expect(AnswerRecordingStore.completeStamps(directory: rig.directory).count == 1)
    }
}

@Suite("#263.8 read-out capture")
struct ReadoutCaptureTests {
    /// WHY: a read that never ends (a pause holding the clip) must not grow
    /// the capture without bound; the server takes at most 6 MB.
    @Test("keeps at most 60 s and counts the rest as dropped")
    func capsAtSixtySeconds() {
        let capture = ReadoutCapture()
        let second = Data(count: 16000 * 2)
        for _ in 0 ..< 61 {
            capture.append(ReadoutAudioChunk(pcm16: second, sampleRate: 16000, hostTimeSeconds: nil))
        }
        let snapshot = capture.finish()
        #expect(snapshot.durationMs == 60000)
        #expect(snapshot.droppedBytes == second.count)
    }

    @Test("a rate change mid-clip (route switch) is dropped, not mixed in")
    func rateChangeIsDropped() {
        let capture = ReadoutCapture()
        capture.append(ReadoutAudioChunk(pcm16: Data(count: 960), sampleRate: 48000, hostTimeSeconds: 1))
        capture.append(ReadoutAudioChunk(pcm16: Data(count: 320), sampleRate: 16000, hostTimeSeconds: 2))
        let snapshot = capture.finish()
        #expect(snapshot.sampleRate == 48000 && snapshot.samples.count == 960)
        #expect(snapshot.droppedBytes == 320 && snapshot.startHostTimeSeconds == 1)
    }
}
