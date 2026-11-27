"""Private, one-metric-per-process adapter. No SDK is imported at module load."""

import asyncio
import json
import math
import os
import sys
from importlib import metadata


PINS = {"ragas": "0.4.4", "deepeval": "4.3.6", "openai": "2.54.0", "httpx": "0.29.0"}
METRICS = ("ragas.faithfulness", "deepeval.answer_relevancy", "ragas.factual_correctness")
ERRORS = {
    "missing_dependency", "dependency_version_mismatch", "dependency_import_failed",
    "authentication_failed", "rate_limited", "provider_timeout", "provider_error",
    "judge_error", "invalid_score", "empty_or_incomplete_verdicts", "incomplete_judge_response",
}


def valid_score(value):
    return type(value) in (int, float) and 0 <= value <= 1 and math.isfinite(value)


class IncompleteResponse(ValueError):
    pass


class IncompleteVerdicts(ValueError):
    pass


def _generate(client, deployment, prompt, schema):
    if schema is None:
        raise IncompleteResponse()
    response = client.responses.parse(
        model=deployment, input=prompt, text_format=schema, store=False,
    )
    if response.status != "completed" or response.output_parsed is None:
        raise IncompleteResponse()
    return response.output_parsed


async def _ragas(metric, sample, client, deployment):
    from ragas.llms.base import InstructorBaseRagasLLM
    from ragas.metrics.collections import FactualCorrectness, Faithfulness

    class RagasJudge(InstructorBaseRagasLLM):
        claim_count = 0

        def generate(self, prompt, response_model):
            parsed = _generate(client, deployment, prompt, response_model)
            items = parsed.claims if hasattr(parsed, "claims") else parsed.statements
            if not items:
                raise IncompleteVerdicts()
            if isinstance(items[0], str):
                if not all(item.strip() for item in items):
                    raise IncompleteVerdicts()
                self.claim_count = len(items)
            elif len(items) != self.claim_count or any(item.verdict not in (0, 1) for item in items):
                raise IncompleteVerdicts()
            return parsed

        async def agenerate(self, prompt, response_model):
            return await asyncio.to_thread(self.generate, prompt, response_model)

    judge = RagasJudge()
    if metric == "ragas.faithfulness":
        result = await Faithfulness(llm=judge).ascore(
            user_input=sample["question"], response=sample["answer"], retrieved_contexts=sample["contexts"],
        )
    else:
        result = await FactualCorrectness(llm=judge, mode="f1").ascore(
            response=sample["answer"], reference=sample["reference"],
        )
    return result.value


def _relevancy(sample, client, deployment):
    from deepeval.metrics import AnswerRelevancyMetric
    from deepeval.models import DeepEvalBaseLLM
    from deepeval.test_case import LLMTestCase

    class DeepEvalJudge(DeepEvalBaseLLM):
        def load_model(self):
            return client

        def get_model_name(self):
            return deployment

        def generate(self, prompt, schema=None):
            return _generate(self.model, deployment, prompt, schema)

        async def a_generate(self, prompt, schema=None):
            return await asyncio.to_thread(self.generate, prompt, schema)

    judge = DeepEvalJudge(model=deployment)
    metric = AnswerRelevancyMetric(model=judge, eval_mode="llm", async_mode=False, include_reason=False)
    metric.measure(LLMTestCase(input=sample["question"], actual_output=sample["answer"]))
    if not metric.statements or not all(item.strip() for item in metric.statements) or len(metric.verdicts) != len(metric.statements):
        return {"error": "empty_or_incomplete_verdicts"}
    return {"score": metric.score}


def run(request):
    metric, sample, model = request["metric"], request["sample"], request["model"]
    if metric not in METRICS:
        return {"error": "judge_error"}
    try:
        for package in (metric.split(".")[0], "openai", "httpx"):
            if metadata.version(package) != PINS[package]:
                return {"error": "dependency_version_mismatch"}
        import httpx
        from openai import OpenAI

        with OpenAI(api_key=os.environ["ASSURANCE_PROVIDER_KEY"], base_url=os.environ["ASSURANCE_PROVIDER_URL"],
                    http_client=httpx.Client(follow_redirects=False, trust_env=False), timeout=30, max_retries=0) as client:
            if metric == "deepeval.answer_relevancy":
                result = _relevancy(sample, client, model)
            else:
                result = {"score": asyncio.run(_ragas(metric, sample, client, model))}
        if "score" in result and not valid_score(result["score"]):
            return {"error": "invalid_score"}
        return result
    except metadata.PackageNotFoundError:
        return {"error": "missing_dependency"}
    except ImportError:
        return {"error": "dependency_import_failed"}
    except IncompleteResponse:
        return {"error": "incomplete_judge_response"}
    except IncompleteVerdicts:
        return {"error": "empty_or_incomplete_verdicts"}
    except Exception as exc:
        codes = {"AuthenticationError": "authentication_failed", "PermissionDeniedError": "authentication_failed",
                 "RateLimitError": "rate_limited", "APITimeoutError": "provider_timeout",
                 "APIConnectionError": "provider_error", "BadRequestError": "provider_error"}
        return {"error": codes.get(type(exc).__name__, "judge_error")}


if __name__ == "__main__":
    with os.fdopen(os.dup(sys.stdout.fileno()), "w") as protocol:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        reply = run(json.load(sys.stdin))
        json.dump(reply, protocol, allow_nan=False)
