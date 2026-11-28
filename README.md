# Clausework Lab | AI Regulatory Change & Compliance Copilot

**When a circular changes, which internal control needs to change, who owns it, and can an officer verify why?** Clausework takes an incoming rule from a PDF or regulator website, compares its obligations with approved policies and controls, and drafts a cited action for the responsible owner. The agents investigate. **Only an officer signs off.**

**[Open the judge demo →](https://goldsharon.github.io/AI-Regulate/)** · [Three-agent architecture](https://goldsharon.github.io/AI-Regulate/observability.html#architecture) · [LangWatch: retrieved chunks and scores](https://goldsharon.github.io/AI-Regulate/observability.html#retrieval) · [Screenshot gallery](docs/GALLERY.md) · [Run locally](#run-the-full-app)

The public demo is a navigable, read-only capture of the working product. No login, API key or model spend is needed. Uploads, live model calls and officer decisions run in the local app, not on the public site.

[![Compliance dashboard with overall review counts, RBI, SEBI and IRDAI departments, and regulator website monitoring](docs/judge/screens/dashboard.png)](https://goldsharon.github.io/AI-Regulate/#dashboard)

## Three minutes at the judges’ table

| Stop | What to try | What to look for |
|---|---|---|
| **1 · Bring in a rule** | [Add Source](https://goldsharon.github.io/AI-Regulate/#source) accepts a text PDF or an official PDF URL. The [website monitor](https://goldsharon.github.io/AI-Regulate/#monitor) supports manual and scheduled checks. | A notice is a lead, not an obligation. A failed fetch is shown as failed, not as “no change.” |
| **2 · Follow one finding** | Open a department, select a finding, and [compare the old and incoming clauses](https://goldsharon.github.io/AI-Regulate/#amendment). | The supplier-access example changes **7 days to 24 hours**. The cited internal policy, control, system and owner explain the operational impact. |
| **3 · Challenge the agent** | [Reopen the evidence](https://goldsharon.github.io/AI-Regulate/#citations), inspect the proposed action, then [review the decision screen](https://goldsharon.github.io/AI-Regulate/#review). | Approve, edit or reject. An approved actionable gap creates an owner ticket; the decision and earlier versions remain auditable. **Approved is not the same as remediated.** |
| **4 · Inspect the AI** | Open the [LangWatch trace explorer](https://goldsharon.github.io/AI-Regulate/observability.html). | Follow extraction → retrieval → mapping → evidence judge. A verified citation and a weak faithfulness score can coexist. |

**Try a new rule yourself.** In the local app, upload [Collateral release V1](sample_data/version-demo/Collateral-Release-V1.pdf) with issue date **2026-10-01**, then [V2](sample_data/version-demo/Collateral-Release-V2.pdf) with **2026-11-15**, both to **RBI**. Open a V2 finding → **Compare with an earlier uploaded PDF** → V1 → clause 1. The scheduling deadline drops from **45 to 15 calendar days**; clause 2 is unchanged; clause 3 adds a **two-business-day escalation**. These are fictional training circulars, not RBI requirements. Selecting an older PDF compares wording; it does not establish legal supersession.

## What makes it agentic?

The host makes coverage mandatory: every enumerated source passage gets a disposition. The **investigator** then chooses its next evidence step—search again, open a passage, traverse a graph edge, or abstain. PostgreSQL holds both the **pgvector semantic index** and the **graph of document, policy, control, system and owner relationships**. A separate judge context reopens the pinned sources. A model-generated quote that cannot be resolved verbatim cannot become a verified finding. The investigator and judge can use the same model deployment; they are not independent model families.

[![Three agent lanes: regulatory investigation, approved-policy Q&A and schema discovery; a shared observability layer and an officer-only sign-off boundary](docs/judge/screens/architecture.png)](https://goldsharon.github.io/AI-Regulate/observability.html#architecture)

Two things are **hybrid** here. First, deterministic code inventories every clause, verifies quotes and enforces sign-off; the model chooses its next investigative tool. Second, the investigator ranks internal passages using vector similarity **and** keyword matching, then follows explicit graph edges to check relationships. Employee Q&A opens clauses directly from an approved catalogue; discovery reads schema metadata. Neither is a vector search over customer data. [Architecture and data-flow diagram](ARCHITECTURE.md)

| Employee Q&A | Personal-data discovery | Officer workflow |
|---|---|---|
| [![Employee chat with approved handbook citation and expandable evaluation scores](docs/judge/screens/employee.png)](https://goldsharon.github.io/AI-Regulate/#employee) | [![Sample database scan showing flagged fields and their categories](docs/judge/screens/discovery.png)](https://goldsharon.github.io/AI-Regulate/#discovery) | [![Officer review with cited evidence and decision controls](docs/judge/screens/review.png)](https://goldsharon.github.io/AI-Regulate/#review) |
| “Can we store customer data in Mossquill Desk?” The assistant must open an approved, effective policy and cite it, or decline to infer permission. | Scans **schema metadata only** on two sample databases. Flags are candidates for privacy review, not legal determinations. | Compare evidence, assign severity, review versions and track owner work. [Mailpit](https://goldsharon.github.io/AI-Regulate/#mailpit) demonstrates department-specific approval email without sending real mail. |

## LangWatch: what happened inside the model run?

[![Native LangWatch trace with the supplier-access question and expanded passages from policy P-17 and control C-17](docs/judge/screens/langwatch-native-context.jpg)](docs/judge/screens/langwatch-native-context.jpg)

**From the LangWatch console:** the expanded retrieval context shows the fictional handbook’s seven-day deadline (`P-17`) and the control owned by Identity Operations (`C-17`). Two of the three retrieved passages were relevant; the third was a bulletin notice. [Inspect all three passages and their scores](https://goldsharon.github.io/AI-Regulate/observability.html#query-access).

[![Read-only visualization of a real LangWatch regulatory trace, including extraction, mapping, evidence judging and per-finding evaluations](docs/judge/screens/langwatch.png)](https://goldsharon.github.io/AI-Regulate/observability.html)

The trace explorer is **our read-only rendering of LangWatch API results**, not a mock trace or a public admin console. We read back the trace IDs and evaluations from the intended project after ingestion. The published [JSON receipts](docs/judge/trace-receipts.json) contain span names, timing and scores—not prompts, policy text, customer rows or credentials. Langfuse can receive the same OpenTelemetry traces as an optional second destination.

| Verified demo run | What was measured | How to interpret it |
|---|---|---|
| [Regulatory investigator](https://goldsharon.github.io/AI-Regulate/observability.html#regulatory) | Both findings had verified citations. Sampled Ragas faithfulness: **0.57**; the second finding was **unscored**. | Exact provenance is not proof that the interpretation is sound. A skipped evaluation is not zero. |
| [Employee Q&A](https://goldsharon.github.io/AI-Regulate/observability.html#employee) | Citation verified; Ragas faithfulness **1.00**; DeepEval answer relevancy **1.00**. | One grounded response to a sample question, not an accuracy claim for the whole assistant. |
| [Personal-data discovery](https://goldsharon.github.io/AI-Regulate/observability.html#discovery) | Flagged-field precision **1.00**, recall **1.00** on the labelled claims sample. | Deterministic comparison against known sample labels, not a guarantee on unseen databases. |

## How do we know it is good?

**1. Did retrieval find the right evidence?** We ran three natural-language queries and one keyword control through the same SQL and embedding deployment as the regulatory investigator. Each had two pre-labelled relevant passages. Across four queries, **Precision@3 = 0.67** (8 of 12 returned slots relevant), **Recall@3 = 1.00** (all 8 expected hits found) and **MRR@3 = 1.00** (a relevant passage ranked first each time). This is a tiny fictional benchmark with repeated topics, not a production accuracy estimate.

[![Supplier-access query: ranked handbook and control chunks, a bulletin distractor, and the three retrieval metrics read back from LangWatch](docs/judge/screens/retrieval.png)](https://goldsharon.github.io/AI-Regulate/observability.html#query-access)

**What to point at:** In the [supplier-access trace](https://goldsharon.github.io/AI-Regulate/observability.html#query-access), `P-17` contains the actual seven-day handbook rule, `C-17` identifies Identity Operations’ weekly control, and `P-31` is about bulletin notices. The system shows the distractor instead of hiding it. In the [keyword control](https://goldsharon.github.io/AI-Regulate/observability.html#query-keywords), inspect both vector and keyword ranks. A fusion score orders candidates; **it is not a trust score**. [Read the LangWatch-generated digest excerpt](docs/judge/screens/langwatch-digest.png) · [Inspect the exact returned data](docs/judge/retrieval-receipts.json) · [Reproduce the benchmark](verification/RETRIEVAL.md).

**2. Does the evidence support the answer?** For grounded employee answers the advisory score is the lower of Ragas faithfulness and DeepEval answer relevancy, after exact citation verification. Regulatory findings use sampled faithfulness; discovery uses the lower of precision and recall on its labelled fixture. If a required score is unavailable the composite stays **unscored**, not zero. A **0.80** review threshold is an uncalibrated triage rule for judged text, not an 80% probability of legal correctness. A reviewer can reject a high-scoring finding.

**3. Did we miss any obligations?** A retrieval hit or an excellent answer score says nothing about a skipped clause. The separate three-circular benchmark below measures misses as well as correct detections.

## What we verified on real circulars

In a separate recorded end-to-end run, the team ingested **three historical RBI PDFs**, dispositioned **29 source units**, extracted **36 duties**, produced **33 mapped drafts**, and re-resolved **159 citations**. Three duties had no supported mapping and stayed visible. Clause detection achieved **94.7% precision and recall** (18 true positives, one false positive, one false negative) against a source-first reference on these three documents—not independently adjudicated legal accuracy. One finding scored 1.00 on faithfulness but was rejected by the demo officer because the internal control was stricter than a permitted ceiling.

[Per-document results and disagreements](verification/RESULTS.md) · [Machine-readable benchmark](verification/live-receipt.json) · [Employee and discovery acceptance checks](verification/POLICY-ACCEPTANCE.md)

## Run the full app

**Stack:** Python, FastAPI, PostgreSQL with pgvector, React, Tailwind, Docker Compose, Azure OpenAI chat and embeddings. LangWatch and the Mailpit demo inboxes are optional. Use synthetic internal data; model and evaluator calls may incur charges.

1. Clone this repository. From its root, run `cp .env.example .env`. Set `AZURE_OPENAI_BASE_URL`, `AZURE_OPENAI_CHAT_DEPLOYMENT`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` and `AZURE_OPENAI_API_KEY` for your Azure resource. Add strong, separate `LAB_DB_PASSWORD` and `OFFICER_KEY` values; retain them across restarts. Never commit `.env`.
2. Run `sh verification/prepare.sh` to download and verify the three historical PDFs, then `docker compose up -d --build`. For a first run without the optional live Q&A judges, set `POLICY_EVAL_LIVE=0` before building.
3. Open `http://127.0.0.1:8790`, choose **Add Source**, and upload a fictional V1/V2 PDF. New investigations need working chat and embedding deployments. The no-key alternative is the public tour above.

[Operator handbook: setup, evaluation, mail, testing and backups](OPERATIONS.md) · [Architecture](ARCHITECTURE.md) · [Public PDF sources](public_demo/USAGE.md) · [Share a judge link with GitHub Pages or zrok](docs/SHARING.md)
