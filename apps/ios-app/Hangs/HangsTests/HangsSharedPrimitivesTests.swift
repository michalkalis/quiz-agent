//
//  HangsSharedPrimitivesTests.swift
//  HangsTests
//
//  Task 52.4: inspector tests for shared design primitives extracted for the
//  Phase-3 screen assembly. Each test asserts a key token/structure property so
//  that a wrong-token regression fails it (CLAUDE.md rule 6).
//
//  Coverage:
//   · HangsBrandRow        — brand wordmark renders in tree
//   · HangsProgressBar     — GeometryReader (fill-width) structure is present
//   · CTA / secondary buttons — covered by HangsButtonInspectorTests.swift
//

import Foundation
@testable import Hangs
import SwiftUI
import Testing
import ViewInspector

// MARK: - HangsBrandRow

@Suite("HangsBrandRow ViewInspector Tests")
@MainActor
struct HangsBrandRowInspectorTests {
    @Test("Brand wordmark 'trubbo' text renders in tree")
    func brandWordmarkRendersInTree() async throws {
        let view = HangsBrandRow()
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) {
                try tree.find(text: "trubbo")
            }
        }
    }

    @Test("Right accessory view renders when provided")
    func rightAccessoryRendersWhenProvided() async throws {
        let view = HangsBrandRow { HangsNavChip(icon: "gearshape", label: "Settings") {} }
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) {
                try tree.find(ViewType.Image.self, where: {
                    try $0.actualImage().name() == "gearshape"
                })
            }
        }
    }
}

// MARK: - HangsProgressBar (slim)

@Suite("HangsProgressBar (slim) ViewInspector Tests")
@MainActor
struct HangsProgressBarInspectorTests {
    @Test("GeometryReader fill-width structure is present")
    func geometryReaderFillWidthStructureIsPresent() async throws {
        let view = HangsProgressBar(progress: 0.5)
        try await ViewHosting.host(view) {
            let tree = try view.inspect()
            #expect(throws: Never.self) {
                try tree.find(ViewType.GeometryReader.self)
            }
        }
    }

    /// Pixel near the right end of a 100pt-wide bar. A filled bar shows the
    /// action color there, an empty one the muted track.
    private func rightEndPixel(progress: Double) throws -> [UInt8] {
        let renderer = ImageRenderer(
            content: HangsProgressBar(progress: progress)
                .frame(width: 100, height: 3)
                .environment(\.colorScheme, .light)
        )
        renderer.scale = 1
        let cgImage = try #require(renderer.cgImage, "render produced no image")
        var pixel = [UInt8](repeating: 0, count: 4)
        let context = try #require(CGContext(
            data: &pixel, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
            space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ))
        context.draw(cgImage, in: CGRect(x: -90, y: -1, width: cgImage.width, height: cgImage.height))
        return pixel
    }

    // WHY: a bad progress value (negative from a count underflow, >1 from an
    // off-by-one) must never draw a fill wider than the track or a negative frame.
    @Test("Clamps progress below zero to an empty bar, above one to a full bar")
    func clampsToTrack() throws {
        let empty = try rightEndPixel(progress: 0)
        let full = try rightEndPixel(progress: 1)
        #expect(empty != full, "control: the right end must differ between empty and full")
        #expect(try rightEndPixel(progress: -0.5) == empty)
        #expect(try rightEndPixel(progress: 1.5) == full)
    }
}
