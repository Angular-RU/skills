type Arm = 'angular-ru' | 'angular' | 'baseline';
type Task = {
    task: string;
    checks: Record<Arm, {passed: number; tokens: number}>;
    attempts: {status: string; tokens: number}[];
};
type Run = {
    model: string;
    tasks: Task[];
    run: number;
    commit: string;
    revision: string;
    intervals: Record<
        string,
        {
            wins: number;
            losses: number;
            ties: number;
            delta_pp: number;
            bootstrap95_pp: number[];
        }
    >;
};
const el = (id: string) => document.getElementById(id)!;
const num = (n: number) => n.toLocaleString('ru-RU');
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
const tokens = (t: Task) => sum(t.attempts.map((a) => a.tokens));
const outcome = (t: Task) => t.attempts[t.attempts.length - 1].status;
const labels: Record<string, string> = {
    PASS: 'Исправлено',
    FAIL: 'Ошибка поведения',
    TYPE_ERROR: 'Ошибка TypeScript',
    RUNTIME_ERROR: 'Ошибка выполнения',
    INVALID: 'Неверный формат',
    TIMEOUT: 'Таймаут',
    OUTPUT_LIMIT: 'Лимит вывода',
};
const arms: Arm[] = ['baseline', 'angular', 'angular-ru'];
const repo = 'https://github.com/Angular-RU/skills';
function row(id: string, values: (string | number)[]) {
    const tr = document.createElement('tr');
    for (const v of values) {
        const td = document.createElement('td');
        td.textContent = String(v);
        tr.append(td);
    }
    el(id).append(tr);
    return tr;
}
function bar(
    id: string,
    label: string,
    value: number,
    max: number,
    detail: string,
    tone = '',
) {
    const line = document.createElement('div');
    line.className = 'line';
    const title = document.createElement('strong');
    title.textContent = label;
    line.append(title, document.createTextNode(detail));
    const meter = document.createElement('progress');
    meter.className = tone;
    meter.max = max;
    meter.value = value;
    meter.setAttribute('aria-label', label);
    el(id).append(line, meter);
}
function stats(run: Run) {
    const passed = run.tasks.filter((t) => outcome(t) === 'PASS');
    return {
        run,
        passed: passed.length,
        first: passed.filter((t) => t.attempts.length === 1).length,
        cost: sum(run.tasks.map(tokens)),
    };
}
function show(data: Run[]) {
    const size = data[0]?.tasks.length;
    if (
        ![30, 40, 50, 100].includes(size) ||
        data.some(
            (r) =>
                r.tasks.length !== size ||
                new Set(r.tasks.map((t) => t.task)).size !== size ||
                r.tasks.some((t) => !t.attempts.length),
        )
    )
        throw Error();
    const ranking = data
        .map(stats)
        .sort((a, b) => b.passed - a.passed || a.cost - b.cost);
    for (const [i, r] of ranking.entries())
        row('rank', [i + 1, r.run.model, r.passed + '/' + size, r.first, num(r.cost)]);
    const best = ranking[0],
        run = best.run,
        tasks = run.tasks;
    el('note').textContent =
        ranking.length === 1
            ? 'Полный прогон есть у одной модели. Для сравнения моделей нужны дополнительные замеры.'
            : 'Детализация для первой модели в таблице.';
    (el('run') as HTMLAnchorElement).href = repo + '/actions/runs/' + run.run;
    (el('code') as HTMLAnchorElement).href =
        repo + '/tree/' + run.commit + '/evals/angular';
    (el('weights') as HTMLAnchorElement).href =
        'https://huggingface.co/' + run.model + '/tree/' + run.revision;
    el('weights').textContent = 'Модель · ' + run.revision.slice(0, 10) + ' ↗';
    el('reproduce').textContent = 'sh dashboard/reproduce.sh ' + run.commit;
    for (const [i, arm] of arms.entries()) {
        const wins = sum(tasks.map((t) => t.checks[arm].passed));
        const cost = sum(tasks.map((t) => t.checks[arm].tokens));
        bar(
            'variants',
            ['Без скилла', 'Angular', 'Angular-RU'][i],
            wins,
            size * 3,
            wins + '/' + size * 3 + ' · ' + num(cost) + ' токенов',
        );
    }
    const comparison = run.intervals.angular;
    el('uncertainty').textContent =
        'Angular-RU относительно Angular: ' +
        comparison.delta_pp +
        ' п.п. Интервал 95% по задачам от ' +
        comparison.bootstrap95_pp.join(' до ') +
        ' п.п.';
    el('pairs').textContent =
        'Победы Angular-RU: ' +
        comparison.wins +
        '. Поражения: ' +
        comparison.losses +
        '. Ничьи: ' +
        comparison.ties +
        '.';
    for (const [code, label] of Object.entries(labels)) {
        const count = tasks.filter((t) => outcome(t) === code).length;
        if (count)
            bar(
                'breakdown',
                label,
                count,
                size,
                count + ' из ' + size,
                code === 'PASS' ? 'good' : 'bad',
            );
    }
    el('totals').textContent =
        'Всего попыток: ' +
        sum(tasks.map((t) => t.attempts.length)) +
        '. На правки ушло ' +
        num(best.cost) +
        ' токенов, включая неудачные попытки.';
    let direction = 0;
    function render() {
        const filter = (el('filter') as HTMLSelectElement).value;
        const rows = tasks.filter(
            (t) =>
                filter === 'all' ||
                (filter === 'retry'
                    ? t.attempts.length > 1
                    : filter === 'errors'
                      ? outcome(t) !== 'PASS'
                      : outcome(t) === 'PASS'),
        );
        rows.sort(
            (a, b) => direction * (tokens(b) - tokens(a)) || a.task.localeCompare(b.task),
        );
        el('tasks').replaceChildren();
        for (const t of rows) {
            const tr = row('tasks', [
                t.task,
                ...arms.map((a) => t.checks[a].passed + '/3'),
                labels[outcome(t)],
                t.attempts.length,
                num(tokens(t)),
            ]);
            tr.cells[4].className = outcome(t) === 'PASS' ? 'good' : 'bad';
        }
        el('count').textContent = 'Показано ' + rows.length + ' из ' + size;
    }
    el('sort').onclick = () => {
        direction = direction === 1 ? -1 : 1;
        el('sort').textContent = 'Токены ' + (direction === 1 ? '↓' : '↑');
        render();
    };
    el('filter').onchange = render;
    render();
    el('loading').hidden = true;
    el('report').hidden = false;
}
fetch('./results.json')
    .then((r) => r.json())
    .then(show)
    .catch(() => {
        el('loading').textContent = 'Не удалось получить полный отчет. Обнови страницу.';
    });
