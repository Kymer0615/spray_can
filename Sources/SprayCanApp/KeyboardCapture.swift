import AppKit
import Carbon
import SprayCanCore

struct CapturedKey {
    let code: UInt16
    let text: String
    let modifiers: KeyModifiers
    let labelModifiers: KeyModifiers
    let repeatKey: Bool
    /// When the key went down (system uptime), for telling a tap from a long press.
    var time: TimeInterval = ProcessInfo.processInfo.systemUptime
}

/// No discovery, rendering, logging of text, or synchronous main-thread work in the callback.
final class KeyboardCapture {
    var onReady: (() -> Void)?
    var isRunning: Bool {
        lock.lock(); let port = tap; lock.unlock()
        return port.map { CGEvent.tapIsEnabled(tap: $0) } ?? false
    }
    var onActivate: ((NavigationMode) -> Void)?
    var onKey: ((CapturedKey) -> Void)?
    var onInterrupted: ((String) -> Void)?
    /// ⌘Tab or ⌘` passed through to macOS during a session.
    var onAppSwitchStarted: (() -> Void)?
    /// Command was released after an app switch, whether or not focus moved.
    var onAppSwitchEnded: (() -> Void)?
    private var switching = false
    private let lock = NSLock()
    private var active = false
    private var activationModifiers = ActivationModifiers()
    private var consumed = Set<UInt16>()
    private var shortcuts = Shortcut.defaults
    private var tap: CFMachPort?
    private var loop: CFRunLoop?
    private var hotKeys: [EventHotKeyRef] = []
    private var disabledModes = Set<NavigationMode>()
    /// Let unbound ⌘/⌃ shortcuts through during navigation; vi changes which ⌃ keys are bound.
    private var passThrough = true
    private var vi = false
    func setKeyRules(passThrough: Bool, vi: Bool) { lock.lock(); self.passThrough = passThrough; self.vi = vi; lock.unlock() }
    /// After a Return click: a second Return within `interval` double-clicks; any other key ends the window.
    var onDoubleClick: (() -> Void)?
    var onReturnUp: ((TimeInterval) -> Void)?
    /// Scroll mode is active: non-scroll keys end it (see `ScrollKeys`).
    var onScrollExit: (() -> Void)?
    private var scrollMode = false
    func setScrollMode(_ on: Bool) { lock.lock(); scrollMode = on; lock.unlock() }
    private var doubleClickArmedAt: TimeInterval?
    private var doubleClickInterval: TimeInterval = 0.5
    func armDoubleClick(interval: TimeInterval) {
        lock.lock(); doubleClickArmedAt = ProcessInfo.processInfo.systemUptime; doubleClickInterval = interval; lock.unlock()
    }
    /// Push-to-talk dictation: start, finish, or cancel on the main thread.
    var onDictation: ((DictationHold.Action) -> Void)?
    private var dictation = DictationHold()
    func setDictationShortcut(_ shortcut: Shortcut?) { lock.lock(); dictation.shortcut = shortcut; lock.unlock() }
    /// A dictation that ended on its own (time limit, error) stops listening for the release.
    func endDictation() { lock.lock(); dictation.reset(); lock.unlock() }
    private var started = false
    private var watchdog: Timer?
    private(set) var conflicts: [String] = []

    func configure(_ bindings: [NavigationMode: Shortcut]) {
        hotKeys.forEach { UnregisterEventHotKey($0) }; hotKeys = []; conflicts = []
        var blocked = Set<NavigationMode>()
        var seen: [Shortcut] = []
        for (index, mode) in NavigationMode.allCases.enumerated() {
            guard let shortcut = bindings[mode] else { continue }
            guard !seen.contains(shortcut) else { conflicts.append(String(localized: "\(mode.localizedTitle): duplicate shortcut")); blocked.insert(mode); continue }
            seen.append(shortcut)
            var carbon: UInt32 = 0
            if shortcut.modifiers.contains(.shift) { carbon |= UInt32(shiftKey) }
            if shortcut.modifiers.contains(.command) { carbon |= UInt32(cmdKey) }
            if shortcut.modifiers.contains(.control) { carbon |= UInt32(controlKey) }
            if shortcut.modifiers.contains(.option) { carbon |= UInt32(optionKey) }
            var ref: EventHotKeyRef?
            let status = RegisterEventHotKey(UInt32(shortcut.keyCode), carbon, EventHotKeyID(signature: 0x53505259, id: UInt32(index + 1)), GetApplicationEventTarget(), 0, &ref)
            if status == noErr, let ref { hotKeys.append(ref) }
            else { conflicts.append(String(localized: "\(mode.localizedTitle): \(shortcutTitle(shortcut)) is already registered")); blocked.insert(mode) }
        }
        lock.lock(); shortcuts = bindings; disabledModes = blocked; lock.unlock()
    }
    func setActive(_ value: Bool) { lock.lock(); active = value; lock.unlock() }
    func start() {
        guard !started else { return }
        started = true
        watchdog?.invalidate()
        Thread.detachNewThread { [weak self] in self?.run() }
        watchdog = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            guard let self else { return }
            if IsSecureEventInputEnabled() {
                self.setActive(false)
                self.onInterrupted?(String(localized: "Secure Input is enabled by another app. Disable it there to resume navigation."))
            }
        }
    }
    private func run() {
        let mask = (1 << CGEventType.keyDown.rawValue) | (1 << CGEventType.keyUp.rawValue) | (1 << CGEventType.flagsChanged.rawValue)
        guard let port = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .headInsertEventTap, options: .defaultTap, eventsOfInterest: CGEventMask(mask), callback: { _, type, event, ref in
            guard let ref else { return Unmanaged.passUnretained(event) }
            return Unmanaged<KeyboardCapture>.fromOpaque(ref).takeUnretainedValue().receive(type, event)
        }, userInfo: Unmanaged.passUnretained(self).toOpaque()) else {
            DispatchQueue.main.async { self.started = false; self.onInterrupted?(String(localized: "Keyboard capture unavailable. Grant Accessibility, then retry.")) }
            return
        }
        lock.lock(); tap = port; lock.unlock()
        loop = CFRunLoopGetCurrent()
        let source = CFMachPortCreateRunLoopSource(kCFAllocatorDefault, port, 0)
        CFRunLoopAddSource(loop, source, .commonModes)
        CGEvent.tapEnable(tap: port, enable: true)
        DispatchQueue.main.async { self.onReady?() }
        CFRunLoopRun()
    }
    private func receive(_ type: CGEventType, _ event: CGEvent) -> Unmanaged<CGEvent>? {
        if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
            if let tap { CGEvent.tapEnable(tap: tap, enable: true) }
            setActive(false)
            DispatchQueue.main.async { self.onInterrupted?(String(localized: "Keyboard capture recovered. Start navigation again.")) }
            return Unmanaged.passUnretained(event)
        }
        let code = UInt16(event.getIntegerValueField(.keyboardEventKeycode))
        let modifiers = KeyModifiers(event.flags)
        lock.lock()
        defer { lock.unlock() }
        activationModifiers.observe(modifiers)
        // Dictation keys never reach the app; a navigation session keeps its own keys.
        if type != .keyDown || !active || dictation.holding {
            let repeated = event.getIntegerValueField(.keyboardEventAutorepeat) != 0
            let action = dictation.handle(type == .flagsChanged ? .flags(modifiers) : type == .keyUp ? .up(code: code) : .down(code: code, modifiers: modifiers, repeated: repeated))
            if action != .pass && action != .swallow { DispatchQueue.main.async { self.onDictation?(action) } }
            if action != .pass && type != .flagsChanged { return nil }
        }
        if type == .flagsChanged {
            if switching && !modifiers.contains(.command) {
                switching = false
                DispatchQueue.main.async { self.onAppSwitchEnded?() }
            }
            return Unmanaged.passUnretained(event)
        }
        if type == .keyUp {
            if consumed.remove(code) != nil {
                // Return clicks on release (holding it right-clicks), so its release matters.
                if code == 36 || code == 76 {
                    let time = ProcessInfo.processInfo.systemUptime
                    DispatchQueue.main.async { self.onReturnUp?(time) }
                }
                return nil
            }
            return Unmanaged.passUnretained(event)
        }
        let repeated = event.getIntegerValueField(.keyboardEventAutorepeat) != 0
        // A key still held from a finished session (a long Return that right-clicked) must not
        // auto-repeat into the app, where it could pick a context-menu item.
        if repeated && !active && consumed.contains(code) { return nil }
        if let armedAt = doubleClickArmedAt {
            doubleClickArmedAt = nil
            if !repeated && DoubleClickWindow.accepts(code: code, modifiers: modifiers, elapsed: ProcessInfo.processInfo.systemUptime - armedAt, interval: doubleClickInterval) {
                consumed.insert(code)
                DispatchQueue.main.async { self.onDoubleClick?() }
                return nil
            }
        }
        // A label can itself be J/K/L. Residual activation modifiers must not
        // reinterpret that letter as another global activation.
        let inheritedLabel = active && !modifiers.isEmpty && activationModifiers.labelModifiers(modifiers).isEmpty
        if !inheritedLabel, let match = shortcuts.first(where: { !disabledModes.contains($0.key) && $0.value.keyCode == code && $0.value.modifiers == modifiers }) {
            consumed.insert(code)
            if !repeated {
                active = true; activationModifiers.begin(modifiers)
                DispatchQueue.main.async { self.onActivate?(match.key) }
            }
            return nil
        }
        guard active else { return Unmanaged.passUnretained(event) }
        // System app switching must stay available, even during a navigation session.
        if !inheritedLabel && ((code == 48 && modifiers.contains(.command)) || (code == 12 && modifiers.contains(.command))) {
            active = false; switching = true
            DispatchQueue.main.async { self.onAppSwitchStarted?() }
            return Unmanaged.passUnretained(event)
        }
        // Explicit physical Latin labels work with IMEs without switching the system input source.
        var text = physicalKeys[code] ?? ""
        if modifiers.contains(.shift) && code == 43 { text = "<" }
        if modifiers.contains(.shift) && code == 47 { text = ">" }
        // macOS and app shortcuts Spray Can doesn't use (copy, Spotlight, …) keep working.
        let ownModifiers = activationModifiers.labelModifiers(modifiers)
        if passThrough && KeyMap.passesThrough(code: code, text: text, modifiers: ownModifiers, vi: vi) {
            return Unmanaged.passUnretained(event)
        }
        // In scroll mode, a key that isn't a scroll key or a shortcut ends the mode and reaches the app.
        if scrollMode && ownModifiers.isDisjoint(with: [.command, .control]) && !ScrollKeys.keeps(code: code, text: text, modifiers: ownModifiers) {
            active = false; scrollMode = false
            DispatchQueue.main.async { self.onScrollExit?() }
            return Unmanaged.passUnretained(event)
        }
        consumed.insert(code)
        let key = CapturedKey(code: code, text: text, modifiers: modifiers,
                              labelModifiers: activationModifiers.labelModifiers(modifiers), repeatKey: repeated)
        DispatchQueue.main.async { self.onKey?(key) }
        return nil
    }
}
