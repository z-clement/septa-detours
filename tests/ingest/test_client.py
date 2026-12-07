"""Tests for ``ingest/client.py``: the client every download uses.

The behaviour tests replace httpcore's socket layer (``SyncBackend``) with
a fake that answers from canned bytes or fails to connect, so the real
client and transport run with no network.
"""

from collections.abc import Iterator

import httpcore
import httpx
import pytest

from septa_detours.ingest.client import USER_AGENT, make_client

OK = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"
BUSY = b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 4\r\n\r\nbusy"
ALERTS_URL = "https://www3.septa.org/api/Alerts/get_alert_data.php"


class RecordingStream(httpcore.MockStream):
    """A canned response that records the request bytes written to it."""

    def __init__(self, response: bytes, sent: list[bytes]) -> None:
        super().__init__([response])
        self.sent = sent

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        self.sent.append(buffer)


class FakeNetwork:
    """Each connection takes the next outcome: response bytes, or a failure."""

    def __init__(self, outcomes: list[bytes | Exception]) -> None:
        self.outcomes: Iterator[bytes | Exception] = iter(outcomes)
        self.connects: list[tuple[str, int, float | None]] = []
        self.sent: list[bytes] = []

    def connect_tcp(
        self, host: str, port: int, timeout: float | None
    ) -> httpcore.NetworkStream:
        self.connects.append((host, port, timeout))
        outcome = next(self.outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return RecordingStream(outcome, self.sent)


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch) -> FakeNetwork:
    """Install a ``FakeNetwork``; tests set its outcomes."""
    fake = FakeNetwork([])

    def connect_tcp(
        backend: httpcore.SyncBackend,
        host: str,
        port: int,
        timeout: float | None = None,
        **kwargs: object,
    ) -> httpcore.NetworkStream:
        return fake.connect_tcp(host, port, timeout)

    monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", connect_tcp)
    monkeypatch.setattr(httpcore.SyncBackend, "sleep", lambda backend, seconds: None)
    return fake


def refused() -> httpcore.ConnectError:
    return httpcore.ConnectError("[Errno 111] Connection refused")


def test_make_client_settings():
    with make_client() as client:
        assert client.headers["User-Agent"] == USER_AGENT
        assert (client.timeout.connect, client.timeout.read) == (30.0, 30.0)
        assert client.follow_redirects is True


def test_a_failed_connection_is_tried_twice_more(network: FakeNetwork) -> None:
    network.outcomes = iter([refused(), httpcore.ConnectTimeout("timed out"), OK])
    with make_client() as client:
        response = client.get(ALERTS_URL)
    assert (response.status_code, response.text) == (200, "ok")
    assert network.connects == [("www3.septa.org", 443, 30.0)] * 3


def test_three_failed_connections_raise(network: FakeNetwork) -> None:
    network.outcomes = iter([refused(), refused(), refused(), OK])
    with make_client() as client, pytest.raises(httpx.ConnectError, match="refused"):
        client.get(ALERTS_URL)
    assert len(network.connects) == 3


def test_a_bad_status_is_not_retried(network: FakeNetwork) -> None:
    network.outcomes = iter([BUSY, OK])
    with make_client() as client:
        response = client.get(ALERTS_URL)
    assert response.status_code == 503
    assert len(network.connects) == 1


def test_redirects_and_headers_go_through_the_transport(network: FakeNetwork) -> None:
    dated = "https://download.geofabrik.de/north-america/us/delaware/delaware-261124.osm.pbf"
    moved = (
        f"HTTP/1.1 307 Temporary Redirect\r\nLocation: {dated}\r\n"
        # Closed, so the next request makes (and records) a new connection.
        "Connection: close\r\nContent-Length: 0\r\n\r\n"
    ).encode()
    network.outcomes = iter([moved, OK])
    with make_client() as client:
        response = client.get(
            "https://download.geofabrik.de/north-america/us/delaware-latest.osm.pbf"
        )
    assert (str(response.url), response.text) == (dated, "ok")
    assert network.connects == [("download.geofabrik.de", 443, 30.0)] * 2
    requests = b"".join(network.sent).split(b"\r\n\r\n")[:2]
    assert [r.split(b"\r\n")[0] for r in requests] == [
        b"GET /north-america/us/delaware-latest.osm.pbf HTTP/1.1",
        b"GET /north-america/us/delaware/delaware-261124.osm.pbf HTTP/1.1",
    ]
    for request in requests:
        assert f"User-Agent: {USER_AGENT}".encode() in request.split(b"\r\n")
