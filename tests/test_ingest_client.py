"""Tests for ``ingest/client.py``: the client every download uses."""

from septa_detours.ingest.client import USER_AGENT, make_client


def test_make_client_settings():
    with make_client() as client:
        assert client.headers["User-Agent"] == USER_AGENT
        assert (client.timeout.connect, client.timeout.read) == (30.0, 30.0)
        assert client.follow_redirects is True
