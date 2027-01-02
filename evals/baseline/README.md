# Skill baseline

For each changed skill directory, compare the proposed SKILL.md, the target branch entry and an empty entry with the same frozen Qwen2.5-Coder-1.5B Q4_K_M model. The base checkout supplies the grader and contracts. Each of two public questions has three rotations. Each correct option occupies A, B and C once. The proposed entry must equal or beat both references on every question. Invalid evidence, missing entries and unknown skills fail closed. Land matching contracts on the target branch before expanding coverage. For a new skill, first register its contract and bootstrap its base entry using a reviewed migration.

These are forced-choice smoke tests. They do not run skill scripts, load linked pages, exercise native routing or prove a production gain. Changes to supporting files trigger the entry check but their behavior needs separate tests. Run unit controls with `python -I evals/baseline/test_check.py`.

## Harness² draft proposals

Run Skill baseline manually on main with a skill name, or set the repository variable `HARNESS_PROPOSAL_SKILL` for Monday at 03:17 UTC. A trusted maintainer must configure `HARNESS_PR_TOKEN` with contents and pull request write access for this repository so drafts trigger normal checks. Do not expose it to pull request jobs. Leave the variable unset to disable weekly runs.

The job tries one fixed, auditable instruction. It keeps the original entry, requires a strict gain over the current entry on the first question, and checks the reserved second question only after that gain. Both must meet the empty baseline. The workflow publishes only the selected entry on a separate branch and includes scores in a draft. An existing branch is never overwritten. Review against independent cases before adoption. The public reserved question is a smoke check, not a blind test after repeated trials.
