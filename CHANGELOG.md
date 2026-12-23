# Changelog

## Spray Can 0.1.27

- **Whisper: “ready” now means ready.** Settings showed the Whisper model as ready as soon as its files were there, but the first time the app loads it, Core ML compiles it for the Neural Engine, which takes several minutes (about 8 on an M1 Pro under load). A dictation started meanwhile stayed on “Transcribing…” until the compile finished. Settings now shows “Preparing the model for this Mac…” until the model is loaded, and holding the shortcut meanwhile says the model is still being prepared. If loading fails, Settings says so and offers Try Again. The compiled model is cached, so later launches and restarts load it in a few seconds; a macOS update can make Core ML compile it again.

Validation: 77 core tests and the localization check passed; universal Release build verified.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.26

- **Whisper for dictation (optional, Apple silicon).** **Settings → General → Dictation → Speech recognition** can switch from Apple to Whisper (large-v3-turbo, quantized, through WhisperKit on the Neural Engine). It is more accurate (on a FLEURS sample, Chinese character errors 9.5% vs 11.4%, English word errors 5.1% vs 8.3%) and detects the language of each recording, but takes about 1 s instead of 0.7 s. It also works on macOS 14 and 15. The 630 MB model is downloaded from Hugging Face only when you click **Download**. Core ML then prepares it once, which takes several minutes the first time. **Remove Model** deletes it. Chinese gets commas at pauses and a final full stop, in the script of your preferred Chinese language. Apple stays the default.
- WhisperKit is the project's first dependency, pinned to 0.18.0 and kept in its own `SprayCanWhisper` module.
- **Ubuntu: a top-bar icon.** Like the macOS menu-bar item, it starts a mode (with its shortcut shown), turns OCR on or off and opens the settings, and fills in while a mode is active. Hide it under **Settings → General → Top bar**. Log out and in after updating.
- **Ubuntu: GPU OCR keeps about 1 GB of VRAM instead of about 10 GB.** RapidOCR's CUDA defaults let a full-screen scan with the server model hold about 10 GB for the helper's life. The memory pool now grows only by what a scan needs and is returned after every scan; scans are about 10% slower (about 0.35 s per window on an RTX 5090). Switching the OCR device in the settings now frees the previous engine, and the **OCR device** setting explains the choice.

Validation (macOS): see docs/VALIDATION.md, "Whisper dictation engine". 77 core tests and the localization check passed; universal Release build verified. Not yet tried in the real app on a desktop.

Validation (Ubuntu): 37 helper tests and the end-to-end checks in an isolated headless GNOME Shell passed; the top-bar menu was checked there (starting Grid from it, the icon state, hiding it). OCR memory and timing measured on six 2500–3600 px screenshots on an RTX 5090.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.25

- **Ubuntu support (GNOME on Wayland).** `linux/` adds a GNOME Shell extension (GNOME 46–50) and a Python D-Bus helper with all four modes. It reads controls through AT-SPI and runs optional OCR with PP-OCRv5 (RapidOCR): the server model on an NVIDIA GPU, the mobile model on the CPU otherwise. Install with `linux/install.sh` (no sudo); see [linux/README.md](linux/README.md).
- **Dictation.** Hold ⌥Space, speak, release: the words are typed where the cursor is, and the clipboard is put back afterwards. Esc cancels. Speech never leaves the computer.
  - **macOS 26 and later:** Apple's on-device speech models (`SpeechAnalyzer` with `DictationTranscriber`), in one language chosen in **Settings → General → Dictation** (Automatic follows your preferred languages); macOS downloads a language's model the first time. Asks for the microphone on first use; the shortcut can be changed in **Settings → Shortcuts**. The app is now signed with the audio-input entitlement, which the hardened runtime requires for the microphone.
  - **Ubuntu:** local Whisper (faster-whisper): large-v3-turbo on an NVIDIA GPU, small on the CPU; language detected per clip, Chinese in simplified characters; Ctrl+Shift+V in terminals, Ctrl+V elsewhere.

Validation (macOS): 75 core tests (7 new for the push-to-talk key handling) and the localization check passed; universal Release build verified with the audio-input entitlement. Apple's recognizer transcribed synthesized Chinese and English clips on macOS 27 in 0.3–0.9 s (the Chinese model downloaded in about 27 s the first time). Holding the key, the microphone prompt, and pasting into apps still need a check on a real desktop.

Validation (Ubuntu): 38 helper tests and the end-to-end checks in an isolated headless GNOME Shell (4 of them for dictation) passed; installed and tried on Ubuntu with GNOME 50 (RTX 5090; GPU OCR about 0.2–0.3 s per window).

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust. Accessibility and Screen Recording permissions are kept; macOS asks for the microphone the first time you hold ⌥Space.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.24

- **The grid appears without a stall on several displays.** With a 1920×1080 and a 2560×1440 display and 60-point cells (1,608 cells), laying the grid took about 210 ms and each typed letter 45–80 ms; now about 48 ms (25 ms once warm) and 8–18 ms.
  - Flat label badges are drawn directly instead of as one SwiftUI view each (about 120 ms for 1,600 badges); only Liquid Glass badges still use SwiftUI.
  - Label placement skips the connector-crossing checks when no label has a connector, as in the grid, where they compared every pair of cells (about 30 ms).
  - Without glass badges, letters are drawn on the overlay itself rather than in a second display-sized layer; each display draws only its own grid lines; the status card is updated instead of rebuilt on every keystroke.

Validation: 68 core tests and a localization check passed. Timed with the new `--time-grid` harness on two displays (release build, three runs each, before and after). README images rendered before and after with flat and glass badges: identical apart from antialiasing at badge edges.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.23

- **No more window-sized label in Spotify.** An app opened with full accessibility builds the same full web tree as enhanced accessibility, including page-sized wrappers marked as pressable; in Spotify one group covered the whole window and shaded it. Those wrappers are now pruned whenever the app runs with `--force-renderer-accessibility`, not only with enhanced accessibility on (0.1.22 had turned enhanced off for Spotify, and pruning with it). App analysis measures relaunched apps the same way.

Validation: 68 core tests and a localization check passed. Spotify snapshot with the flag: the 1512×853 group and one small nested group are gone (149 → 147 targets, connectors 23 → 17); rows, buttons, playback controls, and the queue keep their labels.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.22

- **Spotify labels stay on.** Profiles that asked Spotify (and other CEF apps) for enhanced accessibility, which they ignore, now use **Full accessibility at launch** instead, the only switch that works for them. Spotify also accepts no runtime switch (`AXManualAccessibility` is unsupported), so it has to be opened with the flag.
- **This App** in the menu bar now has **Full accessibility at launch** for Chromium-based apps. Turning it on offers to restart the app right away, and **Restart with Full Accessibility** appears while the app is still running without it.
- In label mode, an app that would expose its controls if opened with full accessibility, but shows almost no labels, says so in the status line and points to the menu item.
- Apps opened just before Spray Can started (Spotify often wins the race at login) are relaunched with the flag too, if they opened less than a minute earlier; an app already in use is never interrupted.

Validation: 68 core tests and a localization check passed. Analysis with a saved profile of enhanced on and the launch flag off: before the change it suggested a relaunch, after it the profile counted as flagged. `AXManualAccessibility` on Spotify returned "attribute unsupported". The menu items and status hint were not exercised live while the installed copy was running.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.21

- **Scroll mode starts at once.** HJKL and the arrows scroll the focused window as soon as you press ⌃J; the scan that used to hold them back (up to 1.3 s in VS Code) now runs in the background and only finds the areas Tab moves between. If you start scrolling before it finishes, the pointer stays where you are.
- **Fixed a crash while drawing labels.** Label letters are now drawn directly with Core Text instead of AppKit's string drawing, which crashed twice inside Core Text after long sessions (0.1.16 and 0.1.20). Labels look the same.

Validation: 65 core tests and a localization check passed. Label snapshots on Finder and Chrome before and after: same label count, connectors, and positions, with identical letters. Scan times measured with the snapshot harness: VS Code 1,324 ms (bounded), Chrome 278 ms, Finder 259 ms, Spotify 253 ms. Scrolling during the scan was not exercised live while the installed copy was running.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.20

- **Full accessibility at launch** for Chromium-based apps such as Spotify (CEF), which ignore enhanced accessibility: Spray Can quits the app and opens it with `--force-renderer-accessibility`, and does so again whenever you open it normally. In Spotify, labels went from 3 to 166 and covered text from 0% to 99%. App analysis suggests it for poorly covered CEF and Chromium apps, tries it after you confirm, and keeps it only if it helps.
- App analysis no longer says "Reads well" when labels cover little of an app's text but nothing more can be turned on; it explains that text recognition and the grid remain.
- "Scan time" is now **Scan time limit**, with its seconds shown (Normal up to 0.85 s, Extended up to 2 s), and analysis shows how long the scan took.
- Enhanced accessibility is no longer offered for CEF apps, which accept but ignore it.

Validation: 65 core tests and a localization check passed. Spotify opened normally: analysis suggested full accessibility at launch; the trial quit and reopened it with the flag and kept the setting (labels 3 → 166, text covered 0% → 99%). With the setting on, Spotify opened normally was relaunched with the flag within seconds. Apps page rendered in Chinese with example results. The Settings flow in the installed copy was not exercised while it was running; see docs/VALIDATION.md.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.19

- **App analysis** in Settings → Apps: choose running apps and analyze them. Analysis only reads: it counts the labels Spray Can finds, measures how much visible text they cover (with Screen Recording), and times the scan. Each app gets suggestions with their risks: enhanced accessibility for web-based apps (WebView2, Chromium, CEF), text recognition for this app, or Extended scan time. Nothing changes until you tick suggestions and confirm.
- **Enhanced accessibility** per app: asks a web-based app for its full accessibility tree and keeps one label per row. When applied from analysis it is tried first and turned off again unless labels grow by 20% or text coverage by 15 points. Spray Can turns it off when you switch it off, remove the app, or quit.

Validation: 65 core tests (app type detection, suggestions, keep rule, row pruning, profile compatibility) and a localization check passed. Analysis run on nine running apps; trials on Teams (57 → 63 labels) and Spotify (3 → 3) were turned off again automatically and confirmed off afterwards. With Teams in enhanced mode, pruning cut labels from 152 to 63 and connectors from 55 to 17. The Settings page and live sessions in the installed copy were not exercised while it was running; see docs/VALIDATION.md.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.18

- Per-app settings: a new **Apps** page in Settings, and **This App** in the menu bar for the app you're working in. For each app, choose text recognition (Same as General, On, Off), whether to prepare text labels in advance, and scan time (Normal or Extended, for apps such as Finder and System Settings that answer slowly). Apps without settings follow General.

Validation: 59 core tests (profile resolution, saved-profile compatibility) and a localization check passed. With the snapshot harness on Chrome, OCR followed the app setting in all six combinations of app setting and global setting. Apps page rendered and checked. The menu-bar submenu and live sessions were not exercised while the installed copy was running; see docs/VALIDATION.md.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.17

- Fixed element labels disappearing in every app (only menu-bar labels remained) while macOS's screenshot helper kept an invisible full-screen layer open, for example after a screenshot that suggested an event. Overlays above normal windows that cover a whole display no longer count as hiding controls.

Validation: 56 core tests (including the overlay rule) and a localization check passed. With the screenshot helper's layer present, labels in Finder went from 8 (menu bar only) to 87; System Settings 45 and Chrome 93. Clicks were unaffected: the accessibility hit test already saw through the layer.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.16

- Text recognition reads only the target window instead of the whole display: about 3× faster (Finder, English: 0.67 s → 0.22 s; English + Chinese + Japanese: about 4.9 s → 1.3 s), so OCR labels reshuffle the label set much sooner.
- New option, off by default: General → Targets → Prepare text labels in advance. About a second after a window gets focus, Spray Can reads it on-device, only when connected to power (not in Low Power Mode or when the Mac is hot). When you activate and a tiny thumbnail shows the window unchanged, text labels appear with the first frame instead of a moment later.

Validation: 55 core tests (pre-scan guards, thumbnail tolerance, reuse rules) and a localization check passed; OCR timing measured on Finder and System Settings with one and three languages; OCR label snapshots on Finder, System Settings, and Chrome. The live pre-scan path was not exercised while the installed copy was running; see docs/VALIDATION.md.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.15

- Scroll mode ends when you press a key that isn't a scroll key, and that key goes to the app as usual (Space pages down, a letter types). Scroll keys (HJKL, D/U, gg/G, Tab), Esc, and ⌘/⌃ shortcuts keep it active.
- Arrow keys scroll in scroll mode, with ⇧ for half pages.

Validation: 52 core tests (including which keys keep scroll mode) and a localization check passed. The live keyboard path was not exercised while the installed copy was running; see docs/VALIDATION.md.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.14

- Hold Return to right-click: after typing a label, holding Return for about half a second right-clicks. A normal press still left-clicks, now on release. Turn it off in General → Clicking → Hold Return to right-click (Return then clicks on press again).
- A Return still held after a right-click no longer auto-repeats into the app, so it can't pick a context-menu item.

Validation: 51 core tests (including the long-press rule) and a localization check passed. The live keyboard path was not exercised while the installed copy was running; see docs/VALIDATION.md.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.13

- Press Return twice to double-click: after a Return click, a second Return within your Mac's double-click speed turns it into a double-click. Any other key ends the window and goes to the app. Turn it off in General → Clicking.
- A more organized General tab: Clicking, Keyboard, Targets, Scrolling, and App sections. Text-recognition options appear only when OCR is on, and the shortcut summary moved to the Shortcuts tab and README.
- A rewritten README in all six languages: a hero demo, three-step how-it-works, a highlights grid, a cheat sheet, and shorter install, privacy, and OCR sections.

Validation: 50 core tests (including the double-click window rule) and a localization check passed. In a native fixture, a second click 0.2 s after the first registered as a double-click (click counts 1, 2). The General tab was rendered with OCR on and off. The live Return-twice path through keyboard capture was not exercised while the installed copy was running; see docs/VALIDATION.md.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.12

- Scroll mode no longer moves the pointer by default: it scrolls whatever is under the pointer, and Tab moves the pointer into a scroll area when you want one. Choose another placement in General → Scrolling → Pointer in scroll mode.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.11

- Adjustable scroll smoothness (General → Scrolling): from Off (instant) to very smooth. The default matches 0.1.10 (about 150 ms per step); the smoothest setting glides for about 300 ms.
- Choose where the pointer waits in scroll mode: right edge (new default, vertically centered), left edge, bottom edge, bottom-right corner, center, or Don't move.

Validation: 49 core tests (including smoothness levels and pointer placements) and a localization check passed. In a native scroll view, one J at smoothness Off, 75%, and 100% settled in 14, 150, and 290 ms, each at exactly 55 pt.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.10

- Smooth scrolling: each scroll step glides in eased increments over about 150 ms instead of jumping, and holding a key scrolls continuously. Top/bottom jumps (gg / G) stay instant.
- Scroll mode no longer puts the pointer in the middle of the window. macOS delivers scroll events wherever the pointer is, so it now waits at the active area's bottom-right corner and returns to where it was when scroll mode ends.
- Use macOS shortcuts during navigation: ⌘ and ⌃ shortcuts Spray Can doesn't use (copy, paste, close window, Spotlight, input source) now reach macOS and apps while labels are shown. Turn it off in General → Let macOS shortcuts work during navigation.

Validation: 48 core tests (including eased scroll steps and which shortcuts pass through) and a localization check passed. In a native scroll view, one J moved through 16 positions over 155 ms to exactly 55 pt, and a held J scrolled continuously. Pass-through and the pointer corner were not exercised live through the keyboard capture; see docs/VALIDATION.md.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.9

- Color schemes for color coding: Vivid (default), Pastel, Color-blind safe (Okabe–Ito based), Bold, and Neon. Each scheme's eight colors are chosen for large perceptual distances, and badge text switches between black and white for contrast.
- A cleaner Appearance page in sections: Labels, Color coding, Colors, and Grid. With color coding on, the label tint, OCR tint, and label text pickers move into a collapsed "Plain label colors (grid mode)" group, since only grid labels still use them; scheme and shading controls are hidden while color coding is off.
- Settings passed as command-line defaults (`-colorCodeTargets NO`, `-shadingOpacity 0.3`) now take effect; boolean and number settings previously ignored them.

Validation: 46 core tests (including per-scheme color separation and neighbor contrast) and a localization check passed. The Appearance page was rendered with color coding on and off, and a real Finder window was checked in all five schemes.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.8

- Fix Return sometimes doing nothing in Chrome (and other Chromium browsers and Electron apps), so it no longer needs a second press. Before clicking, Spray Can checks that nothing covers the target. Chromium often answers that check with a container around the link instead of the link itself, or with the whole page on the first try, so more than half of the links on a typical page failed the first check and showed "Target disappeared". An ancestor now counts as a match, the check is asked again briefly, and a target is accepted when the answer comes from its own window. A different window or app on top still blocks the click.

Validation: on a live github.com page in Chrome, 39 of 40 links and buttons pass the check on the first Return (previously 19 of 40), and a link covered by another app's window is still refused.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.7

- Keep permissions across updates: releases are now signed with the project's own long-lived certificate instead of an ad-hoc signature. macOS ties Accessibility and Screen Recording permission to the signing identity, so from this release on updates keep them. Grant them once more after updating to 0.1.7.

Validation: two different builds signed with the certificate have identical designated requirements, and a self-signed release packaged locally verifies with `codesign --verify --deep --strict`. Permission persistence across a real Homebrew upgrade is confirmed with the next release.

This release is signed with the project's own certificate and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.6

- Fix scroll direction with natural scrolling on: J now scrolls down and K up (and H/L, D/U, gg/G, and the scroll shortcuts in other modes follow suit). macOS applies the natural-scrolling setting to synthesized scroll events too, so Spray Can now follows it.
- Scroll in VS Code and other apps that expose no accessibility scroll areas: scroll mode scrolls under the pointer, and Tab moves to the app's content area.

Validation: 45 core tests (including scroll direction with natural scrolling on and off) and a localization check passed. A native scroll-view fixture confirmed J/K/H/L directions with natural scrolling on, and a VS Code editor scrolled down and back under the pointer. Scroll direction with natural scrolling off is covered by unit tests only; see docs/VALIDATION.md.

This release is ad-hoc signed and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.5

- Shade elements in their label's color, so each label and its element pair up at a glance. Choose Always (default), While typing, or Off in Appearance, and adjust the shading opacity.
- Nearby labels now get clearly different colors: each label takes the palette color most different from its neighbors' colors, with the nearest neighbors counting most (no more red next to orange).
- OCR labels are color-coded and shaded like element labels, with a dashed outline marking them as text locations.
- Color-coded badges are solid even with Liquid Glass, which washed their colors out.
- Typed letters on color-coded badges are dimmed instead of drawn in the highlight color, which could vanish on yellow or green badges.
- Folder rows keep their own label when they contain a disclosure triangle.
- README: new images showing labels beside text, color coding, and shading, rendered from a synthetic example window with default settings.

Validation: 44 core tests (including palette separation and nearest-neighbor contrast), a localization check, and a universal Release build passed. Shading was checked on a real Finder window and in the synthetic documentation scene, before and after typing. Glass rendering of solid color badges on macOS 14–15 remains to be validated; see docs/VALIDATION.md.

This release is ad-hoc signed and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.4

- Readable labels: each label now touches its element and sits right after the element's text, on the same line, instead of drifting away on a connector line. Labels may overlap an element's padding but never its text or icon. Text positions come from the accessibility tree and a fast on-device text pass over the target window; nothing is stored.
- One label per item: a row no longer gets separate labels for its cells, name field, and date column, and a sidebar row that only wraps a button shares that button's label.
- Color coding fills each badge with a color that differs from its neighbors. Outlines appear only while you type, around the elements that still match. OCR labels keep their own tint.
- Fix Space and = drags in the macOS screenshot tool and other apps that ignore a drag that jumps: held moves now glide to the destination, and Return or Space drops once the glide arrives.
- Fix text targeting on windows that span several displays.

Validation: 42 core tests and a localization check passed, along with a universal Release build. Real-window snapshots of System Settings, Finder, and Safari compared before and after: connectors dropped from 108 to 0, 245 to 2, and 11 to 8 (out of 112 labels), and layout takes 2–8 ms per window. A synthetic gliding drag captured a region with the macOS screenshot tool, where a single-jump drag did not. Pressing Space in a live ⇧⌘4 session and non-Latin text positions remain to be validated; see docs/VALIDATION.md.

This release is ad-hoc signed and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.3

- Stop labelling the same element twice: OCR text that an element label already marks (text inside a button, or a title right next to its icon) is skipped. Turn it off with General → Hide text labels on known elements.
- Keep connector lines from crossing each other or running through other labels, and keep moved labels close to their element: labels now try spots flush against every side of the element first, and briefly overlapping a neighboring element beats jumping far away.
- Color-code labels: each element label, its connector, and a box around its element share a color, and nearby labels always get different colors. Toggle it in Appearance → Color-code labels and target boxes.
- Space drags: after a label moves the pointer in Elements or Grid mode, press Space to hold the button, type another label to drag there, and press Space or Return to drop. Useful for screenshot selections.
- Move the status card out of the way: it picks the bottom center, top, or a corner, whichever does not cover labels, their elements, the selection, or the pointer.

Validation: 37 core tests (including OCR de-duplication, connector crossings in dense clusters, label distance, neighbor colors, HUD placement, and the Space binding), a localization consistency check, and a universal Release build with bundle verification passed. On an 800-target page fixture, layout takes about 0.55 s in a Release build with no connector conflicts (previously about 1 s and 942 conflicts). Live dragging with Space, OCR de-duplication, and HUD movement in third-party apps remain to be validated; see docs/VALIDATION.md.

This release is ad-hoc signed and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.2

- Follow the target window: switching tabs or windows, opening, moving, resizing, or closing a window, and switching apps (including ⌘Tab) re-scans and shows fresh labels instead of ending navigation. Partial labels are cleared; an in-progress drag is still cancelled.
- Recognize several OCR languages at the same time. Choose and order any languages Apple Vision supports; each writing system gets its own pass on the same screenshot, so English, Chinese, Japanese, and Korean text can be labelled in one scan.
- Place labels beside their element instead of on top of it. Choose left, right, above, below, or on the element, and tune horizontal and vertical offsets in Appearance.
- Localize the interface in 简体中文, 繁體中文, 日本語, 한국어, and Español, with an in-app language picker (General → Language).
- Add README translations with a language bar.
- Fix the Help & Shortcuts menu link.

Validation: 31 core tests (including window-refresh rules, OCR language grouping and merging, and label placement), a localization consistency check, a universal Release build with bundle verification, and a Vision smoke test on a mixed English/Chinese/Japanese/Korean image (all five strings found with multi-pass OCR; English-only and single combined requests miss some) passed. Live window-following across third-party apps, ⌘Tab behavior, and the translated interface on every macOS version remain to be validated; see docs/VALIDATION.md.

This release is ad-hoc signed and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```

## Spray Can 0.1.1

- Fix the Bilibili crash caused by duplicate accessibility target IDs; retain distinct elements even when their hashes collide.
- Activate Chrome tab-strip tabs through their accessibility action for ordinary left-clicks, with visibility and stale-target checks.
- Move the cursor after one completed label without requiring click-level hit testing; clicks still validate the target.
- Keep label text in a separate foreground layer so native glass cannot hide it.
- Add a saved Liquid Glass toggle and compact two-column color controls.
- Disable background opacity controls and shortcuts while glass or Reduce Transparency is enabled; preserve the setting for plain backgrounds.
- Replace the redundant Input Monitoring setup with actual keyboard-capture status. Accessibility enables navigation; Screen Recording remains optional for OCR.

Validation: 18 core tests, 60 native click cycles, 12 single-entry cursor moves in a disposable Bilibili window, and Bilibili accessibility/OCR layout checks passed. A Chrome tab-selection check passed; broader tab edge cases and cross-version compatibility remain documented in docs/VALIDATION.md.

This release is ad-hoc signed and not notarized by Apple. If macOS blocks first launch, use System Settings → Privacy & Security → Open Anyway for the app you choose to trust.

```sh
brew update
brew upgrade --cask kymer0615/tap/spray-can
```
