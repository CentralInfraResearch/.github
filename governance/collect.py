"""One fixed GitHub.com GET inventory. Emit only selected governance fields."""
import argparse
import base64
import datetime
import json
import re
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit import ORG, REPOS, audit, desired, digest, load, pins, require


def get(path):
    command = ["gh", "api", "--hostname", "github.com", "--method", "GET",
               "--include", "-H", "Accept: application/vnd.github+json", path]
    result = subprocess.run(command, capture_output=True, timeout=40)
    if result.returncode:
        code = re.search(rb"HTTP (\d{3})", result.stderr)
        raise Unavailable("HTTP_" + code[1].decode() if code else "transport")
    headers, sep, body = result.stdout.replace(b"\r\n", b"\n").partition(b"\n\n")
    if not sep or b'rel="next"' in headers.lower():
        raise Unavailable("partial")
    return json.loads(body)


class Unavailable(Exception):
    pass


def observe(read):
    try:
        return read()
    except Unavailable as exc:
        return {"unknown": str(exc)}
    except (OSError, subprocess.TimeoutExpired):
        return {"unknown": "transport"}
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return {"unknown": "response"}


def array(value):
    if not isinstance(value, list):
        raise Unavailable("response")
    return value


def metadata(repo):
    data = get(repo)
    if data["full_name"] != repo.removeprefix("repos/"):
        raise Unavailable("identity")
    return dict(default=data["default_branch"], visibility=data["visibility"],
                archived=data["archived"], admin=data["permissions"]["admin"],
                push=data["permissions"]["push"], merge=data["allow_merge_commit"])


def branch(repo):
    data = get(repo + "/branches/main")
    if data["name"] != "main":
        raise Unavailable("identity")
    return dict(sha=data["commit"]["sha"], protected=data["protected"])


def checks(repo, sha):
    data = get(f"{repo}/commits/{sha}/check-runs?filter=all&per_page=100")
    runs = array(data["check_runs"])
    if len(runs) != data["total_count"] or any(r["head_sha"] != sha for r in runs):
        raise Unavailable("partial")
    return sorted([dict(name=r["name"], app=r["app"]["id"], slug=r["app"]["slug"],
                        result=r["conclusion"] or "pending") for r in runs], key=json.dumps)


def workflows(repo, sha):
    tree = get(f"{repo}/git/trees/{sha}?recursive=1")
    if tree["truncated"] is not False:
        raise Unavailable("partial")
    paths = sorted(item["path"] for item in array(tree["tree"])
                   if re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml", item["path"]))
    if len(paths) != sum(item["path"].startswith(".github/workflows/") and
                         item["path"].endswith((".yaml", ".yml")) for item in tree["tree"]):
        raise Unavailable("response")
    result = {}
    for path in paths:
        data = get(f"{repo}/contents/{path}?ref={sha}")
        text = base64.b64decode(data["content"]).decode()
        result[path] = bool(re.search(r"^  integrity:\s*$", text, re.M))
    return result


def rulesets(repo, inherited):
    path = repo + "/rulesets?per_page=100&includes_parents=" + str(inherited).lower()
    rows = array(get(path))
    if inherited:
        return sorted(row["id"] for row in rows if row["source_type"] != "Repository")
    result = []
    for row in rows:
        number = row["id"]
        if type(number) is not int or row["source_type"] != "Repository":
            raise Unavailable("identity")
        data = get(f"{repo}/rulesets/{number}?includes_parents=false")
        if data["id"] != number or data["source"] != repo.removeprefix("repos/"):
            raise Unavailable("identity")
        if "bypass_actors" not in data:
            raise Unavailable("bypass")
        if set(data["conditions"]) != {"ref_name"}:
            raise Unavailable("unsupported")
        ref = data["conditions"]["ref_name"]
        if set(ref) != {"include", "exclude"}:
            raise Unavailable("unsupported")
        rules = array(data["rules"])
        result.append(dict(id=number, name=data["name"], target=data["target"],
                           enforcement=data["enforcement"], include=sorted(array(ref["include"])),
                           exclude=sorted(array(ref["exclude"])), bypass=len(array(data["bypass_actors"])),
                           rules=sorted([normalize(r) for r in rules], key=lambda r: r["type"])))
    return sorted(result, key=lambda x: x["id"])


def normalize(rule):
    kind = rule["type"]
    if kind == "pull_request":
        p = rule["parameters"]
        flags = {"dismiss_stale_reviews_on_push", "require_code_owner_review",
                 "require_last_push_approval", "required_review_thread_resolution"}
        if not flags <= p.keys() or any(type(p[k]) is not bool for k in flags):
            raise Unavailable("response")
        if set(p) - flags - {"required_approving_review_count", "allowed_merge_methods",
                             "required_reviewers", "dismissal_restriction",
                             "require_extra_approval_for_unattributed_changes"}:
            raise Unavailable("unsupported")
        methods = array(p["allowed_merge_methods"])
        if (not methods or any(m not in ("merge", "squash", "rebase") for m in methods)
                or len(set(methods)) != len(methods)):
            raise Unavailable("response")
        count = p["required_approving_review_count"]
        if type(count) is not int or count < 0:
            raise Unavailable("response")
        # No team-review requirements are modeled. Never flatten malformed
        # or unmodeled records into a compliant empty set.
        reviewers = array(p["required_reviewers"]) if "required_reviewers" in p else []
        if reviewers:
            raise Unavailable("unsupported")
        # These fields are present in current GitHub ruleset responses. Keep
        # configuration separate from effective behavior: extra approval is
        # inert at zero required approvals but must remain observable.
        if "dismissal_restriction" not in p or \
                "require_extra_approval_for_unattributed_changes" not in p:
            raise Unavailable("unsupported")
        dismissal = p["dismissal_restriction"]
        if not isinstance(dismissal, dict) or set(dismissal) != {"enabled", "allowed_actors"}:
            raise Unavailable("response")
        if type(dismissal["enabled"]) is not bool:
            raise Unavailable("response")
        actors = array(dismissal["allowed_actors"])
        if any(type(actor) is not dict or set(actor) != {"id", "type"} or
               type(actor["id"]) is not int or actor["id"] <= 0 or
               actor["type"] not in ("User", "Team", "IntegrationInstallation", "RepositoryRole")
               for actor in actors):
            raise Unavailable("response")
        extra_present = True
        extra_configured = p["require_extra_approval_for_unattributed_changes"]
        if type(extra_configured) is not bool:
            raise Unavailable("response")
        return dict(type=kind, approvals=count, extra=any(p[k] for k in flags),
                    merge="merge" in methods,
                    dismissal_restriction=dict(present="dismissal_restriction" in p,
                                               enabled=dismissal["enabled"],
                                               allowed_actors=actors,
                                               effect="active" if dismissal["enabled"] else "inactive"),
                    extra_approval=dict(present=extra_present, configured=extra_configured,
                                        effect=("inactive" if count == 0 else
                                                "contextual" if extra_configured else "inactive"),
                                        condition=("copilot_without_human_collaborator"
                                                   if count > 0 and extra_configured else None)))
    if kind == "required_status_checks":
        p = rule["parameters"]
        if set(p) - {"required_status_checks", "strict_required_status_checks_policy",
                     "do_not_enforce_on_create"} or p.get("do_not_enforce_on_create", False) is not False:
            raise Unavailable("unsupported")
        return dict(type=kind, strict=p["strict_required_status_checks_policy"],
                    checks=sorted([dict(context=c["context"], app=c.get("integration_id"))
                                   for c in array(p["required_status_checks"])], key=json.dumps))
    return {"type": kind}


def effective(repo):
    rows = array(get(repo + "/rules/branches/main?per_page=100"))
    return sorted([dict(id=r["ruleset_id"], source=r["ruleset_source_type"],
                        rule=normalize(r)) for r in rows], key=json.dumps)


def inventory(name, sha):
    repo = f"repos/{ORG}/{name}"
    return {key: observe(fn) for key, fn in [
        ("repo", lambda: metadata(repo)), ("main", lambda: branch(repo)),
        ("classic", lambda: classic(repo)),
        ("local", lambda: rulesets(repo, False)),
        ("inherited", lambda: rulesets(repo, True)),
        ("effective", lambda: effective(repo)),
        ("checks", lambda: checks(repo, sha)), ("workflows", lambda: workflows(repo, sha)),
    ]}


def classic(repo):
    data = get(repo + "/branches/main/protection")
    return dict(present=True, admins=data["enforce_admins"]["enabled"])


def collect(revisions_path=None):
    revisions = pins(revisions_path)
    org = observe(lambda: sorted(r["id"] for r in array(
        get(f"orgs/{ORG}/rulesets?per_page=100"))))
    repos = {name: inventory(name, revisions[name]) for name in REPOS}
    snapshot = dict(version=1, org=org, repositories=repos, observed=now())
    if revisions_path is not None:
        snapshot["operational_pins_sha256"] = digest(revisions)
    return snapshot


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def corroborate(snapshot, revisions_path, name):
    """Independent, bounded second read. No owner record is generated."""
    require(revisions_path is not None and name in REPOS, "operational scope")
    audit(snapshot, revisions_path)
    repo = f"repos/{ORG}/{name}"
    branches = array(get(repo + "/branches?protected=false&per_page=100"))
    main = [b for b in branches if b["name"] == "main"]
    require(len(main) == 1, "main not uniquely observed in unprotected list")
    observed = main[0]
    return dict(version=1, repository=ORG + "/" + name,
                snapshot_sha256=digest(snapshot), policy_sha256=digest(desired()),
                unprotected=dict(name=observed["name"], protected=observed["protected"],
                                 sha=observed["commit"]["sha"]),
                local=rulesets(repo, False), inherited=rulesets(repo, True),
                effective=effective(repo), observed=now())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revisions")
    parser.add_argument("--corroborate", choices=REPOS)
    parser.add_argument("--snapshot")
    args = parser.parse_args()
    try:
        if args.corroborate or args.snapshot:
            require(args.snapshot and args.corroborate and args.revisions,
                    "corroboration requires snapshot, repo and external revisions")
            result = corroborate(load(args.snapshot), args.revisions, args.corroborate)
        else:
            result = collect(args.revisions)
    except (Unavailable, ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired):
        parser.exit(3, "Incomplete or invalid collection. No usable evidence.\n")
    json.dump(result, sys.stdout, indent=2, sort_keys=True)
    print()
