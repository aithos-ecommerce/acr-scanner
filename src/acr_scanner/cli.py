"""Command line: acr-scan."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

from . import methodology
from .collect import looks_like_store, scan
from .score import score
from .version import __version__

LEARN = "https://agentcommerceratings.com/learn/"


def _print_human(ev: dict, s, out=None):
    grid = methodology()
    w = (out or sys.stdout).write
    w(f"{ev.get('domain')}  {s.total}/100  grade {s.grade}   (methodology {s.methodology_version}, engine {s.engine_version})\n")
    home = ev.get("home") or {}
    if home.get("status") != 200 or home.get("challenge"):
        w(f"  homepage: {home.get('status') or home.get('error') or 'no answer'} {', '.join(home.get('challenge') or [])}\n")
    if s.unmeasured:
        w("  INCOMPLETE: " + ", ".join(s.unmeasured) + " could not be measured; this total is a floor.\n")
    for p in grid.raw["pillars"]:
        w(f"\n  {p['label']:<14} {s.pillars[p['key']]:>2}/{p['max_points']}\n")
        for c in p["controls"]:
            ok = s.checks[c["key"]]
            unknown = c["key"] in s.unmeasured
            w(f"    {'?' if unknown else '✓' if ok else '✗'} {c['title']:<36} {c['points'] if ok else 0:>2}/{c['points']}\n")
    w(f"\n  {ev.get('requests', 0)} requests, {ev.get('started')} → {ev.get('finished')}\n")
    w("  AI user-agent tests are a signal: real agents come from their vendors' own addresses.\n")
    w(f"  What each control means and how to fix it: {LEARN}\n")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="acr-scan", description="Score an online store's readiness for AI shopping agents "
                                 "(Agent Commerce Ratings methodology).")
    ap.add_argument("--version", action="version", version=f"acr-scanner {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    sc = sub.add_parser("scan", help="collect the evidence on a store and score it (default command)")
    sc.add_argument("domain")
    sc.add_argument("--origin", default="", help="label of where the scan runs, e.g. us or fr (recorded, not used to score)")
    sc.add_argument("--json", action="store_true", help="print evidence and score as JSON")
    sc.add_argument("--out", help="write evidence.json (and raw/ with --raw) into this folder")
    sc.add_argument("--raw", action="store_true", help="keep the bodies read (home, robots.txt, agent files, product pages)")
    sc.add_argument("--product", action="append", default=[], help="product page URL to read (repeatable)")
    sc.add_argument("--max-requests", type=int, default=40)
    sc.add_argument("--budget", type=float, default=0, help="seconds; later requests are recorded as not tried")
    sc.add_argument("--timeout", type=float, default=20)
    sc.add_argument("--honest-ua", action="store_true", help="send the browser-profile requests under acr-scanner's own User-Agent")
    sc.add_argument("--guard", action="store_true", help="refuse private addresses and off-site redirects (service mode)")

    rs = sub.add_parser("rescore", help="score evidence files again, without any request")
    rs.add_argument("files", nargs="+")
    rs.add_argument("--json", action="store_true")

    gr = sub.add_parser("grid", help="print the scoring grid")
    gr.add_argument("--format", choices=["scoring-json", "methodology-json", "markdown"], default="markdown")
    gr.add_argument("--grid", dest="grid_version", default="v2", help="grid file name (default v2)")

    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in ("scan", "rescore", "grid", "-h", "--help", "--version"):
        argv.insert(0, "scan")
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 2

    if a.cmd == "scan":
        raw = str(pathlib.Path(a.out) / "raw") if a.out and a.raw else None
        ev = scan(a.domain, origin=a.origin, product_urls=a.product, raw_dir=raw, max_requests=a.max_requests,
                  budget=a.budget, timeout=a.timeout, honest_ua=a.honest_ua, guard=a.guard)
        s = score(ev)
        is_store, why = looks_like_store(ev)
        if a.out:
            p = pathlib.Path(a.out)
            p.mkdir(parents=True, exist_ok=True)
            (p / "evidence.json").write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
            (p / "score.json").write_text(json.dumps(s.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
        if a.json:
            print(json.dumps({"evidence": ev, "score": s.to_dict(), "store": {"is_store": is_store, "why": why}},
                             ensure_ascii=False, indent=1))
        else:
            _print_human(ev, s)
        return 0

    if a.cmd == "rescore":
        rc = 0
        for f in a.files:
            try:
                ev = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
            except Exception as e:
                print(f"{f}: unreadable ({type(e).__name__})", file=sys.stderr)
                rc = 1
                continue
            s = score(ev)
            if a.json:
                print(json.dumps({"file": f, **s.to_dict()}, ensure_ascii=False))
            else:
                status = "INCOMPLETE " if s.unmeasured else ""
                print(f"{status}{s.total:>3} {s.grade}  {ev.get('domain', '?')}  {f}")
        return rc

    if a.cmd == "grid":
        g = methodology(a.grid_version)
        if a.format == "scoring-json":
            print(json.dumps(g.scoring_json(), ensure_ascii=False, indent=1))
        elif a.format == "methodology-json":
            print(json.dumps(g.raw, ensure_ascii=False, indent=1))
        else:
            print(f"# Scoring grid {g.version} (out of {g.raw['total_points']})\n")
            for p in g.raw["pillars"]:
                print(f"## {p['label']} ({p['max_points']})\n")
                for c in p["controls"]:
                    print(f"- **{c['title']}** ({c['points']}): {c['measures']} {c['observed']}")
                print()
            print("Grades: " + " · ".join(f"{x['grade']} ≥ {x['min_score']}" for x in g.raw["grades"]))
        return 0


if __name__ == "__main__":
    sys.exit(main())
