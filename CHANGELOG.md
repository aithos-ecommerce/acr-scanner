# Changelog

Two version numbers move independently: the **engine** (this package, semver) and the **methodology** (the
scoring grid, `src/acr_scanner/methodology/v*.json`). A collection fix bumps the engine only; a grid change
publishes a new grid file, bumps `methodology_version`, and is applied to stored evidence by rescoring.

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
