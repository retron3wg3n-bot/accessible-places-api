"""Tests for how the API reports invalid requests."""

import pytest


def test_validation_errors_do_not_repeat_the_input(user_client):
    response = user_client.post("/places", json={"name": "", "secret": "hunter2"})

    assert response.status_code == 422
    assert "hunter2" not in response.text
    # They still say what was wrong, and where.
    assert {"type", "loc", "msg"} <= response.json()["detail"][0].keys()


# \ud800 is half of a character, which can't be encoded. It must not break the error message.
@pytest.mark.parametrize("body", [r'{"name": "\ud800"}', r'{"\ud800": 1}', '{"name":'])
def test_malformed_text_is_a_client_error(user_client, body):
    headers = {"Content-Type": "application/json"}

    assert user_client.post("/places", content=body, headers=headers).status_code == 422
