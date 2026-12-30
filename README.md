# ローカルサービス管理 (Local Service Manager)

batファイルを叩いて立ち上げるローカルサービス群を、DOS窓を量産せずに
1つの画面から一元管理する常駐型ソフトです。

対象として想定しているのは、たとえば次のような暫定版サービスです
（初回起動時にこの5件が登録済みの状態で始まります）。

- 固定資産簿価管理
- 図書館ESL
- ネットスーパー管理画面
- 脆弱性管理
- ASP商材管理

## できること

- **一元管理**: サービスごとに 起動 / 停止 / 再起動 / ブラウザで開く / ログ表示
- **DOS窓の制御（サービス単位）**: 既定は非表示で、出力は `logs\<サービス名>.log`
  へ記録。設定で「DOS窓を表示する」をONにしたサービスだけ窓を開きます
- **常駐**: ×で閉じてもタスクトレイに残ります（トレイから表示・自動起動対象の
  起動・全て停止・終了）。常駐OFFにすれば×で終了します
- **PC起動時の自動呼び出し**: チェック1つでWindowsログオン時に管理ソフト自体が
  起動します（HKCUのRunキー登録、管理者権限不要）
- **サービス別自動起動**: 「自動起動」チェックを入れたサービスは、管理ソフトの
  起動と一緒に自動で立ち上がります
- **設定画面**: サービス名、管理ディレクトリ、起動コマンド（既定 `start.bat`）、
  利用ポート、URLパス、停止コマンド（任意）、自動起動、DOS窓表示を設定可能
- **追加・削除**: サービスはいつでも追加・削除できます。ポート重複は警告表示
- **状態表示**: ポート疎通で起動中/停止中を3秒ごとに自動判定

停止は、停止コマンド（設定時）→ 管理ソフトが起動したプロセスツリー終了 →
ポートを掴んでいるプロセス終了、の順に試みます。管理ソフト以外から
起動されたサービスも、ポートが設定されていれば停止できます。

## 使い方

### exe版（推奨）

`build_exe.bat` を実行すると `dist\LocalServiceManager.exe` ができます
（PythonとPyInstallerが必要。初回は自動でインストールします）。
exeを任意のフォルダに置いて実行してください。設定 `services.json` と
`logs\` はexeと同じフォルダに作られます。

### ソースから実行

```bat
pip install -r requirements.txt
pythonw service_manager.py
```

`run.bat` でも起動できます。トレイ常駐には pystray + Pillow が必要です
（無くても動作しますが、×で閉じると最小化になります）。

### 初期設定

1. 各サービスの「設定」を開き、管理ディレクトリ（batがあるフォルダ）と
   利用ポートを入れて保存
2. 自動で立ち上げたいサービスに「自動起動」チェック
3. 「PC起動時にこの管理ソフトを自動で呼び出す」にチェック

これでPC起動 → 管理ソフト常駐 → チェック済みサービス自動起動、となります。

## 設定ファイル

`services.json`（exe/スクリプトと同じ場所）に保存されます。手で編集しても
構いません。

```json
{
  "version": 1,
  "start_with_windows": true,
  "start_minimized": false,
  "resident": true,
  "services": [
    {
      "id": "a1b2c3d4e5f6",
      "name": "固定資産簿価管理",
      "directory": "C:\\services\\fixed-assets",
      "command": "start.bat",
      "port": 3400,
      "url_path": "/",
      "autostart": true,
      "stop_command": "",
      "show_console": false
    }
  ]
}
```

## 「Pythonが無い」と言われる場合

`build_exe.bat` / `run.bat` は Python 3.10 以上が必要です。見つからない場合は
bat が案内を出し、winget が使える環境ではその場で Python 3.12 を
インストールできます（インストール後は窓を閉じて bat を再実行）。

手動で入れる場合:

1. https://www.python.org/downloads/ から最新の Python 3.x を入れる
2. インストーラ最初の画面で **「Add python.exe to PATH」に必ずチェック**
3. bat をもう一度実行

Microsoft Store の画面が開いてしまう場合は、Windows の
設定 → アプリ → アプリ実行エイリアス で `python.exe` / `python3.exe` を
OFF にしてください。

## 開発

```bash
pip install pytest
python -m pytest tests/ -q
```

本体はPython標準ライブラリのみ（GUIはtkinter）。トレイ表示だけ
pystray / Pillow を使います。

## ライセンス

MIT
