// Trusted host only. Keep answers and reference implementations outside the container.
import {readFileSync} from 'node:fs';
import ts from 'typescript';
import {cases} from './cases.ts';

const source = readFileSync(new URL('./cases.ts', import.meta.url), 'utf8');
// Function.toString() loses type annotations under Node type stripping.
const ast = ts.createSourceFile('cases.ts', source, ts.ScriptTarget.Latest, true);
const expressions = new Map<string, string[]>();
for (const statement of ast.statements) {
    if (
        !ts.isExpressionStatement(statement) ||
        !ts.isCallExpression(statement.expression)
    )
        continue;
    const call = statement.expression;
    if (call.expression.getText(ast) !== 'task' || !ts.isStringLiteral(call.arguments[0]))
        continue;
    expressions.set(
        call.arguments[0].text,
        call.arguments.slice(2, 4).map((x) => x.getText(ast)),
    );
}
const imports = source.slice(0, source.indexOf('export const cases'));
const tokens = source.slice(
    source.indexOf('const token ='),
    source.indexOf('function hierarchy'),
);
if (!imports || !tokens || cases.length !== 100) throw Error('Fixture format changed');
console.log(
    JSON.stringify(
        cases.map(({id, request, observe, expected}) => ({
            id,
            request,
            imports,
            original: expressions.get(id)![0],
            solution: expressions.get(id)![1],
            expected,
            probe: [
                imports,
                tokens,
                "import answer from './answer.ts';",
                'const observe = ' + observe.toString() + ';',
                'console.log(JSON.stringify(observe(answer)));',
            ].join('\n'),
        })),
    ),
);
