# Angular-RU Skills

Скиллы для Angular и TypeScript: разработка, ревью, рефакторинг и рабочая переписка.

## Установка

```sh
npx skills add Angular-RU/skills --global --all
npx skills add csharp-ru/skills --global --all
```

## Использование

| Задача                      | Скилл                                                                            |
| --------------------------- | -------------------------------------------------------------------------------- |
| Разработать фичу            | [angular-feature-development](skills/angular-feature-development/SKILL.md)       |
| Проверить код               | [splincode-review](skills/splincode-review/SKILL.md)                             |
| Упростить код               | [angular-typescript-refactoring](skills/angular-typescript-refactoring/SKILL.md) |
| Написать сообщение          | [leave-message](skills/leave-message/SKILL.md)                                   |
| Подготовить ретроспективу   | [sprint-retrospective](skills/sprint-retrospective/SKILL.md)                     |
| Проверить результаты тестов | [execution-harness](skills/execution-harness/SKILL.md)                           |

Для ревью: `/splincode-review` в Claude Code или `$splincode-review` в Codex.

<details>
<summary>Как работает ревью</summary>

```mermaid
flowchart TD
    A["Запрос на ревью"] --> B["Выбор проверок по стеку"]
    B --> C["Проверенные замечания"]
    C --> D{"Разрешены исправления?"}
    D -->|Нет| E["Отчет"]
    D -->|Да| F["Исправления и тесты"]
    F --> G{"Нужны еще исправления?"}
    G -->|Да| B
    G -->|Нет| E
```

</details>

## Локальная память ревью

[review-memory](skills/review-memory/SKILL.md) сохраняет подтвержденные замечания и предпочтения в локальной SQLite. По умолчанию память и обучение выключены.

<a name="review-memory-quick-start"></a>

[Настройка памяти и Harness²](docs/guide.md#review-memory-quick-start): setup, status, doctor, провайдеры, раунды и отключение обучения.

[Локальный дашборд Harness²](skills/review-memory/metrics.md#дашборд-по-проектам) показывает результаты обучения, парные замеры токенов и оценки правил по проектам.

## Обновление

```sh
npx skills update --global
```

[Руководство](docs/guide.md) | [Примеры ревью](docs/review-workflow.md) | [Сценарии приемки](evals/README.md) | [Безопасность](docs/guide.md#проверка-безопасности-навыков) | [Taiga UI](https://github.com/splincode-taiga-labs/taiga-ui-jetbrains-plugin/blob/main/docs/agent-integration.md)
