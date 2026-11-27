# Clausework Lab · officer workbench

## Step 1 — architecture

This officer workbench supports historical RBI circulars and fictional amendment fixtures. The browser can request intake, read the case register and submit one human decision at a time. It does not interpret documents, run verification, produce trust scores, dispatch owner tasks or certify that an end-to-end investigation ran.

```text
Officer → React workbench → same-origin /api → Vite proxy → lab API
             │                                              │
             ├── intake: document → receipt                 ├── queues work
             ├── register: cases → findings / citations     ├── owns case state
             └── review: decision + revision + key          └── enforces review & task rules
```

| Boundary | Responsibility |
| --- | --- |
| `src/main.jsx`, `src/Workbench.jsx` | Workbench, intake, search/filter, navigation and write receipts. Refresh on load, manual request, reconnect or acknowledged write; no polling. |
| `src/useRegister.js` | Keep only the newest read response. Preserve the last successful in-memory snapshot and its timestamp on read failure. Pause writes while refreshing, offline, conflicted or more than five minutes out of date. |
| `src/CaseFile.jsx`, `src/model.js` | Show backend answers, connected citations and locators, separate citation and interpretation checks, score, steps and decision history. Bind drafts to finding ID and revision. |
| `src/api.js`, `vite.config.js` | Same-origin JSON requests, finite timeouts, no client caching, no automatic write retries. Server-side upstream configuration; never expose an officer key as a build variable. |

**Design:** Based on `nextlevelbuilder/ui-ux-pro-max-skill` at revision `11ca2b3bdd555649f278ee348c32a9302b24dcf1` (design-system query `regulatory compliance dashboard`, density 7, motion 2, variance 4; style query `internal operations dashboard`). The Swiss grid and blue palette are used for a workbench rather than a marketing landing page. Navy identifies the workspace; orange draws attention to the next pending review. The register and source library share the desktop grid; on phones the register comes first. Quotes are typeset separately from agent interpretations, and scores are explicitly advisory. Typography, SVG artwork and icons render locally without external requests.

Counts come only from the current API snapshot; a missing collection is not zero. The next-review shortcut selects the first pending finding in register order, not a model-assigned priority. It encodes both case and finding ID; a missing target cannot silently open another finding for sign-off.

Desktop navigation stays in a left sidebar; smaller screens use a modal drawer that closes with Escape. The case register (`#register`) and document intake (`#intake`) shortcuts move focus to their section, preserve workbench filters, and support browser Back. Opening the menu does not leave a case or discard a review draft.

## Run locally

From this directory, with Node 22.12+ (Node 24 tested):

```sh
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Both dev and preview proxy `/api` to `http://127.0.0.1:8791` by default. Set `API_PROXY` in the server environment or in a local `.env` and restart Vite to change it. No secrets belong in `.env` or `VITE_*` variables for this UI.

```sh
npm run build
API_PROXY=http://127.0.0.1:8791 npm run preview
```

Stop the dev server first, or specify another port with `npm run preview -- --port 5180`.

### Docker

Build with this directory as the context. The image serves the built assets with Vite preview as `node`; its default upstream is `http://api:8000`. For a standalone container, join the existing Docker network on which `api` resolves:

```sh
docker build -t clausework-lab-ui .
docker run --rm --network "$LAB_NETWORK" -p 127.0.0.1:8790:5173 \
  -e API_PROXY=http://api:8000 clausework-lab-ui
```

This is a localhost hackathon service, not an Internet-facing deployment.

## Contract and review semantics

- `GET /api/cases`: `[]` alone is an empty register. A transport failure, HTTP failure, malformed response or missing nested evidence has its own state. A failed refresh never replaces real data with a fabricated empty list. Missing findings, citations, history, or score are not treated as a passed check. A numeric score of `0` is shown as `0%`; a missing/null/out-of-range score is **Unknown**.
- `POST /api/events`: the source picker sends the configured `RBI-DEMO-1` through `RBI-DEMO-3` or `DEMO-VA-01` through `DEMO-VA-03` ID, not its display title. `{id,status}` is a receipt, not a completed case. One follow-up read, then manual refresh. No runtime fixtures or invented metrics.
- `POST /api/findings/{id}/review`: send `decision`, the displayed `revision`, `note`, and the actual `answer`/`action` values. Omit an absent/blank optional text field instead of inventing an action (the API rejects empty strings). Approve/reject use the original values, never unsaved edits. The `X-Officer-Key` header is set only on this POST. The password field is cleared at dispatch and unmounted on navigation; there is no storage, cookie, telemetry or logging of that key in the UI.
- Verified **covered** and **changed** findings can be signed off without an owner or action. Only the backend can dispatch an owner task for an actionable **gap**. An accepted decision is reported as a decision, not a task receipt.
- A material edit is **not** approval. Refresh to read the new revision. For subsequent approval, honor the server's `requires_attestation` flag (or edit history/invalidated check when absent). The officer must type a note starting exactly `Evidence checked:` and describe the evidence, including on non-gaps. The UI never inserts that attestation on the officer's behalf. Successful citation validation is not approval of an edited interpretation. The backend retains final authority on baseline verification and authorization.
- `409`/`412`: freeze writes; explicitly refresh and inspect the new revision. A different revision drops the old form and key. Ambiguous write failures are never automatically retried.

## QA

```sh
npm test
npm run build
npx playwright install chromium
npm run test:browser
```

Or use `CHROME_BIN=/usr/bin/google-chrome npm run test:browser` with an installed Chrome. The browser suite uses the **built** UI and launches its own preview on loopback port `5184`. Test routes intercept the API inside Chromium; they never enqueue real documents or send a real review. Domain tests cover trust, attestation, evidence completeness and serialization. Browser coverage includes refresh and conflict handling, transient keys, covered/changed sign-off, edits, rejects, mobile reflow, keyboard focus, and axe checks. Screenshots from the 320px and 1440px checks are written to ignored `qa-output/`. These tests exercise the UI contract, not a worker, database workflow, or full accessibility certification.
