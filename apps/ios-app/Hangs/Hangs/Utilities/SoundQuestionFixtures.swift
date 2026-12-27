//
//  SoundQuestionFixtures.swift
//  Hangs
//
//  #267 — sound questions: samples for previews, tests and UI-test mode.
//

import Foundation

#if DEBUG
    extension Question {
        static let previewSound = soundSample(id: "q_sound", options: nil)

        static let previewSoundMCQ = soundSample(
            id: "q_sound_mcq", options: ["a": "Jaguar", "b": "Howler monkey", "c": "Macaw", "d": "Tree frog"]
        )

        private static func soundSample(id: String, options: [String: String]?) -> Question {
            Question(
                id: id,
                question: "Someone seems to be sawing wood in the rainforest. Which animal is it?",
                type: .audio,
                possibleAnswers: options,
                difficulty: "easy",
                topic: "Animals",
                category: "science-nature",
                sourceUrl: "https://en.wikipedia.org/wiki/Jaguar",
                sourceExcerpt: nil,
                mediaUrl: "/api/v1/sounds/clip-04.mp3",
                imageSubtype: nil,
                explanation: "The jaguar's call is a row of short, rough grunts, and people compare it to a saw going through wood.",
                generatedBy: nil,
                factChecked: true,
                mediaCredit: MediaCredit(
                    author: "About Zoos",
                    license: "CC BY 4.0",
                    licenseUrl: "https://creativecommons.org/licenses/by/4.0/",
                    sourcePage: "https://commons.wikimedia.org/wiki/File:Jaguar_saw.flac",
                    changes: "repeated three times"
                )
            )
        }
    }

    extension MediaCredit {
        static let previewList = [
            MediaCredit(
                author: "About Zoos",
                license: "CC BY 4.0",
                licenseUrl: "https://creativecommons.org/licenses/by/4.0/",
                sourcePage: "https://commons.wikimedia.org/wiki/File:Jaguar_saw.flac",
                changes: "repeated three times"
            ),
            MediaCredit(
                author: "National Oceanic and Atmospheric Administration",
                license: "Public domain",
                licenseUrl: nil,
                sourcePage: "https://commons.wikimedia.org/wiki/File:Humpback_whale.ogg",
                changes: nil
            ),
        ]
    }
#endif
