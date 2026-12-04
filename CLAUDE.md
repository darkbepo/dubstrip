# Instructions for every Claude session

This file is project-agnostic: copy it into any repo as-is, together with
`AGENTS.md`. The workflow every AI tool shares lives in `AGENTS.md`, imported
here:

@AGENTS.md

This file adds only what is specific to Claude Code: bootstrap, skills and how
they map onto the workflow. If a skill's instructions conflict with the
standing answers or section 1 of `AGENTS.md`, `AGENTS.md` wins. If a skill
conflicts with anything else in these two files, the files win.

## Standing answers for Claude (don't ask me these again)
- Install missing skills, rename `claude.md`, create missing doc stubs and skill
  config: **yes, always, without asking.**
- Triage labels: not used.

## 0. Bootstrap (automatic; do it, then report)
Do every step without asking. Commit each kind of change separately.

1. **Session type.** `CLAUDE_CODE_REMOTE_SESSION_ID` set = browser (cloud),
   otherwise PC. Use it for `Claimed by:` and `- By:` (`Claude Code · cloud` or
   `Claude Code · <PC name>`).
2. **File names.** If the repo root has `claude.md` (lowercase) and no
   `CLAUDE.md`, `git mv` it to `CLAUDE.md`. If `AGENTS.md` is missing, the
   shared rules above are missing too: tell me to copy it in from my PC, then
   stop. Commit.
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
   is missing, write it from Appendix A of `AGENTS.md` (issue-tracker: the specs
   and tickets part; domain: the domain part). Don't run
   `/setup-matt-pocock-skills`; this replaces it. Commit.
5. **Docs.** Create any missing file from Appendix B of `AGENTS.md`, plus
   `docs/specs/.gitkeep`. Fill in only facts already in the repo; leave the rest
   `_TBD_`. Commit.
6. **Report** in at most 4 lines: session type; what was installed/created (or
   "all present"); the commit author from `git config user.name/user.email`, and
   if it looks like a bot/AI identity, say so once. Then go straight to
   section 2 of `AGENTS.md`.

## Skills in the workflow
- Section 2 (orient, then agree): grill me with the `grilling` skill.
- Section 3 (route): small change → `tdd`; non-trivial → `to-spec`, then
  `to-tickets` if multi-step, then `implement-spec`; feel/UX → `prototype`.
- Section 4: `improve-codebase-architecture` only when I ask, or suggest it once
  at a milestone end.
- grill-me, to-spec, to-tickets, implement-spec, improve-codebase-architecture
  and setup-matt-pocock-skills are marked user-only, so the Skill tool can't
  start them. When this file says to use one, read its `SKILL.md` and follow it
  directly. For grilling, call the `grilling` skill.
- "Publish to the issue tracker", "ADR", "close the ticket": follow `docs/agents/`.
- implement-spec: the integration branch is the session's working branch. Ticket
  branches/worktrees stay local and are merged into it; push only that branch.
- If a skill wants to open a file or report (`xdg-open` etc.) and can't, give me
  the full path or send the file instead.
