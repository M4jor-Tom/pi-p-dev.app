## Agent workflow

- **Verify in the browser** (`/skill:playwright-cli`) for **every** user
  story that affects the UI.
- Always finish a coding task with `/simplify`, then
  `/skill:ponytail-review`, then apply the adjustments.

## Orchestration

- If things go off track, STOP and replan immediately — do not keep pushing.
- Write detailed specs up front to reduce ambiguity.
- Delegate only when authorized by the user or applicable project rules.
- After user corrections: record the pattern in `docs/lessons.md` and
  write a rule for yourself. Only store there information which does not fit in
  project's existing documentation, or project memory's skills.
- Never mark a task as complete without proving it works: run the tests,
  check the logs, demonstrate the fix.
- For nontrivial changes, ask yourself "Is there a more elegant way?".
  Skip this step for simple, obvious fixes.

## Principles

- **Simplicity first**: make every change as simple as possible.
- **No laziness**: find the root causes. No temporary fixes.
- **Minimal impact**: only touch what is necessary.
- **Typed over prose**: before storing any information as prose, ask "is there
  a way to store this in a deterministic, type-enforced form?" (for example
  Gherkin or schema-validated YAML instead of Markdown).
- **Every file has a quality gate**: any file stored in any repo must be
  covered by automated quality enforcement. Any. (For example lint and schema
  validation for Gherkin and LinkML; limits on method, class and file length
  and on cognitive complexity for C#.)
