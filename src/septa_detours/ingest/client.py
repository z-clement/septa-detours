"""The HTTP client every ``ingest`` download uses."""

import httpx

USER_AGENT = "septa-detours/0.1"
"""A generic client name: identifies the tool without personal details."""

TIMEOUT_SECONDS = 30.0
"""For each step (connecting, each read). The alerts API answers in well
under a second; 30 s allows a slow day without letting a hung connection
block forever (httpx's own default, 5 s, is tight over a bad link)."""


def make_client() -> httpx.Client:
    """An ``httpx.Client`` for SEPTA's API, GitHub and Geofabrik.

    It follows redirects: Geofabrik's "latest" extracts and GitHub's
    release downloads (``browser_download_url``) both redirect to the file.
    Use it as a context manager, so its connections are closed. Tests build
    their own client around an ``httpx.MockTransport`` instead, so no test
    touches the network.
    """
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
        follow_redirects=True,
    )
