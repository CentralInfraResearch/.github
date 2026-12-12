"""One fixed GitHub.com GET inventory. Emit only selected governance fields."""
import base64
import datetime
import json
import re
import subprocess
import sys

from audit import ORG, REPOS, pins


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
                             "required_reviewers"}:
            raise Unavailable("unsupported")
        return dict(type=kind, approvals=rule["parameters"]["required_approving_review_count"],
                    extra=any(v for k, v in rule["parameters"].items()
                              if k not in ("required_approving_review_count", "allowed_merge_methods")),
                    merge="merge" in array(p.get("allowed_merge_methods", ["merge"])))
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


def collect():
    revisions = pins()
    org = observe(lambda: sorted(r["id"] for r in array(
        get(f"orgs/{ORG}/rulesets?per_page=100"))))
    repos = {name: inventory(name, revisions[name]) for name in REPOS}
    return dict(version=1, org=org, repositories=repos,
                observed=datetime.datetime.now(datetime.timezone.utc).isoformat())


if __name__ == "__main__":
    json.dump(collect(), sys.stdout, indent=2, sort_keys=True)
    print()
