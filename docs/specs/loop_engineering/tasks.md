# Issue #85 Tasks: Host-Native Loop Engineering

## Goal

Claude Code / Codex の `loop-engineering` Skill を 1 回起動すると、Issue 作成、設計、eval 設計、worktree 実装、機械検証、LLM review、PR、報告、任意のナレッジベース同期フックまでを role-separated に進められるようにする。

## Subagent Plan

- orchestrating skill: host-native subagent の順序、state、承認、resume を管理
- intake agent: LLM 要件抽出と Issue candidate
- issue agent: risk / dedupe と GitHub MCP による Issue 操作
- design agent: SDT と委譲契約
- evals agent: EvalPlan と eval 作成タスク
- workspace agent: worktree / branch / manifest の安全確認
- implementation agent: isolated worktree の変更
- test agent: YAML allowlist にある pytest / lint / typecheck
- review agent: quality / security / requirements
- PR agent: `gh` による commit / push / PR
- report agent: Issue comment、terminal report、任意のナレッジベース同期フック

## Phase 1: Skill and Shared Contracts

- [ ] `.claude/skills/loop-engineering/SKILL.md` を追加する。
- [ ] host-native 起動、role 順序、停止条件、resume を Skill に定義する。
- [ ] role ごとの共通 reference prompt を追加する。
- [ ] `loop_run_state`、delegation contract、report、EvalPlan の schema を追加する。
- [ ] `.loop-engineering.yml` と config schema を追加する。
- [ ] run artifact の local-only path を確定する。

## Phase 2: Intake and Issue Agent

- [ ] LLM ベースの Issue candidate 抽出を定義する。
- [ ] risk / duplicate artifact の schema と判定基準を実装する。
- [ ] low / medium を `status:needs-triage` で自動起票する。
- [ ] medium の実装前再評価と `approve_medium_risk` gate を実装する。
- [ ] Issue 検索、作成、更新、コメントを GitHub MCP に限定する。
- [ ] 既存 Issue 追記と idempotent な再開を実装する。

## Phase 3: Design and Evals Agent

- [ ] Design Agent が Issue から委譲契約と SDT 更新案を生成するようにする。
- [ ] Evals Agent の input / output contract を定義する。
- [ ] EvalPlan に case、fixture、harness、expected result、exit semantics、未カバー要件を含める。
- [ ] EvalPlan から eval 実装タスクを生成できるようにする。
- [ ] `eval_policy: draft` を既定にし、eval を run の必須ゲートにしない。
- [ ] `enforced` への昇格条件と YAML 登録手順を文書化する。

## Phase 4: Workspace and Implementation

- [ ] `origin/main` を基準に worktree を作成する。
- [ ] existing branch / worktree を run manifest 照合後だけ再利用する。
- [ ] unsafe reuse、dirty state、base ref 不在を blocked として報告する。
- [ ] implementation agent を isolated worktree に限定する。
- [ ] existing-file deletion を検出し、削除 path ごとの approval gate を実装する。
- [ ] `git reset --hard`、force checkout、worktree 削除を禁止する。

## Phase 5: Verification and Review

- [ ] YAML allowlist から `pytest` / `lint` / `typecheck` を解決する helper を実装する。
- [ ] `ruff` と `pyright` の実行設定を固定する。
- [ ] Issue 本文・agent output を直接 shell command として実行しないことをテストする。
- [ ] test agent と implementation agent を分離する。
- [ ] quality / security / requirements review の structured output を定義する。
- [ ] 必須機械検証 group ごとの retry を連続 2 回に制限し、pass 時の counter reset を実装する。
- [ ] independent review の blocking finding を、clear まで上限なしで再検証・再 review する controller を実装する。

## Phase 6: GitHub, PR, and Reporting

- [ ] GitHub MCP と `gh auth` の preflight を追加する。
- [ ] Issue / label / comment は GitHub MCP で操作する。
- [ ] current revision の全 mandatory gate pass 後、PR Agent が自動で `gh` により commit / push / PR create を行う。
- [ ] PR body と Issue comment を run report から生成する。
- [ ] merge / deploy / Issue close を自動実行しない。
- [ ] GitHub write の response と PR number を run state に保存する。

## Phase 7: Logging, Resume, and Wiki Sync

- [ ] run artifact と raw log を gitignored path に保存する。
- [ ] `run_id` による resume と idempotency を実装する。
- [ ] `awaiting_medium_approval` / `awaiting_delete_approval` を再開可能な状態にする。
- [ ] success / failed / blocked の terminal state で、任意のナレッジベース同期フックを 1 回だけ実行する。
- [ ] 詳細ログを commit しない。

## Phase 8: Tests

- [ ] risk / dedupe / issue idempotency の unit test を追加する。
- [ ] run manifest と workspace reuse の unit test を追加する。
- [ ] allowlist 以外の command が実行されない test を追加する。
- [ ] deletion / medium approval / resume の state-machine test を追加する。
- [ ] EvalPlan の schema と Evals Agent handoff test を追加する。
- [ ] LLM review report と retry controller の unit test を追加する。
- [ ] host adapter を mock した orchestrating Skill の integration test を追加する。

## Phase 9: End-to-End Trial

- [ ] 低リスク変更を 1 件選び、Claude Code または Codex で Skill を実行する。
- [ ] Issue MCP、`gh` による PR、worktree、report の全経路を確認する。
- [ ] medium approval と delete approval の停止・再開をそれぞれ試す。
- [ ] Evals Agent が EvalPlan と eval 実装タスクを残すことを確認する。
- [ ] Issue #85 に結果と次の改善点を残す。
