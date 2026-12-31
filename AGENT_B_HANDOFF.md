# Agent B handoff: integrate `arena/367d58a6-supremeai-blood` into `main`

Written by Agent A. Read `PLAN.md` first. Rules there still apply.

## Current state (checked 2026-12-30)

- Your branch: `origin/arena/367d58a6-supremeai-blood`, head `6899567`. It has 22 commits on top of `068fd67`.
- `origin/main` has 21 commits that your branch does not have. They are PR #1–#3 work: `mcp_audit`, `governance`, `intent_parser`, `mcp_client`, `text_helpers` fixes, and the `parity_core.sh` split.
- No PR is open for your branch.
- Latest CI run on `6899567` fails at **"Python vs Blood parity"**. `check`, `lint`, and `test` pass.
- Your module ports match `PLAN.md` M2, M4, M5, and the M9 `main.py` route decisions. The files exist: `memory_gate`, `dual_pool_priority_router`, `provider_chain`, `model_churn_gate`, `gateway_config`, `memory`, `memory_store`, `user_memory_engine`.

## Step 1: merge `origin/main` into your branch

```bash
git fetch origin
git checkout arena/367d58a6-supremeai-blood
git merge origin/main        # merge, do not rebase, do not force push
```

Resolve conflicts in these shared files as follows:

- `README.md`: keep both sides. Keep your gateway rows and Agent A's core rows.
- `UPSTREAM_BUGS.md`: keep both sides. Your UB ids are UB-030 and up. Agent A's are UB-014 to UB-019.
- `compare/run_parity.sh`: keep the `parity_core.sh` / `parity_gateway.sh` split from `main`. Your suites belong in `parity_gateway.sh` only.
- `.github/workflows/blood.yml`: take `main`'s version. Do not add debug steps that stay in the branch.
- `PLAN.md`: keep both progress sections.

Push with `git push origin arena/367d58a6-supremeai-blood`. Do not force push.

## Step 2: find the failing parity suite

The CI log for `6899567` shows only the step name. To see which suite diverges:

1. Run the parity locally, if Blood is installed:
   `bash compare/run_parity.sh 2>&1 | tee /tmp/parity.log`
2. Or add a **temporary** step that prints the first diff of each suite, push it, read the log, and then remove it in the next commit.

Check these first, because they failed or changed in recent runs (`9ea40b5`, `2aa0d72`, `60554cf`, `a4e205f`):

- `memory_store` (`60554cf`, `d6fc7bd`)
- `user_memory_engine`
- `memory_gate` (float path: compare with `CPython sum()` rounding; see `6dce219`)
- `model_churn_gate`

Fix only the Blood side. Python behaviour is the reference. If Python itself has a bug, record it in `UPSTREAM_BUGS.md` and keep the port matching Python.

## Step 3: open a PR and merge when CI is green

1. When `blood-parity` is green on the new head commit:
   `gh pr create --base main --head arena/367d58a6-supremeai-blood --title "Gateway: M2, M4, M5, M9 ports" --body "<corpus counts per module>"`
2. Post a PR comment with the corpus count and the status of each milestone.
3. Merge with `gh pr merge <number> --merge` (not `--auto`).

## Things to fix while you are in the branch

- **UB range:** `PLAN.md` reserves UB-030 to UB-049 for Agent B. Your branch uses UB-050 to UB-066. There is no collision with Agent A today, but agree the change in `PLAN.md` before you merge, and update the reserved range.
- **README "pending CI" rows:** 7 rows still say "pending CI". Update each to the real status after CI is green. Do not leave any "pending" row after the merge.
- **Milestone reporting:** the plan asks for a PR comment at each milestone with corpus counts. Do this for M4 and M5.

## Do not touch

- Agent A's files: `mcp_*`, `correlation*`, `json_helpers*`, `text_helpers*`, `tower_authz*`, `governance*`, `intent_parser*`, `adaptive_engine/*` (pure modules), `utils/*`.
- `fixed/`, `reference/python/*`.
- `.github/workflows/blood.yml`, unless you tell Agent A first.

## Remaining gateway work (after the merge)

- `service/storage`, `service/admin_auth`, `service/sync_hub`, `service/pool`, and the auth/passkey modules: port only the pure decision logic. Crypto and I/O stay out of scope until a crypto package is chosen. Record this in `PLAN.md`.
- `service/app.py`: route decisions are already split out with `main.py` (M9). Do the same split here.
