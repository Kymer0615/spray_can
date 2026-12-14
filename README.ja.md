<p align="center">
  <img src="docs/images/icon.png" width="112" alt="Spray Can アプリアイコン">
</p>

<h1 align="center">Spray Can</h1>

<p align="center">
  <strong>マウスに触れずに、画面上のあらゆるものをクリック。</strong><br>
  コントロールにはラベル、それ以外の場所にはグリッド、そしてその間にあるテキストにはプライベートなデバイス上の OCR。
</p>

<p align="center">
  macOS と Ubuntu に対応 · 無料のオープンソース（MIT） · 100% デバイス上で処理
</p>

<p align="center">
  🌐 <a href="README.md">English</a> · <a href="README.zh-Hans.md">简体中文</a> · <a href="README.zh-Hant.md">繁體中文</a> · <strong>日本語</strong> · <a href="README.ko.md">한국어</a> · <a href="README.es.md">Español</a>
</p>

```sh
brew install --cask kymer0615/tap/spray-can              # macOS
git clone https://github.com/Kymer0615/spray_can && spray_can/linux/install.sh   # Ubuntu
```

![Spray Can がウインドウにラベルを付けてファイルをクリックする様子](docs/images/element-demo.gif)

## 使いかた

1. **⇧⌘J** を押します。すべてのボタン、リンク、行、フィールドの、テキストのすぐ隣に短いラベルが表示されます。
2. ラベルを入力します。ポインタがその場所へ移動します。
3. **Return** を押すとクリックします。**2 回**押すとダブルクリック、**長押し**すると右クリックです。

マウスもトラックパッドも不要。カーソルを探す必要もありません。Spray Can は **macOS**（14 以降）でも **Ubuntu**（GNOME on Wayland）でも同じように使えます。

## 主な特長

<table>
<tr>
<td width="50%" valign="top">

### 邪魔にならないラベル
ラベルは要素のテキストの隣に置かれ、これからクリックするテキストやアイコンを隠しません。密集したリストやツールバーでも、ラベルは項目ごとに 1 つです。

<img src="docs/images/elements.png" alt="ファイルウインドウの各項目の隣に表示されたラベル">

</td>
<td width="50%" valign="top">

### 色分け
近くのラベルにははっきり異なる色が使われ、各要素も同じ色で塗られるので、ラベルと要素の対応がひと目でわかります。1 文字入力すると、一致するものだけが残ります。色覚多様性に配慮した配色を含む、5 つの配色から選べます。

<img src="docs/images/color-coding.png" alt="文字を入力する前と後の色分けされたラベル">

</td>
</tr>
<tr>
<td width="50%" valign="top">

### それ以外はグリッドで
キャンバス、ゲーム、リモートデスクトップ、ラベルのないアイコンも、**⇧⌘K** を押せば、どのディスプレイのどの位置にでも届きます。

<img src="docs/images/grid.png" alt="画面全体を覆うグリッドラベル">

</td>
<td width="50%" valign="top">

### ドラッグとスクリーンショット
**Space** でボタンを押したままにし、2 つ目のラベルを入力してそこまでドラッグし、もう一度 **Space** を押してドロップします。システムのスクリーンショットツールも操作できます。

<img src="docs/images/screenshot-demo.gif" alt="グリッドラベルと Space でスクリーンショットを撮る">

</td>
</tr>
</table>

ほかにも:

- **アクセシビリティが見逃すものまで見える。** オプションのデバイス上の OCR が、コントロールを公開していないアプリでも表示中のテキストにラベルを付けます。複数の言語を同時に認識できます。
- **滑らかなスクロールモード。** **⌃J** を押してから **HJKL** または矢印キーで操作します。ほかのキーを押すとモードを終了し、そのキーは App に届きます。滑らかさは調整可能で、VS Code などの Electron アプリでも動作します。
- **ショートカットはそのまま。** ラベルの表示中も、⌘C、⌘V、⌘W、アプリランチャーなど、Spray Can が使わないショートカットは引き続き使えます。
- **フォーカスに追従。** タブ、ウインドウ、アプリを切り替えると（⌘Tab でも）、新しいラベルが表示されます。
- **それぞれのシステムでネイティブ。** macOS では Swift と AppKit で作られたアプリ（macOS 26 では Liquid Glass に対応、インターフェイスは 6 言語）、Ubuntu では GNOME Shell 拡張機能です。

## 4 つのモード

| モード | ショートカット | 用途 |
| --- | --- | --- |
| **要素** | ⇧⌘J | ボタン、リンク、行、フィールド、OCR テキスト |
| **グリッド** | ⇧⌘K | どのディスプレイの任意の位置にも |
| **フリースタイル** | ⇧⌘L | ポインタを少しずつ、またはセル単位で移動 |
| **スクロール** | ⌃J | HJKL でのスクロール、半ページ移動、先頭と末尾へのジャンプ |

グローバルショートカットはすべて設定で変更できます。ショートカットは Mac のキーで表記しています。Ubuntu では ⌘ は Super キーにあたり、デフォルトは ⇧Ctrl/⇧Super+J、K、L と Super+J なので、[Toshy](https://github.com/RedBearAK/toshy) を使えば同じ物理キーで操作できます。[linux/README.md](linux/README.md) を参照してください。

**音声入力：**⌥Space を押したまま話して離すと、カーソル位置に入力されます（Esc でキャンセル）。音声はお使いのコンピュータ上で認識されます。macOS 26 以降では Apple の音声モデル、Ubuntu では Whisper を使います。Apple シリコン搭載の Mac では、**設定 → 一般 → 音声入力**で Whisper に切り替えられます。630 MB を一度だけダウンロードする必要がありますが、より正確で（特に中国語）、言語を自動で判別し、macOS 14 と 15 でも使えます。

## 早見表

| キー | 操作 |
| --- | --- |
| ラベルを入力 | ポインタをその場所へ移動 |
| **Return** | クリック · 素早く 2 回: ダブルクリック · 長押し: 右クリック |
| `]` / `[` / `\` | 右クリック / 中クリック / ダブルクリック |
| **Space** または `=` | ボタンを押したままにしてドラッグ。もう一度押すとドロップ |
| 矢印 · ⌥ 矢印 | ポインタを少し移動 · 1 セル分移動 |
| ⇧ 矢印 | スクロール |
| **Esc** | 入力した文字をクリアし、もう一度押すと終了 |

Emacs と vi のキー割り当てを含む全一覧は [SHORTCUTS.md](docs/SHORTCUTS.md) を参照してください。

## 自分好みにカスタマイズ

設定できる項目はシステムによって少し異なります。macOS では以下のすべてを、Ubuntu ではショートカット、色、ラベルのサイズ、グリッド、スクロール、クリック、OCR を設定できます。

![外観の設定](docs/images/appearance.png)

- ラベルの位置、サイズ、オフセット、Liquid Glass または無地の背景
- 5 つの配色による色分け、要素の塗り、塗りの不透明度
- スクロールの滑らかさと、スクロールモードでのポインタの位置
- ラベルの入力が完了したらすぐにクリック、Return を 2 回押してダブルクリック
- OCR のオン/オフと、テキスト認識の言語
- App ごとの設定：OCR のオン/オフ、応答の遅い App のスキャン制限時間の延長、Spotify など Chromium ベースの App の起動時の完全なアクセシビリティを **設定 → App** またはメニューバーの **この App** から
- **App の分析**：選んだ App を Spray Can がどれだけ読み取れるかを確認し、リスクを確認してから提案を適用（Web ベースの App 向けの拡張アクセシビリティは、まず試して効果がある場合のみ維持）
- すべてのグローバルショートカットと、オプションの vi のキー割り当て

## インストール

### macOS

```sh
brew install --cask kymer0615/tap/spray-can
open "/Applications/Spray Can.app"
```

アップデートは `brew update && brew upgrade --cask kymer0615/tap/spray-can`、削除は `brew uninstall --cask spray-can` で行います（環境設定は保持されます）。[Releases](https://github.com/Kymer0615/spray_can/releases) からユニバーサル ZIP をダウンロードし、**Spray Can.app** を「アプリケーション」フォルダに移動してインストールすることもできます。

Spray Can は以下の権限を要求します。

1. **アクセシビリティ**: コントロールの検出、ナビゲーションキーのキャプチャ、ポインタの移動、クリック、ドラッグ、スクロールに使います。
2. **画面収録**（オプション）: デバイス上の OCR と、ラベルの隣に置くテキストの検出にのみ使います。

リリースは **プロジェクト独自の証明書で署名されており、公証されていません**。すべてのリリースを同じ証明書で署名しているため、アップデートしても macOS は Spray Can の権限を保持します（0.1.7 以降）。初回起動が macOS にブロックされた場合は、**システム設定 → プライバシーとセキュリティ → このまま開く** を使ってください。リリースアーカイブとその SHA-256 チェックサムはバージョン管理されています。[リリース手順](docs/RELEASING.md)を参照してください。

### Ubuntu（GNOME on Wayland）

```sh
git clone https://github.com/Kymer0615/spray_can
spray_can/linux/install.sh
```

sudo は不要です。スクリプトがヘルパーを `~/.local/share/spray-can/` にセットアップし（OCR ランタイムとモデル: NVIDIA では GPU 版、それ以外では CPU 版）、GNOME Shell 拡張機能をインストールします。その後、ログアウトしてログインし直し、`gnome-extensions enable spraycan@kymer0615.github.io` を実行してください。対応環境は Wayland 上の GNOME Shell 46–50 で、X11 セッションには対応していません。権限の確認ダイアログは表示されません。ヘルパーがデスクトップのアクセシビリティスイッチをオンにするので、Chromium、Electron、Firefox がコントロールを公開します。Chrome と Electron のアプリでは `--force-renderer-accessibility` も必要な場合があります。詳細、Toshy に関する注意、トラブルシューティング: [linux/README.md](linux/README.md)。

## プライバシー

すべての処理はお使いのコンピュータ上で行われます。OCR はローカルで動作し（macOS では Apple Vision、Ubuntu では RapidOCR と PP-OCRv5）、スクリーンショットはメモリ内で処理され、スキャン直後に破棄されます。スクリーンショットのログ、分析、クラウド推論は一切なく、アカウントも不要です。**テキストラベルを事前に準備** をオンにすると、ウインドウに切り替えて約 1 秒後にも同じ方法でそのウインドウを読み取ります（電源接続時のみ）。結果はメモリ内にのみ保持されます。**App の分析**は、開始したときだけ、選んだ App のウインドウを 1 回読み取ります。**音声入力**は、ショートカットを押している間だけマイクを使います。録音は文字に変換された後に削除され、テキストはログに残りません。Spray Can 自身がダウンロードするのは、オプションの Whisper モデルだけです。**ダウンロード**をクリックしたときに Hugging Face から取得します。

## OCR

OCR は**複数の言語を同時に**読み取れます。

macOS では Apple Vision を使います。言語の選択と並べ替えは **一般 → テキスト認識の言語** で行います。英語、フランス語、スペイン語のように同じ文字体系を持つ言語はまとめて認識されます。中国語、日本語、韓国語のように文字体系が増えるごとに、同じスクリーンショットに対する認識処理が 1 回追加されるため、スキャンに少し時間がかかります。デフォルトでは、Spray Can はシステムの優先言語と英語を選択します。認識するのは対象のウインドウだけです。**一般 → 対象 → テキストラベルを事前に準備**（デフォルトはオフ）をオンにすると、事前に読み取ってテキストラベルをすぐに表示できます。

Ubuntu では RapidOCR 経由で PP-OCRv5 を使います（デフォルトはオフ。設定でオンにします）。NVIDIA GPU がある場合は大きいサーバーモデルを GPU 上で実行し（ウインドウあたり約 0.2–0.3 秒）、ない場合はモバイルモデルを CPU 上で実行します（1–2 秒）。中国語と英語は 1 回の処理で読み取ります。

OCR が認識するのはテキストの位置であり、クリックできるかどうかではないため、テキストのラベルが見出しを指すことがあります。ラベルのないアイコンやカスタムキャンバスには、グリッドを使ってください。互換性とテスト状況については [VALIDATION.md](docs/VALIDATION.md) を参照してください。

## ソースからビルド

macOS: **Xcode 26 以降** が必要です。

```sh
scripts/test.sh            # core tests + localization check
scripts/build.sh           # universal Release build
scripts/install-local.sh
```

その他のツール: `scripts/render-docs.sh`（README の画像）、`scripts/snapshot-labels.sh`（実際のウインドウに重ねたラベル）、`scripts/integration-test.sh`、`swift scripts/ocr-smoke.swift`、`python3 scripts/check-localizations.py`。`SprayCanCore` にはセッションのステートマシン、ラベルの配置などの純粋なロジックが、`Sources/SprayCanApp` にはアプリ本体、イベントキャプチャ、検出、オーバーレイが含まれます。[AGENTS.md](AGENTS.md) と[アーキテクチャノート](docs/ARCHITECTURE.md)を参照してください。

Ubuntu: `linux/` には GNOME Shell 拡張機能と Python ヘルパーが含まれます。ヘルパーのテスト: `cd linux/helper && ~/.local/share/spray-can/venv/bin/python -m pytest`。`linux/extension/dev/` は分離されたヘッドレスの GNOME Shell を起動し、お使いのセッションに一切触れずにエンドツーエンドテストを実行します。[Linux の設計ノート](linux/docs/DESIGN.md)を参照してください。

## ステータス

macOS では、Spray Can 0.1.26 は macOS 14 以降で動作します。ナビゲーションのコアは 1,000 回の高速な起動サイクルによるストレステストを経ており、ネイティブのテスト用アプリでは 60 回の要素/グリッドのクリックサイクルを、クリックの取りこぼしや入力の漏れなく完了しました。サードパーティ製アプリ、複数ディスプレイ、フルスクリーン、古いバージョンの macOS は現在も検証中です。[VALIDATION.md](docs/VALIDATION.md) を参照してください。

Ubuntu 版（0.1.0）は公開されたばかりです。分離された GNOME Shell で 37 件のヘルパーテストと 32 件のエンドツーエンドチェックに合格しており、GNOME 50 の Ubuntu でテスト済みです。スケーリングが混在する複数モニタ、Flatpak アプリ、GNOME 50 より前のバージョンは現在も検証中です。

## コミュニティ

[Issue や機能のアイデア](https://github.com/Kymer0615/spray_can/issues)、テスト、[コントリビューション](https://github.com/Kymer0615/spray_can/pulls)を歓迎します。特に、アクセシビリティの対応範囲、OCR の検証、インタラクションデザイン、ドキュメント、アプリ間でのテストへの協力をお待ちしています。

<p>
  <a href="https://buymeacoffee.com/ziyang"><img src="docs/images/buymeacoffee.png" width="28" alt="コーヒーをおごる"></a>
  Spray Can が役に立ったら、<a href="https://buymeacoffee.com/ziyang">コーヒーをおごって</a>いただけるとうれしいです。支援は任意であり、機能が解放されることはありません。
</p>

## クレジット

オリジナルの実装とアートワークは [MIT License](LICENSE) の下で公開されています。ワークフローの着想元: [Scoot](https://github.com/mjrusso/scoot) · [Vimac](https://github.com/nchudleigh/vimac)。どちらのプロジェクトのソースコードやビジュアル素材も同梱していません。
