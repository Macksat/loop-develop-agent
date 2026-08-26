# CODEX.md — Codex 向け指示

> Codex で作業を始めるときに読む。詳細・共通ルールは [AGENTS.md](AGENTS.md) が正本。
> このファイルは Codex 固有の実務メモ。

## 最初に読む順番

1. [AGENTS.md](AGENTS.md)
2. [.claude/skills/loop-engineering/SKILL.md](.claude/skills/loop-engineering/SKILL.md)(`.codex/skills` から symlink 経由で同じ内容を参照)
3. 対象 Issue、または今回の自然言語の要求
4. 必要な role reference(`.claude/skills/loop-engineering/references/roles/*.md`)

## host adapter の注意

`SKILL.md` は特定 host の API 名・CLI・SDK・子プロセス起動方法を仮定しない。Codex 側で role を委譲する際も、native な subagent 機構を使い、シェル経由で別の Codex / Claude Code プロセスを起動しない([AGENTS.md](AGENTS.md) §2)。

## よくやる操作・絶対に守ること

Claude Code と共通。[CLAUDE.md](CLAUDE.md) と [AGENTS.md](AGENTS.md) を参照。
