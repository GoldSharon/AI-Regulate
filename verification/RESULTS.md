# End-to-end verification · 27 November 2026 (UTC)

**Functional workflow: passed with live Azure models. Interpretation quality: imperfect.** Playwright queued three real RBI PDFs from the React workbench via its real FastAPI proxy; one worker used `gpt-6.2-astra` and `text-embedding-ada-002`. No model responses or browser routes were mocked in this run. The UI, API and worker ran on the host; PostgreSQL 17 + pgvector ran in a disposable Docker container. A separate container build verified all three PDFs parse in the non-root API image. The existing projects were not used for test writes. This was an as-issued historical simulation with synthetic policies, controls and officer identity, not a legal sign-off.

## What the measurements establish

| Historical RBI instrument | Parsed clauses | Detection TP / FP / FN | Clause precision / recall | Extracted duties → mapped drafts | Re-resolved citations | Sampled Ragas faithfulness |
|---|---:|---:|---:|---:|---:|---:|
| Contactless authentication | 4 | 1 / 0 / 0 | 100% / 100% | 3 → 2 | 9 | 1.00 |
| Payment dispute resolution | 15 | 11 / 0 / 0 | 100% / 100% | 20 → 19 | 99 | 0.167 |
| Return of property documents (withdrawn PDF) | 10 | 6 / 1 / 1 | 85.7% / 85.7% | 13 → 12 | 51 | 0.20 |
| **Total / micro** | **29** | **18 / 1 / 1** | **94.7% / 94.7%** | **36 → 33** | **159** | **3 drafts scored; 30 not scored** |

The denominator is the **29 numbered or opening body/annex paragraphs** in the source profiles across eight pages; it is not every heading or footnote. All received a disposition. The reference has 19 positive and 10 negative clause IDs. It was prepared from the sources before predictions and is not read by the worker (file SHA-256 `03dcc67c0b7d0c22db21fbb3399d15caffb3f747ca43032120ca47d3f0c7c27b`). It is **not independently human-adjudicated**. The percentages do not measure atomic-duty recall, policy-mapping accuracy, or performance on unseen PDFs.

- **False positive:** the extractor marked the lending instrument's opening background paragraph (§1) as operative.
- **False negative:** it did not mark lending §8 (preservation of other remedies) as an obligation under the reference rubric. An exhaustive inventory exposes this disagreement; it does not prevent it.
- **Abstentions in mapping:** one extracted duty per document had no accepted mapping. The case note and inventory retain them for an officer. See `live-receipt.json` for IDs.
- **Score failure worth showing:** the contactless draft earned **1.00 faithfulness** but proposed a gap because the mock policy required authentication below a *permitted* ceiling. The synthetic officer rejected the classification. A faithfully supported description does not establish that a stricter internal control is a regulatory violation. The two other sampled scores were below the advisory 0.80 threshold. Nothing was auto-approved.

## Observed side effects

The fresh API readback showed no tasks before sign-off. Browser rejection of finding `82ac9806-bb0c-4338-ab0c-7a17c0527a73` created none. On ODR Annex §2.1, the synthetic officer edited a proposed improvement to the manual case-creation control: revision 2 stayed pending and created no task. Approval of revision 3, with an explicit evidence attestation, produced **exactly one task** for **Disputes Operations** (`e4f161bd-61df-4ef5-a681-063b1ebf58bd`). Both attempts to submit a stale approval returned HTTP **409**; the task count stayed one. Re-posting all three intake events returned their original case IDs. Other pending drafts were deliberately **not** mass-approved.

## Replay and verification boundary

`live-receipt.json` is the compact, shareable report. The complete local API snapshot and self-contained **read-only replay** are `../artifacts/recorded-run/snapshot.json` and `../artifacts/recorded-run/replay.html`. Expand a finding for its exact quotes and decision history; the original PDF locator and hash can be checked without another model call. Keep these local rather than redistributing regulator text. Snapshot SHA-256 (canonical payload): `826f62c6464d97864def687e92bfad89e10e7dde8b2ae88e0de7b2cdd588676c`. This is an integrity checksum, not a signature.

The first UI queue receipt was at **17:32:45 UTC**. The last case handoff was at **17:38:38 UTC**. Model calls cost money and decisions can vary across live runs. This result establishes the public-PDF intake → investigation → real review UI → audit/task path, not legal accuracy or generic PDF ingestion. LangWatch export was optional and **not exercised against a live collector in this run**. Ragas ran live; DeepEval's separate full-profile API was verified with its locked SDK and mocked transport, not counted as independent live corroboration.
