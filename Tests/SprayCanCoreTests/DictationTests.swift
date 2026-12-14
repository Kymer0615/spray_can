import XCTest
@testable import SprayCanCore

final class DictationTests: XCTestCase {
    private let optionSpace = Shortcut(49, [.option])

    func testHoldStartsAndReleaseFinishes() {
        var hold = DictationHold(shortcut: optionSpace)
        XCTAssertEqual(hold.handle(.down(code: 49, modifiers: [.option], repeated: false)), .start)
        XCTAssertTrue(hold.holding)
        XCTAssertEqual(hold.handle(.down(code: 49, modifiers: [.option], repeated: true)), .swallow)
        XCTAssertEqual(hold.handle(.up(code: 49)), .finish)
        XCTAssertFalse(hold.holding)
        XCTAssertEqual(hold.handle(.flags([])), .pass)
    }

    func testReleasingTheModifierFirstFinishesAndSwallowsTheKeyRelease() {
        var hold = DictationHold(shortcut: optionSpace)
        XCTAssertEqual(hold.handle(.down(code: 49, modifiers: [.option], repeated: false)), .start)
        XCTAssertEqual(hold.handle(.flags([.option])), .pass)
        XCTAssertEqual(hold.handle(.flags([])), .finish)
        // Space was released after Option: it must not type a space into the app.
        XCTAssertEqual(hold.handle(.up(code: 49)), .swallow)
        XCTAssertEqual(hold.handle(.up(code: 49)), .pass)
    }

    func testEscapeCancelsAndOtherKeysAreSwallowed() {
        var hold = DictationHold(shortcut: optionSpace)
        _ = hold.handle(.down(code: 49, modifiers: [.option], repeated: false))
        XCTAssertEqual(hold.handle(.down(code: 0, modifiers: [.option], repeated: false)), .swallow)
        XCTAssertEqual(hold.handle(.up(code: 0)), .swallow)
        XCTAssertEqual(hold.handle(.down(code: 53, modifiers: [.option], repeated: false)), .cancel)
        XCTAssertEqual(hold.handle(.up(code: 53)), .swallow)
        XCTAssertEqual(hold.handle(.up(code: 49)), .swallow)
        XCTAssertEqual(hold.handle(.down(code: 53, modifiers: [], repeated: false)), .pass)
    }

    func testOtherShortcutsAndPlainSpacePass() {
        var hold = DictationHold(shortcut: optionSpace)
        XCTAssertEqual(hold.handle(.down(code: 49, modifiers: [], repeated: false)), .pass)
        XCTAssertEqual(hold.handle(.down(code: 49, modifiers: [.option, .shift], repeated: false)), .pass)
        XCTAssertEqual(hold.handle(.up(code: 49)), .pass)
        hold.shortcut = nil
        XCTAssertEqual(hold.handle(.down(code: 49, modifiers: [.option], repeated: false)), .pass)
    }

    func testRepeatWithoutStartIsSwallowedButDoesNotStart() {
        var hold = DictationHold(shortcut: optionSpace)
        XCTAssertEqual(hold.handle(.down(code: 49, modifiers: [.option], repeated: true)), .swallow)
        XCTAssertFalse(hold.holding)
        XCTAssertEqual(hold.handle(.up(code: 49)), .swallow)
    }

    func testResetEndsHoldingButKeepsReleaseSwallowed() {
        var hold = DictationHold(shortcut: optionSpace)
        _ = hold.handle(.down(code: 49, modifiers: [.option], repeated: false))
        hold.reset()
        XCTAssertFalse(hold.holding)
        XCTAssertEqual(hold.handle(.up(code: 49)), .swallow)
    }

    func testTextAndDefaultLocale() {
        XCTAssertEqual(DictationText.cleaned("  你好，世界。\n"), "你好，世界。")
        XCTAssertEqual(DictationText.cleaned(" \n"), "")
        let supported = ["en_GB", "en_US", "zh_CN", "zh_TW"]
        let map = ["zh-Hans-GB": "zh_CN", "en-GB": "en_GB"]
        XCTAssertEqual(DictationText.defaultLocale(preferred: ["zh-Hans-GB", "en-GB"], supported: supported) { map[$0] }, "zh_CN")
        XCTAssertEqual(DictationText.defaultLocale(preferred: ["xx"], supported: supported) { _ in nil }, "en_US")
        XCTAssertNil(DictationText.defaultLocale(preferred: ["xx"], supported: []) { _ in nil })
    }

    func testWhisperSegmentsGetChinesePunctuationAndScript() {
        XCTAssertEqual(DictationText.joined(whisper: ["钙甲等元素属于金属", " 银和金等元素当然也是金属"], language: "zh", traditional: false), "钙甲等元素属于金属，银和金等元素当然也是金属。")
        XCTAssertEqual(DictationText.joined(whisper: ["好的"], language: "zh", traditional: false), "好的。")
        XCTAssertEqual(DictationText.joined(whisper: ["你好嗎?", "我很好"], language: "zh", traditional: false), "你好吗？我很好。")
        XCTAssertEqual(DictationText.joined(whisper: ["金属, 银和金"], language: "zh", traditional: false), "金属，银和金。")
        XCTAssertEqual(DictationText.joined(whisper: ["这是一个测试"], language: "zh", traditional: true), "這是一個測試。")
        XCTAssertEqual(DictationText.joined(whisper: ["版本 3.5 发布"], language: "zh", traditional: false), "版本 3.5 发布。")
        XCTAssertEqual(DictationText.joined(whisper: [" However, due to", " the slow channels."], language: "en", traditional: false), "However, due to the slow channels.")
        XCTAssertEqual(DictationText.joined(whisper: ["", " "], language: "zh", traditional: false), "")
    }

    func testTraditionalPreferenceAndSilence() {
        XCTAssertFalse(DictationText.prefersTraditional(preferred: ["en-US", "zh-Hans-GB"], language: "zh"))
        XCTAssertTrue(DictationText.prefersTraditional(preferred: ["zh-Hant-TW"], language: "zh"))
        XCTAssertTrue(DictationText.prefersTraditional(preferred: ["zh-HK"], language: "zh"))
        XCTAssertFalse(DictationText.prefersTraditional(preferred: ["en-US"], language: "zh"))
        XCTAssertTrue(DictationText.prefersTraditional(preferred: ["en-US"], language: "yue"))
        // Steady noise, digital silence, and nothing are silent; quiet speech (peaks near -50 dBFS) over a lower floor is not.
        var seed: UInt32 = 1
        func noise(_ amplitude: Float) -> Float { seed = seed &* 1664525 &+ 1013904223; return (Float(seed >> 8) / Float(1 << 24) - 0.5) * 2 * amplitude }
        XCTAssertFalse(DictationText.hasSpeech((0..<32000).map { _ in noise(0.003) }, rate: 16000))
        XCTAssertFalse(DictationText.hasSpeech(Array(repeating: 0, count: 32000), rate: 16000))
        XCTAssertFalse(DictationText.hasSpeech([], rate: 16000))
        let quietSpeech = (0..<32000).map { i in noise(0.0001) + (i > 8000 && i < 24000 ? sin(Float(i) / 7) * 0.002 : 0) }
        XCTAssertTrue(DictationText.hasSpeech(quietSpeech, rate: 16000))
    }
}
