import assert from 'node:assert/strict';
import {isDeepStrictEqual} from 'node:util';
import {cases} from './cases.ts';

assert.equal(cases.length, 100);
assert.equal(new Set(cases.map((c) => c.id)).size, 100);
const tasks = cases.map(
    ({id, request, broken, repair, alternative, observe, expected}) => {
        const candidates = [broken, repair, alternative];
        const sources = candidates.map((fn) => fn.toString().trim());
        assert.equal(
            new Set(sources).size,
            3,
            id + ': expected three distinct candidates',
        );
        for (const candidate of candidates) {
            // Unexpected exceptions fail the fixture, including in defective implementations.
            const actual = observe(candidate);
            assert.equal(isDeepStrictEqual(actual, expected), candidate === repair, id);
        }
        return {id, request, candidates: sources};
    },
);
console.log(
    process.argv.includes('--json')
        ? JSON.stringify(tasks)
        : '100 repairs passed, 100 originals and 100 alternatives failed their checks as expected',
);
