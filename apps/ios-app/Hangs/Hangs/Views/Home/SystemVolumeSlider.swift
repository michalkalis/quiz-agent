//
//  SystemVolumeSlider.swift
//  Hangs
//
//  #257.3: the Home "Volume" row changes the PHONE's volume, and iOS lets an
//  app do that only through Apple's own slider (`MPVolumeView`). Its look is
//  styled as far as the API allows: the track tint and a round thumb. The
//  simulator has no system volume, so the slider is empty there (device-only,
//  docs/testing/system-calls-coverage.md); there a non-interactive stand-in at
//  70 % with the same tint and thumb shows the row as it looks on a phone.
//

import MediaPlayer
import SwiftUI

struct SystemVolumeSlider: UIViewRepresentable {
    var tint: Color = Theme.Hangs.Colors.ink

    #if targetEnvironment(simulator)
        func makeUIView(context _: Context) -> UISlider {
            let view = UISlider(frame: .zero)
            view.value = 0.7
            view.isUserInteractionEnabled = false
            view.setThumbImage(Self.thumb, for: .normal)
            view.isAccessibilityElement = false
            return view
        }

        func updateUIView(_ view: UISlider, context _: Context) {
            view.minimumTrackTintColor = UIColor(tint)
        }
    #else
        func makeUIView(context _: Context) -> MPVolumeView {
            let view = MPVolumeView(frame: .zero)
            view.showsVolumeSlider = true
            view.setVolumeThumbImage(Self.thumb, for: .normal)
            view.isAccessibilityElement = false
            return view
        }

        func updateUIView(_ view: MPVolumeView, context _: Context) {
            view.tintColor = UIColor(tint)
        }
    #endif

    /// A white round thumb with an ink ring, as in the approved layout.
    private static let thumb: UIImage = {
        let size = CGSize(width: 26, height: 26)
        return UIGraphicsImageRenderer(size: size).image { context in
            let rect = CGRect(origin: .zero, size: size).insetBy(dx: 1.5, dy: 1.5)
            UIColor.white.setFill()
            context.cgContext.fillEllipse(in: rect)
            UIColor(Theme.Hangs.Colors.ink).setStroke()
            context.cgContext.setLineWidth(1.5)
            context.cgContext.strokeEllipse(in: rect)
        }
    }()
}
