# Final review report

Use one concise Markdown report in the user's language (Russian by default). For Russian, retain the headings, labels and clean marker below exactly. Translate only when explicitly requested. Use plain language, actual code identifiers and the chain cause → behavior → consequence. No invented terminology or vague suggestions. This is a portable format, not a requirement to publish a comment.

## Findings (verified only)

Omit empty severity sections. Order by actual impact, not originating skill. Each verified finding must have a short descriptive title, a real precise file:line location (prefer a clickable link to the reviewed HEAD when available), the cause/problem, concrete consequence, and "Что сделать". If code exists only in the local worktree, use the actual local path:line instead of fabricating a remote link. For deleted code link the actual base revision and label it. Group duplicates, listing affected locations. Include supporting counterexample/test and confidence where useful. If a candidate cannot be anchored and verified, keep it outside findings.

```markdown
### 🔴 Критично

**1. <Краткий заголовок>**

[<path:line>](<verified HEAD permalink>)

<Проблема: реальная причина и достижимый сценарий.>

**Последствие:** <что именно ломается и при каких условиях.>

**Что сделать:** <минимальное конкретное исправление.>

### 🟠 Стоит исправить

<Тот же формат.>

### 🟡 Можно улучшить

<Тот же формат.>
```

Critical = demonstrated severe correctness/security/data/availability issue; orange = demonstrated material defect or meaningful maintainability risk; yellow = verified concrete lower-impact improvement with clear benefit. Subjective style preferences and speculative ideas are not findings. Non-defect recommendations, if useful, belong in a separate brief section.

## Clean review

Only when agreed scope was covered, applicable checks completed to required depth, all candidates resolved, no verified findings remain and no material verification gap exists, use this exact standalone marker:

**Все четко, замечаний нет**

If no verified findings exist but coverage is incomplete or a material hypothesis remains unresolved, instead state: "Подтвержденных замечаний нет. Ревью не завершено: <конкретная причина>." Do not imply production readiness or guarantee absence of bugs. In FIX mode a clean marker applies only to the final verified revision, with fixed findings reported separately.

## Hypotheses and diagnostics

Stage 1 is Discovery, Stage 2 is Verification. Each candidate gets a stable ID for the run, a pathHint (not a fabricated line), and Stage 2 status VERIFIED / REJECTED / UNRESOLVED. Only VERIFIED candidates meeting location and evidence requirements enter severity sections. Keep rejected and unresolved hypotheses compact, optionally under a Markdown details block, with ID, pathHint, Stage 2 status, and a short reason or missing evidence. Do not assign severity or exact line numbers to unverified hypotheses. Do not hide unresolved material risks.

After findings (or clean marker), optionally add "Исправлено" for FIX mode and "Рекомендации" for non-findings. End with:

```markdown
### Итоги проверки

- Режим и проверенная ревизия: <mode, base/head or local state>.
- Охват: <actually reviewed files / relevant files, changed hunks if known; gaps>.
- Stage 1 (Discovery): <candidate count and coverage>.
- Stage 2 (Verification): <verified / rejected / unresolved; independent or sequential; not started if blocked>.
- Навыки: <project/global skill, origin if safe, actual check/evidence, APPLIED/PARTIAL/SKIPPED/UNAVAILABLE/CONFLICT>.
- Проверки: <actual command and PASS/FAIL/SKIPPED/NOT RUN>.
- Итерации: <actual count, FIX mode>.
- Ограничения: <remaining gaps, blockers, decisions, or none known>.
```

Report only measured counts and observed facts. Reading a skill is not evidence that checks ran; a successful process exit does not prove complete coverage. If an inventory, test, source or required specialist is unavailable, label the affected coverage and result explicitly. Keep diagnostics short and below human-readable findings.
