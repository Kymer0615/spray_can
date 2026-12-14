import Foundation

/// Push-to-talk on the dictation shortcut: recording lasts while the shortcut is held.
/// Every key that belongs to a dictation (the shortcut, its auto-repeats and release,
/// Escape, stray keys pressed while talking) is swallowed so nothing types into the app.
public struct DictationHold {
    public enum Event: Equatable {
        case down(code: UInt16, modifiers: KeyModifiers, repeated: Bool)
        case up(code: UInt16)
        case flags(KeyModifiers)
    }
    public enum Action: Equatable {
        /// Not ours: deliver the event.
        case pass
        /// Ours, nothing to do: drop the event.
        case swallow
        case start, finish, cancel
    }
    public var shortcut: Shortcut?
    public private(set) var holding = false
    /// Keys pressed during a dictation whose release must not reach the app either.
    private var pressed = Set<UInt16>()
    public init(shortcut: Shortcut? = nil) { self.shortcut = shortcut }

    public mutating func handle(_ event: Event) -> Action {
        switch event {
        case let .down(code, modifiers, repeated):
            if holding {
                pressed.insert(code)
                if code == 53 && !repeated { holding = false; return .cancel }
                return .swallow
            }
            guard let shortcut, code == shortcut.keyCode, modifiers == shortcut.modifiers else { return .pass }
            pressed.insert(code)
            // A repeat without a start means the key was already held when dictation was enabled.
            guard !repeated else { return .swallow }
            holding = true
            return .start
        case let .up(code):
            guard pressed.remove(code) != nil else { return .pass }
            if holding && code == shortcut?.keyCode { holding = false; return .finish }
            return .swallow
        case let .flags(modifiers):
            // Letting go of the modifier first also ends the dictation; the key's release is swallowed later.
            guard holding, let shortcut, !modifiers.isSuperset(of: shortcut.modifiers) else { return .pass }
            holding = false
            return .finish
        }
    }
    /// Forget a dictation that ended elsewhere (an error, a time limit). Pending releases stay swallowed.
    public mutating func reset() { holding = false }
}

extension Shortcut {
    /// ⌥Space: Spotlight is ⌘Space and input sources are ⌃Space; on Ubuntu with Toshy it is the same physical key.
    public static let dictationDefault = Shortcut(49, [.option])
}

public enum DictationText {
    /// Transcripts are pasted as they are, minus surrounding whitespace; empty means nothing was heard.
    public static func cleaned(_ text: String) -> String { text.trimmingCharacters(in: .whitespacesAndNewlines) }
    /// The recognizer needs one language: the first preferred language it supports, else the first it supports.
    /// `equivalent` maps a preferred language such as "zh-Hans-GB" to a supported locale identifier.
    public static func defaultLocale(preferred: [String], supported: [String], equivalent: (String) -> String?) -> String? {
        for language in preferred { if let match = equivalent(language), supported.contains(match) { return match } }
        return supported.contains("en_US") ? "en_US" : supported.first
    }

    /// Languages offered for Whisper (ISO 639-1, as Whisper names them); none chosen means it detects each recording's language.
    public static let whisperLanguages = ["zh", "yue", "en", "ja", "ko", "fr", "de", "es", "it", "pt", "ru"]

    /// Whisper marks pauses as segment boundaries but writes Chinese without punctuation (WhisperKit 0.18 drops the
    /// output when given a prompt that would ask for it), sometimes in the other script. Join Chinese and Japanese
    /// segments with commas and end with a full stop; use the script the user reads; join other languages with spaces.
    public static func joined(whisper segments: [String], language: String, traditional: Bool) -> String {
        let parts = segments.map { cleaned($0) }.filter { !$0.isEmpty }
        guard ["zh", "yue", "ja"].contains(language) else { return cleaned(parts.joined(separator: " ")) }
        let comma = language == "ja" ? "、" : "，"
        var text = ""
        for part in parts {
            if let last = text.last, !isPunctuation(last) { text += comma }
            text += part
        }
        if let last = text.last, !isPunctuation(last) { text += "。" }
        text = fullWidthPunctuation(text)
        guard language != "ja" else { return text }
        return text.applyingTransform(StringTransform(traditional ? "Hans-Hant" : "Hant-Hans"), reverse: false) ?? text
    }

    /// Chinese in traditional characters when the first Chinese preferred language asks for it (zh-Hant, Taiwan,
    /// Hong Kong, Macao); without one, Cantonese is written in traditional and Mandarin in simplified characters.
    public static func prefersTraditional(preferred: [String], language: String) -> Bool {
        guard let chinese = preferred.first(where: { $0.hasPrefix("zh") || $0.hasPrefix("yue") }) else { return language == "yue" }
        if chinese.contains("Hans") { return false }
        if chinese.contains("Hant") { return true }
        return ["TW", "HK", "MO"].contains { chinese.hasSuffix("-" + $0) || chinese.hasSuffix("_" + $0) } || chinese.hasPrefix("yue")
    }

    /// Whisper invents words ("Thank you.") when given silence. Loudness alone can't tell silence from quiet speech
    /// (Whisper reads speech peaking near -50 dBFS), so look for contrast: speech makes its loudest 30 ms frames
    /// (98th percentile) at least 4× the quietest (10th percentile, the noise floor); steady noise stays near 1×.
    public static func hasSpeech(_ samples: [Float], rate: Int) -> Bool {
        let frame = max(1, rate * 3 / 100)
        var levels: [Float] = []
        var start = 0
        while start < samples.count {
            let end = min(samples.count, start + frame)
            var sum: Float = 0
            for i in start..<end { sum += samples[i] * samples[i] }
            levels.append((sum / Float(end - start)).squareRoot())
            start = end
        }
        guard !levels.isEmpty else { return false }
        levels.sort()
        let floor = levels[levels.count / 10], top = levels[levels.count - 1 - levels.count / 50]
        return top >= 1e-5 && top >= 4 * max(floor, 1e-6)
    }

    private static func isPunctuation(_ c: Character) -> Bool { c.unicodeScalars.allSatisfy { CharacterSet.punctuationCharacters.contains($0) } }
    private static func isCJK(_ c: Character) -> Bool {
        guard let v = c.unicodeScalars.first?.value else { return false }
        return (0x3040...0x30FF).contains(v) || (0x3400...0x4DBF).contains(v) || (0x4E00...0x9FFF).contains(v) || (0xF900...0xFAFF).contains(v)
    }
    /// "金属, 银" → "金属，银": ASCII punctuation right after a CJK character becomes full-width, dropping the space after it.
    private static func fullWidthPunctuation(_ text: String) -> String {
        let wide: [Character: Character] = [",": "，", "?": "？", "!": "！", ";": "；", ":": "：", ".": "。"]
        var out: [Character] = [], skipSpace = false
        for c in text {
            if skipSpace, c == " " { continue }
            skipSpace = false
            if let w = wide[c], let last = out.last, isCJK(last) { out.append(w); skipSpace = true } else { out.append(c) }
        }
        return String(out)
    }
}
