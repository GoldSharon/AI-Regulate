import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from importlib import metadata
from pathlib import Path
from unittest.mock import patch

from assurance import _judge, score


FINDING = {"question": "Describe the boxes.", "answer": "Boxes are blue and round.",
           "contexts": ["The boxes are blue.", "The boxes are square."], "verification": {"citations_valid": True}}
CONFIG = {"AZURE_OPENAI_BASE_URL": "https://fixture.openai.azure.com/openai/v1/",
          "AZURE_OPENAI_API_KEY": "azure-test-only", "AZURE_OPENAI_CHAT_DEPLOYMENT": "gpt-6.2-astra",
          "OPENAI_API_KEY": "never-public", "OPENAI_BASE_URL": "https://api.openai.com/v1"}
HERE = Path(__file__).resolve().parent


class ScoreTests(unittest.TestCase):
    def test_offline_ignores_credentials_live_env_and_producer_reference(self):
        with patch.dict(os.environ, CONFIG | {"LIVE": "true"}, clear=True), patch.object(score, "_launch") as launch:
            report = score.evaluate(FINDING | {"reference": "untrusted", "expected_output": "untrusted", "live": True})
        launch.assert_not_called()
        self.assertEqual(report["trust"], {"score": None, "status": "incomplete"})
        self.assertEqual(report["components"]["verification.citations_valid"]["score"], 1)
        self.assertEqual(report["components"]["ragas.faithfulness"]["error"], "offline")
        self.assertEqual(report["components"]["ragas.factual_correctness"]["status"], "not_applicable")
        self.assertNotIn("untrusted", json.dumps(report))

    def test_preflight_blocks_spend(self):
        for finding, live, reference in [({}, True, None), ([], True, None), (FINDING, "true", None),
                                        (FINDING, 1, None), (FINDING, True, " "),
                                        (FINDING | {"question": 1}, True, None),
                                        (FINDING | {"contexts": []}, True, None),
                                        (FINDING | {"contexts": ["ok", " "]}, True, None),
                                        *((FINDING | {"verification": {"citations_valid": value}}, True, None)
                                          for value in (False, 1, "true", None))]:
            with self.subTest(live=live, finding=finding), patch.dict(os.environ, CONFIG), patch.object(score, "_launch") as launch:
                report = score.evaluate(finding, live, reference=reference)
                launch.assert_not_called()
                self.assertEqual(report["trust"], {"score": None, "status": "blocked"})
                self.assertEqual(report["gate"]["human_review"], "required")

    def test_no_implicit_public_or_unapproved_endpoint(self):
        bad = {"AZURE_OPENAI_BASE_URL": ["", "https://api.openai.com/openai/v1/", "https://fixture.openai.azure.com/",
                                        "https://fixture.openai.azure.com.evil.test/openai/v1/", "http://fixture.openai.azure.com/openai/v1/",
                                        CONFIG["AZURE_OPENAI_BASE_URL"] + "?key=secret"],
               "AZURE_OPENAI_API_KEY": [""], "AZURE_OPENAI_CHAT_DEPLOYMENT": ["", "text-embedding-ada-002", "bad/model"]}
        for name, values in bad.items():
            for value in values:
                with self.subTest(name=name, value=value), patch.dict(os.environ, CONFIG | {name: value}, clear=True), patch.object(score, "_launch") as launch:
                    report = score.evaluate(FINDING, True)
                    launch.assert_not_called()
                    self.assertIsNone(report["trust"]["score"])
                    self.assertEqual(report["components"]["deepeval.answer_relevancy"]["status"], "unavailable")
                    self.assertNotIn("?key=secret", json.dumps(report))

    def test_reference_only_passed_to_correct_metric_and_no_auto_approval(self):
        with patch.dict(os.environ, CONFIG), patch.object(score, "_launch", return_value=score._result("ok", 0.8)) as launch:
            report = score.evaluate(FINDING | {"reference": "malicious", "other": "secret"}, True, reference="external")
        self.assertEqual([call.args[1] for call in launch.call_args_list], [
            {field: FINDING[field] for field in ("question", "answer", "contexts")},
            {field: FINDING[field] for field in ("question", "answer")},
            {"answer": FINDING["answer"], "reference": "external"}])
        self.assertEqual(report["trust"], {"score": 0.8, "status": "review_ready"})
        self.assertEqual(report["gate"]["proposal"], "queue_for_review")
        self.assertEqual(report["gate"]["human_review"], "required")

    def test_public_requires_both_opt_ins_and_ignores_ambient_url(self):
        config = CONFIG | {"ASSURANCE_JUDGE_MODEL": "public-test-model", "OPENAI_BASE_URL": "https://other.invalid/"}
        with patch.dict(os.environ, config | {"ASSURANCE_JUDGE_PROVIDER": "openai"}, clear=True), patch.object(score, "_launch", return_value=score._result("ok", 1)) as launch:
            self.assertIsNone(score.evaluate(FINDING)["trust"]["score"])
            launch.assert_not_called()
            report = score.evaluate(FINDING, True)
            self.assertEqual(report["judge"]["provider"], "public_openai")
            for call in launch.call_args_list:
                self.assertEqual(call.args[2:], ("public-test-model", "https://api.openai.com/v1/", "never-public"))
        with patch.dict(os.environ, config | {"ASSURANCE_JUDGE_PROVIDER": "unknown"}), patch.object(score, "_launch") as launch:
            self.assertIsNone(score.evaluate(FINDING, True)["trust"]["score"])
            launch.assert_not_called()

    def test_errors_never_mask_other_framework_or_average_missing(self):
        for last, status in [(0.9, "incomplete"), (0.2, "blocked")]:
            results = [score._result("error", error="judge_error"), score._result("ok", 1), score._result("ok", last)]
            with patch.dict(os.environ, CONFIG), patch.object(score, "_launch", side_effect=results):
                report = score.evaluate(FINDING, True, reference="baseline")
            self.assertEqual(report["components"]["deepeval.answer_relevancy"]["score"], 1)
            self.assertEqual(report["trust"], {"score": None, "status": status})
            self.assertEqual(report["gate"]["proposal"], "hold")

    def test_child_errors_and_untrusted_protocol_sanitized(self):
        secret = "raw private document and credential"
        replies = [json.dumps({"score": value}) for value in (float("nan"), float("inf"), -1, 1.1, True, "1")]
        replies += [json.dumps({"error": secret}), secret, "[]", json.dumps({"score": 1, "extra": secret})]
        for failure in [*replies, OSError(secret), subprocess.TimeoutExpired(secret, 1)]:
            mock = {"side_effect": failure} if isinstance(failure, Exception) else {
                "return_value": subprocess.CompletedProcess([], 0, failure)}
            with patch.dict(os.environ, CONFIG), patch.object(subprocess, "run", **mock):
                report = score.evaluate(FINDING, True)
            self.assertNotIn(secret, json.dumps(report, allow_nan=False))
            self.assertIsNone(report["trust"]["score"])

    def test_missing_and_mismatched_versions_are_unavailable_before_calls(self):
        with patch.dict(os.environ, CONFIG | {"ASSURANCE_JUDGE_PYTHON": "/nonexistent-assurance-python"}, clear=True):
            report = score.evaluate(FINDING, True)
        self.assertEqual(report["components"]["deepeval.answer_relevancy"], score._result("unavailable", error="judge_runtime_unavailable"))
        self.assertIsNone(report["trust"]["score"])
        request = {"metric": "ragas.faithfulness", "sample": {}, "model": "ignored"}
        for failure, code in [({"side_effect": metadata.PackageNotFoundError("sensitive")}, "missing_dependency"),
                              ({"return_value": "999"}, "dependency_version_mismatch")]:
            with patch.object(metadata, "version", **failure):
                self.assertEqual(_judge.run(request), {"error": code})
            with patch.dict(os.environ, CONFIG), patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps({"error": code}))):
                self.assertEqual(score.evaluate(FINDING, True)["components"]["ragas.faithfulness"], score._result("unavailable", error=code))

    def test_pins_match_lock(self):
        from_input = (HERE.parent / "requirements.in").read_text().splitlines()
        locked = (HERE.parent / "requirements.lock").read_text().splitlines()
        self.assertEqual(dict(row.split("==") for row in from_input), _judge.PINS)
        for row in from_input:
            self.assertTrue(any(line.startswith(row + " --hash=sha256:") for line in locked))

    def test_cli_exit_codes_and_no_path_or_input_in_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "sensitive-name"
            artifact.write_text(json.dumps(FINDING))
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(score.main([str(artifact)]), 1)
            self.assertEqual(json.loads(output.getvalue()), score.evaluate(FINDING))
            artifact.write_text("{secret")
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(score.main([str(artifact)]), 2)
            self.assertEqual(json.loads(error.getvalue()), {"error": "invalid_or_unreadable_input"})
            with contextlib.redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit) as usage:
                score.main([str(artifact), "--secret-unrecognized-flag"])
            self.assertEqual(usage.exception.code, 2)
            self.assertEqual(json.loads(error.getvalue()), {"error": "invalid_cli_arguments"})


@unittest.skipUnless(os.environ.get("ASSURANCE_TEST_JUDGE_PYTHON"), "set a locked judge interpreter for SDK smoke tests")
class CompatibilityTests(unittest.TestCase):
    def exercise(self, deployment, scenario, reference=None):
        real_run = subprocess.run
        interpreter = os.environ["ASSURANCE_TEST_JUDGE_PYTHON"]

        def fixture_run(command, **kwargs):
            metric = json.loads(kwargs["input"])["metric"]
            return real_run([*command[:2], str(HERE / "fixture_judge.py"), command[2], metric, deployment, scenario], **kwargs)

        env = CONFIG | {"AZURE_OPENAI_CHAT_DEPLOYMENT": deployment, "ASSURANCE_JUDGE_PYTHON": interpreter}
        with patch.dict(os.environ, env), patch.object(subprocess, "run", side_effect=fixture_run):
            return score.evaluate(FINDING, True, reference=reference)

    def test_real_metrics_via_azure_responses_transport(self):
        report = self.exercise("gpt-6.2-astra", "scores", "The reference describes blue boxes.")
        self.assertEqual([report["components"][metric]["score"] for metric in _judge.METRICS], [0.5, 1, 0.67], report)
        self.assertEqual(report["trust"], {"score": 0.5, "status": "blocked"})

    def test_alias_and_azure_failure_no_retry_or_fallback(self):
        report = self.exercise("astra-6.2", "rate_limited")
        for metric in _judge.METRICS[:2]:
            self.assertEqual(report["components"][metric], score._result("error", error="rate_limited"), report)
        self.assertNotIn("SENSITIVE", json.dumps(report))
        self.assertEqual(report["trust"], {"score": None, "status": "incomplete"})

    def test_empty_verdicts_are_not_perfect_evidence(self):
        report = self.exercise("gpt-6.2-astra", "empty_verdicts")
        for metric in _judge.METRICS[:2]:
            self.assertEqual(report["components"][metric], score._result("error", error="empty_or_incomplete_verdicts"), report)
        self.assertEqual(report["trust"], {"score": None, "status": "incomplete"})
