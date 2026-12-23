import Foundation
import SprayCanWhisper
import os

/// Downloads, keeps loaded, and removes the Whisper model for Settings. The model stays loaded while Whisper is
/// the chosen engine, so a dictation doesn't wait about 3 s for it; choosing Apple frees the memory.
/// `ready` means loaded, not just downloaded: the first load in this app makes Core ML compile the model for the
/// Neural Engine, which takes several minutes (the compiled model is cached per app, so a download made by
/// another process doesn't help), and a dictation started meanwhile would wait silently for it.
/// Used from the main thread; `phase` is only changed there.
final class WhisperSetup: ObservableObject {
    static let shared = WhisperSetup()
    enum Phase: Equatable { case missing, downloading(Double), installed, preparing, ready, failed(String), loadFailed(String) }
    @Published private(set) var phase: Phase = WhisperEngine.shared.isInstalled ? .installed : .missing
    private var task: Task<Void, Never>?
    private var wanted = false
    /// Counts keepLoaded calls, so a load that finishes after a newer call doesn't overwrite its phase.
    private var generation = 0
    private let log = Logger(subsystem: "io.github.Kymer0615.SprayCan", category: "dictation")

    func download() {
        guard task == nil else { return }
        phase = .downloading(0)
        task = Task {
            let clock = ProcessInfo.processInfo.systemUptime
            let next: Phase
            do {
                try await WhisperEngine.shared.install { fraction in
                    DispatchQueue.main.async {
                        guard case .downloading = self.phase else { return }
                        self.phase = fraction >= 1 ? .preparing : .downloading(fraction)
                    }
                }
                next = .ready
                log.info("Whisper model installed in \(Int(ProcessInfo.processInfo.systemUptime - clock)) s")
            } catch {
                try? await WhisperEngine.shared.remove()
                if Task.isCancelled || error is CancellationError { next = .missing }
                else {
                    log.error("Whisper download failed: \(error.localizedDescription, privacy: .public)")
                    next = .failed(error.localizedDescription)
                }
            }
            await MainActor.run {
                self.phase = next; self.task = nil
                if next == .ready { self.keepLoaded(self.wanted) }
            }
        }
    }

    func cancel() { task?.cancel() }

    func retryLoad() { keepLoaded(wanted) }

    func remove() {
        task?.cancel()
        generation += 1
        Task {
            let next: Phase
            do { try await WhisperEngine.shared.remove(); next = .missing } catch { next = .failed(error.localizedDescription) }
            await MainActor.run { self.phase = next }
        }
    }

    /// Called when the dictation settings change: load the model while Whisper is in use, free it otherwise.
    func keepLoaded(_ wanted: Bool) {
        self.wanted = wanted
        guard task == nil else { return }
        generation += 1
        let generation = generation, log = log
        guard wanted, WhisperEngine.shared.isInstalled else {
            if WhisperEngine.shared.isInstalled { phase = .installed }
            Task { await WhisperEngine.shared.unload() }
            return
        }
        if phase != .ready { phase = .preparing }
        Task {
            let clock = ProcessInfo.processInfo.systemUptime
            let next: Phase
            do {
                try await WhisperEngine.shared.prepare()
                next = .ready
                log.info("Whisper model loaded in \(Int(ProcessInfo.processInfo.systemUptime - clock)) s")
            } catch is CancellationError {
                next = .installed
            } catch {
                log.error("Whisper model failed to load: \(error.localizedDescription, privacy: .public)")
                next = .loadFailed(error.localizedDescription)
            }
            await MainActor.run { if self.generation == generation { self.phase = next } }
        }
    }
}
