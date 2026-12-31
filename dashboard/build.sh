#!/bin/sh
set -eu
mkdir -p public
evals/angular/node_modules/.bin/tsc --ignoreConfig --strict --target es2022 --module esnext --types node --typeRoots evals/angular/node_modules/@types --skipLibCheck --outDir public dashboard/app.ts
cp dashboard/index.html dashboard/style.css dashboard/results.json public/
