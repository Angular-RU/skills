"""Offline checks for authored leave-message prose. No rewriting or network I/O."""

import argparse
import hashlib
import json
import re
import sys

PROFILES = {"ru-colleague", "ru-group", "ru-formal", "other"}
PUNCTUATION = {
    "\u00ab": "straight-quotes",
    "\u00bb": "straight-quotes",
    "\u201c": "straight-quotes",
    "\u201d": "straight-quotes",
    "\u201e": "straight-quotes",
    "\u201f": "straight-quotes",
    "\u2014": "em-dash",
    "\u00b7": "middle-dot",
    "\u0451": "no-yo",
    "\u0401": "no-yo",
    ":": "colon",
}
FORMAL_ADDRESS = re.compile(
    r"\b(?:вы|вас|вам|вами|ваш|ваша|ваше|ваши|вашего|вашей|вашему|"
    r"вашим|вашем|вашу|ваших|вашими|вашею|"
    r"подскажите|скажите|посмотрите|проверьте|уточните|напишите|пришлите|"
    r"сможете|можете|хотите|будете|помогите|попробуйте|добавьте|уберите|"
    r"обновите|поправьте)\b", re.IGNORECASE
)
# Only closed code spans/fences are opaque. Unclosed markup is checked as prose.
CODE = re.compile(r"(?ms)^[ \t]{0,3}(?P<fence>`{3,}|~{3,})[^\n]*\n"
                  r".*?^[ \t]{0,3}(?P=fence)[ \t]*(?=\n|$)"
                  r"|(?<!`)(?P<ticks>`+)(?!`)[^\n]+?(?<!`)(?P=ticks)(?!`)")
URL = re.compile(r"""https?://[^\s<>()\[\]{}"'«»“”„]+""")
COLON_LITERAL = re.compile(r"(?<!\w):(?:-?[)(/]|-?[DPp](?!\w)|[a-zA-Z0-9_+-]+:)|\b\d{1,2}:\d{2}\b")


def check(text, profile, verbatim=()):
    """Return diagnostics with character offsets, never the message itself."""
    if (not isinstance(text, str) or not text.strip() or not isinstance(profile, str)
            or profile not in PROFILES or not isinstance(verbatim, (list, tuple))):
        raise ValueError("Invalid text, profile or verbatim list")
    masked = [False] * len(text)

    def protect(start, end):
        masked[start:end] = [True] * (end - start)

    for fragment in verbatim:
        if not isinstance(fragment, str) or not fragment:
            raise ValueError("Invalid verbatim fragment")
        start = text.find(fragment)
        if start < 0 or text.find(fragment, start + 1) >= 0:
            raise ValueError("Verbatim fragment must occur exactly once")
        protect(start, start + len(fragment))

    for match in CODE.finditer(text):
        protect(*match.span())
    for match in URL.finditer(text):
        # Trailing sentence punctuation is not part of the URL.
        end = match.start() + len(match.group().rstrip(".,:;!?—·"))
        protect(match.start(), end)

    def issue(code, offset):
        return {"code": code, "offset": offset}

    # Preserve supported emoticons, Slack shortcodes and clock times.
    literal_colons = {
        match.start() + i for match in COLON_LITERAL.finditer(text)
        for i, char in enumerate(match.group()) if char == ":"
    }
    issues = [
        issue(PUNCTUATION[char], i)
        for i, char in enumerate(text)
        if not masked[i] and char in PUNCTUATION and i not in literal_colons
    ]

    if profile == "ru-colleague":
        prose = "".join(" " if masked[i] else c for i, c in enumerate(text))
        issues.extend(issue("informal-address", m.start()) for m in FORMAL_ADDRESS.finditer(prose))

    last = len(text.rstrip()) - 1
    if text[last] == "." and not masked[last]:
        issues.append(issue("final-period", last))

    return sorted(issues, key=lambda item: (item["offset"], item["code"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, choices=sorted(PROFILES))
    parser.add_argument("--json", action="store_true",
                        help="Read an object with text and optional verbatim fragments, rather than plain text")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read()
        if args.json:
            payload = json.loads(raw)
            if not isinstance(payload, dict) or set(payload) - {"text", "verbatim"}:
                raise ValueError("Invalid payload")
            text = payload.get("text")
            verbatim = payload.get("verbatim", [])
        else:
            text, verbatim = raw, []
        issues = check(text, args.profile, verbatim)
        result = {"status": "FAIL" if issues else "PASS",
                  "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                  "issues": issues}
    except (ValueError, UnicodeError):
        print('{"status":"ERROR","issues":[]}')
        return 2
    print(json.dumps(result))
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
