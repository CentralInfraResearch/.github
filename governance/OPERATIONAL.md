# CASE-003-FIX-001 — operational read-back

**No activation or approval.** This is an offline decision aid for the
preconditions of one proposed creation. It cannot authorize a change,
prove a human identity or establish server-side enforcement.

## F001 · Independent revisions

At fe545b7 the collector and comparator always read revisions.json from
the audited tree. Changing the tree to name its new commit changes the tree
again. In the original audit, substituting fe545b7 for the observed .github
main yielded main:revision-changed. This substitution simulated advancement,
not an actual merge.

Keep revisions.json, baseline.json and plan.txt as the historical record.
Commands without --revisions use historical pins. For operations, SGZ reviews
a separate file outside the checkout with exactly the same seven keys and
lowercase full SHA values as revisions.json. Obtain the expected heads from
accepted merge records independently of the inventory. Archive the reviewed
map and its digest outside this repository. Do not copy observed revisions
back as expectations. A later .github merge only requires a new external map.

With --revisions both the collector and comparator use this map. Checks and
workflow files are looked up at those commits. The operational snapshot
carries the map's canonical SHA-256. A changed map, mixing historical and
operational formats, invalid SHA or missing repository is invalid input.
A different live head is UNKNOWN and blocks readiness. No review of the
map or authorship is inferred from its hash.

## F002 · Evidence for one repository

At fe545b7 the only inputs were inventory and policy. Two identical snapshots
with different out-of-band observations necessarily produced identical
decisions. A 403 and a 404 remained unresolved even for a single target.

The new second read has a narrower question: does the selected main at
this exact SHA show up as unprotected, with no competing ruleset observed?
It does **not** answer whether an organization has any inactive rules or
which actors can administer them. It cannot remove a 403 or 404.

1. In a private directory outside the clone, use an independently reviewed
   map. Run the following from the repository root. Replace the illustrative
   path and select only one allowlisted target at a time.

```sh
set -eu
umask 077
D=/path/to/private/review
R=merkle-ci
python3 -IB governance/collect.py --revisions "$D/heads.json" > "$D/snapshot.json"
python3 -IB governance/collect.py --revisions "$D/heads.json" \
  --snapshot "$D/snapshot.json" --corroborate "$R" > "$D/observation.json"
```

2. Check the [filtered branch listing](https://docs.github.com/en/rest/branches/branches#list-branches)
   against the evidence. GET branches?protected=false must return a unique
   main entry, protected false and the exact expected SHA. An empty list
   proves nothing. This separate endpoint is an alternative technical
   observation, not an independent provider. GET rulesets with and without
   parents and GET rules/branches/main must corroborate the absence of local,
   inherited and effective rules. The latter covers active parent rules
   [regardless of level](https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch).
   Pagination, failed reads or conflicting observations cannot qualify.
   No UI statement or arbitrary file digest substitutes for these fields.
3. SGZ must independently check the source observations against authenticated
   GitHub views, verify the scope, inspect contradictions and retain the
   supporting records privately. Compute the digest of the reviewed
   observation using the same canonical JSON representation as the audit:

```sh
python3 -IB - "$D/observation.json" <<'PY'
import sys
sys.path.insert(0, "governance")
from audit import digest, load
print(digest(load(sys.argv[1])))
PY
```

4. Only SGZ records the evidence review outside the checkout. Required
   review.json fields are reviewer (SGZ), purpose (verify-observation),
   reviewed_at (timezone-aware ISO timestamp) and evidence_sha256 (the
   computed digest). The observation binds the repo, entire snapshot,
   manifest and time. The snapshot binds the revision map. Treat these
   files as trusted only through owner custody and independent inspection.
   JSON plus hashes provide consistency, not signatures. A party controlling
   all inputs can fabricate them. No automated approval or UI evidence
   interpretation exists. If provenance is unclear, stop.

```sh
python3 -IB governance/audit.py "$D/snapshot.json" --revisions "$D/heads.json" \
  --evidence "$D/observation.json" --review "$D/review.json" \
  --as-of "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

5. The inventory output and exit code remain unchanged, including exit 2
   for UNKNOWN. Missing or invalid input exits 3. Only a clean creation
   candidate can get EVIDENCE_READY_FOR_REVIEW. The sole tolerated gaps are
   org:HTTP_403 and classic:HTTP_404. Any other missing input, revision
   change, observed protection, missing required check, extra rule or
   precondition drift blocks this result. The second read must follow the
   snapshot and precede the evidence review. A conservative one-hour
   window from snapshot completion to explicit evaluation time is a local
   proposal, not a GitHub guarantee. Use current UTC operationally. A fixed
   historical time is only for replay. Re-read immediately before action.

This result concerns the selected repo only. It never unblocks the other
six. It is not a grant to activate. SGZ must assess outstanding org-wide
visibility risk separately. Conflicts, unverifiable custody or recovery
access, missing authorization or stale evidence mean HOLD. After a change,
use the normal inventory for read-back. The pre-creation test deliberately
cannot qualify an already protected branch.

## F003 · Strict API projection

Source contract: [GitHub REST rules, pull_request parameters](https://docs.github.com/en/rest/repos/rules#create-a-repository-ruleset)
and [branch rule responses](https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch).
The synthetic PARAMETERS in tests/test_fix.py is independent of the manifest.
The API lists merge, squash and rebase. The policy now names all three
explicitly without enabling any repository merge method. The comparator
requires the merge option specifically. It does not assert exact equality
of optional squash/rebase choices. A missing, empty, mixed-type, repeated
or unknown method list cannot establish that merge is enabled.

A supplied required_reviewers must be an array. Nonempty team/path
requirements are outside this model and yield UNKNOWN even when valid.
Omission makes no assertion about team identities. A null value cannot
stand for an empty list. At fe545b7, missing methods, ["merge", 42] and
null reviewers each produced merge=true and extra=false. The new collector
reports response unknowns instead. No live rule was created to test this.

## PILOT-FIX-001 · Live pull-request parameter projection

The recorded response for active ruleset `29379720` is in
[`fixture/`](../fixture/README.md), with SHA-256 files and a separately recorded
pre-fix result. Running the accepted `07be4c1` collector against that response
returned `UNKNOWN / unsupported`. The patched collector was also run against a
fresh read-only GET of the same active ruleset. It preserves parameter presence
and configuration separately from semantic effect:

- Disabled `dismissal_restriction` is represented as present, disabled, and
  inactive. Enabled restrictions remain represented as active, including the
  allowed actor list.
- `require_extra_approval_for_unattributed_changes=true` remains recorded. It
  is inactive when required approvals are zero; with a positive count, it is
  contextual to Copilot opening a PR without a human collaborator, per the
  [GitHub REST contract](https://docs.github.com/en/rest/repos/rules).
- Missing fields, malformed values, and unrecognized parameter names remain
  UNKNOWN. In particular, absent fields are not treated as disabled defaults.

The live ruleset was not changed. This projection establishes only the
repository-level ruleset response and does not resolve organization inventory
UNKNOWNs.

## Regression trace

- F001: test_self_pin_and_replay_separation, test_wrong_pins,
  test_collect_uses_reviewed_pin.
- F002: test_raw_unknown_preserved, test_no_owner_override, test_tampering,
  test_changed_policy_or_snapshot, test_stale, test_conflicting_rules,
  test_other_unknowns_block, test_empty_branch_list_never_proves_absence,
  test_operational_cli.
- F003: test_explicit_control, test_missing_methods, test_bad_methods,
  test_null_reviewers, test_unmodeled_reviewers, test_effective_missing_methods.

ChatGPT reported F001–F003 on review. Codex reproduced them at fe545b7.
The original 31 tests passed after normalization changes. The first expanded
run failed one of 49 tests because isolated Python could not import the
readiness module. Explicit script-directory resolution fixed the CLI.
The next run passed all 49. At that time, no operational review or settings
change followed.

## CIR-GOV-PILOT-F001 · Ruleset parameter projection

The active merkle-ci ruleset returned `dismissal_restriction` and
`require_extra_approval_for_unattributed_changes`, neither of which the
accepted collector at `07be4c1` modeled. The saved response reproduced
`UNKNOWN / unsupported` before the correction. The corrected collector
preserves each parameter's presence and configured value, and computes its
effect separately. Regression controls cover absent and malformed fields,
unknown parameters, enabled dismissal restriction, and zero/nonzero approval
counts. The live ruleset was read again with GET only and its ID, active state,
and normalized parameters matched the saved result. Organization inventory
remains UNKNOWN. The live ruleset and other repositories were not modified.

A GET-only rehearsal on 2026-12-12 used an external copy of the intake
pins for testing, without representing them as newly approved. The seven
inventory results reproduced plan.txt with exit 2. At 19:24:13 UTC the
filtered branch list returned merkle-ci main at
`5c79af3a6c1d7141efcd91c872279240a2ed1ce4` with protected=false and the
second local, inherited and effective reads returned empty lists.
No live SGZ review file was created. Only synthetic tests exercised the
positive review path. The historical snapshot and plan remain unchanged.
