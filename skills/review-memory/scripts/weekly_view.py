"""Static weekly report. No scripts or external resources."""
from collections import Counter
from datetime import date, timedelta
from html import escape

from dashboard_view import HEADER


def render(window, projects):
    days = [(date.fromisoformat(window[0]) + timedelta(days=i)).isoformat() for i in range(7)]
    daily = {day: Counter() for day in days}
    for project in projects:
        for day, runs in project.get("daily", {}).items():
            if day in daily:
                daily[day].update(runs)
    total = sum(daily.values(), Counter())
    done = sum(total.values()) - total["incomplete"]
    failed = sum(p.get("status") == "incomplete" for p in projects)
    out = [HEADER]
    for label, value in [("Доступно проектов", f"{len(projects)-failed} / {len(projects)}"),
                         ("Завершено", done), ("Принято", total["active"]),
                         ("Прервано", total["incomplete"])]:
        out.append(f"<article>{label}<strong>{value}</strong></article>")
    out.append(f'</section><h2>{days[0]} — {days[-1]} · UTC</h2>')
    if failed:
        out.append(f"<p>Неполные данные. Недоступно проектов · {failed}</p>")
    peak = max(sum(row.values()) for row in daily.values())
    if not peak:
        out.append("<p>За неделю нет данных об обучении.</p>")
    else:
        out.append("<div><table><tr><th>Дата</th><th>Запуски</th><th>Принято / завершено</th>"
                   "<th>Доля принятых</th></tr>")
        for day, row in daily.items():
            n = sum(row.values())
            completed = n - row["incomplete"]
            active = row["active"]
            share = (f'<progress max="{completed}" value="{active}"></progress> {active/completed:.0%}'
                     if completed else "—")
            out.append(f'<tr><td>{day}</td><td><progress max="{peak}" value="{n}"></progress> {n}</td>'
                       f'<td>{active} / {completed}</td><td>{share}</td></tr>')
        out.append("</table></div>")
    out.append("<h2>Качество ответов · A/B</h2>")
    if not any(p.get("ab") for p in projects):
        out.append("<p>Нет оцененных пар за неделю.</p>")
    for project in projects:
        key = escape(project.get("project", ""))
        for suite, row in project.get("ab", {}).items():
            if suite == "by_kind":
                continue
            n = row["pairs"]
            p = "нет расхождений" if row["p"] is None else f'p = {row["p"]:.3g}'
            out.append(f'<article>{key} · {escape(suite)}<strong>{row["delta_pp"]:+g} п.п.</strong>'
                       f'Без памяти {row["baseline"]}/{n} · С памятью {row["assisted"]}/{n}'
                       f'<p>Лучше {row["wins"]} · Хуже {row["losses"]} · '
                       f'Без изменений {n-row["wins"]-row["losses"]} · {p}</p></article>')
    out.append("<p>Успех означает прохождение всех проверок. Парный тест Мак-Немара, "
               "без поправки на множественные сравнения. Результат относится к этой выборке.</p>"
               "<h2>Новые активные правила</h2>")
    if not any(p.get("active_rules") for p in projects):
        out.append("<p>Новых активных правил за неделю нет.</p>")
    for project in projects:
        for rule in project.get("active_rules", []):
            label = escape(f'{rule["day"]} · {project.get("project", "")} · {rule["domain"]} #{rule["id"]}')
            out.append(f'<details><summary>{label}</summary><p>'
                       f'{escape(rule.get("lesson", "Текст скрыт"))}</p></details>')
    return "".join(out) + "</main></body></html>"
