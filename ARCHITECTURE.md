# Demonstration architecture: enumerate first, investigate second

**Goal:** show which obligations a historical publication introduced, how the mock organization documented them, and what an officer actually approved. The agent can seek evidence; it cannot decide what part of the publication to skip, sign off, publish a policy or create an owner task.

## System boundary: three agents, not three autonomous approvers

```mermaid
flowchart TD
  UI[React review and agent desk] --> API[FastAPI host]
  Monitor[Scheduled or manual website check] --> Lead[Publication lead for intake]
  Lead --> API
  API -->|PDF intake| Jobs[(Postgres case queue and versioned evidence)]
  Jobs --> INV[1 · Regulatory investigator]
  API -->|Employee question| QA[2 · Approved-policy assistant]
  API -->|Sample scan| PD[3 · Personal-data discovery]
  INV <--> EV[Vector and keyword search, then graph tools]
  QA <--> HB[Approved effective policy catalogue]
  PD <--> DB[Read-only schema metadata]
  INV --> Judge[Reopened evidence in a fresh judge context]
  Judge --> Officer{Officer review}
  Officer --> Audit[(Revision and decision log)]
  Audit -->|Eligible approval only| Task[Owner ticket and escalation outbox]
  QA --> Answer[Cited answer or referral]
  PD --> Flags[Field candidates or incomplete scan]
  INV -. spans and evaluations .-> OT[OpenTelemetry]
  QA -. spans and evaluations .-> OT
  PD -. spans and evaluations .-> OT
  OT --> LW[LangWatch]
```

The monitor is a scheduler, not a fourth agent. The evidence judge is a role inside investigation, not a fourth user-facing assistant. Retrieval labels are used **only after search** in a separate verifier; benchmark runs never create cases, tickets or approvals. [See the three agent traces and the separate retrieval benchmark](https://goldsharon.github.io/AI-Regulate/observability.html).

## Regulatory case life cycle

```mermaid
flowchart LR
  Event[Publication event] --> Bytes[Pinned regulator PDF]
  Bytes --> Host[Host parses pages and enumerates clauses]
  Host --> Inventory[One disposition per clause; zero or more anchored duties]
  Inventory --> Map[Investigator maps duties]
  Map <--> Evidence[Semantic search, control graph and opened passages]
  Map --> Check[Resolve exact quotes and registered owner]
  Check --> Judge[Fresh judge with reopened original records]
  Judge -->|Dispute or missing evidence| Map
  Judge -->|Supported interpretation| Review[Pending officer review]
  Inventory -->|Unclear or unmapped| Review
  Review --> Audit[(Postgres revisions and audit trail)]
  Audit -->|Approved actionable gap or high severity| Task[One internal ticket]
  Task -->|High severity only| Outbox[Per-recipient SMTP outbox]
```

**Discover.** The API accepts an allowlisted source and verifies its bytes. The real-PDF profile parses **eight pages across three RBI circulars**, including the ODR annex. Page-region profiles remove publishing furniture; printed numbering defines the clauses. No prewritten paragraph bodies or gold obligation IDs enter this parser. Document-specific page regions, excluded footnotes and historical/withdrawn editions are explicit limitations, not claims of general-purpose PDF/OCR support. Source ID, SHA-256, printed clause, physical page, and normalized text span bind a citation. The separate fictional fixtures cover amendment and withdrawal behavior.

**Represent.** The host gives the extraction model every source unit, in batches of five. Every ID gets `obligation`, `not_obligation`, or `unclear`. Duplicated/missing batch IDs cannot disappear; an unverifiable response becomes `unclear`. A clause can yield multiple independently anchored duties. Enumeration prevents *silent skipping*, not semantic omissions. All duties stay in the inventory even when mapping runs out of budget. Later publications remain invisible when investigating an earlier fictional instrument.

**Act.** The host opens initial semantic hits and their linked records. The investigator can rephrase a search, request other source passages, traverse policy/control/owner or amendment edges, or submit a proposal. The judge receives the claim and freshly reopened records, not the investigator conversation. The host verifies exact spans and the linked registered owner. Up to 24 duties per document enter mapping, three per group; each group gets at most four mapping turns with at most one evidence-judge call per turn. Unmapped items carry forward as officer follow-up, not as negative findings. PostgreSQL retains case receipts and decisions. The demo deploys one worker; the existing tested lease/idempotency code remains internal plumbing, not an additional service or a judging feature.

**Assurance.** When live judging is enabled, **Ragas Faithfulness** measures source support for the first supported draft per case. The employee assistant also uses **DeepEval Answer Relevancy**: does the answer address the question? This is not a correctness test. An offline or unavailable judge leaves its metric unscored, not zero. Using the same model family for investigation and grading is not independent corroboration. The 0.80 threshold is uncalibrated and advisory. A separate source-first benchmark reports clause-detection TP/FP/FN, precision and recall. These reference labels were prepared before predictions, **not adjudicated by a human compliance officer**. No population accuracy estimate follows from three chosen documents.

**Sign-off.** Approving an actionable gap or high-severity finding inserts one local ticket in the approval transaction. For high severity, the host snapshots the configured recipients into the outbox; a separate SMTP worker can only read committed approved escalations. A severity or interpretation edit invalidates the old judge and score; the revision stays pending. Rejection creates no ticket or email. The scripted demonstration uses a named synthetic officer in a disposable database, not a regulator or a real employee.

**Names.** “Astra” is this project's Azure OpenAI reasoning deployment (`gpt-6.2-astra`). “Ada” is its embedding deployment (`text-embedding-ada-002`, 1,536 dimensions). “Rook” refers only to a prior tool-loop design reference, not a runtime dependency, integration, or certification.

**Agent desk.** The monitor service polls the RBI notifications and SEBI RSS sources (hourly by default). The first successful poll records a baseline; later unseen official circular links enter the publication inbox. An unreachable source retains its last good snapshot. This is a discovery handoff, not arbitrary-URL ingestion: only supported pinned documents can enter the investigation pipeline. The employee assistant can open and return a complete approved, effective sample handbook clause or request clarification/refer the question. The discovery agent can inspect only table and column metadata in the pinned read-only sample SQLite database; the host requires a classification for every column or marks the scan incomplete. Neither assistant creates a finding, exception, task or approval. Each uses a bounded tool loop on the configured Astra deployment. Monitor reads do not use a model.

**Still outside the demo:** generic intake of newly discovered formats, a consolidated current-law/deadline register, and scanning production databases.
