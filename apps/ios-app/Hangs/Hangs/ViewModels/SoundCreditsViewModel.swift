//
//  SoundCreditsViewModel.swift
//  Hangs
//
//  #267 — sound questions: the list of sound authors in Settings.
//

import Combine
import Foundation

@MainActor
final class SoundCreditsViewModel: ObservableObject {
    enum State: Equatable {
        case loading
        case loaded([MediaCredit])
        case failed
    }

    @Published private(set) var state: State = .loading

    private let service: NetworkServiceProtocol

    init(service: NetworkServiceProtocol) {
        self.service = service
    }

    /// The screen appeared: loads once, a shown list or error stays.
    func start() async {
        guard state == .loading else { return }
        await load()
    }

    func retry() async {
        state = .loading
        await load()
    }

    private func load() async {
        do {
            state = try await .loaded(service.soundCredits().credits)
        } catch {
            // Leaving the screen cancels the load; that is not a failure to show.
            guard !Task.isCancelled else { return }
            state = .failed
        }
    }
}
