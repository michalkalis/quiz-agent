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
    @Test("the spread target follows recognition progress and never leaves 0…1")
    func spreadTargetClamps() {
        // A raw score from the recogniser may overshoot; a spread past 1 would over-paint the button.
        #expect(LivingVoiceButtonState.recognizing(progress: 0.4).spreadTarget == 0.4)
        #expect(LivingVoiceButtonState.recognizing(progress: 1.7).spreadTarget == 1)
        #expect(LivingVoiceButtonState.recognizing(progress: -0.2).spreadTarget == 0)
    }

    @Test("only a recognising button spreads")
    func spreadOnlyWhileRecognizing() {
        for state in [LivingVoiceButtonState.idle, .listening, .recognized, .disabled] {
            #expect(state.spreadTarget == 0)
        }
    }

    @Test("a jump in recognition progress is eased, never snapped")
    func spreadEasesTowardsJumps() {
        // Recognition arrives as jumps (partial words); a snap would look like a progress bar lying about speed.
        var orb = OrbDynamics()
        orb.step(at: 0, level: 0.5, listening: true, spreadTarget: 0)
        orb.step(at: 0.033, level: 0.5, listening: true, spreadTarget: 0.75)
        #expect(orb.spread > 0)
        #expect(orb.spread < 0.3)
        for i in 2 ... 40 {
            orb.step(at: Double(i) * 0.033, level: 0.5, listening: true, spreadTarget: 0.75)
        }
        #expect(abs(orb.spread - 0.75) < 0.02)
        // and it relaxes back when recognition ends
        for i in 41 ... 100 {
            orb.step(at: Double(i) * 0.033, level: 0.5, listening: true, spreadTarget: 0)
        }
        #expect(orb.spread < 0.02)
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
