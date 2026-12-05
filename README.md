# Angular-RU Skills

Portable Agent Skills for engineering review, Angular and TypeScript. The orchestrator coordinates installed skills; it is not an agent runtime and does not install or execute third-party code.

## Install

Choose only the agents you use. Inspect the sources and list skills before installing; check existing skill names for collisions and cancel if an unrelated skill would be replaced.

```sh
npx skills list --global
npx skills add Angular-RU/skills --list
npx skills add csharp-ru/skills --list
npx skills add Angular-RU/skills --global --skill '*' --agent codex
npx skills add csharp-ru/skills --global --skill '*' --agent codex
```

Replace `codex` with another supported agent (see `npx skills add --help`), or omit the agent option to select interactively. To intentionally install every skill for every supported agent, use `--all` instead. For Taiga UI, install the existing version-aware skills from [the JetBrains plugin's Agent Skills distribution](https://github.com/splincode-taiga-labs/taiga-ui-jetbrains-plugin/blob/main/docs/agent-integration.md); do not duplicate them here.

After installation, restart/reload the agent if required by its client. Confirm it discovers the intended skills and their paths. Update explicitly with `npx skills update --global`; this updates globally managed skills, not only this pack. Use the documented installer for exported Taiga UI skills. The review workflow itself needs no network or install step. The two repositories remain independently maintained.

## Skills

| Skill | Purpose |
| --- | --- |
| [engineering-review-orchestrator](skills/engineering-review-orchestrator/SKILL.md) | Routes review and authorized iterative fixes across languages. |
| [angular-engineering-review](skills/angular-engineering-review/SKILL.md) | Angular, TS, RxJS, template, CSS and frontend-specific checks. |
| [typescript-engineering-review](skills/typescript-engineering-review/SKILL.md) | TypeScript/JavaScript correctness, contracts and maintainability outside and inside Angular. |

Universal engineering rules are maintained in [csharp-ru/skills](https://github.com/csharp-ru/skills) as `csharp-ru-engineering-review`. The backend and development skills there are selected separately.

## Use

- "Сделай жесткое ревью" / "Do a deep code review": deep, read-only.
- "Сделай жесткое ревью и исправь все проблемы": deep + authorized fixes within scope.
- "Упрости архитектуру и убери лишний boilerplate": iterative refinement within scope.
- "Проверь перед MR": deep, read-only.
- "Проверь весь проект": full audit, read-only unless fixes requested.

Automatic activation is client/model-dependent, not a guarantee of the Agent Skills format. If the client fails to activate the skill, explicitly select `engineering-review-orchestrator` using its supported syntax. An optional user-level instruction (only add with owner approval) is:

> For code review, architecture simplification, or review-and-fix requests, select engineering-review-orchestrator and respect its read-only/fix boundary.

Do not overwrite existing AGENTS.md or agent configuration.

## Compatibility and verification

The files use the [Agent Skills specification](https://agentskills.io/specification). Codex, Claude Code and Gemini CLI have client-specific discovery/invocation; JetBrains Air depends on the selected agent and its available skills. For WebStorm, use the installed agent's supported mechanism; the IDE alone is not a generic skill runner. Corporate clients may restrict local reads, subagents, tests or tools. Use the visible trusted skill inventory and report gaps; do not bypass restrictions.

See [evals](evals/README.md) for reproducible behavioral acceptance criteria. No live model/client compatibility is claimed until recorded runs exist. The static check validates packaging only:

```sh
python3 -m unittest discover -s tests -v
```
