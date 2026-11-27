# Historical RBI evidence pack

Run from `clausework-lab` in a Python 3.11+ virtual environment:

```sh
python -m pip install --require-hashes -r public_demo/requirements.txt
python -m public_demo.download                   # all three; or pass one or more IDs
python -c "from public_demo.sources import load; print(load('RBI-DEMO-1')[2])"
PUBLIC_DEMO_REQUIRE_CACHE=1 python -m unittest discover -s public_demo/tests -v
```

The only network step for source data is `public_demo.download`. It verifies the complete bytes before publishing a file. A valid existing file is reused; on a corrupt cache entry, inspect/remove it explicitly before retrying. For offline transfer, seed `public_demo/.cache/RBI-DEMO-{1,2,3}.pdf` with the exact pinned bytes; `PUBLIC_DEMO_CACHE` overrides that directory. Mount the cache read-only for runtime use. Do not package or redistribute PDFs or extracted circular text. No model, DB or other service is required.

| ID | Historical instrument | Pages | Enumerated clauses | Gold positives |
| --- | --- | ---: | ---: | ---: |
| RBI-DEMO-1 | Contactless card authentication, December 4, 2020 | 2 | 4 | 1 |
| RBI-DEMO-2 | Online dispute resolution, August 6, 2020 | 4 | 15 | 11 |
| RBI-DEMO-3 | Return of loan property documents, September 13, 2023 | 2 | 10 | 7 |

`catalog.json` identifies the issuer, reference, edition hash, byte count, exact official locator and parser profile for each PDF. These are historical bytes, not necessarily first editions or evidence of current law: the ODR file mentions the later integrated ombudsman scheme and the lending PDF is watermarked **Withdrawn**.

`sources.load(document)` returns `(manifest, index, digest)`; documents other than the requested circular are **fictional** approved policies and control rows. The manifest supplies artifact kinds, dates and source hashes. `index` contains `clauses`, `internal` and `edges`. Controls retain six literal tab-separated columns, including linked policy and owner. The digest binds the manifest (including parser version and source hashes) and parsed index, not cache location or labels. This is a loader, not a change to the lab's document allowlist or routing.

**Enumeration.** Every physical page is parsed. Page regions delimit the English body and numbered annex; the parser discovers paragraph numbers, rather than looking up a list of duties. `§1` means the unnumbered opening paragraph. Exclusions are addressee/title blocks, section headings, signatures, letterhead/footers, the watermark and the lending title's definition footnote. Locators are 1-based inclusive ranges of nonblank layout-extracted lines on each physical page. Whitespace is collapsed, not copyedited; occasional typesetting spaces survive. Cross-page paragraphs retain both spans under one ID, including ODR Annex §5.1. The index text is extracted anew each time.

**Evaluation boundary.** `gold.json` classifies all 29 candidates, with atomic duty keys/criteria for hand scoring and explanations for negatives. It was frozen before predictions; SHA-256 `03dcc67c0b7d0c22db21fbb3399d15caffb3f747ca43032120ca47d3f0c7c27b`. This is one source-first annotation, not a legal review or a measured model score. Keep `gold.json`, this usage note and tests out of the model/retrieval context. Runtime needs only `__init__.py`, `sources.py`, `catalog.json`, both TSVs, the pinned dependency and the requested cached PDF. No obligation labels, clause-to-policy answer edges or stored circular passages are used by the loader.
