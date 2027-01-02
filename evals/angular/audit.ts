import {readFileSync, readdirSync} from 'node:fs';
import {join} from 'node:path';
import {getEncoding} from 'js-tiktoken';

const tokenizer = getEncoding('o200k_base');
function size(file: string) {
    return tokenizer.encode(readFileSync(file, 'utf8'), [], []).length;
}
function reduction(before: number, after: number) {
    return Number(((1 - after / before) * 100).toFixed(1));
}
const args = process.argv.slice(2);
const json = args.includes('--json');
const positional = args.filter((arg) => arg !== '--json');
const [before, after, official] = positional;
if (!before || !after)
    throw Error('Usage: audit.ts <before> <after> [official] [--json]');
const sizes = (dir: string) =>
    readdirSync(dir)
        .filter((n) => !n.startsWith('.'))
        .sort();
if (sizes(before).join() !== sizes(after).join())
    throw Error('Skill inventory changed');
const routePages: Record<string, string[]> = {
    'agent-workflow-orchestrator': ['launch', 'invocation'],
    'angular-engineering-review': ['reactivity'],
    'angular-feature-development': ['forms', 'verification'],
    'angular-typescript-refactoring': ['scope', 'changes'],
    'engineering-review-orchestrator': ['routing', 'proof', 'report'],
    'execution-harness': ['run'],
    'leave-message': ['reply'],
    'review-memory': ['learning'],
    'splincode-review': ['dispatch'],
    'sprint-retrospective': ['workflow'],
    'typescript-engineering-review': ['types'],
};
const inventory = sizes(after).map((name) => {
    const entryBefore = size(join(before, name, 'SKILL.md'));
    const entryAfter = size(join(after, name, 'SKILL.md'));
    const pages = readdirSync(join(after, name))
        .filter((file) => file.endsWith('.md') && file !== 'SKILL.md')
        .sort();
    const route = (routePages[name] ?? []).map((file) => `${file}.md`);
    for (const file of route) {
        if (!pages.includes(file))
            throw Error(`${name}: missing route page ${file}`);
    }
    const pageTokens = pages.reduce(
        (sum, file) => sum + size(join(after, name, file)),
        0,
    );
    const routeTokens = ['SKILL.md', ...route].reduce(
        (sum, file) => sum + size(join(after, name, file)),
        0,
    );
    const eagerTokens = entryAfter + pageTokens;
    return {
        name,
        entryBefore,
        entryAfter,
        entryReduction: reduction(entryBefore, entryAfter),
        pages,
        pageTokens,
        routePages: ['SKILL.md', ...route],
        routeTokens,
        routeReduction: reduction(entryBefore, routeTokens),
        eagerTokens,
        eagerReduction: reduction(entryBefore, eagerTokens),
    };
});
const entryBefore = inventory.reduce(
    (sum, skill) => sum + skill.entryBefore,
    0,
);
const entryAfter = inventory.reduce((sum, skill) => sum + skill.entryAfter, 0);
const routeTokens = inventory.reduce(
    (sum, skill) => sum + skill.routeTokens,
    0,
);
const allLoadedTokens = inventory.reduce(
    (sum, skill) => sum + skill.eagerTokens,
    0,
);
const report = {
    tokenizer: 'o200k_base',
    skills: inventory,
    totals: {
        entryBefore,
        entryAfter,
        entryReduction: reduction(entryBefore, entryAfter),
        routeTokens,
        routeReduction: reduction(entryBefore, routeTokens),
        allLoadedTokens,
        allLoadedReduction: reduction(entryBefore, allLoadedTokens),
    },
    officialTokens: official ? size(official) : null,
};
if (json) {
    console.log(JSON.stringify(report, null, 2));
    process.exit(0);
}
let total = 0,
    current = 0;
for (const skill of inventory) {
    console.log(
        skill.name,
        skill.entryBefore,
        skill.entryAfter,
        skill.entryReduction.toFixed(1),
        skill.entryAfter + skill.pageTokens,
    );
    total += skill.entryBefore;
    current += skill.entryAfter;
}
console.log('Total', total, current, ((1 - current / total) * 100).toFixed(1));
if (official) console.log('Official angular-developer', size(official));
for (const skill of inventory) {
    console.log(
        'route',
        skill.name,
        skill.routePages.slice(1).join('+'),
        skill.routeTokens,
        ((1 - skill.routeTokens / skill.entryBefore) * 100).toFixed(1),
    );
}
