# Changelog

Two version numbers move independently: the **engine** (this package, semver) and the **methodology** (the
scoring grid, `src/acr_scanner/methodology/v*.json`). A collection fix bumps the engine only; a grid change
publishes a new grid file, bumps `methodology_version`, and is applied to stored evidence by rescoring.

## Correction — US audits of 5 December 2026

_Published 2026-12-25._

These audits counted requests that were never sent as missing signals. 18,116 stores published on 7 December were
affected. 18,074 were audited again between 8 and 14 December with engine 0.1.1, and 16,287 grades changed (16,258
up, 29 down). 42 stores could not be measured again and keep their previous audit. Figures quoted from the index
between 7 and 14 December understated agent readiness, especially on Shopify.

Known limits of engine 0.1.1, not corrected yet: two checks can miss a signal that a store does publish. They are
WebMCP tools registered in a form the engine does not look for (3 points), and UCP signing keys published in `keys`,
the field used since UCP 2026-08-25 (2 points).

## Engine 0.1.1 — 2026-12-08

A request that was not tried, failed, was rate-limited or got a gateway error never counts as an absence.

- `Fetcher.get(..., scored=True)` for every request that decides a control (homepage, robots.txt, the five scored
  user agents, agent files, sitemaps and product pages): the time budget does not apply to it, and a 429, 502, 503
  or 504 answer is retried once after `Retry-After` (8 s by default, 30 s at most). Unscored requests (terms,
  extra user agents, tag containers) still obey the budget.
- `score()` returns `unmeasured`: the failed controls whose evidence was never measured (not tried, network error,
  429, 5xx). `Score.complete` is false when the list is not empty: the total is then a floor, not the store's score,
  and should not be published as such. Totals are unchanged (parity: the 40 audits checked give the same tuple).
- New evidence key `product_search` (`candidates`, `tried`, `found`, `not_measured`). Older evidence has none:
  there, product data counts as unmeasured when no product page was found and the agent files were cut short.
- Why: with a tight time budget on a busy machine, the homepage tests could use the whole budget, so
  `/.well-known/ucp` and the product pages were never requested and counted as absent. Collected again without
  the cut, such stores score as they should.

## Engine 0.1.0 — unreleased

- First version, extracted from the Agent Commerce Ratings audit pipeline.
- Evidence keys are a strict subset of the audits the index has stored since October 2026, so they can be rescored
  by the same function. Rescoring the 18,385 stored audits gives the index's published scores exactly.
- Polite fetcher (GET only, random pause, request budget, `X-ACR-Scanner` header), guarded mode for online use.
- CLI `acr-scan` (`scan`, `rescore`, `grid`), Python API `scan()`, `score()`.

Known behaviours kept from the pipeline, to be changed in 0.2.0:
- a JSON answer at `/.well-known/ucp` without a `ucp` key fails the format check but its summary is still recorded,
  which gives the UCP check under the published rule ("parses into a non-empty object");
- `/.well-known/http-message-signatures-directory` has no format check: any JSON counts.

## Methodology 2.0.0 — grid v2 (published 2026-11-21)

Protocols 40 · Documentation 20 · Product data 20 · Access 20; grades A ≥ 80, B ≥ 60, C ≥ 40, D ≥ 20.
Same grid as `scoring.json` in the Agent Commerce Ratings dataset (grid_version "2").
