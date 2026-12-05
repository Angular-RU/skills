# Angular-RU Skills

Agent Skills for deep code review and iterative architecture refinement.

## Install

```sh
npx skills add Angular-RU/skills --global --all
npx skills add csharp-ru/skills --global --all
```

Optional: [Taiga UI skills](https://github.com/splincode-taiga-labs/taiga-ui-jetbrains-plugin/blob/main/docs/agent-integration.md).

## How it works

```mermaid
flowchart TD
    A["Review my code"] --> B["Engineering Review Orchestrator"]
    B --> C["Detect stack and discover project + global skills"]
    C --> D["Universal review"]
    C --> E["Angular / TypeScript"]
    C --> F["C# / .NET"]
    C --> G["Taiga UI / third-party review skills"]
    D & E & F & G --> H["Discover, verify and consolidate findings"]
    H --> I{"Fix authorized?"}
    I -->|Yes| J["Simplify, fix and test"]
    J --> K{"Further justified improvements?"}
    K -->|Yes| C
    K -->|No| L["Final report by severity"]
    I -->|No| L
```

## Usage

- **Do a deep code review** — analysis only.
- **Review and fix all issues** — iterative fixes and verification.
- **Simplify the architecture** — remove unnecessary complexity.

All applicable trusted project and global review skills are considered, regardless of author. [Final report format](skills/engineering-review-orchestrator/references/final-report.md). Automatic activation depends on the agent; explicitly select `engineering-review-orchestrator` if needed.

## Update

```sh
npx skills update --global
```

[Skills specification](https://agentskills.io/specification) · [Evaluation scenarios](evals/README.md)
