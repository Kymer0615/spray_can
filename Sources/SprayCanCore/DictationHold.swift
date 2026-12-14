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
}
