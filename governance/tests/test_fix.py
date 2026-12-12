"""Contract projections and scoped preconditions. No live network calls."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import audit
import collect
from readiness import assess

# GitHub REST rules: pull_request.parameters, independent of desired.json.
PARAMETERS = {
    "allowed_merge_methods": ["merge", "squash", "rebase"],
    "dismiss_stale_reviews_on_push": False,
    "require_code_owner_review": False,
    "require_last_push_approval": False,
    "required_approving_review_count": 0,
    "required_review_thread_resolution": False,
    "required_reviewers": [],
    "dismissal_restriction": {"enabled": False, "allowed_actors": []},
    "require_extra_approval_for_unattributed_changes": False,
}


def normalize(parameters):
    return collect.observe(lambda: collect.normalize(
        {"type": "pull_request", "parameters": parameters}))


class ContractTests(unittest.TestCase):
    def test_api_fixture_raw_byte_digests(self):
        root = Path(__file__).parents[2] / "fixture"
        expected = {
            "ruleset-response.json": "32b34ce01072c244b25aa0fc6037632cfa171094797a645e8b6e5d424f686524",
            "live-readback.json": "db5cfbc6e515cdf25941a94b4ffdb3b5d569bbc6c6871f3f700c94820a3c3cb2",
        }
        for name, digest in expected.items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((root / name).read_bytes()).hexdigest(), digest)
                self.assertEqual((root / (name.removesuffix(".json") + ".sha256")).read_text(),
                                 f"{digest}  {name}\n")
        original = json.loads((root / "original-result.json").read_text())
        self.assertEqual(original["fixture_sha256"], expected["ruleset-response.json"])

    def test_explicit_control(self):
        self.assertEqual(normalize(PARAMETERS),
                         dict(type="pull_request", approvals=0, extra=False, merge=True,
                              dismissal_restriction=dict(present=True, enabled=False,
                                                         allowed_actors=[], effect="inactive"),
                              extra_approval=dict(present=True, configured=False,
                                                 effect="inactive", condition=None)))
        self.assertFalse(normalize(dict(PARAMETERS, allowed_merge_methods=["squash"]))["merge"])

    def test_missing_methods(self):
        data = PARAMETERS.copy()
        del data["allowed_merge_methods"]
        self.assertEqual(normalize(data), {"unknown": "response"})

    def test_bad_methods(self):
        for methods in (["merge", 42], ["merge", "unknown"], ["merge", "merge"], [], None):
            with self.subTest(methods=methods):
                self.assertEqual(normalize(dict(PARAMETERS, allowed_merge_methods=methods)),
                                 {"unknown": "response"})

    def test_null_reviewers(self):
        self.assertEqual(normalize(dict(PARAMETERS, required_reviewers=None)),
                         {"unknown": "response"})

    def test_unmodeled_reviewers(self):
        team = dict(file_patterns=["*"], minimum_approvals=1,
                    reviewer=dict(id=7, type="Team"))
        self.assertEqual(normalize(dict(PARAMETERS, required_reviewers=[team])),
                         {"unknown": "unsupported"})

    def test_saved_live_ruleset_fixture(self):
        fixture_path = Path(__file__).parents[2] / "fixture" / "ruleset-response.json"
        data = json.loads(fixture_path.read_text())
        pr = next(rule for rule in data["rules"] if rule["type"] == "pull_request")
        result = normalize(pr["parameters"])
        self.assertEqual(result["extra_approval"],
                         dict(present=True, configured=True, effect="inactive", condition=None))
        self.assertEqual(result["dismissal_restriction"],
                         dict(present=True, enabled=False, allowed_actors=[], effect="inactive"))
        recorded = json.loads((fixture_path.parent / "original-result.json").read_text())
        self.assertEqual(recorded["collector_base"], "07be4c1ad07ae56e7b1167037477f997836e13f1")
        self.assertEqual(recorded["normalized_rules"], "UNKNOWN")
        self.assertEqual(recorded["reason"], "unsupported")
        live_path = fixture_path.parent / "live-readback.json"
        live = json.loads(live_path.read_text())
        live_pr = next(rule for rule in live["rules"] if rule["type"] == "pull_request")
        live_result = json.loads((fixture_path.parent / "live-result.json").read_text())
        self.assertEqual(hashlib.sha256(live_path.read_bytes()).hexdigest(),
                         live_result["api_sha256"])
        self.assertEqual(collect.normalize(live_pr), live_result["normalized_pull_request"])
        self.assertEqual(live["id"], live_result["ruleset_id"])

    def test_extra_approval_effect_depends_on_approval_count(self):
        enabled = dict(PARAMETERS, require_extra_approval_for_unattributed_changes=True)
        self.assertEqual(normalize(enabled)["extra_approval"],
                         dict(present=True, configured=True, effect="inactive", condition=None))
        enabled["required_approving_review_count"] = 1
        self.assertEqual(normalize(enabled)["extra_approval"],
                         dict(present=True, configured=True, effect="contextual",
                              condition="copilot_without_human_collaborator"))
        disabled = dict(PARAMETERS, required_approving_review_count=1)
        self.assertEqual(normalize(disabled)["extra_approval"],
                         dict(present=True, configured=False, effect="inactive", condition=None))

    def test_enabled_dismissal_restriction_is_preserved(self):
        params = dict(PARAMETERS, dismissal_restriction={
            "enabled": True, "allowed_actors": [{"id": 7, "type": "Team"}]})
        self.assertEqual(normalize(params)["dismissal_restriction"],
                         dict(present=True, enabled=True,
                              allowed_actors=[{"id": 7, "type": "Team"}],
                              effect="active"))

    def test_new_parameter_invalid_values_are_unknown(self):
        cases = [
            dict(dismissal_restriction=None),
            dict(dismissal_restriction={"enabled": 0, "allowed_actors": []}),
            dict(dismissal_restriction={"enabled": False, "allowed_actors": None}),
            dict(dismissal_restriction={"enabled": False, "allowed_actors": [], "other": True}),
            dict(dismissal_restriction={"enabled": True,
                                        "allowed_actors": [{"id": "7", "type": "Team"}]}),
            dict(require_extra_approval_for_unattributed_changes="true"),
            dict(unrecognized_future_parameter=False),
        ]
        for update in cases:
            with self.subTest(update=update):
                self.assertEqual(normalize(dict(PARAMETERS, **update)),
                                 {"unknown": "response" if "unrecognized_future_parameter" not in update
                                  else "unsupported"})

    def test_missing_new_parameters_remain_distinguishable(self):
        params = dict(PARAMETERS)
        del params["dismissal_restriction"]
        del params["require_extra_approval_for_unattributed_changes"]
        self.assertEqual(normalize(params), {"unknown": "unsupported"})

    def test_effective_missing_methods(self):
        params = dict(PARAMETERS)
        del params["allowed_merge_methods"]
        raw = dict(type="pull_request", parameters=params, ruleset_id=11,
                   ruleset_source_type="Repository")
        with patch.object(collect, "get", return_value=[raw]):
            self.assertEqual(collect.observe(lambda: collect.effective("repos/test")),
                             {"unknown": "response"})


class OperationalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.path = self.directory / "pins.json"
        self.pins = audit.pins()
        self.name = ".github"
        self.pins[self.name] = "a" * 40
        self.path.write_text(json.dumps(self.pins))
        self.data = audit.load(audit.HERE / "baseline.json")
        self.data["operational_pins_sha256"] = audit.digest(self.pins)
        self.row = self.data["repositories"][self.name]
        self.row["main"]["sha"] = self.pins[self.name]
        self.data["observed"] = "2026-12-12T19:00:00Z"
        self.at = "2026-12-12T19:30:00Z"
        self.branch = dict(name="main", protected=False, commit=dict(sha=self.pins[self.name]))
        self.evidence = self.capture()

    def test_saved_full_operational_inventory_and_audit(self):
        root = Path(__file__).parents[2] / "fixture" / "operational"
        pins_path = root / "revisions.json"
        snapshot_path = root / "snapshot.json"
        recorded = json.loads((root / "sha256.json").read_text())
        for name in ("revisions.json", "snapshot.json", "audit.txt"):
            self.assertEqual(hashlib.sha256((root / name).read_bytes()).hexdigest(),
                             recorded[name])
        snapshot = audit.load(snapshot_path)
        self.assertEqual(snapshot["repositories"]["merkle-ci"]["main"]["protected"], True)
        self.assertEqual(len(snapshot["repositories"]["merkle-ci"]["local"]), 1)
        self.assertEqual(len(snapshot["repositories"]["merkle-ci"]["effective"]), 4)
        with tempfile.TemporaryDirectory() as external_dir:
            external_pins = Path(external_dir) / "revisions.json"
            external_pins.write_bytes(pins_path.read_bytes())
            report = audit.audit(snapshot, external_pins)
        target = report["merkle-ci"]
        self.assertEqual(target["status"], "UNKNOWN")
        self.assertEqual(target["drift"], [])
        self.assertEqual(target["unknown"], ["classic:HTTP_404", "org:HTTP_403"])
        self.assertEqual(audit.render(report) + "\n", (root / "audit.txt").read_text())

    def capture(self):
        with patch.object(collect, "get", side_effect=[[self.branch], [], [], []]) as calls, \
                patch.object(collect, "now", return_value="2026-12-12T19:10:00Z"):
            data = collect.corroborate(self.data, self.path, self.name)
        prefix = "repos/CentralInfraResearch/.github/"
        self.assertEqual([c.args[0] for c in calls.call_args_list], [prefix + path for path in (
            "branches?protected=false&per_page=100", "rulesets?per_page=100&includes_parents=false",
            "rulesets?per_page=100&includes_parents=true", "rules/branches/main?per_page=100")])
        return data

    def review(self):
        return dict(reviewer="SGZ", purpose="verify-observation",
                    reviewed_at="2026-12-12T19:20:00Z", evidence_sha256=audit.digest(self.evidence))

    def result(self):
        return assess(self.data, self.path, self.evidence, self.review(), self.at)[1]

    def test_self_pin_and_replay_separation(self):
        historical = audit.load(audit.HERE / "baseline.json")
        historical["repositories"][self.name]["main"]["sha"] = self.pins[self.name]
        self.assertIn("main:revision-changed", audit.audit(historical)[self.name]["unknown"])
        report = audit.audit(self.data, self.path)
        self.assertNotIn("main:revision-changed", report[self.name]["unknown"])
        with self.assertRaisesRegex(ValueError, "snapshot keys"):
            audit.audit(self.data)
        with self.assertRaisesRegex(ValueError, "snapshot keys"):
            audit.audit(historical, self.path)
        with self.assertRaisesRegex(ValueError, "outside"):
            audit.pins(audit.HERE / "revisions.json")

    def test_wrong_pins(self):
        self.path.write_text(json.dumps(dict(self.pins, **{".github": "b" * 40})))
        with self.assertRaisesRegex(ValueError, "revision binding"):
            audit.audit(self.data, self.path)

    def test_collect_uses_reviewed_pin(self):
        with patch.object(collect, "inventory", side_effect=self.data["repositories"].get) as read, \
                patch.object(collect, "get", return_value=[]):
            snapshot = collect.collect(self.path)
        read.assert_any_call(".github", "a" * 40)
        self.assertEqual(snapshot["operational_pins_sha256"], audit.digest(self.pins))

    def test_raw_unknown_preserved(self):
        before = copy.deepcopy(self.data)
        self.assertEqual(self.result(), "EVIDENCE_READY_FOR_REVIEW")
        self.assertEqual(before, self.data)
        report = audit.audit(self.data, self.path)
        self.assertEqual(report[self.name]["unknown"], ["classic:HTTP_404", "org:HTTP_403"])
        self.assertTrue(all(r["status"] == "UNKNOWN" for r in report.values()))

    def test_no_owner_override(self):
        with self.assertRaisesRegex(ValueError, "evidence fields"):
            assess(self.data, self.path, {"owner_says_ok": True}, self.review(), self.at)
        review = self.review()
        review["reviewer"] = "AI"
        with self.assertRaisesRegex(ValueError, "review scope"):
            assess(self.data, self.path, self.evidence, review, self.at)

    def test_tampering(self):
        review = self.review()
        self.evidence["unprotected"]["sha"] = "c" * 40
        with self.assertRaisesRegex(ValueError, "evidence binding"):
            assess(self.data, self.path, self.evidence, review, self.at)
        self.assertEqual(self.result(), "HOLD_BRANCH")

    def test_changed_policy_or_snapshot(self):
        for key in ("policy_sha256", "snapshot_sha256"):
            with self.subTest(key=key):
                original = self.evidence[key]
                self.evidence[key] = "0" * 64
                with self.assertRaisesRegex(ValueError, "binding"):
                    self.result()
                self.evidence[key] = original

    def test_stale(self):
        self.at = "2026-12-12T20:01:00Z"
        self.assertEqual(self.result(), "HOLD_STALE")

    def test_conflicting_rules(self):
        for key in ("effective", "local", "inherited"):
            self.evidence[key] = [1]
            self.assertEqual(self.result(), "HOLD_RULES")
            self.evidence[key] = []

    def test_other_unknowns_block(self):
        self.row["effective"] = {"unknown": "HTTP_403"}
        self.evidence = self.capture()
        self.assertEqual(self.result(), "HOLD_INVENTORY")

    def test_empty_branch_list_never_proves_absence(self):
        with patch.object(collect, "get", return_value=[]):
            with self.assertRaisesRegex(ValueError, "main not uniquely observed"):
                collect.corroborate(self.data, self.path, self.name)

    def test_operational_cli(self):
        args = [sys.executable, "-IB", str(audit.HERE / "audit.py")]
        for flag, value in (("", self.data), ("--evidence", self.evidence),
                            ("--review", self.review())):
            path = self.directory / (flag + ".json")
            path.write_text(json.dumps(value))
            if flag:
                args.append(flag)
            args.append(str(path))
        result = subprocess.run(args + ["--revisions", str(self.path), "--as-of", self.at],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout.count("EVIDENCE_READY_FOR_REVIEW"), 1)
        self.assertEqual(result.stdout.count(" UNKNOWN "), 7)
