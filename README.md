# Angular-RU Skills

Навыки для глубокого ревью кода, итеративного упрощения архитектуры и рабочей переписки.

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

- **Разработка фичи** — [angular-feature-development](skills/angular-feature-development/SKILL.md) для Angular, Signals, RxJS, Nx и Taiga UI. Например, `$angular-feature-development добавь фильтр и проверь переход из графика к списку`.
- **Единое ревью** — `/splincode-review` в Claude Code или `$splincode-review` в Codex. [Навык](skills/splincode-review/SKILL.md) запускает общий оркестратор и подключает все применимые проверки. Установка обеих коллекций добавляет универсальное инженерное ревью `csharp-ru-engineering-review` для любого стека и `csharp-backend-review` для C#/.NET. Для смешанного diff выполняются обе ветки, Angular/TypeScript и C#/.NET, с одним итоговым отчетом.
- **Сделай жесткое ревью** — только анализ.
- **Сделай ревью и исправь все проблемы** — итеративные исправления и проверки.
- **Упрости архитектуру / отрефактори код** — [рефакторинг Angular и TypeScript](skills/angular-typescript-refactoring/SKILL.md) с сохранением поведения.

- **Подбери слова / ответь в треде / поправь комментарий** — [leave-message](skills/leave-message/SKILL.md) для Slack, GitHub PR, GitLab MR, Time, Jira и Wiki. Черновики не публикуются без явного поручения. [Сценарии приемки](evals/leave-message.md).

Учитываются все применимые доверенные проектные и глобальные навыки независимо от автора. [Формат отчета](skills/engineering-review-orchestrator/references/final-report.md). Автоматическая активация зависит от агента; при необходимости явно выберите `engineering-review-orchestrator`.

[Практическое руководство: от замечания на ревью до готового PR/MR](docs/review-workflow.md) — выбор навыков, Mermaid-схемы, API-тесты, кейсы тестовой системы и проверки перед push.

## Локальная память ревью

Общий навык [review-memory](skills/review-memory/SKILL.md) использует Python 3.10+ и SQLite для Angular, C# и общих инженерных проверок. При установке всей коллекции он уже входит в комплект.

```sh
npx skills add Angular-RU/skills --skill review-memory --global
```

В нужном Git-проекте попроси агента включить локальную память ревью и сохранять обезличенные уроки. По умолчанию запись отключена. База хранится вне проекта в домашнем каталоге без шифрования. Подтвержденное улучшение и независимый контроль активируют подсказку. Ошибка отключает ее. Встроенный экспорт в библиотеку Google Harness² опционален. После отдельного включения автоматического режима Harness² сравнивает варианты правила через Claude Code, совместимый CLI или Ollama. Можно включить локальный опрос GitHub PR и GitLab MR после закрытия или слияния. Для обучения используются синтетические примеры. Тексты обсуждений и записи локальной памяти не включаются в запросы к модели. Для обучения нужны Python 3.12 с Harness² и один настроенный провайдер. Настройка, ограничения и команды описаны в [review-memory](skills/review-memory/SKILL.md). Без этой настройки память работает без модели.

## Execution Harness и защитная приемка .NET

[execution-harness](skills/execution-harness/SKILL.md) выполняет явно согласованные локальные проверки, собирает счетчики unittest/TRX и коды завершения, формирует JSON-отчет и опциональную SQLite-историю. Gate не пропускает отсутствующие, нулевые или частично выполненные тесты. Harness не предоставляет изоляцию или новые полномочия.

[csharp-security-audit](skills/csharp-security-audit/SKILL.md) применяет Harness для приемки утвержденных защитных требований на синтетических данных. Примеры плана и CI требуют адаптации к доверенной среде; зависимости и тестовый раннер выбираются по установленной версии. Устанавливай оба навыка вместе.

## Обновление

```sh
npx skills update --global
```

[Спецификация Agent Skills](https://agentskills.io/specification) · [Сценарии приемки](evals/README.md)

[Автоматизированный benchmark на публичных проектах](evals/README.md#автоматизированный-benchmark-первая-версия).
