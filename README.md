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

```text
自然言語 / 既存Issue
  └─ Intake Agent ──▶ candidate.json
       └─ Risk/Dedupe + Issue Agent ──▶ risk_decision.json / issue_result.json (GitHub MCP)
            └─ Design Agent ──▶ delegation_contract.json + SDT 更新案
                 └─ Evals Agent ──▶ eval_plan.json
                      └─ risk 再評価
                           low ──────────┐
                           medium ─▶ approve_medium_risk 待ち ─┐
                                                                ▼
                                                     Workspace Agent(隔離 worktree)
                                                                │
                                                     Implementation Agent
                                                       │ (削除検知) → approve_delete 待ち
                                                                ▼
                                        Test Agent(pytest/lint/typecheck, group毎に連続2回まで自動修正)
                                                                ▼
                                Review Agent(quality/security/requirements, blocking finding が消えるまで反復)
                                                                ▼
                                              PR Agent(gh で commit/push/PR作成。mergeはしない)
                                                                ▼
                                     Report Agent(terminal report + Issue comment + 任意の知識同期フック)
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
