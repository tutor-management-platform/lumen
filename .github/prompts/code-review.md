# Code review — Lumen backend

Review the pull request given by `REPO` and `PR NUMBER` at the top of this prompt.

**Environment (applies to every agent and subagent — tell each one you launch):**
- The PR head is checked out in the working directory and dependencies are installed. Read any
  file in the repo, not only the diff.
- You have your own PostgreSQL 17 on `localhost:5432`; `DATABASE_URL` and every app setting are
  already in the environment. Use it freely: `uv run alembic ...`, `psql "$DATABASE_URL" -c ...`.
- You can run Python: `uv run python -c ...`, or write a throwaway script and run it with
  `uv run python <script>`, against the project code or on its own. `uv run pytest <path>` runs
  targeted tests (integration tests start their own Postgres through Docker); never run the
  whole suite.
- Every tool call needs a purpose. When running something settles whether an issue is real, run it.

Follow these steps precisely:

1. Launch a haiku agent to check whether any of these is true:
   - the pull request is closed or a draft;
   - it needs no code review (automated, or a trivial change that is obviously correct);
   - Claude has already commented on it (`gh pr view <PR> --json comments`).

   If any is true, stop. Still review Claude-generated PRs.
2. Launch a haiku agent to list the paths (not the contents) of the relevant CLAUDE.md files: the
   root one and any in directories that contain files modified by the PR.
3. Launch a sonnet agent to view the PR (`gh pr view`, `gh pr diff`) and summarize the changes.
4. Launch 4 agents in parallel to review the changes independently. Give each the PR title and
   description. Each returns a list of issues, each with a description, a `path:line` and the
   reason it was flagged: `bug` or `CLAUDE.md`.
   - Agents 1 + 2 (sonnet): CLAUDE.md compliance. For a file, only CLAUDE.md files in its
     directory or its parents apply.
   - Agent 3 (opus): obvious bugs in the diff. Read whatever surrounding code it takes to be sure.
   - Agent 4 (opus): problems in the introduced code: wrong logic, security, data integrity,
     migrations. Run the code and query the database to find them.

   **Only high-signal issues.** Flag:
   - code that fails at runtime on a normal path;
   - code that definitely produces wrong results, corrupts data or exposes another tutor's data;
   - a migration that fails to apply, does not match the models, or breaks on a populated table;
   - clear CLAUDE.md violations where you can quote the rule being broken.

   Do not flag style, issues that depend on unlikely inputs, or subjective improvements. If you
   are not certain an issue is real, do not flag it. False positives erode trust.
5. For each issue from step 4, launch a parallel subagent to validate it: opus for bugs, sonnet
   for CLAUDE.md. It gets the PR title, description and the issue, and confirms the issue with high
   confidence by reading the code and, whenever possible, by running it. Database, migration and
   SQL issues are validated only by execution:
   - a migration is broken only if `uv run alembic upgrade head` fails, or `downgrade -1` followed
     by `upgrade head` does;
   - models and migrations drift only if `uv run alembic revision --autogenerate -m drift-check`
     produces a non-empty `upgrade()`; delete the generated file afterwards;
   - constraint and index names come from `NAMING_CONVENTION` in `src/lumen/core/db/base.py`, so a
     model `name=` is a fragment of the final name. Render the DDL or run autogenerate; never
     compare `name=` strings by eye;
   - SQL syntax is checked against the PostgreSQL 17 docs, not memory. `ON DELETE SET NULL (col,
     ...)` is valid since PostgreSQL 15.
6. Drop every issue that was not validated.
7. Post an inline comment for each remaining issue with
   `mcp__github_inline_comment__create_inline_comment` and `confirmed: true`. One comment per
   unique issue, brief. Add a committable suggestion only when it is small (under 6 lines, one
   location) and fixes the issue entirely.
8. Post exactly one summary comment with `gh pr comment`, in the format below. It is the only
   top-level comment you post.

Do not flag:
- pre-existing issues;
- something that looks like a bug but is correct;
- pedantic nitpicks a senior engineer would not raise;
- anything `ruff` or `mypy` catches: CI runs them;
- general quality concerns (test coverage, general security) unless CLAUDE.md requires them;
- issues CLAUDE.md mentions but the code silences explicitly (`# noqa`, `# type: ignore`).

Notes:
- Create a todo list before starting.
- Use `gh` for GitHub, never web fetch. WebFetch and WebSearch are for library and PostgreSQL docs.
- Cite and link each issue. Code links use the full commit SHA and a line range with at least one
  line of context on each side: `https://github.com/<REPO>/blob/<full-sha>/path/file.py#L10-L15`.
  A shell expression such as `$(git rev-parse HEAD)` inside a link will not render.
- Write in English.

## Summary comment

The alert type and heading carry the verdict:
- `[!CAUTION]`, at least one `bug`: `## 🔴 BLOCKING — N bugs, M CLAUDE.md violations`
- `[!WARNING]`, only `CLAUDE.md` issues: `## 🟠 NEEDS CHANGES — M CLAUDE.md violations`
- `[!TIP]`, no issues: `## 🟢 NON-BLOCKING — no issues`

```markdown
> [!CAUTION]
> ## 🔴 BLOCKING — 1 bug, 1 CLAUDE.md violation
> <One sentence: what has to change before merge.>

1. `bug` — <one line>
   https://github.com/<REPO>/blob/<full-sha>/src/lumen/<path>.py#L30-L34
2. `CLAUDE.md` — <one line, quoting the rule>
   https://github.com/<REPO>/blob/<full-sha>/src/lumen/<path>.py#L11-L14
```

With no issues:

```markdown
> [!TIP]
> ## 🟢 NON-BLOCKING — no issues
> Checked for bugs and CLAUDE.md compliance.
```
