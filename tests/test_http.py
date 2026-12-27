import asyncio
from threading import get_ident

import pytest
from test_scan import dataset

from flatgeobuf import HTTPReader, load_http
from flatgeobuf.http_range_client import HttpRangeClient


@pytest.mark.parametrize("path", ["/full", "/ranges"])
def test_http_scan(http_server, path):
    base, files = http_server
    files[path] = dataset(points=[1, 5])
    headers = []
    assert len(list(HTTPReader(base + path, header_meta_fn=headers.append))) == 2
    assert len(headers) == 1
    assert len(load_http(base + path, bbox=(0, 0, 2, 2)).features) == 1


def test_async_http(http_server, monkeypatch):
    base, files = http_server
    files["/async"] = dataset(points=[1, 5])
    headers = []
    workers = []
    original = HttpRangeClient.get_range

    def record(*args):
        workers.append(get_ident())
        return original(*args)

    monkeypatch.setattr(HttpRangeClient, "get_range", record)

    async def run():
        return [
            f async for f in HTTPReader(base + "/async", header_meta_fn=headers.append)
        ]

    assert len(asyncio.run(run())) == 2
    assert workers and get_ident() not in workers
    assert len(headers) == 1


def test_cache(http_server):
    from flatgeobuf.http_range_client import BufferedHttpRangeClient

    base, files = http_server
    client = BufferedHttpRangeClient(base + "/countries")
    client.get_range(4, 4, 32, "header")
    assert client.get_range(8, 4, 4, "header") == files["/countries"][8:12]
    assert client.http_client.requests_ever_made == 1


def test_public_url():
    import os

    if not os.getenv("FGB_NETWORK_TESTS"):
        pytest.skip("Set FGB_NETWORK_TESTS=1 to test the public dataset")
    result = load_http(
        "https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb",
        bbox=(-26.5699, 63.1191, -12.1087, 67.0137),
    )
    assert [f.properties["id"] for f in result.features] == ["ISL"]


def test_async_invalid_version(http_server):
    from flatgeobuf import load_http_async

    base, files = http_server
    files["/invalid-version"] = b"fgb\x04" + dataset()[4:]
    with pytest.raises(ValueError, match="Not a FlatGeobuf"):
        asyncio.run(load_http_async(base + "/invalid-version"))


def test_download_limit(http_server):
    from flatgeobuf import HTTPOptions

    base, files = http_server
    files["/full"] = dataset(points=[1])
    with pytest.raises(ValueError, match="limit"):
        load_http(base + "/full", options=HTTPOptions(max_download_bytes=0))


def test_retry(monkeypatch, http_server):
    import urllib.request

    from flatgeobuf import HTTPOptions

    original = urllib.request.urlopen
    calls = []

    def flaky(req, timeout):
        calls.append((req.get_header("X-test"), timeout))
        if len(calls) == 1:
            raise TimeoutError
        return original(req, timeout=timeout)

    monkeypatch.setattr(urllib.request, "urlopen", flaky)
    base, files = http_server
    files["/full"] = dataset(points=[1])
    options = HTTPOptions(timeout=3, headers={"X-Test": "ok"}, retries=1)
    assert len(load_http(base + "/full", options=options).features) == 1
    assert calls == [("ok", 3)] * 2


def test_http_projection(http_server):
    from flatgeobuf import inspect_http, load_http_async

    url = http_server[0] + "/countries"
    assert inspect_http(url).features_count == 179
    opts = dict(columns=["id"], limit=1, bbox=(-26.5699, 63.1191, -12.1087, 67.0137))
    result = load_http(url, **opts)
    assert [f.properties for f in result.features] == [{"id": "ISL"}]
    assert asyncio.run(load_http_async(url, **opts)) == result


def test_reuse(http_server):
    from contextlib import closing

    from flatgeobuf import HTTPOptions

    base, files = http_server
    with closing(
        HttpRangeClient(base + "/countries", HTTPOptions(keep_alive=True))
    ) as client:
        assert client.get_range(0, 12, "header") == files["/countries"][:12]
        sock = client._connection.sock
        assert sock is not None
        assert client.get_range(12, 4, "header") == files["/countries"][12:16]
        assert sock is client._connection.sock


def test_response_checks(monkeypatch):
    from io import BytesIO

    from flatgeobuf.errors import RangeRequestError

    client = HttpRangeClient("https://example.org/data")

    def reply(body, etag):
        response = BytesIO(body)
        response.status = 206
        response.headers = {"Content-Range": "bytes 0-3/8", "ETag": etag}
        monkeypatch.setattr(client, "_open", lambda *args: response)

    reply(b"abc", '"a"')
    with pytest.raises(RangeRequestError, match="Incomplete"):
        client.get_range(0, 4, "header")
    reply(b"abcd", '"b"')
    with pytest.raises(RangeRequestError, match="changed"):
        client.get_range(0, 4, "header")


def test_large_full_response(http_server):
    from contextlib import closing

    base, files = http_server
    files["/full"] = b"x" * (4 * 1024 * 1024) + b"end"
    with closing(HttpRangeClient(base + "/full")) as client:
        assert client.get_range(0, 4, "header") == b"xxxx"
        assert client._full._rolled
        assert client.get_range(4 * 1024 * 1024, 3, "feature") == b"end"
        assert client.requests_ever_made == 1
        assert client.bytes_received == len(files["/full"])
