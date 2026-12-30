## pstack on Pi

- Use `/skill:poteto-mode <task>` explicitly. Treat text after the command as
  the task, not a shell command. For `/name` references use `/skill:name` or
  read `$PI_CODING_AGENT_DIR/skills/<name>/SKILL.md`. Resolve `../<name>`
  from that skill's directory, not the project. `worker.md` and `playbooks/`
  are inside `poteto-mode/`.
- These rules replace Cursor instructions in skills and playbooks. Do not
  read or write `.cursor`, run setup or change managed skills. Skip Cursor
  plugins (including `cursor-team-kit`), built-ins, cloud agents, automations,
  transcript scans and scripts needing in-place installs (including
  `watch-pr`). Use a checklist in chat, local verification and `gh` for PR
  status. Report unavailable steps; never assume permission to publish.

### Delegation and models

- When authorized, translate `Task` to Pi's `subagent` tool. Use
  `subagent({agent: "worker", task: "..."})` for `poteto-agent`, writable
  `generalPurpose`, arena candidates and interrogate repros. Give parallel
  workers separate scratch directories. For read-only `generalPurpose`,
  `how`, judges and `comment-sicko`, use `reviewer`. For `no-comments`, ask
  for scoped deletion candidates and constraints to keep; the parent reviews
  and applies edits. Never spawn a Cursor agent.
- Expand paths to absolute names before dispatch. Start poteto briefs with
  `Read <poteto-mode directory>/worker.md before anything else.` Include
  the path to its `SKILL.md` for a full read, this profile's `rules/35-pstack.md`,
  the goal and scope. Children need explicit paths, not assumed skill access.
- For every role omit `model` to inherit the parent. Ignore Cursor slugs
  and model files. If independent vendors are required, use only authorized
  Pi IDs from `subagent({action: "models"})`; report missing diversity or
  skip the judge. For `no-prose` use isolated workers and authorized Pi run
  records for blinding checks. Without evidence, report the evaluation as
  incomplete and do not prune on that basis.
