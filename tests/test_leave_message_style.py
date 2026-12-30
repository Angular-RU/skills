import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/leave-message/scripts/style_gate.py"
SPEC = importlib.util.spec_from_file_location("style_gate", SCRIPT)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


class StyleGateTests(unittest.TestCase):
    def codes(self, text, profile="ru-colleague", verbatim=()):
        return {item["code"] for item in GATE.check(text, profile, verbatim)}

    def test_reported_regression(self):
        text = "Вы можете проверить \u00abфильтр\u00bb \u2014 вс\u0451 готово."
        self.assertEqual(self.codes(text), {
            "informal-address", "straight-quotes", "em-dash", "no-yo", "final-period",
        })

    def test_natural_short_replies(self):
        for text in ("Обновил", "Да", 'Проверь "фильтр"', "Посмотришь?", "Ага, все готово"):
            with self.subTest(text=text):
                self.assertEqual(self.codes(text), set())

    def test_forms_of_address_and_word_boundaries(self):
        for word in ("Вы", "вы", "вас", "Вам", "вами", "Вашей", "вашему", "вашими", "вашу",
                     "Подскажите", "Проверьте", "Сможете", "Поправьте"):
            with self.subTest(word=word):
                self.assertIn("informal-address", self.codes(word))
        self.assertEqual(self.codes("Выборка возвращает новый массив"), set())
        self.assertEqual(self.codes("Проверь фильтр"), set())
        self.assertEqual(self.codes("Проверьте фильтр", "ru-group"), set())
        self.assertEqual(self.codes("Вы проверили?","ru-group"), set())
        self.assertEqual(self.codes("Подскажите, Вы получили письмо?","ru-formal"), set())
        self.assertEqual(self.codes("Could you check?","other"), set())

    def test_all_punctuation_and_uppercase_yo(self):
        self.assertEqual(self.codes("\u201eA\u201c \u201dB\u201f \u00b7 \u0401: "), {
            "straight-quotes", "middle-dot", "no-yo", "colon",
        })
        self.assertIn("colon", self.codes("Причина:Ошибка"))
        self.assertIn("colon", self.codes("Result:Data", "other"))

    def test_code_urls_and_emoticons_are_preserved(self):
        text = "Проверь `const value = { key: '\u00ab\u0451\u00bb', Вы: 1 }`\n" \
               "```ts\nconst a = '\u2014';\n```\n" \
               "Ссылка https://example.org:443/a?x=1 в 10:30 :) :smile:"
        self.assertEqual(self.codes(text), set())
        self.assertEqual(self.codes("Ссылка https://example.org."), {"final-period"})
        self.assertIn("straight-quotes", self.codes("Ссылка https://example.org \u00abтест\u00bb"))
        self.assertIn("straight-quotes", self.codes("[\u00abссылка\u00bb](https://example.org)"))
        self.assertIn("no-yo", self.codes("`незакрытый \u0451"))
        self.assertEqual(self.codes("Есть пример\n~~~ts\nconst value = '\u0451';\n~~~"), set())

    def test_verbatim_only_protects_exact_unique_fragment(self):
        quote = "\u00abВы вс\u0451 проверили?\u00bb"
        self.assertEqual(self.codes("Автор спросил " + quote, verbatim=[quote]), set())
        self.assertEqual(self.codes(quote + " Вы?", verbatim=[quote]), {"informal-address"})
        for fragments in (["отсутствует"], ["Вы"], [""], "Вы"):
            with self.subTest(fragments=fragments), self.assertRaises(ValueError):
                GATE.check("Вы Вы", "ru-colleague", fragments)

    def test_invalid_input_fails_closed(self):
        for text, profile in (("", "ru-colleague"), (" ", "ru-colleague"), (None, "other"), ("Да", "unknown")):
            with self.subTest(text=text, profile=profile), self.assertRaises(ValueError):
                GATE.check(text, profile)

    def invoke(self, body, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), "--profile", "ru-colleague", *args],
                              input=body, capture_output=True, text=True, check=False)

    def test_cli_exit_codes_and_no_message_echo(self):
        reply = "Обновил"
        result = self.invoke(json.dumps({"text": reply}), "--json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {
            "status": "PASS", "sha256": hashlib.sha256(reply.encode()).hexdigest(), "issues": [],
        })
        result = self.invoke("Вы можете проверить?")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["issues"], [
            {"code": "informal-address", "offset": 0}, {"code": "informal-address", "offset": 3},
        ])
        self.assertNotIn("можете", result.stdout + result.stderr)
        for malformed in ("not json", "{}", '{"text":"Да","skip":true}'):
            result = self.invoke(malformed, "--json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)["status"], "ERROR")

    def test_runtime_contract_references_gate_in_all_paths(self):
        skill = (ROOT / "skills/leave-message/SKILL.md").read_text(encoding="utf-8")
        delivery = (ROOT / "skills/leave-message/references/delivery.md").read_text(encoding="utf-8")
        self.assertIn("scripts/style_gate.py", skill)
        self.assertIn("style-quality-gate.md", skill)
        self.assertIn("style-quality-gate.md", delivery)
        self.assertIn("PASS", delivery)


if __name__ == "__main__":
    unittest.main()
