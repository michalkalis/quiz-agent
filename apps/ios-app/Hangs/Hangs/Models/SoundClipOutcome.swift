//
//  SoundClipOutcome.swift
//  Hangs
//
//  #267 — sound questions: how one clip the player asked for ended.
//

import Foundation

enum SoundClipOutcome {
    case played
    /// Something newer took over (mute, an answer, another clip).
    case cut
    /// It could not be loaded or played.
    case failed
}
