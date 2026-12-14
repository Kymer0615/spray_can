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
}
