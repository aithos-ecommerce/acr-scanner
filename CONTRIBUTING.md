# Contributing

Thanks for helping. You do not need to know agentic commerce to start: most open issues are small, self-contained
Python changes that come with a way to reproduce them.

## Your first contribution

1. Pick an issue labelled [`good first issue`](https://github.com/aithos-ecommerce/acr-scanner/labels/good%20first%20issue)
   or [`help wanted`](https://github.com/aithos-ecommerce/acr-scanner/labels/help%20wanted), and say in a comment
   that you are taking it. Found something else? Open an issue first if it changes scores; otherwise go ahead.

   For now we accept **one pull request per contributor**, so that the open issues go to as many people as
   possible. If one of yours is already merged, please do not start another: we would have to close it, whatever
   its quality. You don't need to wait for an answer before you start: a pull request that comes without a claim
   is welcome too, and we merge it as soon as it is ready.
2. Set up (Python 3.10 or later):

   ```sh
   git clone https://github.com/<you>/acr-scanner && cd acr-scanner
   python -m venv .venv && . .venv/bin/activate
   pip install -e '.[test]'
   pytest -q          # a few seconds, no network
   ```

3. Write the failing test first, then the fix. Open a pull request against `main`, even unfinished, as a draft.

Where things are:

| File (`src/acr_scanner/`) | What it does |
|---|---|
| `fetch.py` | polite HTTP: pauses, request budget, retries, challenge detection, guarded mode |
| `collect.py` | the order of a scan; builds the evidence |
| `products.py` | finds product pages, reads their structured data |
| `agentfiles.py`, `robots.py`, `platform.py` | read agent files, robots.txt, platform fingerprints |
| `score.py`, `methodology/` | evidence to score; the grid as data |
| `tests/fakesite.py` | a recorded store served without network |

Some strings in the evidence are in French (`accueil`, `non tenté`): stored audits and the score read them, so
please do not translate them in passing.

## Three kinds of change, three rules

1. **Collection** (what is fetched and how it is read: a better product-page finder, a new format check).
   Add a test in `tests/` that serves recorded responses through `tests/fakesite.py`: tests never touch the
   network. Say in the pull request which checks can change. Before/after scans of a store or two are welcome, not
   required: the maintainers measure the effect on stored audits. They also set the engine version and the
   `CHANGELOG.md` entry at release time, so you do not have to.
2. **Grid** (points, thresholds, wording, a rule read from evidence already collected). Never edit a published grid
   file: add `vN.json`, point `CURRENT` to it in `methodology/__init__.py`, describe the change and its effect on
   scores in `CHANGELOG.md`. Grid changes are decided by the maintainers of the index, since every published score
   moves with them; open an issue first.
3. **A new check.** Needs both: the collection that gathers its evidence and a new grid version that scores it.

Manners are not negotiable: GET only, the pauses, the request budget, the identifying header. Pull requests that
work around a bot challenge (CAPTCHA, proof of work, fingerprint evasion) will be closed: a challenge is a
finding, recorded as such.

Security issues: please do not open a public issue, see [SECURITY.md](SECURITY.md).

Contributions are accepted under the licence of the file they change: Apache-2.0 for code, CC BY 4.0 for the grid.
Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).
