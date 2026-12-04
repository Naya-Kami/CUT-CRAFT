# CUT-CRAFT

CutCraft Proは、動画のカット、字幕、BGM・効果音の編集から書き出しまでをオフラインで行えるデスクトップアプリです。起動すると内蔵素材を使ったサンプルで操作を試せます。

![CutCraft Proの編集画面。左に素材、中央にプレビュー、右に設定、下に5トラックのタイムライン](docs/images/editor.png)

## 起動する

GitHubの **Code → Download ZIP** からダウンロードして展開し、`cutcraft_desktop` フォルダを開きます。

- **Windows** — Python 3.10以上をインストールし、`run_windows.bat` を実行します。初回はPythonライブラリをダウンロードします。音声付きMP4やWebM・GIF・MP3の書き出しにはFFmpegが必要です。FFmpegは `winget install Gyan.FFmpeg` で導入できます。
- **Ubuntu・Zorin OS** — `sudo apt install ffmpeg python3-venv` を実行し、`cutcraft_desktop` フォルダで `bash run_linux.sh` を実行します。

## 動画を編集する

1. **素材を追加する** — 上部の「動画を追加」でファイルを読み込みます。左の素材ライブラリで内蔵素材をダブルクリックして追加することもできます。
2. **カットする** — タイムラインで分割したい位置に再生ヘッドを移し、「分割」または `S` を押します。`Space` で再生・一時停止、`Ctrl+Z` で取り消しができます。
3. **字幕や音を調整する** — 上部の「追加」から字幕・BGM・効果音を追加します。タイムラインで素材を選ぶと、右パネルで設定できます。効果音は開始位置・長さ・音量を指定できます。
4. **保存・書き出しする** — `Ctrl+S` で編集用プロジェクトを保存します。動画を作るときは、右上の「書き出し」から形式と保存先を選びます。

![効果音を選んだ状態。右パネルに開始位置・長さ・音量と位置合わせのボタンが表示される](docs/images/effect-inspector.png)

保存したプロジェクトの再開、自動保存からの復元、素材の再リンクについては[詳しい使い方](cutcraft_desktop/README.md)を参照してください。
