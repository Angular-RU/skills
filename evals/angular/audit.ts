import {readFileSync, readdirSync} from 'node:fs';
import {join} from 'node:path';
import {getEncoding} from 'js-tiktoken';

const tokenizer = getEncoding('o200k_base');
function size(file: string) {
    return tokenizer.encode(readFileSync(file, 'utf8'), [], []).length;
}
const [before, after, official] = process.argv.slice(2);
const sizes = (dir: string) =>
    readdirSync(dir)
        .filter((n) => !n.startsWith('.'))
        .sort();
if (sizes(before).join() !== sizes(after).join()) throw Error('Skill inventory changed');
let total = 0,
    current = 0;
for (const name of sizes(before)) {
    const a = size(join(before, name, 'SKILL.md'));
    const b = size(join(after, name, 'SKILL.md'));
    const extra = readdirSync(join(after, name))
        .filter((f) => f.endsWith('.md') && f !== 'SKILL.md')
        .reduce((sum, f) => sum + size(join(after, name, f)), 0);
    console.log(name, a, b, ((1 - b / a) * 100).toFixed(1), b + extra);
    total += a;
    current += b;
}
console.log('Total', total, current, ((1 - current / total) * 100).toFixed(1));
if (official) console.log('Official angular-developer', size(official));
const routes = {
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
for (const [name, files] of Object.entries(routes)) {
    const a = size(join(before, name, 'SKILL.md'));
    const b = ['SKILL', ...files].reduce(
        (sum, file) => sum + size(join(after, name, file + '.md')),
        0,
    );
    console.log('route', name, files.join('+'), b, ((1 - b / a) * 100).toFixed(1));
}
