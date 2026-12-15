import pytest

from acr_scanner.agentfiles import ucp_details
from acr_scanner.score import evaluate


@pytest.mark.parametrize("text", ["[]", '"x"', '{"ucp": []}'])
def test_ucp_details_rejects_non_object_profiles(text):
    assert ucp_details(text) == {"parse_error": True}


def test_ucp_parse_error_does_not_score_as_present():
    assert evaluate({"ucp": {"parse_error": True}})["ucp"] is False
