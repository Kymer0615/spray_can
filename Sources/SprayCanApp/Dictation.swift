import AppKit
import AVFoundation
import Speech
import SprayCanCore
import SprayCanWhisper
import os

/// Push-to-talk dictation: records while the shortcut is held, transcribes on this Mac with Apple's
/// speech models (macOS 26 and later) or, when chosen and downloaded, Whisper, and pastes the text where the cursor is.
/// Audio goes to a temporary file that is deleted after transcription; transcripts are never logged.
final class Dictation {
    enum State { case idle, recording, transcribing }
    private(set) var state = State.idle
    /// The recording ended without the shortcut's release (time limit, error): stop listening for it.
    var onEnded: (() -> Void)?
    static let maximum: TimeInterval = 120, minimum: TimeInterval = 0.3
    static var appleAvailable: Bool { if #available(macOS 26, *) { return true }; return false }
    /// Whisper is offered on Apple silicon only: on Intel Macs the model is too slow for dictation.
    static var whisperSupported: Bool {
        #if arch(arm64)
        return true
        #else
        return false
        #endif
    }
    static func available(engine: String) -> Bool { engine == "whisper" ? whisperSupported : appleAvailable }
    private let settings = Settings.shared
    private let engine = AVAudioEngine()
    private var url: URL?
    private var started: TimeInterval = 0
    private var limit: DispatchWorkItem?
    /// Starts downloading the language's model (once) while the user is still talking.
    private var install: Task<Void, Error>?
    private let hud = DictationHUD()
    private let log = Logger(subsystem: "io.github.Kymer0615.SprayCan", category: "dictation")

    func start() {
        guard state == .idle else { return }
        let whisper = settings.dictationEngine == "whisper"
        guard Self.available(engine: settings.dictationEngine) else { fail(String(localized: "Dictation needs macOS 26 or later.")); return }
        // Only once the model is loaded: during the first load Core ML compiles it for several minutes.
        guard !whisper || WhisperSetup.shared.phase == .ready else {
            switch WhisperSetup.shared.phase {
            case .downloading, .installed, .preparing: fail(String(localized: "The Whisper model is still being prepared."))
            case .loadFailed: fail(String(localized: "The Whisper model couldn’t be loaded. Try again in Settings → General."))
            default: fail(String(localized: "Download the Whisper model in Settings → General first."))
            }
            return
        }
        switch AVCaptureDevice.authorizationStatus(for: .audio) {
        case .authorized: break
        case .notDetermined:
            // The permission prompt takes the keyboard, so the release would be lost: ask, then let the user hold again.
            onEnded?()
            AVCaptureDevice.requestAccess(for: .audio) { granted in
                DispatchQueue.main.async {
                    self.hud.flash(granted ? String(localized: "Microphone ready. Hold the shortcut again to dictate.")
                                           : String(localized: "Allow the microphone in System Settings → Privacy & Security → Microphone."))
                }
            }
            return
        default: fail(String(localized: "Allow the microphone in System Settings → Privacy & Security → Microphone.")); return
        }
        do { try record() } catch { log.error("recording failed: \(error.localizedDescription, privacy: .public)"); fail(String(localized: "Couldn’t start the microphone.")); return }
        state = .recording; started = ProcessInfo.processInfo.systemUptime
        hud.show(String(localized: "Listening… release to type · Esc cancels"), recording: true)
        let work = DispatchWorkItem { [weak self] in self?.onEnded?(); self?.finish(cancel: false) }
        limit = work; DispatchQueue.main.asyncAfter(deadline: .now() + Self.maximum, execute: work)
        if whisper {
            install = Task { try await WhisperEngine.shared.prepare() }
        } else if #available(macOS 26, *) {
            let language = settings.dictationLanguage
            install = Task { try await Self.installModel(Self.locale(language)) }
        }
    }

    func finish(cancel: Bool) {
        guard state == .recording else { return }
        limit?.cancel(); limit = nil
        engine.inputNode.removeTap(onBus: 0); engine.stop()
        let seconds = ProcessInfo.processInfo.systemUptime - started
        guard let url else { state = .idle; hud.hide(); return }
        self.url = nil
        guard !cancel, seconds >= Self.minimum else {
            try? FileManager.default.removeItem(at: url); state = .idle
            if cancel { hud.flash(String(localized: "Dictation cancelled")) } else { hud.hide() }
            return
        }
        state = .transcribing
        hud.show(String(localized: "Transcribing…"), recording: false)
        let language = settings.dictationLanguage, install = install, clock = ProcessInfo.processInfo.systemUptime
        let whisper = settings.dictationEngine == "whisper", whisperLanguage = settings.whisperLanguage
        Task {
            let outcome: Result<String, Error>
            do {
                try await install?.value
                if whisper { outcome = .success(try await Self.transcribe(url, whisperLanguage: whisperLanguage)) }
                else if #available(macOS 26, *) { outcome = .success(DictationText.cleaned(try await Self.transcribe(url, locale: Self.locale(language)))) }
                else { outcome = .success("") }
            } catch { outcome = .failure(error) }
            try? FileManager.default.removeItem(at: url)
            let text = (try? outcome.get()) ?? ""
            let failure: Error? = if case .failure(let error) = outcome { error } else { nil }
            await MainActor.run {
                self.state = .idle
                let ms = Int((ProcessInfo.processInfo.systemUptime - clock) * 1000)
                if let failure {
                    self.log.error("transcription failed after \(ms) ms: \(failure.localizedDescription, privacy: .public)")
                    self.fail(whisper ? String(localized: "Whisper dictation failed. Try downloading the model again in Settings → General.")
                                      : String(localized: "Dictation failed. Check the language in Settings → General."))
                } else if text.isEmpty {
                    self.log.info("nothing recognized in \(seconds, format: .fixed(precision: 1)) s of audio (\(ms) ms)")
                    self.hud.flash(String(localized: "No speech recognized"))
                } else {
                    self.log.info("transcribed \(seconds, format: .fixed(precision: 1)) s of audio in \(ms) ms")
                    self.hud.hide(); self.paste(text)
                }
            }
        }
    }

    private func record() throws {
        let input = engine.inputNode, format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else { throw CocoaError(.fileReadUnknown) }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("SprayCan-dictation-\(UUID().uuidString).caf")
        let file = try AVAudioFile(forWriting: url, settings: format.settings, commonFormat: format.commonFormat, interleaved: format.isInterleaved)
        // The tap owns the file; removing the tap closes it.
        input.installTap(onBus: 0, bufferSize: 4096, format: format) { buffer, _ in try? file.write(from: buffer) }
        engine.prepare()
        do { try engine.start() } catch { input.removeTap(onBus: 0); try? FileManager.default.removeItem(at: url); throw error }
        self.url = url
    }

    /// The chosen language, or the first preferred language the recognizer supports.
    @available(macOS 26, *)
    static func locale(_ chosen: String) async -> Locale {
        if !chosen.isEmpty { return Locale(identifier: chosen) }
        let supported = await DictationTranscriber.supportedLocales.map(\.identifier)
        var equivalents: [String: String] = [:]
        for language in Locale.preferredLanguages {
            equivalents[language] = await DictationTranscriber.supportedLocale(equivalentTo: Locale(identifier: language))?.identifier
        }
        return Locale(identifier: DictationText.defaultLocale(preferred: Locale.preferredLanguages, supported: supported) { equivalents[$0] } ?? "en_US")
    }
    /// Speech models are managed by macOS; a language is downloaded the first time it is used.
    @available(macOS 26, *)
    private static func installModel(_ locale: Locale) async throws {
        let module = DictationTranscriber(locale: locale, preset: .longDictation)
        if let request = try await AssetInventory.assetInstallationRequest(supporting: [module]) { try await request.downloadAndInstall() }
    }
    @available(macOS 26, *)
    private static func transcribe(_ url: URL, locale: Locale) async throws -> String {
        // The long-dictation preset finalizes its results (the short ones only report volatile text) and adds punctuation.
        let module = DictationTranscriber(locale: locale, preset: .longDictation)
        let analyzer = SpeechAnalyzer(modules: [module])
        let results = Task {
            var final = "", latest = ""
            for try await result in module.results {
                if result.isFinal { final += String(result.text.characters) } else { latest = String(result.text.characters) }
            }
            return final.isEmpty ? latest : final
        }
        let audio = try AVAudioFile(forReading: url)
        if let end = try await analyzer.analyzeSequence(from: audio) { try await analyzer.finalizeAndFinish(through: end) }
        else { await analyzer.cancelAndFinishNow() }
        return try await results.value
    }

    private static func transcribe(_ url: URL, whisperLanguage: String) async throws -> String {
        let transcript = try await WhisperEngine.shared.transcribe(url, language: whisperLanguage.isEmpty ? nil : whisperLanguage)
        let traditional = DictationText.prefersTraditional(preferred: Locale.preferredLanguages, language: transcript.language)
        return DictationText.joined(whisper: transcript.segments, language: transcript.language, traditional: traditional)
    }

    /// Paste through the clipboard, which works in every app, then put the previous clipboard back.
    private func paste(_ text: String) {
        let board = NSPasteboard.general
        let saved: [NSPasteboardItem] = (board.pasteboardItems ?? []).map { item in
            let copy = NSPasteboardItem()
            for type in item.types { if let data = item.data(forType: type) { copy.setData(data, forType: type) } }
            return copy
        }
        board.clearContents()
        board.setString(text, forType: .string)
        // Clipboard managers skip transient items (nspasteboard.org).
        board.setData(Data(), forType: NSPasteboard.PasteboardType("org.nspasteboard.TransientType"))
        let change = board.changeCount
        whenModifiersReleased(deadline: ProcessInfo.processInfo.systemUptime + 1.5) {
            let source = CGEventSource(stateID: .privateState)
            for down in [true, false] {
                let event = CGEvent(keyboardEventSource: source, virtualKey: 9, keyDown: down)
                event?.flags = .maskCommand; event?.post(tap: .cgSessionEventTap)
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                guard board.changeCount == change else { return }
                board.clearContents()
                if !saved.isEmpty { board.writeObjects(saved) }
            }
        }
    }
    /// A held ⌥ or ⇧ would turn ⌘V into another command (⌥⌘V moves files in Finder).
    private func whenModifiersReleased(deadline: TimeInterval, _ then: @escaping () -> Void) {
        let held = CGEventSource.flagsState(.hidSystemState).intersection([.maskAlternate, .maskShift, .maskControl, .maskCommand])
        guard !held.isEmpty, ProcessInfo.processInfo.systemUptime < deadline else { then(); return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) { self.whenModifiersReleased(deadline: deadline, then) }
    }
    private func fail(_ message: String) { state = .idle; hud.flash(message) }
}

/// A small pill at the bottom of the screen with the pointer; never takes focus or clicks.
final class DictationHUD {
    private var panel: NSPanel?
    private let label = NSTextField(labelWithString: "")
    private let dot = NSTextField(labelWithString: "●")
    private var hideWork: DispatchWorkItem?

    func show(_ text: String, recording: Bool) {
        hideWork?.cancel(); hideWork = nil
        let panel = self.panel ?? makePanel()
        label.stringValue = text
        dot.isHidden = !recording
        let stack = panel.contentView?.subviews.first?.subviews.first as? NSStackView
        let size = stack?.fittingSize ?? NSSize(width: 300, height: 24)
        let frame = NSSize(width: size.width + 32, height: size.height + 18)
        let mouse = NSEvent.mouseLocation
        let screen = NSScreen.screens.first { NSMouseInRect(mouse, $0.frame, false) } ?? NSScreen.main
        if let visible = screen?.visibleFrame {
            panel.setFrame(NSRect(x: visible.midX - frame.width / 2, y: visible.minY + 60, width: frame.width, height: frame.height), display: true)
        }
        panel.orderFrontRegardless()
    }
    func flash(_ text: String) {
        show(text, recording: false)
        let work = DispatchWorkItem { [weak self] in self?.hide() }
        hideWork = work; DispatchQueue.main.asyncAfter(deadline: .now() + 2.5, execute: work)
    }
    func hide() { hideWork?.cancel(); hideWork = nil; panel?.orderOut(nil) }

    private func makePanel() -> NSPanel {
        let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 300, height: 40), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.level = .statusBar; panel.isOpaque = false; panel.backgroundColor = .clear; panel.hasShadow = true
        panel.ignoresMouseEvents = true; panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        let effect = NSVisualEffectView()
        effect.material = .hudWindow; effect.state = .active; effect.blendingMode = .behindWindow
        effect.wantsLayer = true; effect.layer?.cornerRadius = 20; effect.layer?.masksToBounds = true
        dot.textColor = NSColor(srgbRed: 1, green: 0.27, blue: 0.23, alpha: 1); dot.font = .systemFont(ofSize: 14)
        label.font = .systemFont(ofSize: 14, weight: .medium); label.textColor = .labelColor
        let stack = NSStackView(views: [dot, label]); stack.spacing = 8; stack.translatesAutoresizingMaskIntoConstraints = false
        effect.addSubview(stack)
        NSLayoutConstraint.activate([stack.centerXAnchor.constraint(equalTo: effect.centerXAnchor), stack.centerYAnchor.constraint(equalTo: effect.centerYAnchor)])
        panel.contentView = NSView()
        effect.frame = panel.contentView!.bounds; effect.autoresizingMask = [.width, .height]
        panel.contentView?.addSubview(effect)
        self.panel = panel
        return panel
    }
}
