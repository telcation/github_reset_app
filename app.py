from flask import Flask, render_template, request, jsonify
import json
import requests
import subprocess
import tempfile
import os
import shutil

app = Flask(__name__)

TOKENS_FILE = os.path.join(os.path.dirname(__file__), "tokens.json")


def load_tokens():
    with open(TOKENS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_tokens(tokens):
    with open(TOKENS_FILE, "w", encoding="utf-8") as f:
        json.dump(tokens, f, indent=2, ensure_ascii=False)


def github_headers(token):
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def get_repos(username, token):
    """アカウントの全リポジトリを取得"""
    repos = []
    page = 1
    while True:
        r = requests.get(
            f"https://api.github.com/user/repos",
            headers=github_headers(token),
            params={"per_page": 100, "page": page, "affiliation": "owner"},
        )
        if r.status_code != 200:
            return None, r.json().get("message", "エラー")
        data = r.json()
        if not data:
            break
        repos.extend(data)
        page += 1
    return repos, None


def get_collaborators(owner, repo, token):
    """リポジトリのCollaborator一覧を取得（オーナー除く）"""
    r = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}/collaborators",
        headers=github_headers(token),
        params={"affiliation": "direct"},
    )
    if r.status_code != 200:
        return []
    return [c["login"] for c in r.json() if c["login"] != owner]


def delete_repo(owner, repo, token):
    """リポジトリを削除"""
    r = requests.delete(
        f"https://api.github.com/repos/{owner}/{repo}",
        headers=github_headers(token),
    )
    return r.status_code == 204


def reset_commit_history(owner, repo, token):
    """コミット履歴をリセット（orphanブランチで上書き）"""
    clone_url = f"https://{token}@github.com/{owner}/{repo}.git"
    tmpdir = tempfile.mkdtemp()
    try:
        # クローン
        result = subprocess.run(
            ["git", "clone", "--depth=1", clone_url, tmpdir],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode != 0:
            return False, result.stderr

        # デフォルトブランチ名取得
        r = requests.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=github_headers(token),
        )
        default_branch = r.json().get("default_branch", "main")

        # orphanブランチ作成・強制プッシュ
        cmds = [
            ["git", "-C", tmpdir, "checkout", "--orphan", "temp_reset"],
            ["git", "-C", tmpdir, "rm", "-rf", "."],
            ["git", "-C", tmpdir, "commit", "--allow-empty", "-m", "Initial commit"],
            ["git", "-C", tmpdir, "push", "origin", f"temp_reset:{default_branch}", "--force"],
        ]
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        for cmd in cmds:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
            if res.returncode != 0:
                # rm -rf . が空のときに失敗するのは無視
                if "rm" in cmd and "did not match" in res.stderr:
                    continue
                return False, res.stderr
        return True, None
    except Exception as e:
        return False, str(e)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def remove_collaborators(owner, repo, token):
    """Collaboratorを全削除"""
    collabs = get_collaborators(owner, repo, token)
    errors = []
    for collab in collabs:
        r = requests.delete(
            f"https://api.github.com/repos/{owner}/{repo}/collaborators/{collab}",
            headers=github_headers(token),
        )
        if r.status_code != 204:
            errors.append(collab)
    return len(errors) == 0, errors


# ─────────────── Routes ───────────────

@app.route("/")
def index():
    tokens = load_tokens()
    accounts = list(tokens.keys())
    return render_template("index.html", accounts=accounts)


@app.route("/api/repos", methods=["POST"])
def api_repos():
    """選択アカウントのリポジトリ一覧を取得"""
    data = request.json
    accounts = data.get("accounts", [])
    tokens = load_tokens()
    result = {}
    for account in accounts:
        token = tokens.get(account, "")
        if not token or token.startswith("ghp_xxx"):
            result[account] = {"error": "PATが未設定です"}
            continue
        repos, err = get_repos(account, token)
        if err:
            result[account] = {"error": err}
        else:
            repo_list = []
            for repo in repos:
                collabs = get_collaborators(account, repo["name"], token)
                repo_list.append({
                    "name": repo["name"],
                    "private": repo["private"],
                    "collaborators": collabs,
                })
            result[account] = {"repos": repo_list}
    return jsonify(result)


@app.route("/api/execute", methods=["POST"])
def api_execute():
    """選択した操作を実行"""
    data = request.json
    tasks = data.get("tasks", [])   # [{account, repo, ops:[delete_repo, reset_history, remove_collabs]}]
    tokens = load_tokens()
    results = []

    for task in tasks:
        account = task["account"]
        repo = task["repo"]
        ops = task["ops"]
        token = tokens.get(account, "")
        item_results = {"account": account, "repo": repo, "ops": {}}

        if not token or token.startswith("ghp_xxx"):
            item_results["error"] = "PATが未設定"
            results.append(item_results)
            continue

        # リポジトリ削除（選択時は他の操作は不要）
        if "delete_repo" in ops:
            ok = delete_repo(account, repo, token)
            item_results["ops"]["delete_repo"] = "✅ 削除成功" if ok else "❌ 削除失敗"
            results.append(item_results)
            continue

        # Collaborator削除
        if "remove_collabs" in ops:
            ok, errors = remove_collaborators(account, repo, token)
            item_results["ops"]["remove_collabs"] = (
                "✅ Collaborator削除成功" if ok else f"❌ 失敗: {errors}"
            )

        # コミット履歴リセット
        if "reset_history" in ops:
            ok, err = reset_commit_history(account, repo, token)
            item_results["ops"]["reset_history"] = (
                "✅ 履歴リセット成功" if ok else f"❌ 失敗: {err}"
            )

        results.append(item_results)

    return jsonify(results)


@app.route("/api/tokens", methods=["GET"])
def api_get_tokens():
    tokens = load_tokens()
    # マスク表示
    masked = {k: ("設定済み" if v and not v.startswith("ghp_xxx") else "未設定")
              for k, v in tokens.items()}
    return jsonify(masked)


@app.route("/api/tokens", methods=["POST"])
def api_save_token():
    data = request.json
    account = data.get("account")
    token_val = data.get("token", "").strip()
    if not account or not token_val:
        return jsonify({"error": "不正なリクエスト"}), 400
    tokens = load_tokens()
    if account not in tokens:
        return jsonify({"error": "アカウントが存在しません"}), 404
    tokens[account] = token_val
    save_tokens(tokens)
    return jsonify({"message": f"{account} のPATを保存しました"})


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
