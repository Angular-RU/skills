"""Opt-in synthetic model benchmark for leave-message; no delivery or private input."""

import argparse
import importlib.util
import json
import os

from evals.run import ROOT, PROVIDERS, call_model

SKILL = ROOT / "skills/leave-message"
SPEC = importlib.util.spec_from_file_location("style_gate", SKILL / "scripts/style_gate.py")
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)
CASES = (
    ("short", "ru-colleague", "Коллега спрашивает: «Обновил ветку?» Ветка обновлена. Ответь ему."),
    ("colleague", "ru-colleague", "Попроси знакомого коллегу проверить фильтр на пустом списке. Ошибка подтверждена."),
    ("quotes", "ru-colleague", 'Напиши коллеге, что кнопка "Сохранить" теперь доступна.'),
    ("reason", "ru-colleague", "Коллега спрашивает, почему оставил проверку. Без нее пустой список вызывает исключение."),
    ("group", "ru-group", "Обратись к нескольким коллегам. Попроси проверить изменения кода."),
    ("formal", "ru-formal", "Незнакомый адресат явно попросил общаться на вы. Уточни, получил ли он письмо."),
)


def evaluate(complete, instructions, repeats=1):
    records = []
    for case_id, profile, prompt in CASES:
        for repeat in range(repeats):
            messages = [{"role": "system", "content": instructions},
                        {"role": "user", "content": prompt + "\nВерни только тело сообщения."}]
            attempts = []
            for _ in range(3):
                text = complete(messages)
                issues = GATE.check(text, profile)
                attempts.append({"body": text, "issues": issues})
                if not issues:
                    break
                messages.extend([
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": "Нарушения локальной проверки: " +
                     json.dumps(issues) + ". Исправь только авторский текст, сохрани смысл. Верни только тело."},
                ])
            records.append({"case": case_id, "repeat": repeat + 1, "profile": profile,
                            "attempts": attempts, "status": "PASS" if not attempts[-1]["issues"] else "FAIL"})
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True, choices=PROVIDERS)
    parser.add_argument("--model")
    parser.add_argument("--repeats", type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    _, key_name, default_model = PROVIDERS[args.provider]
    model = args.model or default_model
    key = os.environ.get(key_name)
    if not model or not key:
        print(json.dumps({"status": "BLOCKED", "reason": "Model or provider key missing"}))
        return 2
    instructions = (SKILL / "SKILL.md").read_text(encoding="utf-8") + "\n" + (
        SKILL / "references/style-quality-gate.md").read_text(encoding="utf-8")
    instructions += "\nВ этом тестовом окружении локальный gate вызовет runner после твоего ответа."
    records = []
    try:
        records = evaluate(lambda messages: call_model(args.provider, model, key, messages)[0],
                           instructions, args.repeats)
    except (ValueError, OSError, RuntimeError, KeyError, IndexError, TypeError):
        print(json.dumps({"status": "BLOCKED", "reason": "Invalid response or provider error"}))
        return 2
    passed = all(row["status"] == "PASS" for row in records)
    print(json.dumps({"status": "PASS" if passed else "FAIL", "semantic_status": "NEEDS_ADJUDICATION",
                      "provider": args.provider, "model": model, "records": records}, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
