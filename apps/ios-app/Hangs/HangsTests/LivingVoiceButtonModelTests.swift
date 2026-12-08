//
//  LivingVoiceButtonModelTests.swift
//  HangsTests
//
//  #257.1: the rules that keep the living voice button honest. A lit button
//  must always mean "say this now", and Reduce Motion must really stop it.
//

@testable import Hangs
import Testing

@Suite("LivingVoiceButton model")
struct LivingVoiceButtonModelTests {
    @Test("the fill follows recognition progress and never leaves 0…1")
    func fillClamps() {
        // A raw score from the recogniser may overshoot; a fill past the button edge would draw outside it.
        #expect(LivingVoiceButtonState.recognizing(progress: 0.4).fillFraction == 0.4)
        #expect(LivingVoiceButtonState.recognizing(progress: 1.7).fillFraction == 1)
        #expect(LivingVoiceButtonState.recognizing(progress: -0.2).fillFraction == 0)
    }

    @Test("only a recognising button is filled")
    func fillOnlyWhileRecognizing() {
        for state in [LivingVoiceButtonState.idle, .listening, .recognized, .disabled] {
            #expect(state.fillFraction == 0)
        }
    }

    @Test("the orb lives only while the app listens for this command")
    func orbOnlyWhileListening() {
        // An idle or disabled button must look plain, or "lit" stops meaning "say this now".
        #expect(LivingVoiceButtonState.listening.showsOrb)
        #expect(LivingVoiceButtonState.recognizing(progress: 0.3).showsOrb)
        #expect(!LivingVoiceButtonState.idle.showsOrb)
        #expect(!LivingVoiceButtonState.disabled.showsOrb)
        #expect(!LivingVoiceButtonState.recognized.showsOrb)
    }

    @Test("the light on the word stops once recognition starts")
    func sweepStopsWhenRecognizing() {
        #expect(LivingVoiceButtonState.listening.sweepsWord)
        #expect(!LivingVoiceButtonState.recognizing(progress: 0.1).sweepsWord)
        #expect(!LivingVoiceButtonState.idle.sweepsWord)
    }

    @Test("Reduce Motion stops every frame; a plain button never ticks")
    func reduceMotionAndIdleProduceNoFrames() {
        #expect(LivingVoiceButtonState.listening.animates(reduceMotion: false))
        #expect(!LivingVoiceButtonState.listening.animates(reduceMotion: true))
        #expect(!LivingVoiceButtonState.recognizing(progress: 0.5).animates(reduceMotion: true))
        #expect(!LivingVoiceButtonState.idle.animates(reduceMotion: false))
    }

    @Test("only recognized flashes mint")
    func flashOnlyWhenRecognized() {
        #expect(LivingVoiceButtonState.recognized.flashesRecognized)
        #expect(!LivingVoiceButtonState.listening.flashesRecognized)
    }

    @Test("orb energy follows the voice and falls back to rest in silence")
    func energyFollowsLevel() {
        var orb = OrbDynamics()
        for i in 0 ... 40 {
            orb.step(at: Double(i) * 0.03, level: 0.9, listening: true)
        }
        #expect(orb.energy > 0.8)
        for i in 41 ... 120 {
            orb.step(at: Double(i) * 0.03, level: 0, listening: true)
        }
        #expect(orb.energy < 0.05)
    }

    @Test("a louder voice moves the orb faster")
    func loudMovesFaster() {
        var quiet = OrbDynamics(), loud = OrbDynamics()
        for i in 0 ... 40 {
            quiet.step(at: Double(i) * 0.03, level: 0, listening: true)
            loud.step(at: Double(i) * 0.03, level: 1, listening: true)
        }
        #expect(loud.phase > quiet.phase * 1.5)
    }

    @Test("a long gap does not fling the orb")
    func longGapIsCapped() {
        // The button can be off screen for minutes; the first frame back must move at most one frame's worth.
        var orb = OrbDynamics()
        orb.step(at: 0, level: 0, listening: true)
        orb.step(at: 600, level: 0, listening: true)
        #expect(orb.phase <= 0.05 + 1e-9)
    }

    @Test("out-of-range levels are clamped")
    func levelClamped() {
        var orb = OrbDynamics()
        for i in 0 ... 60 {
            orb.step(at: Double(i) * 0.03, level: 5, listening: true)
        }
        #expect(orb.energy <= 1)
    }
}
