import Foundation
import SprayCanWhisper
import os

/// Downloads, keeps loaded, and removes the Whisper model for Settings. The model stays loaded while Whisper is
/// the chosen engine, so a dictation doesn't wait about 3 s for it; choosing Apple frees the memory.
/// Used from the main thread; `phase` is only changed there.
final class WhisperSetup: ObservableObject {
    static let shared = WhisperSetup()
    enum Phase: Equatable { case missing, downloading(Double), preparing, ready, failed(String) }
    @Published private(set) var phase: Phase = WhisperEngine.shared.isInstalled ? .ready : .missing
    private var task: Task<Void, Never>?
    private var wanted = false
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

    func remove() {
        task?.cancel()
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
        let log = log
        Task {
            if !wanted { await WhisperEngine.shared.unload(); return }
            guard WhisperEngine.shared.isInstalled else { return }
            do { try await WhisperEngine.shared.prepare() }
            catch { log.error("Whisper model failed to load: \(error.localizedDescription, privacy: .public)") }
        }
    }
}
