"""Scope a secondary observation to one proposed ruleset creation."""
import datetime

from audit import ORG, REPOS, audit, desired, digest, require, shape

WINDOW = datetime.timedelta(hours=1)


def timestamp(value):
    shape(value, str, "timestamp")
    instant = datetime.datetime.fromisoformat(value)
    require(instant.tzinfo is not None, "timezone")
    return instant


def assess(snapshot, revisions_path, evidence, review, as_of):
    """Report a bounded precondition result. Never modify the inventory."""
    require(revisions_path is not None, "external revisions")
    report = audit(snapshot, revisions_path)
    require(type(evidence) is dict and set(evidence) == {
        "version", "repository", "snapshot_sha256", "policy_sha256", "observed",
        "unprotected", "local", "inherited", "effective"}, "evidence fields")
    require(type(evidence["version"]) is int and evidence["version"] == 1, "evidence version")
    repo = evidence["repository"]
    require(isinstance(repo, str) and repo in {ORG + "/" + r for r in REPOS}, "repository")
    name = repo.split("/")[1]
    require(evidence["snapshot_sha256"] == digest(snapshot), "snapshot binding")
    require(evidence["policy_sha256"] == digest(desired()), "manifest binding")
    shape(review, dict(reviewer=str, reviewed_at=str, evidence_sha256=str,
                       purpose=str), "evidence review")
    require(review["reviewer"] == "SGZ" and review["purpose"] == "verify-observation",
            "review scope")
    require(review["evidence_sha256"] == digest(evidence), "evidence binding")
    start = timestamp(snapshot["observed"])
    end = timestamp(as_of)
    require(start <= timestamp(evidence["observed"]) <= timestamp(review["reviewed_at"]) <= end,
            "observation chronology")
    if end - start > WINDOW:
        return name, "HOLD_STALE"
    result = report[name]
    if result["plan"] not in ("HOLD_PROPOSE_CREATE", "PROPOSE_CREATE_AFTER_REVIEW"):
        return name, "HOLD_INVENTORY"
    # A positive main row in GitHub's protected=false list is required.
    # No absence inference from an empty response, 403 or 404.
    row = snapshot["repositories"][name]
    branch = evidence["unprotected"]
    shape(branch, dict(name=str, sha=str, protected=bool), "unprotected branch")
    if branch != dict(name="main", sha=row["main"]["sha"], protected=False):
        return name, "HOLD_BRANCH"
    for field in ("local", "inherited", "effective"):
        if evidence[field] != [] or row[field] != []:
            return name, "HOLD_RULES"
    return name, "EVIDENCE_READY_FOR_REVIEW"
