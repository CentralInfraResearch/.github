# Operational inventory replay

The files in this directory record one read-only inventory of all seven
CentralInfraResearch repositories, collected at `2026-12-12T22:33:15.960027Z`
with the corrected collector. `revisions.json` contains the exact main refs
used for the run, independently read from GitHub after the accepted merges.
It is a provenance record, not a new SGZ approval or an authorization to
change settings. `snapshot.json` is the normalized collector output.
`audit.txt` is the complete deterministic result. `sha256.json` records raw
file-byte SHA-256 digests for all three artifacts.

Replay the audit offline from the repository root:

```sh
python3 -c 'import json,pathlib,tempfile,sys; sys.path.insert(0,"governance"); import audit; d=pathlib.Path("fixture/operational"); s=audit.load(d/"snapshot.json"); t=tempfile.TemporaryDirectory(); p=pathlib.Path(t.name)/"revisions.json"; p.write_bytes((d/"revisions.json").read_bytes()); r=audit.audit(s,p); out=audit.render(r)+"\n"; expected=(d/"audit.txt").read_text(); assert out==expected; print(out); print("merkle-ci:",r["merkle-ci"])'
```

Expected for merkle-ci: `protected=true`; one local `cir-main-v1` ruleset;
four effective rules, all normalized; no configuration drift; remaining
unknowns `classic:HTTP_404` and `org:HTTP_403`; inventory status `UNKNOWN`.
The other six repositories remain unprotected and show policy drift, as
expected before rollout. The full audit also preserves their unknowns.

The snapshot records read-time state only. It does not prove complete
organization visibility, authenticate API response custody, or authorize any
settings change. Recollect before relying on it for a later operational
decision.
