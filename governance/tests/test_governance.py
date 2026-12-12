import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit
import collect

BASE = audit.HERE / "baseline.json"
TOPIC = "merkle-ci"


def fixture():
    # Synthetic normalized read-back. The live snapshot remains untouched.
    data = audit.load(BASE)
    data["org"] = []
    for name, row in data["repositories"].items():
        row["classic"] = dict(present=False, admins=False)
        row["main"]["protected"] = True
        rules = [dict(type="deletion"), dict(type="non_fast_forward"),
                 dict(type="pull_request", approvals=0, extra=False, merge=True,
                      dismissal_restriction=dict(present=True, enabled=False,
                                                 allowed_actors=[], effect="inactive"),
                      extra_approval=dict(present=True, configured=True,
                                          effect="inactive", condition=None))]
        if name != ".github":
            rules.append(dict(type="required_status_checks", strict=True,
                              checks=[dict(context="integrity", app=15368)]))
        row["local"] = [dict(id=11, name="cir-main-v1", target="branch",
                             enforcement="active", bypass=0, include=["refs/heads/main"],
                             exclude=[], rules=rules)]
        row["effective"] = [dict(id=11, source="Repository", rule=copy.deepcopy(r))
                            for r in rules]
    return data


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture()
        self.row = self.data["repositories"][TOPIC]
        self.local = self.row["local"][0]

    def drift(self, reason):
        result = audit.audit(self.data)[TOPIC]
        self.assertEqual(result["status"], "DRIFT")
        self.assertEqual(result["drift"], [reason])

    def test_exact_match_including_exception(self):
        result = audit.audit(self.data)
        self.assertEqual(len(result), 7)
        for row in result.values():
            self.assertEqual(row, dict(status="MATCH", unknown=[], drift=[], plan="NONE"))

    def test_missing_extra_or_renamed_repo(self):
        repos = self.data["repositories"]
        row = repos.pop(TOPIC)
        with self.assertRaisesRegex(ValueError, "allowlist"):
            audit.audit(self.data)
        repos["other"] = row
        with self.assertRaisesRegex(ValueError, "allowlist"):
            audit.audit(self.data)
        repos[TOPIC] = row
        with self.assertRaisesRegex(ValueError, "allowlist"):
            audit.audit(self.data)

    def test_default(self):
        self.row["repo"]["default"] = "trunk"
        self.drift("repo.default")

    def test_unprotected(self):
        self.row["main"]["protected"] = False
        self.drift("unprotected")

    def test_missing_check(self):
        self.local["rules"].pop()
        self.drift("local:required-check")

    def test_wrong_binding(self):
        check = self.local["rules"][-1]["checks"][0]
        for app in (None, 42):
            check["app"] = app
            self.drift("local:context-or-app")
        check.update(app=15368, context="other")
        self.drift("local:context-or-app")

    def test_observed_run(self):
        for runs in ([], self.row["checks"] * 2, [dict(self.row["checks"][0], app=99)],
                     [dict(self.row["checks"][0], result="failure")]):
            self.row["checks"] = runs
            self.drift("integrity-run:missing-ambiguous-or-wrong")

    def test_strict(self):
        self.local["rules"][-1]["strict"] = False
        self.drift("local:strict")

    def test_force_delete_and_pr(self):
        for index, reason in enumerate(("deletion", "force-push", "PR")):
            removed = self.local["rules"].pop(index)
            self.drift("local:" + reason)
            self.local["rules"].insert(index, removed)

    def test_bypass(self):
        self.local["bypass"] = 1
        self.drift("local:bypass")

    def test_unexpected_rule(self):
        self.local["rules"].append(dict(type="update"))
        self.drift("local:unexpected-rule")

    def test_target(self):
        self.local["include"] = ["refs/heads/*"]
        self.drift("local:target")

    def test_approval_deadlock(self):
        self.local["rules"][2]["approvals"] = 1
        self.drift("local:PR-settings")

    def test_effective_independent(self):
        self.row["effective"].pop()
        self.drift("effective:required-check")

    def test_org_rule(self):
        self.row["effective"][0]["source"] = "Organization"
        self.drift("effective:other-source")

    def test_inheritance(self):
        self.row["inherited"] = [94]
        self.drift("inherited:review-existing")

    def test_unavailable(self):
        for key in audit.FIELDS:
            for reason in ("HTTP_403", "HTTP_404", "partial", "unsupported"):
                with self.subTest(field=key, reason=reason):
                    data = copy.deepcopy(self.data)
                    data["repositories"][TOPIC][key] = dict(unknown=reason)
                    result = audit.audit(data)[TOPIC]
                    self.assertEqual(result["status"], "UNKNOWN")
                    self.assertEqual(result["unknown"], [key + ":" + reason])

    def test_changed_main(self):
        self.row["main"]["sha"] = "1" * 40
        result = audit.audit(self.data)[TOPIC]
        self.assertEqual(result["unknown"], ["main:revision-changed"])
        self.assertEqual(result["plan"], "REVIEW_ONLY")

    def test_manifest_guard(self):
        for field, value in (("organization", "other"), ("order", []),
                             ("append_except", TOPIC), ("version", True)):
            bad = dict(audit.desired(), **{field: value})
            with patch.object(audit, "load", return_value=bad):
                with self.assertRaisesRegex(ValueError, "manifest"):
                    audit.desired()

    def test_malformed(self):
        self.local["bypass"] = False
        with self.assertRaisesRegex(ValueError, "bypass"):
            audit.audit(self.data)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            audit.unique([("main", 1), ("main", 0)])

    def test_baseline_and_determinism(self):
        data = audit.load(BASE)
        report = audit.audit(data)
        for row in report.values():
            self.assertIn("unprotected", row["drift"])
            self.assertEqual(row["unknown"], ["classic:HTTP_404", "org:HTTP_403"])
        data["repositories"] = dict(reversed(data["repositories"].items()))
        self.assertEqual(audit.render(report), audit.render(audit.audit(data)))
        self.assertEqual(audit.render(report) + "\n", (audit.HERE / "plan.txt").read_text())
        cmd = [sys.executable, "-IB", str(audit.HERE / "audit.py"), str(BASE)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, audit.render(report) + "\n")


class CollectorTests(unittest.TestCase):
    def test_only_get_and_no_raw_error(self):
        failure = subprocess.CompletedProcess([], 1, b"private", b"private (HTTP 403)")
        with patch.object(collect.subprocess, "run", return_value=failure) as call:
            snapshot = collect.collect()
        self.assertEqual(len(call.call_args_list), 57)
        for invocation in call.call_args_list:
            cmd = invocation.args[0]
            self.assertEqual(cmd[:6], ["gh", "api", "--hostname", "github.com", "--method", "GET"])
            self.assertEqual(len(cmd), 10)
            self.assertTrue(cmd[-1].startswith(("repos/CentralInfraResearch/",
                                                "orgs/CentralInfraResearch/")))
        self.assertNotIn("private", json.dumps(snapshot))
        self.assertEqual(snapshot["org"], dict(unknown="HTTP_403"))

    def test_pagination_not_empty(self):
        response = subprocess.CompletedProcess([], 0, b'HTTP/2 200\nLink: <more>; rel="next"\n\n[]', b'')
        with patch.object(collect.subprocess, "run", return_value=response):
            self.assertEqual(collect.observe(lambda: collect.get("test")), {"unknown": "partial"})

    def test_hidden_bypass_is_unknown(self):
        name = "CentralInfraResearch/merkle-ci"
        replies = [[dict(id=4, source_type="Repository")], dict(id=4, source=name)]
        with patch.object(collect, "get", side_effect=replies):
            value = collect.observe(lambda: collect.rulesets("repos/" + name, False))
        self.assertEqual(value, {"unknown": "bypass"})

    def test_api_round_trip(self):
        manifest = audit.desired()
        data = fixture()
        name = "CentralInfraResearch/" + TOPIC
        raw = dict(manifest["ruleset"], id=11, source=name)
        raw["rules"].append(manifest["additional_rule"])
        replies = [[dict(id=11, source_type="Repository")], raw,
                   [dict(r, ruleset_id=11, ruleset_source_type="Repository")
                    for r in reversed(raw["rules"])]]
        row = data["repositories"][TOPIC]
        with patch.object(collect, "get", side_effect=replies):
            row["local"] = collect.rulesets("repos/" + name, False)
            row["effective"] = collect.effective("repos/" + name)
        self.assertEqual(audit.audit(data)[TOPIC]["status"], "MATCH")

    def test_missing_parameters(self):
        raw = audit.desired()["ruleset"]["rules"][-1]
        del raw["parameters"]["require_last_push_approval"]
        self.assertEqual(collect.observe(lambda: collect.normalize(raw)), {"unknown": "response"})

    def test_org_unknown_even_with_match(self):
        data = fixture()
        data["org"] = {"unknown": "HTTP_403"}
        for row in audit.audit(data).values():
            self.assertEqual(row["status"], "UNKNOWN")
            self.assertEqual(row["unknown"], ["org:HTTP_403"])
            self.assertFalse(row["drift"])

    def test_unexpected_input(self):
        data = fixture()
        data["repositories"][TOPIC]["repo"]["unrecognized"] = True
        with self.assertRaisesRegex(ValueError, "repo"):
            audit.audit(data)

    def test_disabled_ruleset(self):
        data = fixture()
        data["repositories"][TOPIC]["local"][0]["enforcement"] = "disabled"
        self.assertEqual(audit.audit(data)[TOPIC]["drift"], ["local:enforcement"])

    def test_incomplete_preconditions(self):
        data = audit.load(BASE)
        row = data["repositories"][TOPIC]
        self.assertEqual(audit.audit(data)[TOPIC]["plan"], "HOLD_PROPOSE_CREATE")
        row["checks"] = {"unknown": "HTTP_403"}
        self.assertEqual(audit.audit(data)[TOPIC]["plan"], "REVIEW_ONLY")

    def test_available_clean_baseline(self):
        data = audit.load(BASE)
        data["org"] = []
        data["repositories"][TOPIC]["classic"] = dict(present=False, admins=False)
        row = audit.audit(data)[TOPIC]
        self.assertEqual(row["status"], "DRIFT")
        self.assertEqual(row["plan"], "PROPOSE_CREATE_AFTER_REVIEW")
