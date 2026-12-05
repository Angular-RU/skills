# Angular-RU Skills

Навыки для глубокого ревью кода и итеративного упрощения архитектуры.

## Установка

```sh
npx skills add Angular-RU/skills --global --all
npx skills add csharp-ru/skills --global --all
```

Дополнительно: [навыки Taiga UI](https://github.com/splincode-taiga-labs/taiga-ui-jetbrains-plugin/blob/main/docs/agent-integration.md).

## Как это работает

```mermaid
flowchart TD
    A["Сделай жесткое ревью"] --> B["Оркестратор ревью"]
    B --> C["Определение стека, поиск проектных и глобальных навыков"]
    C --> D["Универсальное ревью"]
    C --> E["Angular / TypeScript"]
    C --> F["C# / .NET"]
    C --> G["Taiga UI / сторонние навыки"]
    D & E & F & G --> H["Поиск, проверка и объединение замечаний"]
    H --> I{"Исправления разрешены?"}
    I -->|Да| J["Рефакторинг, исправления и тесты"]
    J --> K{"Есть обоснованные улучшения?"}
    K -->|Да| C
    K -->|Нет| L["Итоговый отчет по серьезности"]
    I -->|Нет| L
```

## Использование

- **Сделай жесткое ревью** — только анализ.
- **Сделай ревью и исправь все проблемы** — итеративные исправления и проверки.
- **Упрости архитектуру / отрефактори код** — [рефакторинг Angular и TypeScript](skills/angular-typescript-refactoring/SKILL.md) с сохранением поведения.

Учитываются все применимые доверенные проектные и глобальные навыки независимо от автора. [Формат отчета](skills/engineering-review-orchestrator/references/final-report.md). Автоматическая активация зависит от агента; при необходимости явно выберите `engineering-review-orchestrator`.

## Обновление

```sh
npx skills update --global
```

[Спецификация Agent Skills](https://agentskills.io/specification) · [Сценарии приемки](evals/README.md)

[Автоматизированный benchmark на публичных проектах](evals/README.md#автоматизированный-benchmark-первая-версия).
