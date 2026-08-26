# Issue #85 Design: Host-Native Loop Engineering

## Design Goal

Loop Engineering は Claude Code / Codex の内部で動く Skill である。Python CLI が別の Claude Code / Codex プロセスを起動して制御する設計にはしない。ホストは native subagent、MCP、terminal、git worktree を提供し、repo は共通ルール、artifact schema、設定、決定的 helper を提供する。

Claude Code と Codex の差異は host adapter に閉じ込める。どちらの host でも role 間の入出力、リスク境界、GitHub 操作、run state は同じにする。

## High-Level Flow

```text
Host app: invoke loop-engineering Skill once
  -> Intake Agent -> Risk / Dedupe Agent -> Issue Agent (GitHub MCP)
  -> Design Agent -> Evals Agent -> Workspace Agent
  -> Implementation Agent -> Test Agent -> Review Agent
  -> per-group verification retry (at most twice, reset on pass) / independent review loop -> PR Agent (gh) -> Report Agent
  -> terminal run state -> knowledge base sync hook once
```

通常経路はノンストップで進める。`approve_medium_risk` と `approve_delete` は、ユーザーが選んだ例外的な停止・再開ポイントである。

## Runtime Boundaries

| Concern | Owner | Rule |
|---|---|---|
| 実行の開始・subagent 起動 | Claude Code / Codex host | native mechanism を使い、repo script から host を起動しない。 |
| Issue / label / comment | Issue Agent | GitHub MCP のみ。 |
| commit / push / PR create | PR Agent | `gh` を許可。必須ゲート通過後だけ。 |
| worktree / diff / test command | Workspace / Test Agent | terminal を使う。YAML allowlist のみ実行。 |
| knowledge base sync hook | Report Agent | terminal state ごとに 1 回。 |
| 既存ファイル削除 | Approval Gate | 明示承認前の commit / push / PR を禁止。 |

## Proposed File Layout

```text
.claude/skills/loop-engineering/
  SKILL.md
  references/
    roles/
      design.md
      intake.md
      issue.md
      evals.md
      implementation.md
      test.md
      review.md
      report.md

.loop-engineering.yml

schemas/
  delegation_contract.schema.json
  loop_run_report.schema.json
  loop_engineering_config.schema.json
  loop_run_state.schema.json
  eval_plan.schema.json

tools/loop_engineering/
  __init__.py
  models.py
  run_state.py
  workspace.py
  verification.py
  report.py
  schema_validation.py
```

`.agents/skills` と `.codex/skills` は既存 symlink を通じて同じ Skill を読む。host 固有の subagent API をラップするコードは作らず、Skill が host に native subagent を依頼する。

## Run Artifacts and Context Hygiene

run ごとに `run_id` を発行し、以下を `data/loop_engineering/runs/<run_id>/` に保存する。このディレクトリは gitignore 対象である。

```text
candidate.json
risk_decision.json
issue_result.json
delegation_contract.json
eval_plan.json
workspace_plan.json
verification_result.json
review_result.json
run_report.md
run_state.json
```

- 各 subagent は必要な artifact だけを入力にし、前段の全文会話を引き継がない。
- 失敗ログは artifact から短く要約し、raw stdout/stderr は local-only に置く。
- SDT、Issue、PR body、最終 report は人間レビュー用の versioned artifact とする。

## Agent Roles

### Orchestrating Skill

- input を受け、run state を作成し、role を順に native subagent へ委譲する。
- 停止条件・承認条件・idempotency を判定する。
- role の会話を混ぜず、artifact path と short summary だけを次 role に渡す。

### Intake Agent

- LLM で自然言語を `IssueCandidate` に抽出する。
- Goal / next action が不足する場合は高リスクでない限り `needs-triage` 向けに最小化する。

### Issue Agent

- risk・dedupe artifact を読み、create / append / reject を決める。
- Issue 検索・作成・更新・コメントを GitHub MCP で行う。
- medium は `needs-triage` として起票できる。実装可否は後段の Risk Gate が決める。

### Design Agent

- Issue を委譲契約と SDT 更新案へ変換する。
- scope、prohibited actions、acceptance criteria、allowed paths、verification groups を確定する。

### Evals Agent

- acceptance criteria、SDT、既存 test を入力に `EvalPlan` を作る。
- 新規 eval の case、fixture、harness、期待結果、exit semantics、ownership を設計する。
- 必要なら eval artifact の実装タスクを Implementation Agent へ渡す。
- 初期 policy は `draft`。Evals Agent 自身が `enforced` へ昇格してはならず、policy 変更は YAML と人間レビューで行う。

### Workspace Agent

- `origin/main` を確認し、branch / worktree / manifest の一致を検証する。
- branch と path が存在しても、Issue number・run manifest・差分が一致しない場合は再利用せず stopped state にする。
- `git reset --hard`、force checkout、既存 worktree の削除を行わない。

### Implementation Agent

- isolation 済み worktree で only-in-scope の変更を行う。
- 削除を検知したら対象 path を state に記録し、後段の Approval Gate に渡す。

### Test Agent

- `.loop-engineering.yml` の group 名を解決して `pytest` / `lint` / `typecheck` を実行する。
- Issue 本文、PR 本文、agent 出力から shell command を受け取らない。
- `evals` は `eval_policy: enforced` のときだけ実行する。

### Review Agent

- 委譲契約・diff・検証結果だけを読み、quality / security / requirements の 3 pass を独立して行う。
- structured finding に severity、evidence、required action、pass/fail を含める。

### PR Agent

- mandatory gate が pass し、削除・medium risk の承認条件も満たした場合だけ commit・push・PR create を `gh` で行う。
- PR は human review 用に作成し、merge は行わない。

### Report Agent

- Issue comment は MCP、PR body は PR Agent が `gh` で設定する。
- terminal report と knowledge base sync hook を 1 回だけ実行する。

## Risk and Approval State Machine

```text
intake -> issue_created_or_appended -> design -> eval_plan -> risk_recheck
  low -> workspace -> implementation -> verify -> review -> pr
  medium + approved -> workspace -> implementation -> verify -> review -> pr
  medium + not approved -> awaiting_medium_approval
  high -> blocked

implementation detects existing-file deletion
  -> awaiting_delete_approval
  -> approved -> verify / review / pr
```

`awaiting_medium_approval` と `awaiting_delete_approval` は terminal failure ではない。run artifact を保存し、同じ `run_id` で再開する。

## GitHub Integration

- duplicate search、Issue CRUD、Issue comment、label 操作は GitHub MCP を使う。
- commit、push、PR create / update は `gh` を使ってよい。
- `gh auth status` と GitHub MCP の読み取りは preflight で確認する。どちらかが使えない場合、外部書き込み前に blocked state にする。
- PR 作成後の最終人間操作は PR review。自動 merge は行わない。

## Configuration and Verification

`.loop-engineering.yml` は少なくとも以下を持つ。

```yaml
base_ref: origin/main
worktree_root: ../loop-develop-agent-worktrees
verification:
  pytest: ["uv", "run", "--with", "pytest", "python3", "-m", "pytest", "-q"]
  lint: ["..."]
  typecheck: ["..."]
eval_policy: draft
```

- `lint` と `typecheck` の具体コマンドは実装時に `ruff` / `pyright` で固定する。
- command list は YAML の allowlist のみを使う。Issue の `Verification` section は group 名の追加候補にしか使えない。
- `eval_policy: draft` では Evals Agent の `EvalPlan` を出力する。`enforced` では YAML に登録済みの eval group だけを実行する。

## Retry, Resume, and Reporting

- 必須機械検証の失敗は delegation contract の retry limit（通常は group ごとに連続 2 回）を run state にコピーして修正を許可し、group の pass でその count を reset する。上限を超える連続失敗は failed terminal state とし、PR を作らない。
- quality / security / requirements の独立 review は blocking finding が無くなるまで数値上限なしで繰り返す。review 起因の修正後は必ず全機械検証と 3 pass review をやり直す。
- current revision の必須機械検証と 3 review がすべて pass したら、PR Agent を自動起動して commit・push・PR 作成を行う。resume は head branch の既存 PR を照会して重複作成を避ける。
- GitHub write の response、commit SHA、PR number を `run_state.json` に保存し、再開時に重複操作を避ける。
- success / failed / blocked / awaiting approval の終端報告には、変更、機械検証、EvalPlan、LLM review、retry、残課題、人間レビュー点を含める。
- knowledge base sync hook は success / failed / blocked の terminal state でのみ 1 回。awaiting approval は再開可能な中間 state のため同期しない。
