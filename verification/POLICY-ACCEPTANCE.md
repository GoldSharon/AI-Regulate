# Demo acceptance · 27 November 2026

## Fresh live checks

The React workbench at `127.0.0.1:5185` used the real FastAPI agent service, PostgreSQL, and the configured Azure deployment. No route, answer, judge, or handbook response was mocked in `ui/tests/live-policy.mjs`.

| Test | Observation |
|---|---|
| Ask “Can we store customer data in Mossquill Desk?” | The agent opened and cited `P-24`; its answer matched the approved fictional handbook `DEMO-HB-01` v1.0 §9, line 15. The browser opened the original file and verified both the exact line and the full-file SHA-256. |
| Evaluate without a labelled answer | Ragas faithfulness **1.00**, DeepEval answer relevancy **1.00**, advisory minimum **1.00**. The dashboard had **2/2** fully scored, exact-citation-verified answers after the API and browser checks. Both used the same example and judge deployment; this is not an accuracy benchmark. |
| Scan the sample database | The live agent completed all **6** schema fields and flagged personal-data candidates without reading customer rows. |
| Monitor regulators | RBI recorded a successful poll. SEBI was unavailable from the monitor; the UI reported the failure rather than reporting “no new circulars”. The monitor is a publication inbox, not automatic interpretation or approval. |
| Fetch from regulator websites | Downloaded the three allowlisted RBI PDFs into a fresh empty cache and verified their byte counts and SHA-256s. Website intake is limited to supported sources. |
| Export custom scores | Two local test collectors received the same OTLP trace ID. The Langfuse protocol test received linked numeric scores (including a genuine zero); LangWatch received custom evaluation events with missing metrics marked skipped. **Neither external project was configured** during the live checks; no external dashboard delivery is claimed. |

## Regulatory workflow: replay against original evidence

`tests/test_demo_acceptance.py` checks the retained real investigation against the pinned original PDFs and the mock handbook/control register, not merely the receipt's totals. This is not a claim that all three live investigations were rerun today during the policy test.

| Required behavior | Checked evidence |
|---|---|
| Extract what, who and when; exact regulatory clause for every finding | All 3 RBI circulars, 29 inventoried source units, 36 extracted duties, 33 mapped drafts and 159 re-resolved source quotes. Each finding had an actor, deadline field and regulatory citation. Unknown and event-relative deadlines are not fabricated dates. |
| Map and flag gaps | Each case cited mock handbook and control-register records. Cited controls resolved to named systems and owners: e.g. POS Switch, Claims Portal and Loan Vault. Gaps had severity; three duties had no supported mapping and remained visible for review. |
| Draft plans for owners | Every recorded finding included an interpretation, owner and action field. One approved actionable gap created a task for Disputes Operations. A draft is not a dispatched task. |
| Officer review and audit | The recorded UI run contains edit, approve and reject decisions. Real-PostgreSQL integration tests also checked immutable versions, stale writes, and atomic task creation. The live workbench shows an obligation register with review status, severity, owner and deadline; review approval does not mean remediation is complete. |

The source-first clause-detection reference gave **94.7% precision and recall** on these documents. This is not a measure of legal correctness, performance on unseen sources, or performance of the employee assistant. See `RESULTS.md` for disagreements and unscored drafts.
