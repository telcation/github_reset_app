# GitHub 練習アカウント リセットツール

## セットアップ

```bash
pip install -r requirements.txt
python app.py
```

ブラウザで http://localhost:5000 を開く

## 初回設定：PATの登録

1. 画面上部の **「🔑 PAT設定」タブ** を開く
2. 各アカウントのPATを入力して「保存」
3. PATの取得方法：
   - GitHub にログイン → Settings → Developer settings
   → Personal access tokens → Tokens (classic) → Generate new token
   - 有効期限：**No expiration**
   - 権限（scope）：✅ `repo`、✅ `delete_repo`

## 使い方

1. **「🔄 リセット操作」タブ**を開く
2. リセット対象のアカウントにチェック → 「リポジトリを取得」
3. 操作を選択（削除 / 履歴リセット / Collaborator削除）
4. 「選択した操作を実行」→ 確認ダイアログで「実行する」

## 注意事項

- **リポジトリ削除は元に戻せません**
- `tokens.json` は機密情報です。共有・公開しないでください
- コミット履歴リセットには `git` コマンドが必要です（実行環境にインストール済みであること）
