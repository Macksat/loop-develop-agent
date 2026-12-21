# loop-develop-agent — Claude Code / Codex 内蔵の host-native 開発ループ

> 自然言語の要求または既存 GitHub Issue から、**Issue 作成 → 設計 → 隔離 worktree での実装 → 機械検証 → 独立レビュー → PR 作成 → 報告** までを、Claude Code / Codex の中で 1 回の Skill 起動で完走させる。

このリポジトリはプログラムではなく **Skill + 決定的な補助ツール** です。`loop-engineering` Skill を起動すると、host(Claude Code / Codex)自身が native subagent 機構で各役割を委譲します。リポジトリの Python コードが別の agent プロセスを起動することはありません。詳しい設計思想は [docs/vision.md](docs/vision.md)。

## できること

- **1 回の起動で完走する。** 通常経路(low risk)は人間の追加確認なしに、Issue 起票から PR 作成まで進む。
- **リスクに応じて止まる。** medium risk は実装開始前に `approve_medium_risk` を要求し、既存ファイルの削除は commit / push / PR の前に `approve_delete` を要求する。high risk は起票も実装もしない。
- **artifact だけで役割を繋ぐ。** 各 role は前工程の会話全文ではなく、schema 検証済みの JSON/Markdown artifact だけを受け取る。Review Agent は実装 agent の会話を一切見ない。
- **機械検証は有限回、独立レビューは finding が消えるまで。** `pytest` / `lint` / `typecheck` の失敗は group ごとに連続 2 回まで自動修正。quality / security / requirements の 3 独立レビューは、blocking finding が無くなるまで回数無制限で修正・再検証を繰り返す。
- **書き込み権限を1箇所に絞る。** Issue / label / comment は GitHub MCP のみ。commit / push / PR の作成・更新は PR Agent だけが `gh` で行う。merge は自動化しない。
- **再開できる。** `run_id` で resume し、記録済みの GitHub 操作結果を見て Issue / commit / PR を重複作成しない。

## クイックスタート

### 1. リポジトリをフォークまたはクローン

```bash
git clone https://github.com/<your-username>/<your-repo-name>.git
cd <your-repo-name>
```

### 2. 初期設定

1. **[AGENTS.md](AGENTS.md)** を読む — エージェントの全ルールが書かれた正本
2. **[CLAUDE.md](CLAUDE.md) / [CODEX.md](CODEX.md)** の `<your-github-username>` / `<your-repo-name>` を自分のものに置換
3. **[.loop-engineering.yml](.loop-engineering.yml)** の `verification` を自分のプロジェクトの `pytest` / `lint` / `typecheck` コマンドに置き換える(このリポジトリ自身は `tools/loop_engineering` と `tests/` を対象にした設定を同梱)
4. GitHub MCP サーバーと `gh auth login` を設定する
5. [docs/github_conventions.md](docs/github_conventions.md) を見て、`status:needs-triage` ラベルが Issue Agent の唯一の必須ラベルであることを確認する

### 3. Skill を起動する

Claude Code または Codex を起動し、こう言うだけ:

```
「〇〇を直したい」
「#123 を実装して」
```

## フロー

要求を役割ごとの成果物へ変換し、実装・検証・レビューを回します。機械検証の修正回数には上限があり、独立レビューは blocking finding が解消するまで繰り返します。

```mermaid
flowchart TD
    Input["自然言語の要求 / 既存 GitHub Issue"]
    Intake["要求を整理"]
    Risk{"リスク・重複を確認"}
    Blocked["停止・理由を報告"]
    Issue["Issue 作成 / 既存 Issue に接続"]
    Design["設計・役割分担・成果物の契約を作成"]
    Evals["検証計画を作成"]
    Gate{"実装前にリスクを再評価"}
    Approval["人間の承認を待つ"]
    Workspace["隔離 worktree を準備"]
    Impl["実装・修正"]
    Delete{"既存ファイルの削除あり？"}
    DeleteApproval["削除の承認を待つ"]
    Test["機械検証<br/>テスト / lint / 型チェック"]
    TestResult{"検証結果"}
    Failed["停止・失敗を報告"]
    Review["独立した3観点のレビュー<br/>品質 / セキュリティ / 要求適合"]
    Findings{"blocking finding あり？"}
    PR["commit・push・PR 作成"]
    Report["結果報告・Issue に記録"]
    Merge["人間がマージを判断"]

    Input --> Intake --> Risk
    Risk -->|high| Blocked
    Risk -->|low / medium| Issue
    Issue --> Design --> Evals --> Gate
    Gate -->|high| Blocked
    Gate -->|medium| Approval
    Gate -->|low| Workspace
    Approval -->|承認| Workspace
    Workspace --> Impl --> Delete
    Delete -->|なし| Test
    Delete -->|あり| DeleteApproval
    DeleteApproval -->|承認| Test
    Test --> TestResult
    TestResult -->|失敗・同一グループで連続2回まで| Impl
    TestResult -->|同一グループで3回連続失敗| Failed
    TestResult -->|すべて成功| Review
    Review --> Findings
    Findings -->|あり・回数制限なしで修正| Impl
    Findings -->|なし| PR
    PR --> Report --> Merge
```

## リポジトリ構成

```text
.claude/skills/loop-engineering/   # Skill 本体 + 10 role reference
.agents/skills, .codex/skills      # 上記への symlink(Codex からも同じ内容を参照)
tools/loop_engineering/            # 決定的な補助: state machine / workspace safety / verification allowlist / schema validator
schemas/                           # artifact の JSON Schema 契約
tests/                             # 上記の unit / integration test
docs/specs/loop_engineering/       # spec / design / tasks(元設計の記録)
docs/vision.md                     # なぜこの設計なのか
docs/github_conventions.md         # Issue Agent が依存する最小規約
.loop-engineering.yml              # 検証コマンドの allowlist(信頼済みリポジトリ設定)
data/loop_engineering/runs/        # run ごとの local-only artifact(commit しない)
```

## 開発元

このリポジトリは、個人の行動基盤 [personal_hub](https://github.com/macksat/personal_hub) で実運用していた `loop-engineering` Skill から、汎用的に使える部分を抽出したものです。個人のタスク・生活管理機能([life-management-agent](https://github.com/macksat/life-management-agent) 参照)とは独立した、コーディングタスク専用のツールです。

## ライセンス

[MIT](LICENSE)
