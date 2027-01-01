[eval]:1
process.stdout.write(require('fs').readFileSync(/tmp/angular-skills-check/evals/angular/verify.ts, 'utf8'))
                                                ^
Unknown regular expression flags.

SyntaxError: Invalid regular expression flags
    at makeContextifyScript (node:internal/vm:194:14)
    at compileScript (node:internal/process/execution:388:10)
    at evalTypeScript (node:internal/process/execution:260:22)
    at node:internal/main/eval_string:71:3

Node.js v24.24.0
