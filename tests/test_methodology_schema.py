import json
import pathlib

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).parents[1]
METHODOLOGY_DIR = ROOT / "src" / "acr_scanner" / "methodology"
SCHEMA_PATH = ROOT / "src" / "acr_scanner" / "schema" / "methodology.schema.json"


def test_every_versioned_methodology_matches_its_json_schema():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    grids = sorted(METHODOLOGY_DIR.glob("v*.json"))
    assert grids, "expected at least one versioned methodology grid"

    for path in grids:
        document = json.loads(path.read_text(encoding="utf-8"))
        errors = sorted(validator.iter_errors(document), key=lambda error: list(error.absolute_path))
        assert not errors, f"{path.name} does not match the methodology schema: " + "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '<root>'}: {error.message}"
            for error in errors
        )
