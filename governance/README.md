# CIR-05-CASE-003 — Main branch governance proposal

**Not activated.** [Issue #4](https://github.com/CentralInfraResearch/research-core/issues/4)
registers a single prospective observation in environment B. This PR changes
no repository settings. Adoption of these documents cannot authorize activation.
The operator must resolve the gaps below and obtain a separate SGZ decision.
Scope remains CIR-01 through CIR-05. Factory adoption stays on hold.

## GET inventory and limits (AC01)

[Observed data](baseline.json) · [Frozen initial revisions](revisions.json) ·
[Offline comparison](plan.txt) · [Desired policy](desired.json)

All seven public repositories matched the registered main revisions.
All returned default branch main, protected false, archived false and merge
commits enabled. The authenticated principal reported push and admin rights.
These booleans describe this principal at read time. They establish neither
write scope for a particular token nor an entitlement to change rules.

| Repository | Main | Baseline Actions | Proposed main gate |
| --- | --- | --- | --- |
| [research-core](https://github.com/CentralInfraResearch/research-core/tree/2eaedc0a679dbf62988c8770b7fd07c91c34fa6f) | `2eaedc0` | [PASS](https://github.com/CentralInfraResearch/research-core/actions/runs/49009719150) | PR + strict integrity |
| [merkle-ci](https://github.com/CentralInfraResearch/merkle-ci/tree/5c79af3a6c1d7141efcd91c872279240a2ed1ce4) | `5c79af3` | [PASS](https://github.com/CentralInfraResearch/merkle-ci/actions/runs/49012352804) | PR + strict integrity |
| [semantic-primitives](https://github.com/CentralInfraResearch/semantic-primitives/tree/a6b983262ab10cf6868b71c71f5ae4b7d57af0bd) | `a6b9832` | [PASS](https://github.com/CentralInfraResearch/semantic-primitives/actions/runs/49012376004) | PR + strict integrity |
| [semantic-state](https://github.com/CentralInfraResearch/semantic-state/tree/e655f74328c416abc690fda1cd03dc59132b1061) | `e655f74` | [PASS](https://github.com/CentralInfraResearch/semantic-state/actions/runs/49012371774) | PR + strict integrity |
| [verifiable-state-transitions](https://github.com/CentralInfraResearch/verifiable-state-transitions/tree/ef02e8c771b9bad25f769c70b499ad5d11f04f1a) | `ef02e8c` | [PASS](https://github.com/CentralInfraResearch/verifiable-state-transitions/actions/runs/49012381267) | PR + strict integrity |
| [agentic-engineering](https://github.com/CentralInfraResearch/agentic-engineering/tree/dfdf2759cd24c08dd4188c2345752fc2a75120f5) | `dfdf275` | [PASS](https://github.com/CentralInfraResearch/agentic-engineering/actions/runs/49013396408) | PR + strict integrity |
| [.github](https://github.com/CentralInfraResearch/.github/tree/87e4eabc5fbbf9b80dd954d16ee5af95eda9fb19) | `87e4eab` | No workflow or check | PR only |

Every repository returned empty local ruleset, inherited ruleset and
effective main rule lists. Thus no local ruleset bypass entries were observed.
The six engineering check-run records each identify one successful
`integrity` check, app `github-actions`, ID `15368`. The pinned trees and
workflow files corroborate the job key. The collector looks for a literal
job key in these known files, not a general YAML interpretation. The identity
comes from check runs. Workflow listing was unavailable at intake.

Two limitations block activation:

1. GET /orgs/CentralInfraResearch/rulesets returned 403 with a Team upgrade
   message. A complete organization inventory, including inactive policy
   and organization bypass assignments, is **unknown**. This differs from
   [effective branch rules](https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch),
   which include active parent rules even when the org list is unavailable.
2. GET /repos/{owner}/{repo}/branches/main/protection returned 404 on all
   seven ("Branch not protected"). The separate branch observation confirms
   protected=false. The classic endpoint supplied no readable admin or
   exception configuration. Preserve 404 as UNKNOWN even after ruleset
   activation if it persists. Do not equate inaccessible data with absence.

The organization list records IDs only if accessible. Parent applicability
is assessed separately using includes_parents and effective rules. The
collector counts local bypass actors without disclosing identities. A hidden
bypass list is unknown. Existing classic settings, inherited controls, other
rules or additional targets require manual reconciliation. Never remove a
stronger control to make the comparator green. This is a main-specific
inventory, not an audit of every organization permission or identity.

## Proposed settings and authority (AC02–03)

Choose [repository branch rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
for the seven public repos. They can be scoped to an exact ref, read back
by ID and disabled individually without replacing classic controls.
Organization-wide availability is a separate plan question. Confirm local
availability in the actual settings UI before any change.

For each repo use the manifest's ruleset object verbatim. Append the
additional_rule to rules for every repo except .github. Target only
refs/heads/main. Require PRs, prevent deletion and non-fast-forward pushes,
allow no bypass actors (including admins, teams and apps). No required
approving review, code owner review or last-pusher approval. No restriction
on feature branches or draft submission. Admins can still edit settings.
This is a residual administrative risk.

Bind the six checks by context and integration ID. [Strict status checks](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)
require bringing the PR branch up to date with main before merging. An update
changes the head and invalidates prior acceptance. The five topic workflows
test the proposed head, while Core uses the default PR merge preview.
Record both tested and proposed SHAs where different. A green head alone
does not demonstrate a green merge result. Check main again after merging.
App plus context cannot uniquely bind workflow code. Review workflow changes
and inspect actual logs and conclusions, including skipped or neutral jobs.

At intake .github had no workflow. This PR adds an advisory `governance` job
on exact HEAD. Do not require it or invent an integrity check here. Without
a required check there is no strict up-to-date check for .github. SGZ must
verify freshness manually. Any later required job needs separate review.

**SGZ alone accepts and merges.** Record the PR URL, base, full proposed HEAD,
review disposition, checks, decision and time in an owner-controlled record.
Re-read immediately before merge. Re-review on any head change, changed base
or stale checks. AI may prepare authorized PRs but may not self-approve,
merge or treat a prior GO as authorization. Scientific status, authorship
and publication require independent SGZ decisions. A GitHub principal or
comment cannot prove human intent when an assistant shares the credential.
A sole PR author cannot supply an independent approving review. Requiring
one could deadlock this process. Zero mandatory approvals leaves a technical
path for a writer to merge without SGZ. Keep this procedural risk explicit.
Do not invent a reviewer or grant bypass authority.

## Reproduction (AC04–06)

Use Python 3.11+ standard library. Live collection additionally needs an
already authenticated GitHub CLI. Inspect the collector before running.
No token is requested, logged or embedded. CI runs only offline tests.

```sh
python3 -IB governance/test_runner.py
python3 -IB governance/audit.py governance/baseline.json
# Expected exit 2. Compare stdout with governance/plan.txt.
python3 -B governance/collect.py > /tmp/cir-current.json
python3 -IB governance/audit.py /tmp/cir-current.json
```

The collector calls gh api with explicit GET and fixed github.com targets.
It reads repo metadata, main, classic protection, local rulesets and details,
parent-inclusive lists, effective main rules, pinned checks, trees and
workflow contents. No writes or production push probes. Missing fields,
unsupported conditions, unavailable endpoints or pagination beyond one
page do not establish compliance. Inspect the snapshot before sharing it.
Only reviewed normalized data belongs in Git.

The audit validates an exact seven-repo map and the v1 manifest. The only
valid missing-data representation is an explicit unknown reason. Invalid
input exits 3. Each row lists known drift even when UNKNOWN (exit 2) takes
precedence over DRIFT (1) and MATCH (0). MATCH means agreement with the
modeled snapshot only. The positive fixture models independently confirmed
absence of classic protection. The live collector never converts a 404
into that fixture. A changed main blocks comparison against stale pins.
Check runs and files refer to the registered revisions, never floating HEAD.
A fresh, separately reviewed revision set is needed after a main change,
including a merge of this PR. Keep this historical baseline immutable.
A proposed creation is conditional, never an apply command.

| AC | Checks and review evidence |
| --- | --- |
| 01 | test_baseline_and_determinism, test_changed_main, test_unavailable, test_org_unknown_even_with_match, test_hidden_bypass_is_unknown |
| 02 | test_manifest_guard, test_default, test_unprotected, test_force_delete_and_pr, test_bypass, test_missing_check, test_wrong_binding, test_strict, test_observed_run |
| 03 | test_approval_deadlock and manual review of the SGZ procedure above |
| 04 | test_missing_extra_or_renamed_repo, test_target, test_unexpected_rule, test_malformed, test_unexpected_input, test_effective_independent, test_inheritance, test_org_rule |
| 05 | test_exact_match_including_exception, test_api_round_trip, test_disabled_ruleset, test_missing_parameters and the negative controls above |
| 06 | test_runner.py rejects zero/skipped tests. See PR head checks, plan and runbook. No prior .github CI existed. |
| 07 | test_only_get_and_no_raw_error, test_pagination_not_empty and manual diff review. No apply implementation. |

The accepted collector returned `UNKNOWN / unsupported` for the recorded
active ruleset response before PILOT-FIX-001. The current fixture replay and
live read-back evidence, including digests, are documented in
[`fixture/`](../fixture/README.md). Current regression count: 56.

## Separate activation and recovery (AC06–07)

See [operational inputs and evidence](OPERATIONAL.md) for FIX-001.
The frozen revision file is for historical comparison only.

1. **Stop now.** Obtain external reviewed heads and collect fresh inventory.
   For each target require the separately reviewed technical observations
   described in OPERATIONAL.md. Keep any organization-wide UNKNOWN visible.
   SGZ must assess residual risk, examine UI settings and postpone on
   conflict. Never replace an API UNKNOWN with a human assertion.
2. After proposal review, inventory new heads and recheck all policy layers,
   allowlist, workflow identities, PR triggers and recent successful runs.
   Preserve a sanitized before-state with rule IDs, enforcement and bypass
   details in restricted owner storage. Confirm an existing authorized owner
   can access settings and recover the account independently of main writes.
   Without a recovery path, stop. Obtain explicit SGZ authorization for
   named repos, exact heads, reviewed policy digest, residual visibility
   limits and recovery scope. Evidence review alone cannot authorize this.
3. Pilot merkle-ci. Immediately before each change re-read the target and
   stop on any unexpected difference. SGZ manually creates only the reviewed
   ruleset. Record its ID. Re-read conditions, exclusions, enforcement,
   bypass actors, check identity and strictness, plus effective rules.
   Do not assume creation proves enforcement.
4. Use a safe feature-branch documentation PR. Check draft submission, the
   pending check gate and successful result. With a naturally stale branch
   confirm the update requirement, or mark that behavior unverified until
   observable. Inspect merge eligibility without bypass. No direct push,
   force push, deletion experiment or test merge. Check the next authorized
   merge and main run before further rollout.
5. On success proceed one at a time in manifest order, repeating steps 3–4.
   For .github verify PR-only behavior and the advisory check separately.
   Preserve all discrepancies. Never silently weaken protections.
6. On lockout, missing checks, bypass exposure or mismatched read-back,
   halt rollout. Under explicit recovery authority SGZ uses repository
   settings to disable only the newly recorded ruleset by ID, preserving
   unrelated rules. Restore the recorded prior enforcement state if needed.
   Invalidate all pre-change evidence. Recollect using independently
   verified current revisions and compare the prior and restored state.
   Record disabled rulesets as residual drift. Confirm feature PR operation. Report any
   re-opened protection gap. If settings are inaccessible use the existing
   organization owner recovery route or GitHub Support. No bypass, new
   credential, forced update or automatic retry. Resume only after review.

## Prospective observation notes

The intake predates implementation. ChatGPT specified and will review,
Codex implemented and tested, SGZ decides. GitHub MCP read the issue and
serves PR delivery and CI review. Shell, Git, Python, GitHub CLI 2.46.0 and
GitHub documentation supported the work. Codex CLI 0.177.3 reported session
model gpt-6.3-astra. Reasoning effort, comparable token cost and total
human time are unknown. No CIC knowledge service or Factory was involved.
The owner requested a draft only and withheld activation authority.

At 19:08:19 and 19:11:50 UTC on 2026-12-12 independent GET passes returned
identical normalized data except for time. The org 403 and seven classic
404s persisted. A preliminary check on research-core also returned the
classic 404. These are unresolved visibility limits. The plan reports both
known drift and HOLD_PROPOSE_CREATE for this combination. Missing checks,
wrong permissions or a changed main require REVIEW_ONLY. No setting was
corrected. Fixture runs progressed from 24 to 29 to 31 tests as checks
were added. No failing local suite or excluded repo observed.

Specification clarifications for review: strict freshness cannot be configured
for the PR-only exception without a check. Requiring an independent approver
would conflict with the current one-author workflow. Human-only acceptance
is procedural. Complete org visibility is unavailable through the attempted
API. None of these limits justifies a bypass. No active enforcement or
scientific result is asserted.
