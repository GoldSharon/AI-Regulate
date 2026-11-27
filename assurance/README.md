# Clausework assurance · v1

An optional, synchronous **review-triage** harness for one investigator finding. Default: no network, no judge imports, no paid calls. It never approves a finding or changes investigator state.

## Worker contract

The competition worker passes `profile="faithfulness"` and opts into at most the first supported draft per circular. Ragas is the only required metric in this profile; DeepEval and reference F1 are `not_applicable`. The standalone API/CLI defaults to the full profile below. Release APIs used here: `ragas.metrics.collections.Faithfulness(...).ascore(user_input=..., response=..., retrieved_contexts=...)` and optional `deepeval.metrics.AnswerRelevancyMetric(...).measure(LLMTestCase(...))`; the bundled SDK tests exercise both. See official Ragas *Faithfulness* and DeepEval *Answer Relevancy* metric documentation. See `../verification/RESULTS.md` for what ran live.

With `clausework-lab` on the Python path (Python 3.10+):

```python
from assurance.score import evaluate

# evaluate(artifact: dict, live: bool = False, *, reference: str | None = None) -> dict
report = evaluate(finding)  # even with credentials in the environment, no calls
trust = report["trust"]     # {"score": None, "status": "incomplete"} for valid offline input
evidence = report["components"]
```

Input is one decoded JSON object, e.g. `{"question":"What color are the boxes?","answer":"Blue.","contexts":["The boxes are blue."],"verification":{"citations_valid":true}}`. Pass the upstream resolver's **verbatim independent quotes**, not reconstructed or answer-generated contexts. The harness consumes the upstream citation verdict; it does not re-resolve quotes. Only the named fields are read. In particular, finding-supplied `reference`, `expected_output`, `trust`, `live`, prompts/config, and model-review reasons have no authority. Supply an independent, evaluator-owned expected answer only via `reference=...` or `--reference-file` (UTF-8 plain text). Never derive it from the candidate. Missing reference is allowed; a supplied blank reference blocks the run.

## Components and gates

All components have stable keys `{status, score, error}`. `score` is a finite 0–1 number only when `status == "ok"`, else `null`. Status is `ok`, `not_run`, `unavailable`, `error`, or `not_applicable`; errors are fixed codes, not diagnostic text.

| Component | Evidence / inputs |
| --- | --- |
| `verification.citations_valid` | 1/0 for the strict upstream boolean. Anything other than `true`, empty quotes, or malformed core fields blocks **before spending**. |
| `ragas.faithfulness` | Ragas claim support against the question, answer and independently resolved quotes. |
| `deepeval.answer_relevancy` | DeepEval's standalone answer-relevancy metric against question and answer; relevance is not source support. |
| `ragas.factual_correctness` | Ragas claim F1 comparing answer and external reference; `not_applicable` without one, **required** when supplied. |

`trust.score` is the **minimum**, not the average, of all applicable measured judge scores after citation preflight. Missing/failed applicable evidence yields `null`; successful sibling components remain visible. Empty or incomplete verdict lists, invalid scores, provider failures and missing/mismatched packages cannot pass. No embedding metric is used: `text-embedding-ada-002` is neither needed nor called.

| `trust.status` | `gate.proposal` | Rule |
| --- | --- | --- |
| `blocked` | `hold` | Invalid input/citations or any measured applicable component < 0.80, even if another component failed. |
| `incomplete` | `hold` | No known blocker, but required evidence unavailable (includes offline mode). |
| `review_ready` | `queue_for_review` | All applicable components measured and each ≥ 0.80. |

`gate.reasons` explains holds; `gate.human_review == "required"` **in every state**. This is advisory evidence, not a calibrated confidence, probability of legal correctness, proof of compliance, or authorization. Both frameworks can share a judge's bias; quoted material can influence the judge. Calibrate thresholds on adjudicated findings before operational use. The caller owns independent human disposition, artifact/reference identity, and invalidation after edits.

## Run

Run all commands from `clausework-lab`. Offline requires only Python:

```sh
python3 -m assurance.score finding.json
python3 -B -m unittest discover -s assurance/tests -v
```

The CLI prints one JSON report to stdout: exit **0** = queue for human review only, **1** = hold (including offline or invalid fields), **2** = usage error or unreadable/malformed JSON or reference file. The import returns the dict even on an ordinary hold; it never calls `sys.exit`.

**Optional isolated install** (verified CPython 3.13.18, Linux x86_64):

```sh
python3.13 -m venv assurance/.venv
export ASSURANCE_JUDGE_PYTHON="$PWD/assurance/.venv/bin/python"
"$ASSURANCE_JUDGE_PYTHON" -m pip install --only-binary=:all: --require-hashes -r assurance/requirements.lock
"$ASSURANCE_JUDGE_PYTHON" -m pip check
ASSURANCE_TEST_JUDGE_PYTHON="$ASSURANCE_JUDGE_PYTHON" python3 -B -m unittest discover -s assurance/tests -v
```

Use an **absolute, operator-controlled** interpreter path or omit it to use the caller's Python. This allows the lab and judges to pin different SDK versions. The last command tests the actual installed Ragas/DeepEval metrics and OpenAI SDK with synthetic responses at the HTTP transport, with socket access denied. It uses dummy credentials, not your deployment.

**Live Azure**: opt in only when the finding, quotes, and optional reference may be sent to the configured service. Provide `AZURE_OPENAI_API_KEY` using the deployment's secret store, then:

```sh
export ASSURANCE_JUDGE_PROVIDER=azure  # default provider, NOT permission to spend
export AZURE_OPENAI_BASE_URL='https://your-resource.openai.azure.com/openai/v1/'
export AZURE_OPENAI_CHAT_DEPLOYMENT='gpt-6.2-astra'  # use astra-6.2 only if that is your deployment name
python3 -m assurance.score finding.json --live  # optionally: --reference-file reviewed-answer.txt
```

Use a lowercase Azure resource hostname in the example URL. Accepted commercial resource suffixes: `openai.azure.com`, `services.ai.azure.com`, `cognitiveservices.azure.com`; exact `/openai/v1` path, HTTPS, default port or 443, no credentials/query/fragment. Custom gateways and sovereign suffixes are not enabled by this profile. Both adapters explicitly share the same routing logic: `OpenAI(base_url=..., api_key=...).responses.parse(model=<deployment>, ..., store=False)`. No alias rewriting, sampling parameters, embeddings, tools, web search, or automatic retries. The deployment must support Responses **and** structured outputs; incompatibility is a sanitized error, never a switch to another provider. Transport mocks verify routing, not live service permissions, availability or data-retention terms.

**Optional public OpenAI** requires *both* `ASSURANCE_JUDGE_PROVIDER=openai` and explicit `live=True`/`--live`; supply `OPENAI_API_KEY` and `ASSURANCE_JUDGE_MODEL`. The endpoint is fixed to the public API; ambient `OPENAI_BASE_URL` is ignored. Azure errors never fall back to public. `live` must be a literal boolean; strings/integers block the run.

Live calls are blocking. Each applicable metric runs in a separate child with isolated temp home, allowlisted environment, telemetry disabled, 30-second SDK request timeout and 120-second wall deadline per metric. This profile normally makes two model requests per framework's core metric, plus four for reference F1. No periodic runs or background scoring. Use a bounded job queue/offload in async services. The report contains the configured deployment/model label (use non-sensitive names), fixed codes, versions and numbers; it omits prompts, source text, credentials, endpoints, provider exception bodies and SDK stdout/stderr. No LangWatch integration is included.

## Versioning and sources

`schema_version: "1.0"` versions field names/types/status meanings (major = breaking; minor = additive). `policy_version: "quote-review-v1"` fixes metric identities, thresholds, reference handling, aggregation and package profile. Bump policy on scoring/gate/adapter or pin changes; compare runs only within a policy, model/deployment revision, evidence set and reference regime. A deployment alias can change behind its name; record its revision externally. Scores are not deterministic even with the lock. `judge.required_versions` describes the required direct pins, **not** a claim that packages were installed offline. A live metric refuses mismatched direct pins.

`requirements.in` lists direct pins; `requirements.lock` pins all 129 resolved distributions with the hash of the specific tested Linux/CPython wheel. Do not silently loosen hashes on another platform. For a refresh: use a clean target interpreter, resolve from PyPI (`uv pip compile --only-binary :all: --generate-hashes requirements.in`), download with `pip download --require-hashes --only-binary=:all:`, retain hashes of the selected wheels, install into an empty env, run `pip check` and both test suites, then version the scoring profile. The initial resolution used uv 0.13.10 with a 2026-11-27 00:00 UTC cutoff.

Primary references: [Azure v1 routing](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/api-version-lifecycle), [Azure structured outputs](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/structured-outputs), [Ragas faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/), [Ragas factual correctness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/factual_correctness/), [DeepEval answer relevancy](https://deepeval.com/docs/metrics-answer-relevancy), [custom DeepEval judges](https://deepeval.com/guides/guides-using-custom-llms).
