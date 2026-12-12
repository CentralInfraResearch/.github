"""Compare a strict, versioned governance snapshot without writing settings."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ORG = "CentralInfraResearch"
REPOS = ("research-core", "merkle-ci", "semantic-primitives", "semantic-state",
         "verifiable-state-transitions", "agentic-engineering", ".github")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate key")
    return dict(pairs)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=lambda _: require(False, "nonfinite"))


def external(path):
    resolved = Path(path).resolve(strict=True)
    require(not resolved.is_relative_to(HERE.parent) and resolved.is_file(),
            "operational inputs must be outside the governance checkout")
    return resolved


def pins(path=None):
    data = load(external(path) if path is not None else HERE / "revisions.json")
    require(type(data) is dict and set(data) == set(REPOS), "revision allowlist")
    for sha in data.values():
        require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha), "revision")
    return data


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def desired():
    data = load(HERE / "desired.json")
    # Explicit safety invariants. Manifest edits must be reviewed with this contract.
    policy = {
        "version": 1, "organization": ORG, "order": [*REPOS[1:-1], REPOS[0], ".github"],
        "ruleset": {
            "name": "cir-main-v1", "target": "branch", "enforcement": "active",
            "bypass_actors": [],
            "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
            "rules": [{"type": "deletion"}, {"type": "non_fast_forward"},
                      {"type": "pull_request", "parameters": {
                          "required_approving_review_count": 0,
                          "allowed_merge_methods": ["merge", "squash", "rebase"],
                          "dismiss_stale_reviews_on_push": False,
                          "require_code_owner_review": False,
                          "require_last_push_approval": False,
                          "required_review_thread_resolution": False,
                          "dismissal_restriction": {"enabled": False, "allowed_actors": []},
                          "require_extra_approval_for_unattributed_changes": True}}]},
        "append_except": ".github",
        "additional_rule": {"type": "required_status_checks", "parameters": {
            "strict_required_status_checks_policy": True,
            "required_status_checks": [{"context": "integrity", "integration_id": 15368}]}}}
    require(canonical(data) == canonical(policy), "unsafe or unsupported manifest")
    return data


def shape(value, spec, path):
    if isinstance(spec, dict):
        require(type(value) is dict and value.keys() == spec.keys(), path)
        for key in spec:
            shape(value[key], spec[key], path + "." + key)
    elif isinstance(spec, list):
        require(type(value) is list, path)
        for entry in value:
            shape(entry, spec[0], path)
    elif isinstance(spec, type):
        require(type(value) is spec, path)
        if spec is int:
            require(value >= 0, path)
        if spec is str:
            require(bool(value) and value.isprintable(), path)
    else:
        spec(value, path)


def rule(value, path):
    require(type(value) is dict and type(value.get("type")) is str, path)
    fields = {
        "pull_request": dict(approvals=int, extra=bool, merge=bool,
                             dismissal_restriction=dismissal_projection,
                             extra_approval=extra_approval_projection),
        "required_status_checks": dict(strict=bool, checks=[dict(context=str, app=app_id)])}
    shape(value, dict(type=str, **fields.get(value["type"], {})), path)


def dismissal_projection(value, path):
    shape(value, dict(present=bool, enabled=bool, allowed_actors=list, effect=str), path)
    require(value["present"], path)
    require(value["effect"] == ("active" if value["enabled"] else "inactive"), path)
    require(all(type(actor) is dict and actor.keys() == {"id", "type"} and
                type(actor["id"]) is int and actor["id"] > 0 and
                actor["type"] in ("User", "Team", "IntegrationInstallation", "RepositoryRole")
                for actor in value["allowed_actors"]), path)


def extra_approval_projection(value, path):
    require(type(value) is dict and value.keys() ==
            {"present", "configured", "effect", "condition"}, path)
    for key in ("present", "configured"):
        require(type(value[key]) is bool, path)
    require(type(value["effect"]) is str, path)
    require(value["condition"] is None or type(value["condition"]) is str, path)
    require(value["present"], path)
    require(value["effect"] in ("inactive", "contextual"), path)
    require(value["condition"] == ("copilot_without_human_collaborator"
                                    if value["effect"] == "contextual" else None), path)
    require(value["effect"] != "contextual" or value["configured"], path)


def app_id(value, path):
    require(value is None or type(value) is int and value > 0, path)


def workflow(value, path):
    require(type(value) is dict, path)
    for name, flag in value.items():
        require(re.fullmatch(r"\.github/workflows/[\w.-]+\.ya?ml", name)
                and type(flag) is bool, path)


FIELDS = {
    "repo": dict(default=str, visibility=str, archived=bool, admin=bool, push=bool, merge=bool),
    "main": dict(sha=str, protected=bool),
    "classic": dict(present=bool, admins=bool),
    "local": [dict(id=int, name=str, target=str, enforcement=str, include=[str],
                   exclude=[str], bypass=int, rules=[rule])],
    "inherited": [int],
    "effective": [dict(id=int, source=str, rule=rule)],
    "checks": [dict(name=str, app=int, slug=str, result=str)],
    "workflows": workflow,
}


def unknown(value, spec, path):
    if type(value) is dict and set(value) == {"unknown"}:
        reason = value["unknown"]
        require(type(reason) is str and re.fullmatch(
            r"HTTP_[45][0-9]{2}|partial|transport|identity|response|bypass|unsupported", reason), path)
        return path + ":" + reason
    shape(value, spec, path)
    return None


def compare(name, row, sha, org_issue, policy):
    require(type(row) is dict and row.keys() == FIELDS.keys(), "snapshot fields")
    gaps = [org_issue] if org_issue else []
    drift = []

    def expect(ok, reason):
        if not ok:
            drift.append(reason)

    known = {}
    for key, spec in FIELDS.items():
        gap = unknown(row[key], spec, key)
        if gap:
            gaps.append(gap)
        else:
            known[key] = row[key]
    if "repo" in known:
        for key, target in dict(default="main", visibility="public", archived=False,
                                admin=True, push=True, merge=True).items():
            expect(known["repo"][key] == target, "repo." + key)
    if "checks" in known:
        require(all(c["app"] > 0 for c in known["checks"]), "check app id")
    if "main" in known:
        actual = known["main"]["sha"]
        require(re.fullmatch("[0-9a-f]{40}", actual), "main SHA")
        if actual != sha:
            gaps.append("main:revision-changed")
        expect(known["main"]["protected"], "unprotected")
    if "classic" in known:
        require(known["classic"]["present"] or not known["classic"]["admins"], "classic")
        expect(not known["classic"]["present"], "classic:review-existing")
        if known["classic"]["present"] and not known["classic"]["admins"]:
            drift.append("classic:admin-bypass")
    if "inherited" in known:
        require(all(i > 0 for i in known["inherited"]), "inherited id")
        expect(not known["inherited"], "inherited:review-existing")

    strict = name != policy["append_except"]
    checks = [dict(context="integrity", app=15368)]
    if strict:
        if "checks" in known:
            matches = [c for c in known["checks"] if c["name"] == "integrity"]
            expect(matches == [dict(name="integrity", app=15368, slug="github-actions",
                                    result="success")], "integrity-run:missing-ambiguous-or-wrong")
        if "workflows" in known:
            expect(sum(known["workflows"].values()) == 1, "integrity-workflow")

    def compare_rules(rules, prefix):
        def test(condition, reason):
            expect(condition, prefix + ":" + reason)

        kinds = [r["type"] for r in rules]
        test(len(kinds) == len(set(kinds)), "duplicate")
        test("deletion" in kinds, "deletion")
        test("non_fast_forward" in kinds, "force-push")
        test("pull_request" in kinds, "PR")
        test(("required_status_checks" in kinds) == strict, "required-check")
        for r in rules:
            if r["type"] == "pull_request":
                dismissal = r["dismissal_restriction"]
                extra_approval = r["extra_approval"]
                test(r["approvals"] == 0 and not r["extra"] and r["merge"] and
                     dismissal["effect"] == "inactive" and
                     extra_approval["effect"] == "inactive", "PR-settings")
            elif r["type"] == "required_status_checks":
                test(r["strict"], "strict")
                test(r["checks"] == checks, "context-or-app")
            elif r["type"] not in ("deletion", "non_fast_forward"):
                test(False, "unexpected-rule")

    if "local" in known:
        local = known["local"]
        expect(len(local) == 1, "local:missing-or-extra")
        for rs in local:
            require(rs["enforcement"] in ("active", "disabled", "evaluate"), "enforcement")
            require(rs["id"] > 0, "local id")
            expect(rs["name"] == policy["ruleset"]["name"], "local:name")
            expect(rs["target"] == "branch" and rs["include"] == ["refs/heads/main"]
                   and not rs["exclude"], "local:target")
            expect(rs["enforcement"] == "active", "local:enforcement")
            expect(rs["bypass"] == 0, "local:bypass")
            compare_rules(rs["rules"], "local")
    if "effective" in known:
        active = known["effective"]
        if "local" in known:
            ids = {rs["id"] for rs in known["local"]}
            expect(all(r["source"] == "Repository" and r["id"] in ids for r in active),
                   "effective:other-source")
        compare_rules([r["rule"] for r in active], "effective")

        require(all(r["id"] > 0 for r in active), "effective id")
    status = "UNKNOWN" if gaps else "DRIFT" if drift else "MATCH"
    action = "NONE"
    if gaps or drift:
        action = "REVIEW_ONLY"
        missing = {"unprotected", "local:missing-or-extra", "effective:PR",
                   "effective:deletion", "effective:force-push"}
        if strict:
            missing.add("effective:required-check")
        if (set(drift) == missing and known.get("local") == []
                and known.get("inherited") == [] and known.get("effective") == []
                and not (set(gaps) - {"classic:HTTP_404", "org:HTTP_403"})):
            action = "HOLD_PROPOSE_CREATE" if gaps else "PROPOSE_CREATE_AFTER_REVIEW"
    return dict(status=status, drift=sorted(set(drift)), unknown=sorted(gaps), plan=action)


def digest(data):
    return hashlib.sha256(canonical(data).encode()).hexdigest()


def audit(snapshot, revisions_path=None):
    config, revisions = desired(), pins(revisions_path)
    keys = {"version", "observed", "org", "repositories"}
    if revisions_path is not None:
        keys.add("operational_pins_sha256")
    require(type(snapshot) is dict and set(snapshot) == keys, "snapshot keys")
    if revisions_path is not None:
        require(snapshot["operational_pins_sha256"] == digest(revisions), "revision binding")
    require(type(snapshot["version"]) is int and snapshot["version"] == 1, "version")
    shape(snapshot["observed"], str, "observed")
    require(datetime.datetime.fromisoformat(snapshot["observed"]).tzinfo is not None, "timezone")
    org_issue = unknown(snapshot["org"], [int], "org")
    if not org_issue:
        require(all(i > 0 for i in snapshot["org"]), "org id")
    repos = snapshot["repositories"]
    require(type(repos) is dict and set(repos) == set(REPOS), "repository allowlist")
    return {n: compare(n, repos[n], revisions[n], org_issue, config) for n in config["order"]}


def render(report):
    lines = []
    for name, row in report.items():
        lines.append(f'{name} {row["status"]} {row["plan"]}')
        for field in ("drift", "unknown"):
            if row[field]:
                lines.append(f'  {field}: {", ".join(row[field])}')
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--revisions", type=Path, help="reviewed external main SHA map")
    parser.add_argument("--evidence", type=Path, help="independent read-back for one repo")
    parser.add_argument("--review", type=Path, help="external SGZ evidence review record")
    parser.add_argument("--as-of", help="explicit timezone-aware evaluation time")
    try:
        args = parser.parse_args()
        snapshot = load(args.snapshot)
        report = audit(snapshot, args.revisions)
        if args.evidence or args.review or args.as_of is not None:
            require(args.revisions and args.evidence and args.review and args.as_of,
                    "operational revisions, evidence, review and as-of required together")
            evidence = load(external(args.evidence))
            review = load(external(args.review))
            sys.path.insert(0, str(HERE))
            from readiness import assess
            name, result = assess(snapshot, args.revisions, evidence, review, args.as_of)
            print(f"{name} repository preconditions: {result} (no authorization)")
    except (ValueError, OSError) as exc:
        parser.exit(3, f"Invalid inventory or manifest: {exc}\n")
    print(render(report))
    return max({"MATCH": 0, "DRIFT": 1, "UNKNOWN": 2}[r["status"]] for r in report.values())


if __name__ == "__main__":
    raise SystemExit(main())
