import httpx
import pytest

from fpl_data.api import FPLClient, save_snapshot


def test_bootstrap_validates_payload_shape():
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"elements": [], "teams": [], "events": []})
    )
    with FPLClient(
        client=httpx.Client(transport=transport, base_url="https://test/"),
        min_request_interval=0,
    ) as api:
        assert api.bootstrap()["elements"] == []


def test_bootstrap_rejects_unexpected_payload():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=[]))
    with FPLClient(
        client=httpx.Client(transport=transport, base_url="https://test/"),
        min_request_interval=0,
    ) as api:
        with pytest.raises(ValueError):
            api.bootstrap()


def test_save_snapshot_is_content_addressed(tmp_path):
    path, digest = save_snapshot({"hello": "world"}, tmp_path, "bootstrap-static")
    assert path.exists()
    assert len(digest) == 64
