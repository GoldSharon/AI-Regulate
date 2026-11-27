"""Synchronous public API and single-finding JSON CLI (standard library only)."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import _judge


THRESHOLD = 0.8
AZURE_V1 = re.compile(r"https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\."
                      r"(?:openai\.azure\.com|services\.ai\.azure\.com|cognitiveservices\.azure\.com)"
                      r"(?::443)?/openai/v1/?", re.ASCII)
DEADLINE_SECONDS = 120


def _result(status, score=None, error=None):
    return {"status": status, "score": score, "error": error}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _config():
    selection = os.environ.get("ASSURANCE_JUDGE_PROVIDER", "azure")
    if selection == "azure":
        provider = "azure_openai_v1"
        base_url = os.environ.get("AZURE_OPENAI_BASE_URL", "").strip()
        key = os.environ.get("AZURE_OPENAI_API_KEY", "").strip()
        model = os.environ.get("AZURE_OPENAI_CHAT_DEPLOYMENT", "").strip()
    elif selection == "openai":
        provider = "public_openai"
        base_url = "https://api.openai.com/v1/"
        key = os.environ.get("OPENAI_API_KEY", "").strip()
        model = os.environ.get("ASSURANCE_JUDGE_MODEL", "").strip()
    else:
        return None, None, None, None, "unsupported_provider"
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", model) or model == key
            or model.lower().startswith(("text-embedding-", "sk-"))):
        return provider, None, None, None, "missing_or_invalid_chat_deployment"
    if selection == "azure" and not AZURE_V1.fullmatch(base_url):
        return provider, model, None, None, "missing_or_invalid_azure_v1_url"
    if not key:
        return provider, model, None, None, "missing_azure_api_key" if selection == "azure" else "missing_public_api_key"
    return provider, model, base_url, key, None


def _worker_env(directory, base_url, key):
    return {
        "HOME": directory, "TMPDIR": directory, "XDG_CACHE_HOME": directory,
        "PATH": os.defpath, "ASSURANCE_PROVIDER_KEY": key, "ASSURANCE_PROVIDER_URL": base_url,
        "OPENBLAS_NUM_THREADS": "1",
        "DEEPEVAL_TELEMETRY_OPT_OUT": "1", "DEEPEVAL_DISABLE_DOTENV": "1",
        "DEEPEVAL_FILE_SYSTEM": "READ_ONLY", "DEEPEVAL_UPDATE_WARNING_OPT_IN": "0",
        "DEEPEVAL_RETRY_MAX_ATTEMPTS": "1", "RAGAS_DO_NOT_TRACK": "true",
        "HF_HUB_OFFLINE": "1", "HF_DATASETS_OFFLINE": "1", "OTEL_SDK_DISABLED": "true",
    }


def _launch(metric, sample, model, base_url, key):
    request = json.dumps({"metric": metric, "sample": sample, "model": model})
    bundled = Path('/opt/judges/bin/python')
    executable = os.environ.get("ASSURANCE_JUDGE_PYTHON") or (str(bundled) if bundled.is_file() else sys.executable)
    try:
        with tempfile.TemporaryDirectory(prefix="assurance-") as directory:
            process = subprocess.run(
                [executable, "-IB", str(Path(_judge.__file__).resolve())], cwd=directory,
                env=_worker_env(directory, base_url, key), input=request, text=True, encoding="utf-8",
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=DEADLINE_SECONDS,
                check=True,
            )
        reply = json.loads(process.stdout)
        if isinstance(reply, dict) and set(reply) == {"score"} and _judge.valid_score(reply["score"]):
            return _result("ok", float(reply["score"]))
        if isinstance(reply, dict) and isinstance(reply.get("error"), str) and reply["error"] in _judge.ERRORS:
            code = reply["error"]
            return _result("unavailable" if code.startswith(("missing_", "dependency_")) else "error", error=code)
    except subprocess.TimeoutExpired:
        return _result("error", error="judge_deadline_exceeded")
    except (FileNotFoundError, PermissionError):
        return _result("unavailable", error="judge_runtime_unavailable")
    except (OSError, ValueError, subprocess.SubprocessError):
        return _result("error", error="judge_process_failed")
    return _result("error", error="invalid_judge_reply")


def evaluate(artifact: dict, live: bool = False, *, reference: str | None = None, profile='full') -> dict:
    """Evaluate one decoded finding. Only explicit live=True permits sending data to a judge."""
    finding = artifact if isinstance(artifact, dict) else {}
    verification = finding.get("verification")
    citations = verification.get("citations_valid") if isinstance(verification, dict) else None
    contexts = finding.get("contexts")
    reasons = []
    if type(live) is not bool:
        reasons.append("invalid_live_flag")
    if not _text(finding.get("question")) or not _text(finding.get("answer")):
        reasons.append("invalid_question_or_answer")
    if not isinstance(contexts, list) or not contexts or not all(_text(quote) for quote in contexts):
        reasons.append("missing_or_invalid_contexts")
    if citations is not True:
        reasons.append("invalid_verification" if type(citations) is not bool else "citations_not_valid")
    if reference is not None and not _text(reference):
        reasons.append("invalid_external_reference")

    blocked = bool(reasons)
    provider = model = base_url = key = config_error = None
    if live is True:
        provider, model, base_url, key, config_error = _config()
    components = {"verification.citations_valid": (
        _result("ok", float(citations)) if type(citations) is bool else _result("error", error="invalid_verification")
    )}
    required_scores = []
    if profile not in {'full', 'faithfulness'}:
        raise ValueError('Unknown metric profile')
    for metric in _judge.METRICS:
        if profile == 'faithfulness' and metric != 'ragas.faithfulness':
            components[metric] = _result('not_applicable')
            continue
        if metric == "ragas.factual_correctness" and reference is None:
            components[metric] = _result("not_applicable")
            continue
        if blocked:
            result = _result("not_run", error="preflight_blocked")
        elif not live:
            result = _result("not_run", error="offline")
        elif config_error:
            result = _result("unavailable", error=config_error)
        else:
            fields = {"ragas.faithfulness": ("question", "answer", "contexts"),
                      "deepeval.answer_relevancy": ("question", "answer"),
                      "ragas.factual_correctness": ("answer",)}[metric]
            sample = {field: finding[field] for field in fields}
            if metric == "ragas.factual_correctness":
                sample["reference"] = reference
            result = _launch(metric, sample, model, base_url, key)
        components[metric] = result
        required_scores.append(result["score"])
        if result["status"] == "ok" and result["score"] < THRESHOLD:
            reasons.append(f"{metric}:below_threshold")
        elif result["status"] != "ok" and not blocked:
            reasons.append(f"{metric}:{result['error']}")

    score = min(required_scores) if None not in required_scores else None
    low = any(value is not None and value < THRESHOLD for value in required_scores)
    status = "blocked" if blocked or low else "incomplete" if score is None else "review_ready"
    return {
        "schema_version": "1.0", "policy_version": "faithfulness-only-v1" if profile == 'faithfulness' else "quote-review-v1",
        "judge": {"mode": "live" if live is True else "offline", "provider": provider, "model": model,
                  "required_versions": dict(_judge.PINS)},
        "components": components, "trust": {"score": score, "status": status},
        "gate": {"proposal": "queue_for_review" if status == "review_ready" else "hold",
                 "threshold": THRESHOLD, "reasons": reasons, "human_review": "required"},
    }


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"error":"invalid_cli_arguments"}\n')


def main(argv=None):
    parser = _Parser(description=__doc__)
    parser.add_argument("artifact", type=Path, help="UTF-8 JSON object for one finding")
    parser.add_argument("--reference-file", type=Path, help="separate evaluator-owned UTF-8 plain text")
    parser.add_argument("--live", action="store_true", help="permit external, potentially paid judge calls")
    args = parser.parse_args(argv)
    try:
        artifact = json.loads(args.artifact.read_text(encoding="utf-8"))
        reference = args.reference_file.read_text(encoding="utf-8") if args.reference_file else None
    except (OSError, ValueError, RecursionError):
        print(json.dumps({"error": "invalid_or_unreadable_input"}), file=sys.stderr)
        return 2
    report = evaluate(artifact, args.live, reference=reference)
    print(json.dumps(report, allow_nan=False))
    return 0 if report["trust"]["status"] == "review_ready" else 1


if __name__ == "__main__":
    sys.exit(main())
