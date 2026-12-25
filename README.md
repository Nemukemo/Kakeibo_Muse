# Muse 家計簿 — local MVP

個人利用の家計簿。v0.1.2 要件定義に沿い、スマホ向けUIとPython REST API・SQLiteによる永続保存を実装した初期版です。**Muse のメインチャット／スペースとの直接連携は未検証**。このリポジトリ単体でローカルから起動することを前提にしています。

## 起動（Python 3.12）

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell では .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

ブラウザで http://127.0.0.1:8000 を開きます。最初に「管理」で信金・ゆうちょ・手持ち・PayPayの基準残高を設定します。カードを利用する場合はカード名・引落口座・期首未払を追加します。取引と予定を入力するだけで、残高・未払・実績・使える見込額が計算されます。

- SQLiteファイル: `data/ledger.sqlite3`（`KAKEIBO_DB` で変更可能）。
- データはローカルだけに保存します。Gitには含めないでください。
- 画像からの入力: 写真を選択して手動入力／ローカルOCR候補を確認。Tesseract（日本語の場合は jpn 学習データ）が別途必要です。画像は永続保存しません。読み取り結果は自動確定しません。
- チャット入力: Web画面内の自然文下書き（円の明示金額のみ対応）。外部Museからの連携は次の段階です。

## 機能の状態

|機能|状態|
|---|---|
|口座初期残高、収入、出費、振替、カード未払・返済、返金、残高調整|実装・単体テスト|
|出費予定の独立管理、支払確定、既存支出への紐付け、取消・編集|実装・単体/APIテスト|
|サブスク予定生成・終了日設定・重複防止|実装・単体テスト|
|残高・30日見込・口座別不足の暫定推定|実装・単体テスト|
|HTML/CSS/JSによるホーム・明細・入力・予定・管理|実装、JS構文確認。実ブラウザ操作テストは未完了|
|自然文入力／画像OCR確認|下書き機能。自然文APIテスト済み。日本語OCR未検証|
|取引訂正、取消、監査履歴、JSON/CSV出力|実装。バックアップ復元のUI未実装|
|Muse側の直接連携、スマホ実機、認証と公開インフラ|未実装・未検証|
|カード締日別請求明細、個別引落額、サブスク詳細編集、期間変更・高度な検索|未実装または暫定表示|

カード未払は全額を使える見込額から控除。口座別の見込では登録されたカードの未払全額を次回引落日に置く暫定計算であり、確定請求額ではありません。引落日未設定・口座未設定は警告表示されます。

## API と Muse 連携方針

- `GET /api/state?month=YYYY-MM&until=YYYY-MM-DD`（現在残高・実績・予定・未払など）
- `POST /api/chat/draft`（自然文から確認用の下書き）
- `POST /api/action/transaction` ほか（確定した操作を保存）
- `POST /api/action/add_plan`, `POST /api/action/settle_plan`
- `GET /api/export.json`, `GET /api/export.csv`

全書込に `request_id`（重複しないID）が必要。同じID・同じ内容は再実行しても二重登録しません。異なる内容の再利用は拒否します。例は架空データのみ。

```json
{"request_id":"demo-unique-001","kind":"expense","date":"2026-12-25","amount":550,"account":"paypay","description":"コンビニ","category":"食費","source":"chat"}
```

Museからの直接API呼び出しが可能かをダミーで確認した後、個人認証・HTTPS・アクセス制限・監査を備えた接続方式を別途設計すること。現状のアプリはループバック専用であり、そのままトンネル・インターネットへ公開してはいけません。Museが外部APIを使えない場合は構造化した入力を手動でフォームに移す方式を採用します。

## テスト

```bash
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
node --check app/static/app.js
```

ブラウザ smoke test: Chromium と Playwright を使用し、新規一時DBのサーバーに対して `PYTHONPATH=. python tests/browser_smoke.py` を実行してください。実データのDBでは実行しないでください。

## セキュリティ制約

- 実際の振込・決済・金融機関へのログイン・サブスク契約変更は実行しません。
- 1ユーザー・1ローカル環境のみ。Host/OriginとJSON入力チェックあり。公開運用に必要な認証、CSRF、HTTPS、通信の制御等はこの版の範囲外です。
- JSON/CSVには金融情報が入ります。GitHubにアップロードするのはこのリポジトリのソースと架空の設計データのみ。
- 要件定義の詳細は [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)、作業状況は [docs/PROGRESS.md](docs/PROGRESS.md) を参照。
