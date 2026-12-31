#!/bin/sh
# From a full checkout of Angular-RU/skills, with Node 24.24, Python 3.12 and Docker.
set -eu
sha=${1:?Pass the measured commit}
test "$(git rev-parse --verify --end-of-options "$sha^{commit}")" = "$sha"
root=$(mktemp -d)
echo "Temporary environment and results in $root"
git worktree add --detach "$root/source" "$sha"
cd "$root/source"
python3 -m venv "$root/venv"
export PATH="$root/venv/bin:$PATH"
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.9.1
python -m pip install transformers==4.57.3
npm ci --prefix evals/angular --ignore-scripts --no-fund --no-audit
npm test --prefix evals/angular
curl -fsSL --retry 2 https://raw.githubusercontent.com/angular/skills/292159b1144a3f7c33f682d5b73e8b6e3ccd97c5/angular-developer/SKILL.md -o "$root/official.md"
docker pull "$(python -c 'from evals.angular.sandbox import IMAGE; print(IMAGE)')"
mkdir parts
for i in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do
    python -m evals.angular.full "$root/official.md" --shard "$i"
    mv "part-$i.json" parts/
done
python -m evals.angular.full "$root/official.md"
echo "Report: $root/source/benchmark.json"
