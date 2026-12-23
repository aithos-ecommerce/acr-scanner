# acr-scanner

<p align="center">
  <a href="https://agentcommerceratings.com/"><img src="docs/banner.webp" width="1500" alt="Is your website ready for AI shopping agents? A crowd of friendly agent characters: acr-scanner, the open engine of Agent Commerce Ratings"></a>
</p>

[![PyPI](https://img.shields.io/pypi/v/acr-scanner)](https://pypi.org/project/acr-scanner/)
[![tests](https://github.com/aithos-ecommerce/acr-scanner/actions/workflows/tests.yml/badge.svg)](https://github.com/aithos-ecommerce/acr-scanner/actions/workflows/tests.yml)
[![Licence: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-blue)](LICENSE)
[![Grid and data: CC BY 4.0](https://img.shields.io/badge/grid%20%26%20data-CC%20BY%204.0-green)](https://agentcommerceratings.com/methodology/)

**How ready is an online store for AI shopping agents?** `acr-scanner` reads a store's public pages the way an
agent would meet them, records what it observed, and scores the store out of 100 with the
[Agent Commerce Ratings](https://agentcommerceratings.com/) methodology. It is the engine behind the index's
audits and behind the free check at [agentcommerceratings.com/check](https://agentcommerceratings.com/check/).

Agent Commerce Ratings aims to be **the independent, open and verifiable rating of agentic commerce readiness**: a
neutral yardstick that merchants, platform teams and spec authors can all use, and check
([how](#independent-open-verifiable-who-publishes-this-and-how-to-check-it)).

```console
$ pip install acr-scanner
$ acr-scan example-store.com
example-store.com  71/100  grade B   (methodology 2.0.0, engine 0.1.1)

  Protocols      25/40
    ✓ UCP profile                          15/15
    ✓ Agent checkout                        7/7
    ✗ Payment handlers                      0/5
  ...
```

## What it checks

25 checks in four pillars, all from public pages, with no account, cart or payment:

| Pillar | Points | Checks |
|---|---|---|
| Protocols | 40 | UCP profile, agent checkout, payment handlers, MCP endpoint, A2A agent card, ACP, signed agent identity |
| Documentation | 20 | llms.txt, llms-full.txt, agents.md, WebMCP, robots.txt, robots.txt naming AI agents |
| Product data | 20 | schema.org Product, price, availability, GTIN/SKU/MPN, shipping or returns |
| Access | 20 | homepage served to a browser without a challenge; homepage served to GPTBot, ChatGPT-User, ClaudeBot, Claude-User, Perplexity-User; no AI crawler shut out in robots.txt |

Grades: A ≥ 80 · B ≥ 60 · C ≥ 40 · D ≥ 20 · E < 20. What each check means and how to pass it:
[agentcommerceratings.com/learn](https://agentcommerceratings.com/learn/). `acr-scan grid` prints the grid.

## How the score is computed

Two steps, kept apart on purpose:

1. **Evidence.** `scan()` fetches the homepage, robots.txt, five user-agent variants of the homepage, eleven
   agent files (`/.well-known/ucp`, `/llms.txt`, …) and up to two product pages, and writes down what it saw:
   statuses, bot challenges, parsed files, product structured data, with times and URLs. About 20 to 30 requests.
2. **Score.** `score()` is a pure function of that evidence and of the grid. No network, no clock: the same
   evidence always gives the same score.

The grid is data, not code: [`src/acr_scanner/methodology/v2.json`](src/acr_scanner/methodology/v2.json) holds the
pillars, points, thresholds and the published wording of every check. When the grid changes, a new file and a new
`methodology_version` are published, and stored evidence is rescored without fetching anything again
(`acr-scan rescore evidence.json`). Every result records both `engine_version` (the collection code) and
`methodology_version` (the grid).

## Use

```sh
acr-scan example.com                      # human summary
acr-scan example.com --json               # evidence + score as JSON
acr-scan example.com --out ./audit --raw  # writes evidence.json, score.json and the bodies read
acr-scan rescore ./audit/evidence.json    # score again, no request
acr-scan grid --format scoring-json       # the grid, machine-readable
```

```python
from acr_scanner import scan, score

evidence = scan("example.com")
result = score(evidence)
print(result.total, result.grade, [k for k, ok in result.checks.items() if not ok])
```

Options: `--max-requests` (default 40), `--budget` (seconds), `--timeout`, `--honest-ua` (send the browser-profile
requests under the tool's own User-Agent), `--guard` (refuse private addresses and redirects to other hosts; used
by the online service).

### In CI

The [Agent Commerce Readiness Check](https://github.com/marketplace/actions/agent-commerce-readiness-check) GitHub
Action ([source](https://github.com/aithos-ecommerce/agent-readiness-check)) runs this engine on a store (or a
preview deployment), writes the score and the checks not passed to the job summary, and can fail below a score or a
grade:

```yaml
- uses: aithos-ecommerce/agent-readiness-check@v1
  with:
    domain: example-store.com
    min-grade: B
```

### Hosted API and MCP server (no install)

The same data is served by [Agent Commerce Ratings](https://agentcommerceratings.com/developers/): free, no key,
data under CC BY 4.0.

- **MCP server**: `https://api.agentcommerceratings.com/mcp` (Streamable HTTP, no authentication). Tools:
  `get_store_rating`, `search_stores`, `get_index_stats`, `get_methodology`, and `check_store` /
  `get_check_result` to audit a store now with this engine (about a minute, rate-limited).

  ```json
  { "mcpServers": { "agent-commerce-ratings": { "url": "https://api.agentcommerceratings.com/mcp" } } }
  ```

- **REST API**: `https://api.agentcommerceratings.com`, JSON, open to any origin
  ([OpenAPI 3.1](https://agentcommerceratings.com/openapi.json)): `GET /v1/stores/{domain}`,
  `GET /v1/stores?q=&country=&grade=&platform=&min_score=&limit=`, `GET /v1/stats`.

  ```sh
  curl https://api.agentcommerceratings.com/v1/stores/deskbot.shop
  ```

Reading is free within reason; live checks are limited per caller and per day. Please cite Agent Commerce Ratings
with the date of the data.

## Manners

- GET requests only. No form, no login, no cart, no checkout.
- A random pause of 0.8 to 2.2 s between two requests to the same store, at most 40 requests per store, and the
  scan stops at once when the store does not answer.
- Every request carries `X-ACR-Scanner: acr-scanner/<version> (+https://agentcommerceratings.com/check/)`.
- The browser profile uses a regular browser User-Agent, because the "Homepage reachable" check is about what an
  ordinary visitor is served. The five AI user-agent tests send those agents' published User-Agent strings.
  **They are a signal, not a verdict:** the real agents come from their vendors' own network addresses, and a store
  may treat them differently from our requests. Results say "refused when the user agent is X", never "X cannot
  buy here".

## Limits

- Public signals only. Nothing is purchased, so the score says whether an agent *can find and read* what it needs,
  not whether a checkout would succeed.
- One network location per scan. Stores that filter data-centre addresses may refuse a scan from a cloud machine
  and serve a home connection; the evidence records the status and challenge seen so readers can tell.
- Product pages are found from homepage links and the sitemap; a store whose product pages are only reachable
  through search or scripts may be scored as having no product data.
- ACP, AP2 and card-network agent programmes leave no standard public file; the ACP check is a probe.

## Independent, open, verifiable: who publishes this, and how to check it

Independence here is something you can check, not a slogan:

- **Not run by a platform or a protocol author.** Agent Commerce Ratings is not run by any of the commerce
  platforms it rates or by the authors of the protocols it measures. It is published by Aithos (Innoestate
  Holdings), which also sells services and badge apps to online merchants. That is why everything needed to check
  a score is public: this engine, the grid as data, the evidence format and the dataset.
- **One grid for everyone.** The same engine and the same grid are applied to every store, whatever its platform.
  The grid is versioned data under CC BY 4.0 ([`v2.json`](src/acr_scanner/methodology/v2.json)).
- **Nothing else enters the score.** `score()` is a pure function of the public evidence and the grid. Any
  published score can be reproduced with `acr-scan` and disputed in public (below).
- **One tool among others.** Other scanners exist, some run by platforms or vendors ([Other tools](#other-tools));
  ACR measures and does not replace them.

## Disputing a score

If you think a published score is wrong, open a **Score dispute** issue: the store, the check you think is wrong,
and what you see on the store. We re-audit the store with the current engine and answer in the issue. If the
score changes, the issue says so, with the date and the cause. Errors in our own collection are also recorded in
`CHANGELOG.md`.

## Other tools

`acr-scanner` is one readiness checker among several, and we would rather you used the right one for your question.
Ours applies one public grid to every platform and publishes the results; the others below are useful to test a
store in depth or on one protocol, and some are run by a commerce platform or a vendor, which we name. Listed
alphabetically, each described by its own documentation (checked 2026-12-08, updated 2026-12-23):

- [agent-readiness-cli](https://pypi.org/project/agent-readiness-cli/): Python, MIT. Scores any URL on llms.txt,
  JSON-LD, AI-bot rules in robots.txt, MCP and more.
- [agentready](https://github.com/swarmclawai/agentready): TypeScript, npm. Readiness scanner for agent-facing
  websites, merchants, APIs and docs.
- [Agentic Commerce Readiness Scanner](https://www.agenticcommerce.shop/): run by the Agentic Commerce Alliance, with
  shopware AG. Reads what an agent can see without an account (crawl rules, product pages, structured data, feeds,
  policies); its UCP simulator also walks a test checkout with a virtual agent.
- [AI Agent Readiness for Magento 2](https://packagist.org/packages/expandingwebcom/module-agent-readiness): MIT.
  Runs readiness checks inside the Magento / Adobe Commerce admin.
- [Is It Agent Ready?](https://isitagentready.com/): web scanner for discovery, content, bot access control and
  API / MCP discovery.
- [Shopify Agentic Readiness](https://www.shopify.com/agentic-readiness): Shopify's free scanner, 31 checks on any
  public storefront.
- [UCP Checker](https://ucpchecker.com/): checks a store's UCP profile.
- Protocol validators: [ucp-schema](https://github.com/universal-commerce-protocol/ucp-schema) for UCP profiles.

Missing a tool, or a description is out of date? Open a pull request on this list.

## Licence

Code: Apache-2.0 (`LICENSE`). Scoring grid (`methodology/*.json`) and the Agent Commerce Ratings data
([agentcommerceratings.com/data/shops.json](https://agentcommerceratings.com/data/shops.json)): CC BY 4.0.
Cite with `CITATION.cff`.

## Contributing

See `CONTRIBUTING.md`. Changes to collection go with a recorded test (no network in tests); changes to the grid go
with a new grid file and a changelog entry.

<p align="center">
  <img src="docs/mascot-two-thumbs.webp" width="150" alt="The Agent Commerce Ratings mascot, a fluffy blue shopper with heart eyes and a shopping bag, giving two thumbs up"><br>
  <sub>The open engine of <a href="https://agentcommerceratings.com/">Agent Commerce Ratings</a>. Found a wrong score? <a href="https://github.com/aithos-ecommerce/acr-scanner/issues/new?template=score-dispute.yml">Tell us</a>.</sub>
</p>
