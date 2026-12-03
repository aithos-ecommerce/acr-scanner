# Contributing

Thanks for helping. Three kinds of change, three rules:

1. **Collection** (what is fetched and how it is read: a better product-page finder, a new format check).
   Add a test in `tests/` that serves recorded responses through `tests/fakesite.py`: tests never touch the
   network. Say in the pull request how the change moves scores on real stores (before/after on a few stores you
   scanned yourself). Bump the engine version in `src/acr_scanner/version.py` and add a `CHANGELOG.md` line.
2. **Grid** (points, thresholds, wording, a rule read from evidence already collected). Never edit a published grid
   file: add `vN.json`, point `CURRENT` to it in `methodology/__init__.py`, describe the change and its effect on
   scores in `CHANGELOG.md`. Grid changes are decided by the maintainers of the index, since every published score
   moves with them; open an issue first.
3. **A new check.** Needs both: the collection that gathers its evidence and a new grid version that scores it.

Manners are not negotiable: GET only, the pauses, the request budget, the identifying header. Pull requests that
work around a bot challenge (CAPTCHA, proof of work, fingerprint evasion) will be closed: a challenge is a
finding, recorded as such.

Development:

```sh
pip install -e '.[test]'
pytest -q
```

Security issues: please do not open a public issue; contact the maintainers privately (see the About page of agentcommerceratings.com).
