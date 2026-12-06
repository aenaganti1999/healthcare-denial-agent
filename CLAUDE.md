# CLAUDE.md

Compatibility entry point for Claude Code. **All repository coding rules live in [AGENTS.md](AGENTS.md) — read it first.**

Quick pointers:

- Requirements (source of truth): [PROJECT_SPEC.md](PROJECT_SPEC.md)
- System design: [ARCHITECTURE.md](ARCHITECTURE.md)
- What to work on next: [TASKS.md](TASKS.md) → [PLAN.md](PLAN.md)
- Where we are / resume after compaction: [PROGRESS.md](PROGRESS.md)
- Why things are the way they are: [DECISIONS.md](DECISIONS.md)

These Markdown files are for the *coding agent*. The runtime investigation agent never reads them; it loads only `skills/**/SKILL.md` and `src/denial_agent/prompts/` explicitly through the skill registry and context manager.
