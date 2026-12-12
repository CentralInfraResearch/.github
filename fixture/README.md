# Ruleset API evidence

`ruleset-response.json` is the recorded positive GitHub REST response for
`GET /repos/CentralInfraResearch/merkle-ci/rulesets/29379720` taken during the
pilot review. The SHA-256 of the exact file bytes is recorded in
`ruleset-response.sha256`; no JSON canonicalization is applied. The original accepted collector at
`07be4c1ad07ae56e7b1167037477f997836e13f1` was run against this response before
implementation changes and returned `UNKNOWN / unsupported`, recorded in
`original-result.json`.

The later read-only response is in `live-readback.json`; its SHA-256 and the
patched collector projection are recorded in `live-result.json`. Reproduce the
current normalization and verify the response digest with:

```sh
cd fixture && sha256sum -c ruleset-response.sha256 && sha256sum -c live-readback.sha256
cd ..
python3 -c 'import json,sys; sys.path.insert(0,"governance"); import collect; d=json.load(open("fixture/live-readback.json")); print(json.dumps(sorted([collect.normalize(r) for r in d["rules"]],key=lambda r:r["type"]),sort_keys=True,indent=2))'
```

GitHub documents `require_extra_approval_for_unattributed_changes` as requiring
one additional approval only when a non-zero approval count is required, and
documents the dismissal restriction's `enabled` flag and allowed actor
identifiers/types in the [REST rules contract](https://docs.github.com/en/rest/repos/rules).
The fixture remains evidence of the observed platform response; it does not
authenticate its source or establish organization-wide completeness.

## Full operational replay

[`operational/`](operational/README.md) contains the seven-repository
GET-only snapshot, external revision map as provenance, deterministic audit
output and file digests. The offline test copies the revision map outside the
checkout before invoking the audit, as required by the operational-input
boundary.
