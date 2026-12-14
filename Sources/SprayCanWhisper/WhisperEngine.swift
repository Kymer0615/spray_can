import Foundation
import SprayCanCore
import WhisperKit

/// The optional Whisper engine for dictation: WhisperKit runs OpenAI's Whisper large-v3-turbo (quantized to about
/// 630 MB) with Core ML on this Mac. The model is downloaded from Hugging Face only when the user asks for it,
/// kept in Application Support, and then works offline. Kept in its own module so the app layer never sees WhisperKit.
public actor WhisperEngine {
    public static let shared = WhisperEngine()
    public static let variant = "openai_whisper-large-v3-v20240930_turbo_632MB"
    public enum Failure: Error { case notInstalled }
    public struct Transcript: Sendable { public let segments: [String]; public let language: String }

    nonisolated public let folder = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("Spray Can/Whisper", isDirectory: true)
    nonisolated private var modelFolder: URL { folder.appendingPathComponent("models/argmaxinc/whisperkit-coreml/\(Self.variant)") }
    /// Written after the first successful load, so an interrupted download never counts as installed.
    nonisolated private var marker: URL { folder.appendingPathComponent("installed") }
    nonisolated public var isInstalled: Bool { FileManager.default.fileExists(atPath: marker.path) }

    private var pipe: WhisperKit?
    private var loading: Task<WhisperKit, Error>?

    /// Downloads the model, then loads it once: that fetches the tokenizer and lets Core ML compile the model for this Mac.
    public func install(progress: @escaping @Sendable (Double) -> Void) async throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        _ = try await WhisperKit.download(variant: Self.variant, downloadBase: folder) { progress($0.fractionCompleted) }
        try Task.checkCancellation()
        _ = try await load()
        try Task.checkCancellation()
        try Data().write(to: marker)
    }

    /// Loads the installed model (about 3 s once compiled) so the next dictation doesn't wait for it.
    public func prepare() async throws {
        guard isInstalled else { throw Failure.notInstalled }
        _ = try await load()
    }

    public func unload() async {
        loading?.cancel(); loading = nil
        await pipe?.unloadModels(); pipe = nil
    }

    public func remove() async throws {
        await unload()
        if FileManager.default.fileExists(atPath: folder.path) { try FileManager.default.removeItem(at: folder) }
    }

    /// `language` nil detects it. Segments split at pauses; recordings without speech return nothing.
    public func transcribe(_ url: URL, language: String?) async throws -> Transcript {
        guard isInstalled else { throw Failure.notInstalled }
        let pipe = try await load()
        let audio = AudioProcessor.convertBufferToArray(buffer: try AudioProcessor.loadAudio(fromPath: url.path))
        guard DictationText.hasSpeech(audio, rate: WhisperKit.sampleRate) else { return Transcript(segments: [], language: language ?? "") }
        let seconds = Float(audio.count) / Float(WhisperKit.sampleRate)
        var options = DecodingOptions(task: .transcribe, language: language, temperature: 0, usePrefillPrompt: true,
                                      detectLanguage: language == nil, skipSpecialTokens: true, withoutTimestamps: false)
        // Whisper decodes another window from its last timestamp to the end of the audio; for the silent tail of a
        // recording that window is invented text ("Thank you."). Skip windows shorter than 4 s (half of short clips).
        let tail: Float = min(4, seconds / 2)
        options.windowClipTime = tail
        let results = try await pipe.transcribe(audioArray: audio, decodeOptions: options)
        let segments = results.flatMap(\.segments).filter { $0.seek == 0 || seconds - Float($0.seek) / Float(WhisperKit.sampleRate) >= tail }
        return Transcript(segments: segments.map(\.text), language: results.first?.language ?? language ?? "")
    }

    private func load() async throws -> WhisperKit {
        if let pipe { return pipe }
        if let loading { return try await loading.value }
        let config = WhisperKitConfig(downloadBase: folder, modelFolder: modelFolder.path, verbose: false, logLevel: .error, download: false)
        let task = Task { try await WhisperKit(config) }
        loading = task
        defer { loading = nil }
        let loaded = try await task.value
        guard !task.isCancelled else { throw CancellationError() }   // unloaded while it was loading
        pipe = loaded
        return loaded
    }
}
