//
//  HangsSurfaceAdaptivityTests.swift
//  HangsTests
//
//  Issue #54 task 54.1 (dark mode broken): card surfaces hardcoded `Color.white`
//  instead of the adaptive `bgCard` token, producing white cards with near-white
//  `ink` text in dark mode (illegible while driving). These tests render the
//  actual primitives in dark mode and assert the surface pixel is dark — a
//  revert to `Color.white` turns the pixel white and fails the test, which a
//  structure-only inspector test cannot catch.
//

import Foundation
@testable import Hangs
import SwiftUI
import Testing
import UIKit

@MainActor
struct HangsSurfaceAdaptivityTests {
    /// Render the view at its natural size in the given appearance and return
    /// the relative luminance (0 black … 1 white) of the center pixel.
    ///
    /// The view is hosted in a real window and drawn from the view hierarchy,
    /// the way the screen is drawn on a phone. `ImageRenderer` is not used: it
    /// returns a fully transparent image for anything that needs the render
    /// server (Liquid Glass) and, on a loaded machine, for plain fills too —
    /// a transparent pixel reads as luminance 0, so the light-mode check failed
    /// and the dark-mode check passed without testing anything. A transparent
    /// pixel now fails loudly instead.
    private func centerLuminance(of content: some View, dark: Bool) throws -> CGFloat {
        let host = UIHostingController(rootView: content)
        let size = host.sizeThatFits(in: CGSize(width: 390, height: 844))
        let scene = try #require(
            UIApplication.shared.connectedScenes.first as? UIWindowScene,
            "no window scene to host the view in"
        )
        let window = UIWindow(windowScene: scene)
        window.frame = CGRect(origin: .zero, size: size)
        window.overrideUserInterfaceStyle = dark ? .dark : .light
        window.rootViewController = host
        window.isHidden = false
        defer { window.isHidden = true }
        window.layoutIfNeeded()

        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        format.opaque = false
        let image = UIGraphicsImageRenderer(size: size, format: format).image { _ in
            window.drawHierarchy(in: CGRect(origin: .zero, size: size), afterScreenUpdates: true)
        }
        let cgImage = try #require(image.cgImage, "render produced no image")
        let width = cgImage.width, height = cgImage.height
        var pixel = [UInt8](repeating: 0, count: 4)
        let context = try #require(CGContext(
            data: &pixel, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
            space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ))
        // Draw so the source center pixel lands in the 1×1 destination.
        context.draw(cgImage, in: CGRect(x: -width / 2, y: -height / 2, width: width, height: height))
        try #require(pixel[3] == 255, "render is transparent at the center, nothing was drawn (\(pixel))")
        return (0.2126 * CGFloat(pixel[0]) + 0.7152 * CGFloat(pixel[1]) + 0.0722 * CGFloat(pixel[2])) / 255
    }

    /// bgCard dark = #1F1F22 (luminance ≈ 0.12); a white card is 1.0. The 0.5
    /// threshold separates "dark surface" from "light surface" robustly.
    private func assertSurfaceAdapts(
        _ content: some View, _ name: String,
        sourceLocation: SourceLocation = #_sourceLocation
    ) throws {
        let darkLum = try centerLuminance(of: content, dark: true)
        #expect(darkLum < 0.5, "\(name) surface stays light in dark mode (luminance \(darkLum))",
                sourceLocation: sourceLocation)
        let lightLum = try centerLuminance(of: content, dark: false)
        #expect(lightLum > 0.5, "\(name) surface unexpectedly dark in light mode (luminance \(lightLum))",
                sourceLocation: sourceLocation)
    }

    @Test("HangsCard surface adapts to dark mode")
    func cardSurfaceAdapts() throws {
        try assertSurfaceAdapts(
            HangsCard { Color.clear.frame(width: 80, height: 80) },
            "HangsCard"
        )
    }

    @Test("HangsAnswerRow surface adapts to dark mode")
    func answerRowSurfaceAdapts() throws {
        // Empty label/value so the sampled center pixel is pure background.
        try assertSurfaceAdapts(
            HangsAnswerRow(label: "", value: "").frame(width: 200, height: 60),
            "HangsAnswerRow"
        )
    }

    @Test("HangsSecondaryButton pill adapts to dark mode")
    func secondaryButtonSurfaceAdapts() throws {
        try assertSurfaceAdapts(
            HangsSecondaryButton(title: " ") {}.frame(width: 200),
            "HangsSecondaryButton"
        )
    }
}
