import json

from acr_scanner import cli
from acr_scanner.collect import scan
from fakesite import fetcher
from test_scan import good_store


def test_rescore_and_grid(tmp_path, capsys):
    ev = scan("mugs.example", fetcher=fetcher(good_store()))
    p = tmp_path / "evidence.json"
    p.write_text(json.dumps(ev))
    assert cli.main(["rescore", str(p)]) == 0
    assert capsys.readouterr().out.startswith(" 84 A  mugs.example")
    assert cli.main(["grid", "--format", "scoring-json"]) == 0
    assert json.loads(capsys.readouterr().out)["grid_version"] == "2"


def test_human_summary(capsys):
    from acr_scanner import score
    ev = scan("mugs.example", fetcher=fetcher(good_store()))
    cli._print_human(ev, score(ev))
    out = capsys.readouterr().out
    assert "84/100  grade A" in out and "✗ A2A agent card" in out and "signal" in out


def test_incomplete_summary_marks_unmeasured_controls(tmp_path, capsys):
    from acr_scanner import score

    ev = scan("mugs.example", fetcher=fetcher(good_store()))
    ev["ucp"] = {}
    ev["agent_files"] = [dict(x, status=None, error="non tenté") for x in ev["agent_files"]]
    s = score(ev)
    cli._print_human(ev, s)
    out = capsys.readouterr().out
    assert "INCOMPLETE:" in out and "? UCP profile" in out

    p = tmp_path / "evidence.json"
    p.write_text(json.dumps(ev))
    assert cli.main(["rescore", str(p)]) == 0
    assert capsys.readouterr().out.startswith("INCOMPLETE ")
