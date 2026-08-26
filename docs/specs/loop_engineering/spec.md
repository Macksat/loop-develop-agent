# Issue #85 Spec: Loop Engineering

> **Note:** この spec / design / tasks は、個人リポジトリ `personal_hub` の Issue #85 で書かれた原設計を、公開テンプレート `loop-develop-agent` 向けに一般化したものです。Issue 番号・年月日はオリジナルの記録のまま残しています。

## Status

- Issue: #85 Loop Engineering MVP
- Date: 2026-08-13
- State: active
- Source of truth: GitHub Issue-driven decisions in this repository
- Purpose: Claude Code / Codex 内で動く完成版の実行契約を定義する

## One Line Goal

「何か作りたい」という自然言語入力から、低リスクなら GitHub Issue を自動作成し、アプリ内の `loop-engineering` Skill が native subagent を使って、隔離環境で実装・検証・レビュー・PR 作成・報告まで完走する。

## Context

本機能の実行主体は、このリポジトリ内の Python CLI ではない。Claude Code または Codex アプリがホストとなり、共通 Skill、役割定義、YAML 設定、run artifact を読み取って loop engineering を進める。このリポジトリは実行手順と記録の正本である。

人間の通常の最終確認点は PR レビューのみとする。例外は既存ファイル削除と、修正後も medium risk が残る実装実行であり、いずれも明示承認が必要である。

## Confirmed Decisions

| No | 決定 |
|---:|---|
| 1 | 特定の1リポジトリ専用にする(複数リポジトリ・複数ドメインへの一般化は Non-Goal)。 |
| 2 | アプリ内の Skill 起動 1 回で通常経路を完走させる。 |
| 3 | 人間の通常の最終確認点は PR レビューのみ。 |
| 4 | low / medium risk を自動起票対象にする。 |
| 5 | Claude Code / Codex がホストとして native subagent を実行する。repo 内スクリプトは決定的な補助だけを担い、エージェントを子プロセス起動しない。 |
| 6 | LLM による要件抽出は必須。 |
| 7 | Issue / label / comment 操作は GitHub MCP を使う。PR 作成・push のみ `gh` を明示許可する。 |
| 8 | low risk の Issue は自動作成可。 |
| 9 | commit・push・PR は、全必須ゲート通過後に自動実行可。merge は自動化しない。 |
| 10 | 自動実行対象に含める。 |
| 11 | medium risk は `needs-triage` で自動起票可。実装前の再評価後も medium なら明示承認フラグ付きでのみ実行可。 |
| 12 | `status:needs-triage` で作成だけは許可する。 |
| 13 | 既存ファイル削除だけは、commit / push / PR 前に人間確認する。 |
| 14 | worktree は必須。 |
| 15 | 既存 branch / worktree は、当該 run manifest と安全に一致するときだけ再利用する。 |
| 16 | base branch は `origin/main`。 |
| 17 | repo config は YAML 管理。 |
| 18 | `evals` はまず Evals Agent が設計・作成する。実行ゲートへの昇格は eval policy が `enforced` になってから行う。 |
| 19 | 現時点の必須機械ゲートは `pytest` / `lint` / `typecheck`。LLM による品質・セキュリティ・要件充足レビューも必須。 |
| 20 | 詳細実行ログは commit せず、`.gitignore` 対象にする。 |
| 21 | プロジェクト定義の任意のナレッジベース同期フックは loop の終端状態で 1 回だけ実行する。 |
| 22 | 設計・intake・Issue 作成・eval 設計・実装・テスト・レビュー・報告をそれぞれ subagent に分ける。 |

## Non-Goals

- merge / deploy / Issue close / archive の自動実行。
- 外部サービスへの送信、投稿、共有、購入。
- 複数リポジトリや複数ドメインへの初期一般化。
- 失敗時の無限再試行。
- アプリ自身を repo スクリプトから起動・制御すること。

## Functional Requirements

### FR-1: Host-Native Entry Point

完成版は `.claude/skills/loop-engineering/` の共通 Skill をエントリポイントとする。Claude Code / Codex は各自の native Skill 実行・subagent 機構を使う。

- 通常経路は Skill 起動 1 回で完走する。
- Skill は `text` または既存 Issue 番号を受ける。
- Python script は、run state 検証、worktree 判定、report 整形などの決定的な補助に限定する。
- 各 host 固有の subagent 起動方法は Skill の host adapter に閉じ込め、共通の成果物スキーマを変えない。

### FR-2: LLM Intake

自然言語入力から Issue candidate を生成する。LLM による要件抽出は必須とする。

必須フィールド:

- `title`, `context`, `goal`, `next_action`
- `suggested_category`, `candidate_type`, `suggested_status`, `suggested_priority`
- `acceptance_criteria`
- `risk_level`, `risk_reasons`, `dedupe_query`, `human_confirmation_reason`

### FR-3: Issue Creation and Risk Decision

candidate ごとに `create`, `append_to_existing`, `needs_confirmation`, `reject` を返す。

- low / medium は、goal と next_action があり、重複がなく、既存ラベルに収まる場合は `status:needs-triage` で自動起票する。
- high は起票・実装を止めて理由を報告する。
- medium の起票に承認は不要。実装前に mitigation を反映して再評価し、medium が残る場合だけ `approve_medium_risk` を要求する。
- 既存ファイル削除を含む変更は、Issue 起票ではなく実装の commit / push / PR 前に削除対象を示して停止する。
- Issue の検索・作成・更新・コメントは GitHub MCP で行う。

### FR-4: Duplicate Detection

open issues を GitHub MCP で読み、title の normalized similarity、`dedupe_query` の一致、明示 Issue 番号を比較する。候補には number、title、url、match reason、confidence を返す。

### FR-5: Issue and Delegation Contract

新規 Issue は `Context` / `Goal` / `Next Action` / `Acceptance Criteria` / `Notes` を持つ。`ready` 以上の task / improvement / habit は、理想・現状・問題点・方針の 4 点セットも持つ。

委譲契約の必須フィールド:

- `run_id`, `target_issue`, `purpose`, `scope`, `out_of_scope`
- `prohibited_actions`, `acceptance_criteria`, `verification_groups`
- `retry_limit`, `report_format`, `human_review_points`
- `allowed_paths`, `base_ref`, `workspace_path`

### FR-6: Native Subagent Handoffs

全 role は、前工程の長い会話ではなく schema 準拠の artifact を入力にする。

- versioned: SDT、Issue、PR body、最終サマリー
- local-only: `data/loop_engineering/runs/<run_id>/` の JSON / Markdown artifact と詳細ログ
- review agent は実装 agent の会話を受け取らず、委譲契約・diff・検証結果だけを読む。

### FR-7: Workspace Isolation and Resume

- 実装は必ず `origin/main` を基準にした worktree で行う。
- branch / worktree は `issue_number` と `run_id` を含む manifest で紐付ける。
- 既存 workspace は、manifest が対象 Issue・branch・path と一致し、想定外の未コミット差分がない場合だけ再利用する。
- unsafe な再利用、`git reset --hard`、既存 worktree 削除、force checkout は禁止する。
- 停止後は同じ `run_id` を指定して再開でき、Issue / commit / PR を重複作成しない。

### FR-8: Verification and Evals Design

検証コマンドは `.loop-engineering.yml` の allowlist から group 名で解決する。Issue 本文や agent 出力の任意文字列を shell command として実行してはならない。

現時点の必須実行 group:

- `pytest`
- `lint`
- `typecheck`

Evals Agent は acceptance criteria と既存テストを入力に、次を含む `EvalPlan` を作成・更新する。

- unit / integration / end-to-end / review の各評価対象
- case、fixture、期待結果、実行 harness、失敗時の exit semantics
- 既存テストとの差分と未カバー要件
- `draft` または `enforced` の policy

`draft` の eval は PR に設計・作成結果を含めるが、run の成否を止めない。`enforced` に昇格した eval だけを必須実行 group に追加する。

### FR-9: Review, Retry, and Approval Gates

- LLM は quality / security / requirements の 3 review を独立して実行する。
- 必須機械検証が失敗したときの修正は、failed group ごとに連続最大 2 回。group が pass した時点でその group の連続 retry count を 0 に戻す。resume や terminal state では reset しない。
- 独立 review の blocking finding は retry 上限に数えず、修正→必須機械検証→独立 3 pass review を finding が解消するまで繰り返す。
- 機械検証 group が 3 回連続で失敗した場合だけ、commit / push / PR を行わず terminal `failed` report を残す。
- existing-file deletion は `approve_delete` に対象パスを含む明示承認があるまで commit / push / PR を禁止する。
- medium risk は `approve_medium_risk` があるまで実装を開始しない。

### FR-10: PR, Report, and Sync

- 全必須ゲートが current implementation revision で通過した直後、PR Agent が自動で commit・push・PR 作成を `gh` で実行する。通常の追加承認は不要で、merge は行わない。
- PR body と Issue comment は run report から生成する。
- 最終 report は target issue、workspace、changes、verification、eval plan、review、retry、remaining work、human review points、未実行の禁止操作を含む。
- 任意のナレッジベース同期フックは success / blocked / failed のいずれかの terminal state で 1 回だけ実行する。

## Acceptance Criteria

- [ ] Claude Code / Codex 内の共通 Skill が、host-native subagent を使って通常経路を 1 回の起動で完走する。
- [ ] low / medium risk を `needs-triage` で自動起票できる。
- [ ] medium の実装は明示承認なしに開始しない。
- [ ] Issue / label / comment は MCP、commit / push / PR は `gh` で実行される。
- [ ] `pytest` / `lint` / `typecheck` と 3 種類の LLM review を必須ゲートとして記録する。
- [ ] Evals Agent が各 run の EvalPlan を作成し、draft eval を実行ゲート扱いしない。
- [ ] Issue 本文から任意の shell command を実行しない。
- [ ] worktree 再利用と resume が run manifest により安全に判定される。
- [ ] 削除検知時は commit / push / PR 前に明示承認へ停止する。
- [ ] terminal state ごとに、任意のナレッジベース同期フックを 1 回だけ実行し、詳細ログを commit しない。
