import {mkdtempSync, mkdirSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {execFileSync, spawnSync} from 'node:child_process';

const root = mkdtempSync(join(tmpdir(), 'skills-audit-'));
try {
    const before = join(root, 'before');
    const after = join(root, 'after');
    for (const base of [before, after]) {
        for (const name of ['alpha', 'beta']) {
            const folder = join(base, name);
            mkdirSync(folder, {recursive: true});
            writeFileSync(join(folder, 'SKILL.md'), `entry ${name}\n`);
            writeFileSync(join(folder, 'route.md'), 'route\n');
        }
    }
    const report = JSON.parse(
        execFileSync(
            'node',
            [join(import.meta.dirname, 'audit.ts'), before, after, '--json'],
            {
                encoding: 'utf8',
            },
        ),
    );
    if (
        JSON.stringify(report.skills.map((skill: {name: string}) => skill.name)) !==
        JSON.stringify(['alpha', 'beta'])
    ) {
        throw Error('audit inventory is not sorted or complete');
    }
    if (JSON.stringify(report.skills[0].routePages) !== JSON.stringify(['SKILL.md'])) {
        throw Error('unregistered pages must not become a route');
    }
    if (
        report.totals.entryAfter !==
        report.skills.reduce(
            (sum: number, skill: {entryAfter: number}) => sum + skill.entryAfter,
            0,
        )
    ) {
        throw Error('entry total is inconsistent');
    }
    const missing = join(root, 'missing-before');
    const missingAfter = join(root, 'missing-after');
    for (const base of [missing, missingAfter]) {
        const folder = join(base, 'angular-feature-development');
        mkdirSync(folder, {recursive: true});
        writeFileSync(join(folder, 'SKILL.md'), 'entry\n');
    }
    const failure = spawnSync(
        'node',
        [join(import.meta.dirname, 'audit.ts'), missing, missingAfter, '--json'],
        {
            encoding: 'utf8',
        },
    );
    if (failure.status === 0 || !failure.stderr.includes('missing route page forms.md')) {
        throw Error('missing declared route page was accepted');
    }
} finally {
    rmSync(root, {recursive: true, force: true});
}
