# CLAUDE.md — Claude Code 向け指示

> Claude Code で作業を始めるときに読む。詳細・共通ルールは [AGENTS.md](AGENTS.md) が正本。
> このファイルは Claude Code 固有の実務メモ。

## 最初に読む順番

1. [AGENTS.md](AGENTS.md)
2. [.claude/skills/loop-engineering/SKILL.md](.claude/skills/loop-engineering/SKILL.md)
3. 対象 Issue、または今回の自然言語の要求
4. 必要な role reference(`.claude/skills/loop-engineering/references/roles/*.md`)

> **Skills:** `loop-engineering` は Claude Code の Agent Skills として `.claude/skills/` に配置済み。description に合致すると自動で参照される。

## よくやる操作

- **新しい変更要求を受けたら:** `loop-engineering` Skill を 1 回起動する。テキストまたは `#123` のような既存 Issue 番号を渡す。
- **中断した run を再開するとき:** 同じ `run_id` を渡し、必要なら `approve_medium_risk` または `approve_delete` を明示する。
- **Issue 検索(重複確認):** `mcp__github__search_issues`(query: `repo:<your-github-username>/<your-repo-name> <keywords>`)
- **Issue 作成:** `mcp__github__issue_write`(method: `create`, labels は [docs/github_conventions.md](docs/github_conventions.md) の範囲に収める)
- **PR 作成・push:** PR Agent の役割。他の role からは行わない([AGENTS.md](AGENTS.md) §2)。

## 絶対に守ること(要約)

- Python から別の agent プロセスを起動しない。
- Issue / label / comment は GitHub MCP、commit / push / PR は PR Agent だけが `gh` を使う。
- medium risk と既存ファイル削除は明示承認まで実装・commit を進めない。
- `.loop-engineering.yml` の allowlist 外のコマンドを実行しない。
- merge / deploy / Issue close・archive を自動実行しない。

詳細は [AGENTS.md](AGENTS.md) を参照。
