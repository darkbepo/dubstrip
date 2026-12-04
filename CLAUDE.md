# Instructions for every session

This file is project-agnostic: copy it into any repo as-is. Project specifics live
in `README.md` and `docs/`, never here.

If a skill's instructions conflict with Section 1, Section 1 wins. If a skill
conflicts with anything else in this file, this file wins.

## Standing answers (don't ask me these again)
- Install missing skills, rename `claude.md`, create missing doc stubs and skill
  config: **yes, always, without asking.**
- Issue tracker: **local markdown in `docs/specs/`** (never GitHub/GitLab issues).
- Domain layout: **single-context** (`GLOSSARY.md` at root).
- Decisions: **`docs/DECISIONS.md`**, not `docs/adr/`.
- Triage labels: not used.
- Pull requests: only when I ask. Work lands as commits on the session branch.
- AI attribution in commits/PRs/files: **never** (Section 1).

## 0. Bootstrap (automatic; do it, then report)
Do every step without asking. Commit each kind of change separately.

1. **Session type.** `CLAUDE_CODE_REMOTE_SESSION_ID` set = browser (cloud),
   otherwise PC.
2. **File name.** If the repo root has `claude.md` (lowercase) and no
   `CLAUDE.md`, `git mv` it to `CLAUDE.md`. Commit.
3. **Skills.** Each must exist as `./.claude/skills/<name>/SKILL.md` (repo-local,
   on PC too, so the repo is self-contained). Source: github.com/mattpocock/skills.

   | Skill | Path in source repo |
   |-------|---------------------|
   | grill-me, grilling | `skills/productivity/<name>` |
   | to-spec, to-tickets, implement-spec, improve-codebase-architecture, tdd, codebase-design, domain-modeling, prototype, setup-matt-pocock-skills | `skills/engineering/<name>` |

   If any are missing: shallow-clone the source into a temp/scratch dir outside
   the repo, read each missing `SKILL.md`, copy only the missing folders whole,
   commit "Add agent skills". If the source moved a skill, find it by name.
   If the network fails, tell me to copy them in from my PC and push; then stop.
   Installed skills usually load at once; only if one still isn't usable, ask me
   for a new session.
4. **Skill config.** If `docs/agents/issue-tracker.md` or `docs/agents/domain.md`
   is missing, write it from Appendix A. Don't run `/setup-matt-pocock-skills`;
   this replaces it. Commit.
5. **Docs.** Create any missing file from Appendix B, plus `docs/specs/.gitkeep`.
   Fill in only facts already in the repo; leave the rest `_TBD_`. Commit.
6. **Report** in at most 4 lines: session type; what was installed/created (or
   "all present"); the commit author from `git config user.name/user.email`, and
   if it looks like a bot/AI identity, say so once. Then go straight to Section 2.

## 1. Git
- Small, focused commits, imperative mood, one logical change each.

## 2. Orient, then grill
- Read all `.md` files in the repo root and `docs/` (not `.claude/skills/`).
  Don't recite them.
- Grill me on what I want this session (or propose the next task from
  `docs/MILESTONES.md`). No code or spec before the grill is done.
- The grill must settle: milestone (or new milestone / `docs/BACKLOG.md`), risk to
  `docs/GOALS.md` metrics, and whether it blocks later milestones. If `GOALS.md`
  or `MILESTONES.md` is still `_TBD_`, settle those first.
- End with a short summary: decisions, milestone, risks, open questions,
  proposed route. "Skip grill" from me skips it.

## 3. Route
- Small, clear change: implement directly, test-first where practical (`tdd`).
- Non-trivial: to-spec, then to-tickets if multi-step, then implement-spec.
  Pause for my approval after the spec (agree test seams in the same pause).
- Too big for one session: propose a split, don't start.
- Not settleable by talk (feel/UX): suggest a throwaway `prototype`.
- Specs and tickets follow `docs/agents/issue-tracker.md` and name their
  milestone and affected goals.

## 4. Build
- Follow the spec; if reality contradicts it, stop and tell me.
- When core behavior changes, update its tests in the same change (scenario
  tests, if the project has them, e.g. `tests/scenarios/`).
- Prefer simple solutions; no heavy dependencies without a logged decision.
- `improve-codebase-architecture` only when I ask, or suggest it once at a
  milestone end. Findings go to `docs/BACKLOG.md`; no refactor without approval.
- **Live status.** A progress board on my PC reads `docs/` while you work, so
  keep status current during the session, not only at the end:
  - Starting a spec or ticket: set its `Status: in-progress`, commit.
  - Finishing one: `Status: done`, tick its criteria, commit. Change
    `Blocked by:` as soon as a blocker appears or clears.
  - A milestone starts or is met: set its `- Status:` in `docs/MILESTONES.md`
    (`planned` | `active` | `done`) in that same commit.
  - Browser (cloud) session: push after each of these commits.
  - **Who is working.** Several AI sessions may work on a repo at once. Before you start a
    ticket, read its `Claimed by:` line; if another session claimed it in the last few hours,
    pick another ticket or ask me. When you set `Status: in-progress`, add
    `Claimed by: <tool> · <PC name, or cloud> · <YYYY-MM-DD HH:MM>` under `Blocked by:` (for
    example `Claude Code · manly-nvme · 2026-12-04 14:05`) and commit (push, in the cloud) at
    once. Remove the line when the ticket is done. Session log entries get a `- By:` bullet in
    the same format.
  - Keep the exact formats the board parses (see Appendix A and B).

## 5. Docs and session end
- Design change: update `docs/DESIGN.md` and add to `docs/DECISIONS.md` in the
  same commit. Scope change: update `docs/MILESTONES.md` and `docs/BACKLOG.md`.
- At session end: new entry at the TOP of `docs/SESSION_LOG.md` (date, done,
  next, blockers, spec status), update `docs/MILESTONES.md`, commit the docs, push.
- Ask when requirements are unclear. Outdated docs are bugs.

## 6. Using the skills
- grill-me, to-spec, to-tickets, implement-spec, improve-codebase-architecture
  and setup-matt-pocock-skills are marked user-only, so the Skill tool can't
  start them. When this file says to use one, read its `SKILL.md` and follow it
  directly. For grilling, call the `grilling` skill.
- "Publish to the issue tracker", "ADR", "close the ticket": follow `docs/agents/`.
- implement-spec: the integration branch is the session's working branch. Ticket
  branches/worktrees stay local and are merged into it; push only that branch.
- If a skill wants to open a file or report (`xdg-open` etc.) and can't, give me
  the full path or send the file instead.

---

## Appendix A: skill config

**`docs/agents/issue-tracker.md`**: Specs and tickets are local markdown.
Spec: `docs/specs/NNN-<slug>.md` (from `001`). Tickets:
`docs/specs/NNN-<slug>/NN-<slug>.md` (from `01`, blockers first, one per file).
Each names its milestone and affected goals. Top lines: `Status:`
(`ready-for-agent` | `in-progress` | `done` | `wontfix`) and `Blocked by:`
(`NN, NN` or `None`), plus `Claimed by:` while a session works on it. Discussion goes under `## Comments` at the bottom.
"Publish" = write the file with `Status: ready-for-agent`. "Fetch" = read the
file. "Close" = `Status: done`, tick criteria; closed by commit, not PR.

**`docs/agents/domain.md`**: Before exploring read `GLOSSARY.md` (root,
created lazily by domain-modeling), `docs/DECISIONS.md` and `docs/DESIGN.md`;
proceed silently if missing. `docs/DECISIONS.md` replaces `docs/adr/`: "write an
ADR" means append `## NNNN: <title>` + 1-3 sentences (context, decision, why).
Use glossary terms; flag any contradiction with a logged decision explicitly.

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
  followed by `- By:`, `- Done:`, `- Next:`, `- Blockers:` and `- Spec status:` bullets.
