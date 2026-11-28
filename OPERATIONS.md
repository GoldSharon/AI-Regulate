# Clausework Lab · operator handbook

For the judge walkthrough, screenshots and measured results, see the [project README](README.md).

**Two-version upload demo:** In **Add Source**, upload [Collateral release V1](sample_data/version-demo/Collateral-Release-V1.pdf) first (RBI; issue date `2026-10-01`), then [Collateral release V2](sample_data/version-demo/Collateral-Release-V2.pdf) (RBI; `2026-11-15`). Use a distinct title for each. Open a V2 finding and choose **Compare with an earlier uploaded PDF** → V1 → clause 1. The deadline for scheduling collection changes from 45 to 15 calendar days. Clause 2 stays the same, and V2 adds an overdue-case requirement in clause 3. Both PDFs are fictional, not RBI circulars; uploading them does not approve an internal policy change.

## Department dashboard

The landing screen (`/#dashboard`) and department shortcuts (`/#dept/RBI`, `/#dept/SEBI`, `/#dept/IRDAI`) read `GET /api/departments/overview`. Visible dashboards update every ten seconds and when the browser regains focus. They do not request the investigation transcripts or model evaluations. The existing intake, review, history, and mail workers remain intact in this dashboard release.

- The three review counts are **Pending**, **Approved**, and **Rejected**. Pending means awaiting an officer’s decision; these are not owner-ticket statuses.
- **Actively Scanned Website** at the bottom of the dashboard previews the first two sources in registration order. Their names link to the feeds; **More websites** opens the full registry. The dashboard refreshes every ten seconds while visible. Automatic monitoring means a schedule is enabled; **Scanning now** identifies checks actually in progress, even for a source outside the preview. A failed check is not reported as a successful scan.
- On the main dashboard only, **Sensitive data fields** counts contact, personal identifier and possibly personal fields in the latest completed sample database scan. It reads `GET /api/agents/discovery/summary` without starting a scan. A dash means no count is available; zero means a completed scan flagged no fields. Select the metric to open Data discovery and its scan history.
- Historical RBI catalogue sources have a known department. Other inputs use explicit `case_departments` assignments only. Legacy unassigned findings count in the overall totals, never in an inferred department.
- On a department dashboard, **List policies** shows each cited internal policy clause with its approved wording and policy source. It does not repeat the related findings. Select **Back** to return to the findings, their regulatory citations and review details, with your previous status filter intact.

### Compare a new rule with the baseline

Open **RBI**, **SEBI**, or **IRDAI** to see its findings on the department dashboard. The status filter defaults to **All** and also offers **Pending**, **Approved**, and **Rejected**. Select a finding to inspect its cited evidence. For findings across departments or the approved policy baseline, use **Compare rules** on Add Source. The comparison reopens the case's pinned evidence and displays the exact internal policy and incoming clause. An **Earlier regulatory rule** appears only for a cited, explicitly linked amendment or withdrawal, not a topic match. In the fictional supplier-access amendment, compare **7 days** with **24 hours**, inspect the weekly internal procedure, then open **Officer review**. Sign-off records a decision; it does not replace the handbook. Uploaded PDFs without verified predecessor links still support policy gap review.

For an uploaded PDF, **Compare with an earlier uploaded PDF** lets you select an older source and passage and inspect the wording differences. Sources dated on or after the incoming PDF and sources assigned to a different known department are excluded. This read-only comparison does not add an amendment edge, change a finding, or record an officer decision.

### Populate the dashboard with fictional cases

`sample_data/departments/` includes one short, clearly marked training PDF for each desk: **RBI** card authorisation, **SEBI** settlement disputes, and **IRDAI** claim payment complaints. Each has three numbered exercise clauses. These are not official circulars or examples of current law.

From `clausework-lab/`, use the same Compose project and environment as your running demo:

```bash
docker compose run --rm -T --no-deps -v "$PWD/sample_data/departments:/demo:ro" \
  -e PYTHONPATH=/app api python /demo/seed.py --apply
```

Omit `--apply` for a preview without database writes. The importer uses normal PDF intake, assigns each source to its named desk and returns its case ID. The running worker extracts the obligations and drafts findings, just as it would for an upload; live model calls can incur cost. Rerunning the importer with the same PDFs reuses the existing cases and does not reset officer decisions. No scores, approvals, tasks or emails are seeded. Open `/#case/<id>` to review a specific sample or `/#dashboard` for the department totals.

Start with **`ARCHITECTURE.md`**, **`public_demo/USAGE.md`** and **`verification/RESULTS.md`**. The minimum demo uses three real historical RBI PDFs and a mock bank handbook/register. The three fictional instruments are optional amendment/withdrawal fixtures. This folder does not migrate or write to the earlier applications.

**Model roles:** `AZURE_OPENAI_CHAT_DEPLOYMENT` selects Astra for investigation, independent evidence checking and optional metric judges. `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` selects Ada-002 for search only. Defaults mirror this workspace (`gpt-6.2-astra`, `text-embedding-ada-002`); if the portal shows `astra-6.2` and `ada-002`, use those exact deployment names instead. Ada requests omit the `dimensions` parameter and validate all 1,536 coordinates. No public OpenAI or local-model fallback.

## Start the isolated demo

From `clausework-lab/`, with Docker Compose and access to an Azure OpenAI v1 resource:

```bash
cp .env.example .env
sh verification/prepare.sh   # explicit HTTPS downloads of the three hash-pinned public PDFs
# Edit .env: set the Azure base URL and your two deployment names.
export LAB_DB_PASSWORD="$(openssl rand -hex 24)" OFFICER_KEY="$(openssl rand -hex 24)"
# Keep these stable while reusing the database. Use a secret store for future sessions.
read -rs -p 'Azure OpenAI key: ' AZURE_OPENAI_API_KEY; echo; export AZURE_OPENAI_API_KEY
docker compose up -d --build
```

Open `http://127.0.0.1:8790` (FastAPI health: `http://127.0.0.1:8791/health`). Supply the officer key in the review form; it is never forwarded to Azure. The API has no Azure key. This is a loopback, single-officer, synthetic-data demo, **not** a public multi-tenant deployment. With no Azure key the worker leaves cases queued; it will not substitute scripted findings. Recreate the worker after changing its environment.

1. Queue **RBI-DEMO-1**, **RBI-DEMO-2** and **RBI-DEMO-3** in the UI. They cover contactless authentication, payment disputes and return of property documents respectively. This is an as-issued simulation; the third source is marked withdrawn. The original PDFs are fetched explicitly and mounted read-only. The pinned page-region layouts are not a generic arbitrary-PDF adapter.
2. Open the **Clause inventory** and compare a finding with its original clause, approved policy and control row. A well-cited recommendation can still overstate a permission. To demonstrate amendment tracing separately, queue fictional **DEMO-VA-02**. Earlier documents can be read as evidence without a prior officer decision.
3. Edit a draft, refresh, verify the new revision and approve or reject with a reason. Approved actionable gaps create internal tickets, as do all newly approved high-severity findings. Inspect **Tickets & alerts**. Offline checks and synthetic expected results never populate the dashboard.

## Tickets and email escalation

**Hackathon shortcut: local inbox, no Gmail or email account.** From this directory, use the same Compose project name and database settings as your running app. Start capture mode:

```bash
docker compose -f compose.yaml -f compose.demo-mail.yaml up -d --build api ui demo-inbox mailer upload-inbox upload-mailer
```

Open `http://127.0.0.1:8025` in a second tab. Save `compliance-demo@example.test` under **Tickets & alerts → Severe alert recipients**. Start with an awaiting high-severity finding, inspect its clause, then approve with your officer key. Within a few seconds the local inbox should show **[HIGH] Approved regulatory ticket …**. Open it to show the revision, clause reference, owner, deadline and link back to the finding. Drafts and rejections do not send. If a ticket already says **Held**, set the list and choose **Queue held email** instead of approving it again.

Only the inbox web page is published, on host loopback. SMTP is confined to the shared loopback of the mailer and Mailpit; this override clears real relay credentials and configures no forwarding. No message reaches an external mailbox, even if you type a real address. Captured messages survive restarts in the `demo-mail` volume. Use the override whenever starting the demo mailer. To leave capture mode, stop `mailer` and `demo-inbox` with both compose files before starting a mailer from the base file; inspect queued alerts and recipient settings before enabling any external relay.

1. Under **Tickets & alerts → Officer controls**, enter the officer key, open **Severe alert recipients**, load the list, enter one mailbox per line, then save. The list starts empty. Addresses are not supplied by the model, inferred from a citation, or exposed in the public ticket queue.
2. Review a finding and its quoted clause. Severity is an operational assessment, not the regulator's opinion. To change it, choose **Edit**, select the severity, and save a revision with a reason. Approval of an edited revision still requires the evidence attestation. Neither edits nor rejections create email.
3. On officer approval, a **high** finding creates one open ticket and queues one email per configured recipient in the same database transaction. Non-high actionable gaps still create tickets but send no email. A high ticket without recipients is **held**; configure the list and explicitly choose **Queue held email** on that ticket. Replacing a list does not redirect mail already queued. Pre-existing approvals are not mailed retroactively.
4. Configure `SMTP_HOST`, `SMTP_FROM`, `SMTP_PORT` (587 for STARTTLS or 465 for implicit TLS), `SMTP_SECURITY` (`starttls` or `tls`), and the relay credentials `SMTP_USERNAME` and `SMTP_PASSWORD` if needed. Set `TICKET_APP_URL` to a dashboard address your recipients can reach for a direct finding link. Keep secrets outside source control and run `docker compose up -d --build mailer`. Without a configured relay, queued messages wait. The worker does not need model credentials. `SMTP_SECURITY=local` is for a loopback-only test sink, never a remote plaintext relay.
5. Track work **Open → In progress → Resolved**. The ticket history records transitions and notification outcomes. **Accepted** means the SMTP relay accepted the message, not that it reached an inbox. Explicit failures can be retried by an officer. An ambiguous disconnect or a crashed in-flight attempt is marked **uncertain** rather than automatically sent twice; verify it with the relay operator.

For a read-only, zero-spend demo of the recorded live run, open `artifacts/recorded-run/replay.html`. To capture your own run, use `python -m verification.report capture --base http://127.0.0.1:8791` with the PDF parser installed and `PUBLIC_DEMO_CACHE` pointing at the same PDFs. `python -m verification.report replay` checks the local snapshot and regenerates the page without the API or Azure. Raw transcripts and quotes stay local; the compact receipts in `verification/` contain metrics and IDs instead.

## Dashboard and source center

Department mail uses a **separate local Mailpit**, `http://127.0.0.1:8026` (`UPLOAD_INBOX_PORT` overrides the port). In **Add Source → PDF document**, choose the receiving department for a file or an official PDF URL. Each case has two distinct notification stages:

- **Upload receipt:** goes to `rbi@example.test`, `sebi@example.test` or `irdai@example.test` when the PDF is accepted. Resubmitting the same PDF returns the original receipt; a conflicting department is rejected.
- **Approval request:** when a case has findings awaiting sign-off, only the assigned department's approver (`rbi-approver@example.test`, `sebi-approver@example.test` or `irdai-approver@example.test`) gets the case link and pending count. The upload mailer also picks up existing pending cases when it starts; it skips unassigned cases and does not send a second request on re-upload or restart. Decisions still require officer credentials in Clausework.

Mailpit captures all demo recipients in one inbox. Search e.g. `to:rbi-approver@example.test` to isolate the RBI approver's mail. Neither message attaches the PDF or grants approval. Post-approval high-severity ticket alerts still use the original inbox on port 8025.

**Accept or decline from Mailpit:** Open the original department approval email in the local inbox on port 8026. Select **Accept** or **Decline**, choose a finding if prompted, check its cited clauses, and confirm. No officer key is needed inside this demo inbox; the confirmed reply is threaded and recorded as the department’s **demo mailbox**, not a named person. Anyone with access to this shared local inbox can act as a demo approver: do not expose it publicly or use it for production sign-off. The server checks the captured message against the delivered request and rejects mismatched, ambiguous or stale approvals. The original citation stays unchanged. Intake receipts have no decision buttons. Direct Clausework reviews and mail-client replies still require officer credentials. High-severity approvals retain their usual ticket and alert rules.

For a mail client already connected to the department Mailpit SMTP sink, **Get code for an email client** authorizes without sending: reply to the original thread from the specified alias and paste the supplied body above any quoted text. The single-use code expires in ten minutes and is bound to the selected finding, revision, exact decision and note. Forged sender headers or an `Approved` message without authorization cannot grant sign-off. The default demo does not expose SMTP externally or require Gmail; use the built-in sender in a browser-only demo.

**Add a source** opens `/#sources`, with two choices:

- **PDF document:** upload a text PDF or paste a direct official PDF URL, enter its title and issue date, then open the case receipt. The worker inventories the extracted passages, searches the internal mock policies and controls, and drafts findings for officer sign-off. The original PDF is retained with a content hash. The general parser accepts up to 5 MiB, 40 text-bearing pages and 120 passages; it does not do OCR. Page/passage locators and normalized quoted text are available for review. Reimporting identical bytes with the same issue date returns the existing case.
- **Regulator website:** save an official RBI, SEBI or IRDAI HTTPS feed or supported publication listing. Choose **Manual only** or an automatic check interval (5 minutes to 7 days). **Fetch now** works in either mode. The monitor service must be running for scheduled checks. The first successful check establishes a baseline, and later unseen links are new leads. Fetch failures remain visible. Open an HTML lead to locate its PDF, or use **Prepare PDF intake** on a direct PDF lead. Discovery never grants sign-off or creates a task.

Dashboard metrics distinguish source investigations from individual obligations and findings. Mapping coverage counts inventoried duties with a mapped draft; citation coverage counts findings with verified quoted evidence. Review completion counts approvals and rejections, not remediation. Rejected gaps are excluded from risk totals. Overdue work counts only open owner tasks with an explicit ISO calendar date before today (UTC), not event-relative deadlines. The advisory mean excludes unscored findings and displays its sample size; missing data and undefined rates are shown as a dash rather than a fabricated zero.

**Findings and sign-off** shows clickable total, awaiting, signed-off (approved only), and rejected counts. Select a bar to inspect the same findings by assigned department/owner, intake institution/business unit (e.g. SBI), or issuing regulator. Each detail links to the exact finding. Use the optional institution field in PDF intake for new cases. Untagged institutions, unknown issuers and fictional instruments are labelled separately; a bank name in a title does not establish attribution.

## Evaluation and observability

Open **AI agents** in the sidebar (or mobile Menu):

- **Employee Q&A** (`/#assistant`): ask “Can we store customer data in Mossquill Desk?” or “How do customers report a failed transfer?” The model must open an approved, effective staff handbook or operating-policy clause before citing it. Open the original to verify its exact wording. Without applicable evidence the assistant asks for clarification or refers to the policy owner. The last three completed turns provide topic hints, not evidence. **Response metrics** shows the evaluation for each reply. **New chat** clears the in-memory conversation without deleting its private version history.
- **Personal-data discovery** (`/#discovery`): select **Contact and service catalog** (pinned SQLite file) or **Insurance claims intake** (synthetic, empty in-memory SQLite database), then **Scan sample database**. The model inspects table names, column names and types, never records. It must account for every field to complete. Results distinguish flagged candidates, unclear fields and fields with no schema signal. Scan history belongs to the selected database; the main dashboard reports the latest completed scan, not a sum across databases. No model classification is a legal determination.

The `agents` FastAPI service runs both tool loops. The separate regulator monitor (`/#monitor`) checks for new publications without an Azure key. For local Vite, `AGENTS_PROXY` defaults to `http://127.0.0.1:8792`. Both services are configured in Compose. The default monitor interval is one hour (`MONITOR_INTERVAL_SECONDS`, minimum five minutes).

If the demo UI and the running `agents` service belong to **separate Compose projects**, include `-f compose.split-agentdesk.yaml` after the other Compose files whenever recreating the UI. Using the demo’s existing project name and env file, run `docker compose -f compose.yaml -f compose.demo-mail.yaml -f compose.split-agentdesk.yaml up -d --no-deps ui`. This connects just the UI to the existing agent network (`clausework-agentdesk_default`, configurable with `AGENTDESK_NETWORK`) without starting duplicate agents or changing either database. Verify through the dashboard port: `curl -fsS http://127.0.0.1:8790/api/agents/discovery/databases`. Single-project installs do not need the extra file.

- Set `INSTALL_ASSURANCE=1` and `ASSURANCE_LIVE=1` in `.env`, then `docker compose up -d --build worker` for **one sampled Ragas faithfulness assessment per document**. Other findings have a null score. Default is off; the standalone full assurance CLI retains DeepEval for separate experiments. Inspect `assurance/README.md` for exact APIs, dependencies and failure behavior.
- The worker emits metadata-only OpenTelemetry spans for case, Astra decisions, tool execution, embedding calls, metric status and trust. Set `LANGWATCH_OTLP_ENDPOINT` to your reachable LangWatch **full** `/api/otel/v1/traces` URL and export `LANGWATCH_API_KEY` (project API key for `X-Auth-Token`); recreate the worker. No prompt, source text, row values or model responses are attached. Trace delivery is not proof of a persisted officer decision.
- Existing Helm assets: `/home/ubuntu/Desktop/Gold_Sharon/POC/LangWatch/k8s/`. Use `kubectl get svc -A` to identify the actual release and service when your cluster is running. Prefer an authenticated HTTPS ingress reachable from Docker. `localhost` inside the worker is the container, not the host's port-forward; on Linux a host loopback-only forward is not reachable at the Docker bridge gateway. Do not expose an unauthenticated forward on all interfaces. No Kubernetes installation or cluster changes are required for the core demo.

## Verify without model spend

```bash
python3 evidence/validate.py
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pip install --require-hashes -r public_demo/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
(cd ui && npm ci && npm test && npm run build)
```

The tool-loop tests use scripted **test doubles**, never as an application provider. `LAB_TEST_DATABASE_URL` enables the retrieval and review integration tests; point it only at a **disposable** PostgreSQL server with pgvector and a role permitted to create temporary test databases. `docker compose down` stops only this project; keep its volume if you need review history.

## Retained business state

Open a case → **Version history**. Select a saved version and **Compare with** an earlier one, or copy **Link to this version**. Archived findings cannot be approved, edited, or rejected. Case versions count committed changes to the whole case; the revision beside a finding counts just its officer edits and decisions. A replayed intake, rejected write, or lease heartbeat creates no version.

PostgreSQL retains full snapshots (source fingerprint, clause inventory, in-progress mapping batches, findings, verbatim citations, verification and trust, officer decisions and assigned tasks). Deferred triggers capture the final state in the same transaction as the change. Existing cases/feeds start with a labelled migration baseline, not a fabricated timeline. Versions are local to each case, employee-answer stream, sample scan stream, or regulator feed, not a global rewind across services.

**View version history** on the agent pages shows completed, started and failed runs, or each feed check including corrected notice titles. Policy history uses a private browser key; clearing local site data loses access to that browser's stream. Employee question text, customer rows, private model reasoning and credentials are not part of the archive. A crashed run can remain `run_started`; it is not represented as completed. The archive freezes results and cited text, not copies of arbitrary external websites or every PDF edition.

History survives application/container restarts when the PostgreSQL volume is retained. Ordinary SQL `UPDATE`, `DELETE`, and `TRUNCATE` against the version table are rejected. This is not an off-site backup or protection against a database owner disabling triggers: back up the database/volume, restrict database-owner access, and do not remove the volume to reset the application if the history must be kept.

## Policy evidence and scores

Ask the employee assistant about Mossquill Desk. **Open original handbook** opens the approved fictional handbook at its content-addressed URL; **Verbatim passage and source details** gives the exact quote, clause, edition, effective date, line and SHA-256. The original approved file bytes are retained in PostgreSQL; a later edition does not replace them. Pending policies are not served. Links to an archived edition are historical evidence, not proof that the edition is still in force.

For grounded answers the host reopens the approved source and compares the quote exactly. Ragas faithfulness (support in the passages) and DeepEval answer relevancy (response to the question) run without a reference answer. The advisory score is the minimum of the two; if either judge fails, it is **not scored**, never zero by default. Referrals have no score. Judging uses the configured model deployment and may incur cost. Set `POLICY_EVAL_LIVE=0` for a zero-judge-call deployment. The workbench shows aggregate counts and denominators. No score grants permission or signs off a finding.

### Agent traces and evaluations

Application traces below omit source content. For a **separate, explicitly opt-in** retrieval trace containing actual text, see the [synthetic retrieval benchmark](verification/RETRIEVAL.md). It accepts only a pinned, public fixture and fixed questions; it never exports uploaded circulars, employee conversations or database rows.

| Trace to search for | Evaluations attached to the trace |
| --- | --- |
| `policy.answer` (Employee Q&A) | Verified approved-source citation, Ragas faithfulness and DeepEval answer relevancy for grounded answers. Referrals are not scored. |
| `discovery.scan` (personal-data discovery) | Field-level precision and recall against fixed labels for both sample databases. The target is detection of potentially personal fields, not a legal verdict. Unclear fields are not flagged; incomplete scans or changed schemas are not scored. Zero predicted positives makes precision undefined, not 100%. |
| `compliance.investigate` (regulatory case worker) | Citation checks and, when enabled, one sampled Ragas faithfulness assessment per case. A score never approves a finding. |

LangWatch and Langfuse use **separate project keys**. Configure either or both on `agents` and `worker`. LangWatch takes `LANGWATCH_API_KEY` and the full `LANGWATCH_OTLP_ENDPOINT`; Langfuse takes `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY`. Keep keys out of source control. For the local Helm/k3d install on port 5560, `compose.langwatch-local.yaml` connects only the two exporting services to the existing `k3d-langwatch` Docker network. With the LangWatch key supplied privately, add `-f compose.langwatch-local.yaml` to your existing Compose invocation when recreating them. For split deployments recreate only `agents` in the agentdesk project and only `worker` in the case project; preserve each project's existing environment and use `--no-deps`.

Ask the employee a test question or scan a sample database. Each API response includes `trace_id` if tracing is enabled. Search that ID in the chosen project's Traces view to see the model calls, tools and evaluation. For cases search `compliance.investigate` by `app.case.id`. Scores are computed by Clausework; LangWatch receives custom evaluation events, not raw content for a second remote judge. Only identifiers, tool names, statuses, usage and numeric measurements are exported: no prompts, answer text, policy passages or row values. Delivery is best effort; a configured exporter or a trace ID alone is not proof of receipt. PostgreSQL retains the local results.

Run the repeatable PDF/evidence acceptance test with `python -m unittest discover -s tests -p test_demo_acceptance.py`. It requires the local recorded run and three verified PDFs. For the **live**, potentially paid browser test, run `CHROME_BIN=/usr/bin/google-chrome node tests/live-policy.mjs` from `ui` with the local demo up: policy question → open original → verify bytes and both metrics → dashboard → sample database scan → feed health. It does not review or approve a live case.
