"""Offline, opt-in checkout analytics for review-memory."""
import argparse
from contextlib import closing
from html import escape
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import memory
import insights
import experiment
import knowledge
import maintenance
import policy
import training_stats
import rule_critic
from dashboard_view import HEADER
import subprocess

RATINGS = ("helpful", "neutral", "harmful")
SCHEMA = """CREATE TABLE IF NOT EXISTS rule_use(
 lesson_id INTEGER REFERENCES lessons(id) ON DELETE CASCADE,
 event TEXT, rating TEXT, PRIMARY KEY(lesson_id,event))"""
PAIRS = """CREATE TABLE IF NOT EXISTS token_pairs(
 event TEXT PRIMARY KEY, baseline INTEGER NOT NULL, assisted INTEGER NOT NULL)"""


def checked_id(value):
    if not isinstance(value, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("Expected an anonymous ID")
    return value


def write(db, args):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if args.action == "label":
            db.execute("CREATE TABLE IF NOT EXISTS dashboard_label(id INTEGER PRIMARY KEY, label TEXT)")
            db.execute("INSERT OR REPLACE INTO dashboard_label VALUES(1,?)", (checked_id(args.name),))
            return
        if args.action == "restore":
            rule_critic.restore(db, args.rule)
            knowledge.sweep(db, args.rule)
            return
        event = checked_id(args.event)
        if args.action == "ab-start":
            return experiment.start(db, checked_id(args.suite), event, args.kind)
        if args.action == "ab-score":
            experiment.score(db, checked_id(args.suite), event, json.loads(args.raw))
            return
        if args.action == "pair":
            if not args.matched or not (0 < args.baseline <= 10**12 and 0 < args.assisted <= 10**12):
                raise ValueError("Require matched, measured runs")
            db.execute(PAIRS)
            db.execute("INSERT OR IGNORE INTO token_pairs VALUES(?,?,?)", (event, args.baseline, args.assisted))
            if tuple(db.execute("SELECT baseline,assisted FROM token_pairs WHERE event=?", (event,)).fetchone()) != (
                    args.baseline, args.assisted):
                raise ValueError("Conflicting pair")
            return
        db.execute(SCHEMA)
        rule_critic.schema(db)
        if args.action == "use":
            if not db.execute("SELECT 1 FROM lessons WHERE id=? AND state='active'", (args.rule,)).fetchone():
                raise ValueError("Expected active rule")
            inserted = db.execute("INSERT OR IGNORE INTO rule_use(lesson_id,event) VALUES(?,?)", (args.rule, event))
            if inserted.rowcount:
                knowledge.sweep(db, args.rule)
                maintenance.weekly(db)
            if getattr(args, "target", None) is not None:
                insights.observe(db, args.rule, event, args.target, json.loads(args.raw))
        elif args.action == "rate":
            if args.rating not in RATINGS or not db.execute(
                    "UPDATE rule_use SET rating=? WHERE lesson_id=? AND event=?",
                    (args.rating, args.rule, event)).rowcount:
                raise ValueError("Unknown use or rating")
            rule_critic.reconcile(db, args.rule)


def project(db, key):
    db.execute("BEGIN")
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "lessons" not in tables:
        raise ValueError("Unknown database")
    row = db.execute("SELECT label FROM dashboard_label WHERE id=1").fetchone() if "dashboard_label" in tables else None
    result = dict(project=row[0] if row else key[:12], key=key[:12], training=training_stats.summary(db),
                  pairs=0, baseline=0, assisted=0, rules=[])
    if "token_pairs" in tables:
        result["pairs"], result["baseline"], result["assisted"] = db.execute(
            "SELECT count(*),coalesce(sum(baseline),0),coalesce(sum(assisted),0) FROM token_pairs").fetchone()
    result["daily"] = []
    if "training_days" in tables:
        result["daily"] = list(db.execute("SELECT day,status,runs FROM training_days"))
    critics = {}
    if "rule_use" in tables and "critic" in {r[1] for r in db.execute("PRAGMA table_info(rule_use)")}:
        for number, verdict, count in db.execute(
                "SELECT lesson_id,critic,count(*) FROM rule_use WHERE critic IS NOT NULL GROUP BY 1,2"):
            critics.setdefault(number, {})[verdict] = count
    result["conflicts"] = insights.conflicts(db)
    result["retention_days"] = knowledge.retention(db)
    result["archived"] = [x[0] for x in db.execute("SELECT id FROM lessons WHERE state='archived' ORDER BY id")]
    measured = insights.counts(db)
    result["recurrence"] = insights.combine(measured.values())
    scores = maintenance.trust(db)
    links = maintenance.aliases(db)
    ratings = {}
    if "rule_use" in tables:
        for number, rating, count in db.execute("SELECT lesson_id,rating,count(*) FROM rule_use GROUP BY 1,2"):
            ratings.setdefault(number, {})[rating] = count
    for number, domain, state in db.execute("SELECT id,domain,state FROM lessons ORDER BY id"):
        counts = ratings.get(number, {})
        result["rules"].append(dict(id=number, domain=domain, state=state, trust=scores.get(number), merged_into=links.get(number), recurrence=measured.get(number, insights.rates(0,0,0)), critic=critics.get(number, {}), uses=sum(counts.values()),
                                    unrated=counts.get(None, 0), **{k: counts.get(k, 0) for k in RATINGS}))
    return result


def collect():
    root = policy.root()
    rows, skipped = [], 0
    for directory in sorted(root.iterdir()) if root.exists() else []:
        if not re.fullmatch("[a-f0-9]{64}", directory.name) or directory.is_symlink() or not directory.is_dir():
            continue
        path = directory / "memory.sqlite3"
        try:
            if not path.is_file() or path.is_symlink() or not policy.memory_enabled(path):
                continue
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                rows.append(project(db, directory.name))
        except (OSError, sqlite3.Error, KeyError, TypeError, ValueError):
            skipped += 1
    baseline = sum(p["baseline"] for p in rows)
    delta = baseline - sum(p["assisted"] for p in rows)
    daily = {}
    for project_row in rows:
        for day, status, runs in project_row["daily"]:
            counts = daily.setdefault(day, dict.fromkeys(training_stats.OUTCOMES, 0))
            counts[status] += runs
    return dict(recurrence=insights.combine(p["recurrence"] for p in rows), daily=daily, projects=rows, unavailable=skipped, pairs=sum(p["pairs"] for p in rows),
                saved_tokens=delta if baseline else None,
                saved_pct=round(100 * delta / baseline, 1) if baseline else None)


def fmt(n):
    return "—" if n is None else f"{n:,}".replace(",", " ")


def render(data):
    projects = data["projects"]
    completed = sum(p["training"]["completed"] for p in projects)
    accepted = sum(p["training"]["outcomes"]["active"] for p in projects)
    rules = [r for p in projects for r in p["rules"]]
    helpful = sum(r["helpful"] for r in rules)
    rated = sum(r["uses"] - r["unrated"] for r in rules)
    pct = data["saved_pct"]
    cards = [("Проекты", len(projects), f'Недоступно баз · {data["unavailable"]}'),
             ("Принято правил", f"{accepted} / {completed}", "Из завершенных экспериментов"),
             ("Экономия токенов", fmt(data["saved_tokens"]), "Нет парных замеров" if pct is None else
              f'{pct}% · пар {data["pairs"]}'),
             ("Полезные применения", f"{helpful} / {rated}", "Из оцененных применений")]
    out = [HEADER]
    for label, value, hint in cards:
        out.append(f"<article>{label}<strong>{value}</strong><small>{hint}</small></article>")
    out.append("</section><h2>Повторные ошибки без правила и с ним</h2>")
    out.append("<p>" + insights.display(data.get("recurrence", insights.rates(0,0,0))) + "</p>")
    out.append("<h2>Доля принятых правил по дням · UTC</h2>")
    if not data["daily"]:
        out.append("<p>Дневные замеры появятся после первого эксперимента новой версии</p>")
    else:
        out.append("<div><table><tr><th>Дата</th><th>Принято</th><th>Доля</th><th>Незавершено</th></tr>")
        for day, counts in sorted(data["daily"].items(), reverse=True):
            n = sum(counts.values()) - counts["incomplete"]
            k = counts["active"]
            bar = f'<progress max="{n}" value="{k}"></progress> {k/n:.1%}' if n else "—"
            out.append(f'<tr><td>{escape(day)}</td><td>{k} / {n}</td><td>{bar}</td>'
                       f'<td>{counts["incomplete"]}</td></tr>')
        out.append("</table></div>")
    out.append("<h2>Проекты и правила</h2>")
    if not projects:
        out.append("<p>Нет доступных проектов с включенной памятью</p>")
    for p in projects:
        t = p["training"]
        usage = fmt(t["known_tokens"])
        if t["total_tokens"] is None and t["known_tokens"] is not None:
            usage = "≥ " + usage
        delta = p["baseline"] - p["assisted"] if p["pairs"] else None
        out.append(f'<details><summary>{escape(p["project"])} <small>Принято {t["outcomes"]["active"]} / '
                   f'{t["completed"]} · обучение {usage} ток. · экономия {fmt(delta)} ток.</small></summary>')
        out.append(f'<p>Измерено вызовов {t["measured_calls"]} / {t["calls"]} · незавершенных попыток '
                   f'{t["outcomes"]["incomplete"]} · пар {p["pairs"]} · без памяти {fmt(p["baseline"] if p["pairs"] else None)}'
                   f' · с памятью {fmt(p["assisted"] if p["pairs"] else None)}</p>')
        out.append("<p>Повторы · " + insights.display(p["recurrence"]) + "</p>")
        if p["archived"]:
            out.append(f'<p>В архиве · {p["archived"]}</p>')
        for conflict in p["conflicts"]:
            out.append(f'<p>Возможное противоречие · {conflict["positive"]} и {conflict["negative"]}</p>')
        if p["rules"]:
            out.append("<div><table><tr><th>Правило</th><th>Доверие · оценок</th><th>Применено</th><th>Помогло</th>"
                       "<th>Нейтрально</th><th>Помешало</th><th>Без отзыва</th><th>Critic + / = / − / ?</th><th>Повторы</th></tr>")
            for r in p["rules"]:
                score = r["trust"]
                label = f'{score["score"]}/100 · {score["votes"]}' if score else "Нет оценок"
                link = f' → #{r["merged_into"]}' if r["merged_into"] else ""
                out.append(f'<tr><td>{escape(r["domain"])} #{r["id"]} · {escape(r["state"])}{link}</td><td>{label}</td>' +
                           "".join(f"<td>{r[k]}</td>" for k in ("uses", *RATINGS, "unrated")) +
                           "<td>" + " / ".join(str(r["critic"].get(k, 0)) for k in (*RATINGS, "uncertain")) + "</td><td>" + insights.display(r["recurrence"]) + "</td></tr>")
            out.append("</table></div>")
        else:
            out.append("<p>Нет правил для отображения</p>")
        out.append("</details>")
    return "".join(out) + """<footer>Экономия учитывает только подтвержденные пары одинакового качества.
    Отрицательное значение означает перерасход. Обучение учитывается отдельно. Прочерк означает отсутствие данных.
    Это локальный снимок. Для обновления сформируй новый отчет.</footer></main></body></html>"""


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("report").add_argument("--html", type=Path)
    sub.add_parser("label").add_argument("name")
    sub.add_parser("restore").add_argument("rule", type=int)
    for action in ("use", "rate"):
        cmd = sub.add_parser(action)
        cmd.add_argument("rule", type=int)
        cmd.add_argument("event")
        if action == "use":
            cmd.add_argument("--critic", action="store_true")
            cmd.add_argument("--target", type=int, help="Index of the known regression check, starting at 0")
        if action == "rate":
            cmd.add_argument("rating", choices=RATINGS)
    for action in ("ab-start", "ab-score"):
        cmd = sub.add_parser(action)
        cmd.add_argument("suite")
        cmd.add_argument("event")
        if action == "ab-start":
            cmd.add_argument("--kind", choices=experiment.KINDS, default="synthetic")
    pair = sub.add_parser("pair")
    pair.add_argument("event")
    pair.add_argument("baseline", type=int)
    pair.add_argument("assisted", type=int)
    pair.add_argument("--matched", action="store_true", required=True)
    args = parser.parse_args()
    try:
        if args.action == "report":
            data = collect()
            if args.html:
                html = render(data)
                with args.html.open("x", encoding="utf-8") as output:
                    output.write(html)
            else:
                print(json.dumps(data))
            return
        path = policy.safe_file(memory.location())
        if not path.is_file() or not policy.memory_enabled(path):
            raise ValueError("Memory disabled")
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA foreign_keys=ON")
            if args.action == "ab-score" or (args.action == "use" and (args.critic or args.target is not None)):
                args.raw = sys.stdin.read(4097)
                if len(args.raw) > 4096:
                    raise ValueError("Check vector too large")
            result = write(db, args) or {"saved": True}
            if getattr(args, "critic", False):
                try:
                    result["critic"] = rule_critic.assess(db, path, args.rule, args.event, args.raw)
                except (ValueError, OSError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError):
                    result["critic"] = "incomplete"
            if getattr(args, "target", None) is not None:
                result["recurrence"] = insights.counts(db)[args.rule]
            if hasattr(args, "rule"):
                result["state"] = db.execute("SELECT state FROM lessons WHERE id=?", (args.rule,)).fetchone()[0]
        print(json.dumps(result))
    except (OSError, sqlite3.Error, ValueError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
