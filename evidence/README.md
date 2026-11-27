# Clausework fictional evidence pack

Scenario snapshot: **2026-04-10**. Copy this directory as a unit; paths are relative to its root. All instruments, organizations and systems here are fictional. No network, database server or office application is needed.

| Consumer | Give it | Do not give it |
| --- | --- | --- |
| Investigator | `index.json` and read-only access to the seven `sources/` files as needed; use `manifest.json` for source lookup and dates | `evaluation/`, this guide, the validator, checksum list, or the upstream guide/manifest as retrieval context |
| Employee Q&A | Only `internal` rows with `kind=policy`, `status=approved`, and non-null `effective <= as_of` | Proposals (even newer ones), circulars, control records and schema metadata as employee-policy authority |
| Officer or offline evaluator | `evaluation/officer-memo.md` (interpretation), `evaluation/ground-truth.json` (answer key) | Do not ingest either into search, graph evidence or investigator prompts |

## Runtime contract

`index.json` contains exactly `clauses`, `internal`, and `edges` arrays. Join each row's `document` to `manifest.artifacts[].id`; open its `file` relative to this directory. Every row has a globally unique `id`, a human-readable `locator`, and `text`. PDF passages join visual line wraps without changing words or punctuation. HTML omits markup. Register text is six actual cell values separated by tabs, in the order shown in `Controls!A1:F1`. Database passages are exact `main.sqlite_schema.sql` strings, not data samples.

Every edge is `source → relation → target` between two indexed IDs, never an implicit owner or system endpoint. `amends_in_part`, `withdraws_in_full` and `references` encode express textual references; `lists_policy` comes from the register's `policy_id` cell. Scope and dates come from the passage, not the relation name alone. There are **no inferred clause-to-control mappings**, findings or assessment labels in the index. Owner and system names are searchable cell values on the control row.

Index rows cover the full snapshot and are **not a prefiltered view**. Filter documents by `manifest.artifacts[].dates` before retrieval, including graph traversal (both endpoints must be visible). `issued` determines when a circular becomes knowable; `effective` and the applicable trigger determine when its rule binds. `approved` and `effective` are distinct for the handbook; `submitted` is not approval for the proposal. The register and database use `snapshot` dates. Do not expose the pending document to the investigator or employee Q&A. Do not recursively index this directory.

## Verify offline

From this directory, using Python 3.9+ and Poppler's `pdftotext` on `PATH`:

```sh
sha256sum -c SHA256SUMS
python3 -B validate.py
# Optional provenance check when the original repository is present:
python3 -B validate.py --originals ../../clausework-next/samples/fictional
```

The checksum list covers the delivered files other than itself. It detects accidental changes, not malicious re-signing. The validator independently reads PDF sections, the HTML fragment, Markdown headings/status, all 24 register cells, and SQLite DDL and aggregate counts (read-only, no records selected). It checks memo quotes at those anchors, graph references, control owners/systems, dated lifecycle and example deadlines. The two one-page PDFs were also visually inspected at pack creation. These checks establish fixture consistency; they are not a compliance decision or proof of operating effectiveness.
