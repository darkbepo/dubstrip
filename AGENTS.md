# Instructions for every AI session (any tool)

This file is project-agnostic: copy it into any repo as-is, next to `CLAUDE.md`.
Project specifics live in `README.md` and `docs/`, never here. Claude Code reads
this file through `CLAUDE.md`; Codex, Cursor, Copilot, Jules and other agents
read it directly.

## Standing answers (don't ask me these again)
- Create missing doc stubs: **yes, always, without asking.**
- Issue tracker: **local markdown in `docs/specs/`** (never GitHub/GitLab issues).
- Domain layout: **single-context** (`GLOSSARY.md` at root).
- Decisions: **`docs/DECISIONS.md`**, not `docs/adr/`.
- Pull requests: only when I ask. Work lands as commits on the session branch.
- AI attribution in commits/PRs/files: **never** (no co-author or session
  trailers, no "generated with" lines). The one exception is the `Claimed by:`
  and `- By:` lines below, which the progress board needs.

## 1. Git
- Small, focused commits, imperative mood, one logical change each.
- Pull before you start, and again before you claim a ticket: other sessions may
  have pushed claims or work since.
- A branch you create is named `<tool>/<short-topic>` (for example
  `codex/fix-login`), so the board can tell which tool works on it.

## 2. Orient, then agree on the task
- Read all `.md` files in the repo root and `docs/` (not `.claude/skills/`).
  Don't recite them.
- Ask me what I want this session (or propose the next task from
  `docs/MILESTONES.md`). No code or spec until we agree.
- Settle: milestone (or new milestone / `docs/BACKLOG.md`), risk to
  `docs/GOALS.md` metrics, and whether it blocks later milestones. If `GOALS.md`
  or `MILESTONES.md` is still `_TBD_`, settle those first.
- End with a short summary: decisions, milestone, risks, open questions,
  proposed route. "Skip grill" from me skips it.

## 3. Route
- Small, clear change: implement directly, test-first where practical.
- Non-trivial: write a spec, then tickets if it has several steps, then build.
  Pause for my approval after the spec (agree the test seams in the same pause).
- Too big for one session: propose a split, don't start.
- Not settleable by talk (feel/UX): suggest a throwaway prototype.
- Specs and tickets follow Appendix A and name their milestone and goals.

## 4. Build
- Follow the spec; if reality contradicts it, stop and tell me.
- When core behavior changes, update its tests in the same change (scenario
  tests, if the project has them, e.g. `tests/scenarios/`).
- Prefer simple solutions; no heavy dependencies without a logged decision.
- Architecture reviews only when I ask; findings go to `docs/BACKLOG.md`, no
  refactor without approval.
- **Live status.** A progress board on my PC reads `docs/` while you work, so
  keep status current during the session, not only at the end:
  - Starting a spec or ticket: set its `Status: in-progress`, commit.
  - Finishing one: `Status: done`, tick its criteria, commit. Change
    `Blocked by:` as soon as a blocker appears or clears.
  - A milestone starts or is met: set its `- Status:` in `docs/MILESTONES.md`
    (`planned` | `active` | `done`) in that same commit.
  - Cloud sessions: push after each of these commits.
  - Keep the exact formats the board parses (Appendix A and B).
- **Who is working.** Several AI sessions may work on a repo at once.
  - Before you start a ticket, read its `Claimed by:` line. If another session
    claimed it in the last few hours, pick another ticket or ask me.
  - When you set `Status: in-progress`, add
    `Claimed by: <tool> · <PC name, or cloud> · <YYYY-MM-DD HH:MM>` under
    `Blocked by:` (for example `Codex · cloud · 2026-12-04 14:05`), then commit
    and push at once so other sessions see it.
  - Remove the line when the ticket is done. At session end, also remove it
    from any ticket you leave unfinished, and say where you stopped under
    `- Next:` in the session log.

## 5. Docs and session end
- Design change: update `docs/DESIGN.md` and add to `docs/DECISIONS.md` in the
  same commit. Scope change: update `docs/MILESTONES.md` and `docs/BACKLOG.md`.
- At session end: new entry at the TOP of `docs/SESSION_LOG.md` (Appendix B),
  update `docs/MILESTONES.md`, commit the docs, push.
- Keep session log bullets short: a few plain sentences each, details in the
  specs and commits. The board shows `- Next:` and `- Blockers:` first.
- Ask when requirements are unclear. Outdated docs are bugs.

---

## Appendix A: specs and tickets
Spec: `docs/specs/NNN-<slug>.md` (from `001`). Tickets:
`docs/specs/NNN-<slug>/NN-<slug>.md` (from `01`, blockers first, one per file).
Top lines:

```
# NN: <title>

Status: ready-for-agent | in-progress | done | wontfix
Blocked by: NN, NN | None
Claimed by: <tool> · <PC name, or cloud> · <YYYY-MM-DD HH:MM>   (only while in progress)
Milestone: M<n>
Goals: G<n>, G<n>
```

Discussion goes under `## Comments` at the bottom. "Publish" = write the file
with `Status: ready-for-agent`. "Close" = `Status: done`, tick criteria; closed
by commit, not PR.

Domain: before exploring read `GLOSSARY.md` (root), `docs/DECISIONS.md` and
`docs/DESIGN.md`; proceed silently if missing. "Write an ADR" means append
`## NNNN: <title>` + 1-3 sentences (context, decision, why) to
`docs/DECISIONS.md`. Use glossary terms; flag any contradiction with a logged
decision explicitly.

## Appendix B: doc stubs (all in `docs/`)
- `GOALS.md`: table `ID | Goal | Metric | Target`, one `_TBD_` row.
- `MILESTONES.md`: `## M1: _TBD_` with Goals / Done when / Status (`planned` |
  `active` | `done`), each as a `- Goals:` / `- Done when:` / `- Status:` bullet;
  the status word comes first on its line.
- `DESIGN.md`: one line: no design yet, vision in `README.md`.
- `DECISIONS.md`: append-only, newest at the bottom; seed with 0001 "Specs and
  tickets live in docs/specs/" and 0002 "Decision log replaces ADRs".
- `BACKLOG.md`: `- [source, YYYY-MM-DD] item`, newest at the top.
- `SESSION_LOG.md`: newest at the top; each entry is `## YYYY-MM-DD: <title>`
  followed by `- By:`, `- Done:`, `- Next:`, `- Blockers:` and `- Spec status:`
  bullets.
