# Validation status

Tested on 2026-09-23 using macOS 27.0 (26A428), Apple Silicon, Xcode 27.0 (27A266a), with a macOS 14 deployment target. Build compatibility is broader than the runtime environments verified here.

## Automated and live results

| Check | Result |
| --- | --- |
| Core suite | 9 tests, zero failures |
| Immediate-input state-machine stress | 1,000 cycles, zero lost/duplicated selections |
| Real event-tap → accessibility → pointer → native button | 30 cycles passed |
| Real immediate grid shortcut + label + Return | 30 cycles passed |
| Leaked navigation characters in fixture field | Zero |
| Held activation modifiers | Alternated on every live cycle; passed |
| Cursor directly over selected control on next activation | Passed after excluding WindowServer cursor windows from occlusion |
| Universal application build | arm64 and x86_64 |
| Extracted release ZIP signature | Ad-hoc signature verified with `codesign --verify --deep --strict` |
| OCR fixture | All four expected strings found: Projects, Research, Personal, Documents |
| Documentation views | Settings, element/grid overlays, and illustrated workflow GIFs rendered and inspected |

The core stress test exercises buffered labels and stale generations independently of macOS. The live harness activates the real event tap, reads current element labels, injects mouse events, and checks a separate native fixture process's click counter. For grid cycles, it injects the known deterministic label immediately after activation, before waiting for the overlay. It aborts if focus leaves the fixture and restores settings afterward.

The first cold OCR smoke run took approximately 63 seconds in this environment, including Vision initialization; it is **not** evidence of interactive OCR performance. OCR is optional and asynchronous, and never blocks accessibility/grid input. Measure warm performance on target machines before treating OCR latency as validated.

## Reproduce

```sh
scripts/test.sh
scripts/integration-test.sh
swift scripts/ocr-smoke.swift
scripts/release.sh 0.1.0 adhoc
```

Live tests need an interactive desktop and Accessibility/Input Monitoring for the executing app/terminal. They create a temporary fixture with synthetic controls, inject input only while it is frontmost, then close it. They do not click personal documents or browser content.

## Still requires manual acceptance

These are unverified, not implied by a successful compile:

| Environment | Required scenarios | Status |
| --- | --- | --- |
| macOS 14 / 15 | Materials fallback, permissions, native controls | Pending |
| macOS 26 | Liquid Glass appearance and complete navigation | Pending |
| Intel Mac | Launch and full interaction | Pending; binary built |
| Finder | List/icon views, rename fields, context menus, real drag/drop | Pending |
| Safari / Chrome | Links, form controls, long pages, tabs | Pending |
| System Settings | Nested panes, toggles, sheets | Pending |
| VS Code | Editor/sidebar controls, Electron accessibility | Pending |
| 0.1.3 overlay | Space drag across apps, OCR de-duplication on real pages, HUD repositioning | Pending; core logic unit-tested |
| 0.1.4 labels | Snapshots of System Settings, Finder (list view), and Safari on github.com: labels touch their elements and sit beside their text; connectors 108→0, 245→2, and 11→8 (of 112 labels) against 0.1.3; layout 2–8 ms per window in a release build | Passed on macOS 27; CJK-only text falls back to accessibility frames (fast recognition is Latin-only) |
| 0.1.24 Grid on two displays | `--time-grid`, 1920×1080 + 2560×1440, 60-point cells (1,608), release build, warm overlay: grid 170 ms layout + 42 ms draw → 8 ms + 40 ms (≈20 ms draw once warm); first letter 58 + 20 ms → 5 + 14 ms; second letter 30 + 13 ms → 3 + 5 ms. SwiftUI badge layout was 46 + 73 ms per display; connector checks 7 + 23 ms. README images (flat and glass) pixel-compared before and after: antialiasing differences only | Passed on macOS 27.0.1; perceived smoothness in a live session not measured |
| 0.1.23 Pruning flagged trees | Spotify with `--force-renderer-accessibility` and enhanced off (0.1.22 migration): an untitled 1512×853 `AXGroup` was labelled and shaded the whole window; pruning on the flag removes it and one 42×14 nested group (149 → 147 targets, connectors 23 → 17), other labels unchanged | Passed on macOS 27.0.1 (snapshot harness) |
| 0.1.22 Spotify launch flag | Installed profile had enhanced on, launch flag off (set before 0.1.20), Spotify opened normally: 3 labels, 0% of 74–82 lines; `AXManualAccessibility` unsupported (-25205), `AXEnhancedUserInterface` 1 but ignored; with migration the analysis no longer suggests the relaunch (profile counted as flagged); migration, hint, and start-time relaunch rules unit-tested | Passed on macOS 27.0.1; This App menu items and status hint pending (installed copy running) |
| 0.1.21 Scroll start and label drawing | Scan before scroll mode responds: VS Code 1,324 ms (bounded), Chrome 278 ms, Finder 259 ms, Spotify 253 ms, Slack 196 ms, Teams 212 ms; scroll keys now act on the focused window during the scan. Two crash reports (0.1.16, 0.1.20) in `HintTextCanvas.draw` → `NSAttributedString.size` → Core Text attribute copy; labels now drawn with `CTFontDrawGlyphs`; Finder and Chrome snapshots match before and after | Passed on macOS 27.0.1; live scrolling during the scan pending (installed copy running) |
| 0.1.20 Full accessibility at launch | Spotify (CEF) opened normally: 3 labels, 0% of 86 text lines; relaunched with `--force-renderer-accessibility`: 161–166 labels, 99–100%; analysis trial kept it; with the profile set, a normal launch was relaunched with the flag (new process with the argument); enhanced switch alone: no change | Passed on macOS 27.0.1; Settings flow in the installed app pending |
| 0.1.19 App analysis | Analysis harness (`--analyze-apps`) on nine running apps: Teams 57 labels/77%, Spotify 3/0% (suggests enhance + OCR), Finder 85/96%, System Settings 41/82% (622 ms), Chrome 102/78%, Code 105/78%, WeChat 32/45%, Reminders 76/100%, Joplin 79/56%; trials on Teams (57 → 63) and Spotify (3 → 3) turned off again and read back off; Teams enhanced: 152 → 63 labels, 55 → 17 connectors after pruning; Apps page rendered with example results | Passed on macOS 27.0.1; Settings flow in the installed app pending; a kept enhancement not observed (no current app gained enough) |
| 0.1.18 Per-app settings | Profile resolution and decoding unit-tested; snapshot harness on Chrome: app Off → no OCR with global on or off, Same as General → follows global, On → OCR with global off; Extended scan time on Finder (85 labels either way); Apps page rendered | Passed on macOS 27.0.1; menu-bar submenu and live sessions pending |
| 0.1.17 Overlay occlusion | With screencaptureui's transparent 1920×1200 layer-24 window on screen: Finder labels 8 → 87, System Settings 45, Chrome 93; AX hit test unaffected; overlay rule unit-tested | Passed on macOS 27.0.1 |
| 0.1.16 OCR speed and pre-scan | `--time-ocr` harness: window-only capture vs. whole display on Finder (0.67→0.22 s English; 4.98→1.37 s with Chinese and Japanese) and System Settings (0.63→0.23 s; 4.36→1.28 s), same or more text found; parallel passes no faster; thumbnail of an unchanged window matches; OCR label snapshots on Finder, System Settings, Chrome; pre-scan guards and reuse rules unit-tested | Passed on macOS 27; live pre-scan watcher and reuse at activation pending |
| 0.1.15 Scroll exit | Scroll-mode key rule unit-tested (scroll keys, Esc, ⌃[, Tab, arrows keep; other keys exit and pass through; ⌘/⌃ decided by the shortcut rules) | Live keyboard path pending |
| 0.1.14 Hold Return | Long-press rule unit-tested (0.45 s threshold; ⇧Return, drops, and disabled setting stay immediate) | Live keyboard path pending |
| 0.1.13 Return twice | Native fixture: second click 0.2 s later → click counts 1, 2 (apps trust the click-state field, so the event tap's interval check is what limits the window); window rule unit-tested; General tab rendered with OCR on/off | Passed on macOS 27; live keyboard path pending |
| 0.1.11 scroll settings | Native scroll view: one J at smoothness 0 / 0.75 / 1 settled in 14 / 150 / 290 ms at exactly 55 pt; General tab rendered with the Scrolling group | Passed on macOS 27 |
| 0.1.10 scroll & keys | Native scroll view: one J glides through 16 positions in 155 ms to exactly 55 pt; held J continuous. Wheel events always go to the pointer location (setting the event location warps the cursor), hence the corner placement. Shortcut pass-through rule unit-tested | Passed on macOS 27; live pass-through and corner placement pending |
| 0.1.9 schemes | Appearance page rendered with color coding on and off; real Finder window in all five schemes: neighbors distinct and badge text readable | Passed on macOS 27 |
| 0.1.8 click check | Chrome on github.com: 39/40 links and buttons pass the pre-click hit test on the first try (19/40 before); a link covered by another app's window is refused | Passed on macOS 27 |
| 0.1.6 scroll | Natural scrolling on: native scroll-view fixture moved down/up/right/left for J/K/L/H; VS Code (no AX scroll areas) editor scrolled down and back under the pointer. Synthesized events arrive with their sign flipped when natural scrolling is on (measured) | Passed on macOS 27; natural scrolling off untested live |
| 0.1.5 color | Shading (Always, While typing, opacity 0.16 and 0.3) on a real Finder window and in the documentation scene; neighbor colors in the synthetic file list alternate between contrasting hues; typed letters stay readable on yellow and green badges | Passed on macOS 27 |
| 0.1.4 drag | Synthetic Space-drag glide against the macOS screenshot tool (`screencapture -i`) produced the dragged region; a single-jump drag did not | Passed; live keyboard path with ⇧⌘4 pending |
| Menus / Dock / Control Center | Open menus, status items, Dock targets | Pending |
| Displays and Spaces | Mixed scaling, negative origins, fullscreen, hot-plug | Geometry tests pass; live acceptance pending |
| OCR capture | Permission changes, screen capture, late-result behavior, warm latency | Core merge and offline recognition pass; capture acceptance pending |
| Lifecycle | Sleep/wake, Secure Input, tap disable/recovery, permission revocation | Recovery paths implemented; manual fault injection pending |
| Signed distribution | Developer ID, notarization, fresh-machine Gatekeeper | Pending credentials |

## Release gate

Version 0.1.0 ships with the limitations above explicitly documented. To broaden compatibility confidence, complete the runtime matrix, verify capture permissions and warm OCR latency, test real drag/drop and modified/right/middle/double clicks, exercise cancellation during drag, and run installation/uninstallation on a clean Mac. No universal clickable-element coverage claim is made.

## Appearance and community update — 2026-09-23

The universal build passed with native Liquid Glass hint views, five persistent sRGB color preferences, and the About support link. The core suite now contains 10 passing tests, including invalid/missing color defaults and sRGB normalization. A separate live run passed 30 element and 30 immediate grid click cycles with no leaked characters or duplicate clicks. An earlier run correctly aborted when a documentation window took focus; it was rerun without concurrent window rendering.

Documentation images now capture only synthetic windows through ScreenCaptureKit, because view bitmap caching omits WindowServer-composited glass. Appearance and About images were visually inspected. The built bundle's universal architectures and ad-hoc signature were verified. Older-macOS material fallback, Reduce Transparency, custom-color persistence across a full application relaunch, and mixed-display glass appearance still require manual acceptance. No new release was published.

## Adaptive label placement — 2026-09-23

The core suite now has 15 passing tests. New geometry coverage includes vertical/horizontal clusters, coincident targets, corners, translated display origins, fixed grid centers, connector endpoints, deterministic ordering, and best-effort handling of impossible density. Placement is cached for the full target set before prefix filtering. The universal build passed; the native live fixture again completed 30 element and 30 immediate grid click cycles without missed/duplicate clicks or leaked characters. The synthetic cluster image was rendered and visually inspected: vertical controls use side offsets, horizontal controls use above/below offsets, and connector dots identify the original target centers. Physical multi-display and arbitrary third-party dense-control acceptance remain pending.

## Browser and appearance fixes — 2026-09-24

- The crash report from September 23 identified `Dictionary.init(uniqueKeysWithValues:)` in `HintCanvas.layout()` as the fatal duplicate-key trap. Accessibility identity now uses equality-aware, generation-scoped unique IDs instead of `CFHash` values. Defensive deduplication precedes labels/rendering, and discovery sorting is transitive.
- All 18 core tests passed, including deliberate hash collisions, repeated IDs, and deterministic ordering. The universal app built successfully; a clean staged copy and the installed app passed architecture and ad-hoc signature verification.
- A disposable Chrome window passed discovery, tab revalidation, AXPress activation, and the selected-state assertion. A later repeat fixture failed to expose its named tab within the scan period; this is recorded rather than treated as a universal Chrome pass. Pinned/reordered/removed tabs, tab close buttons, and obscured/modified-click browser cases still need broader manual acceptance.
- Bilibili's homepage completed five accessibility discovery/layout cycles with 140 unique targets, then five further cycles with 139 unique targets. On-device OCR returned 198 unique text targets that also completed label assignment/layout. This verifies the previously failing identity/layout path, not every possible page state.
- The live native fixture passed 30 element and 30 immediate grid click cycles with no missed/duplicate clicks or leaked characters.
- Synthetic window captures at 40% and 100% background opacity were inspected with glass enabled and disabled. Text remains separate from the faded background. The opacity and glass preferences were read back through fresh Settings instances, and the runner restored the original values afterward. The two-column color controls and glass-off switch were visually inspected. System Reduce Transparency and cross-version appearance still require manual acceptance.

The local app was updated with a backup of the previous bundle. These changes have not been released or published to the Homebrew tap.

## Glass text, keyboard status, and first-entry movement — 2026-09-24

Label letters now render in a transparent AppKit foreground view above the native glass hosting view. Composited captures using the actual HintCanvas in a nonactivating panel show visible letters with glass enabled at 40% and 100% background opacity; the glyph layer never inherits material opacity. Glass-off behavior is retained.

The misleading Input Monitoring permission row and listen-access preflight gate were removed. Keyboard capture reports the actual active event tap, Accessibility state, and Secure Input availability. Accessibility and optional Screen Recording have separate request/open-settings actions. This app uses an active `.defaultTap`, not a passive listen-only tap. Fresh-install/revocation checks across older macOS versions remain manual.

Completing an element label now validates its bounds without requiring click-level hit testing. Actual clicks still revalidate the hit target. A disposable Bilibili window passed 12 cursor-movement checks, each with exactly one label entry and no clicks posted. The full 18-test suite and 60-cycle live keyboard/click harness passed. The universal build and installed app signature verified.

The ignored `build/Test/Spray Can.app` path now links to the installed app in `~/Applications`, avoiding FileProvider metadata that repeatedly invalidated signatures inside the project directory. Previous app copies were preserved outside the repository. No app bundle was staged or committed, and no release was published.

## Glass opacity policy — 2026-09-24

The background-opacity slider is now disabled whenever Use Liquid Glass or Reduce Transparency is enabled. Glass renders at its native material opacity, and opacity shortcuts explain the restriction instead of changing an ineffective saved value. Turning glass off restores the saved opacity for plain backgrounds. This supersedes the earlier attempt to fade native glass through an outer opacity modifier. The universal app build is used to validate this small UI change.

## Dictation — 2026-12-14

Push-to-talk dictation on ⌥Space (macOS 26+). `DictationHold` is covered by 7 core tests (press/release, modifier released first, Escape, stray keys, repeats without a start, reset); the full suite (75 tests) and the localization check passed, and the universal Release build verified with `com.apple.security.device.audio-input` in its signature. On macOS 27.2.1 (Apple silicon), `SpeechAnalyzer` + `DictationTranscriber` transcribed synthesized clips: Chinese "你好，这是一个语音输入的测试，明天下午3:00开会" (5.3 s of audio, 0.29–0.35 s), English (3.2 s, 0.26 s); the zh_CN model downloaded on first use in about 27 s. The `.shortDictation` preset and custom options without volatile results produced no final results, so `.longDictation` is used. Not yet checked on a real desktop: holding the key with the event tap, the microphone prompt, the HUD, and pasting into apps. Not tested on macOS 14–25, where the setting reports that macOS 26 is required.

## Whisper dictation engine — 2026-12-14

Optional Whisper engine (WhisperKit 0.18.0, `openai_whisper-large-v3-v20240930_turbo_632MB`) on a MacBook Pro M1 Pro, macOS 27.2.1, measured through `WhisperEngine` itself with a small harness. Test set: 30 Mandarin and 20 US-English FLEURS test clips (real speakers, 543 s in total), scored after removing punctuation and converting to simplified characters.

| Engine | Chinese CER | English WER | Median per clip |
| --- | --- | --- | --- |
| Apple `DictationTranscriber` | 11.4% | 8.3% | 0.70 / 0.66 s |
| Whisper (as shipped) | 9.5% | 5.1% | 1.23 / 0.97 s |

- Language detection: all 50 clips detected correctly. Segments joined with Chinese punctuation, e.g. "钙甲等元素属于金属，银和金等元素当然也是金属。".
- WhisperKit 0.18 returns empty text whenever `promptTokens` is set, with any prompt, with `firstTokenLogProbThreshold` off, and with the full model too. That is why punctuation comes from timestamped segments rather than from a prompt.
- Without the tail rule, 17 of 50 transcripts ended in an invented "Thank you." / "Obrigado." from the last window; with it, none did. A silent recording returns nothing. A 48 kHz float CAF, the format the app records, transcribes correctly.
- The silence check uses contrast, not loudness: 9 English clips peak near −50 dBFS and were wrongly dropped by a −46 dBFS threshold. Speech clips have a 98th/10th-percentile frame ratio of 11.8 or more; steady noise has about 1.1.
- Install: the download from Hugging Face took 35 s. Core ML's first Neural Engine compile took 396–414 s (reproduced on a fresh copy); later loads take about 2.6 s. Running the encoder on the GPU compiles in 77 s but needs 2.3 s per clip, so the Neural Engine is kept. The process footprint stays under 100 MB, because the model lives in the Neural Engine service.
- Checks: 77 core tests (2 new for Whisper text and silence) and the localization check (250 strings) passed; universal Release build verified (app 18 MB, was 6.7 MB).
- Not yet checked: the Settings download flow and dictation with Whisper in the real app (holding the key, HUD, paste), macOS 14–15, and recompilation after a macOS update.
