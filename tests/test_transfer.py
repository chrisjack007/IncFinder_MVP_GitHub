"""Exercise the installer transfer path using only synthetic bytes and loopback."""

import hashlib
import os
import sys
import threading
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import transfer


_URL = "https://github.com/example/fixture/releases/download/1/unit"
_HUB = "https://huggingface.co/example/fixture/resolve/1/unit"
_DATA = bytes(range(256)) * 64
_SPEC = {"size_bytes": len(_DATA), "sha256": hashlib.sha256(_DATA).hexdigest()}
_CUT = 3865


@pytest.fixture
def server(tmp_path, monkeypatch):
    job = SimpleNamespace(requests=[], fault="cut", etag='"original"',
                          dest=tmp_path / "unit", part=tmp_path / "unit.part",
                          state=tmp_path / "unit.part.json",
                          metrics={"network_bytes": 0, "copied_bytes": 0})

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            requested = self.headers.get("Range")
            job.requests.append((requested, self.headers.get("If-Range")))
            fault = job.fault
            if fault == "denied":
                self.send_error(403)
                return
            partial = requested and fault != "ignore"
            if partial and fault in ("412", "416"):
                self.send_error(int(fault))
                return
            start = int(requested[6:-1]) if partial else 0
            etag = job.etag
            self.send_response(206 if partial else 200)
            size = len(_DATA)
            if partial:
                if fault == "changed":
                    etag = '"changed"'
                bounds = f"bytes {start}-{size - 1}/{size}"
                if fault == "range":
                    bounds = f"bytes 0-{size - 1}/{size}"
                if fault != "missing-range":
                    self.send_header("Content-Range", bounds)
            if etag:
                self.send_header("ETag", etag)
            if fault != "overrun":
                mismatch = fault == "length" or (bool(partial) and fault == "range-length")
                self.send_header("Content-Length", str(size - start + int(mismatch)))
            if fault == "encoding":
                self.send_header("Content-Encoding", "gzip")
            self.end_headers()
            body = {"cut": _DATA[:_CUT], "corrupt": b"!" * size,
                    "overrun": _DATA + b"!"}.get(fault, _DATA[start:])
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Handler) as httpd:
        def loopback(url, headers):
            conn = HTTPConnection(*httpd.server_address, timeout=5)
            conn.request("GET", "/unit", headers=headers)
            return conn.getresponse()

        def run(url=_URL, spec=_SPEC):
            transfer.fetch(url, job.dest, spec, job.metrics)

        job.run = run
        monkeypatch.setattr(transfer, "_open", loopback)
        monkeypatch.setattr(transfer, "_CHUNK", 1024)
        thread = threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            yield job
        finally:
            httpd.shutdown()
            thread.join()


def interrupt(job):
    with pytest.raises(OSError):
        job.run()
    assert not job.dest.exists() and job.part.read_bytes() == _DATA[:_CUT]
    assert job.metrics == {"network_bytes": _CUT, "copied_bytes": 0}
    job.fault = None


def test_resume_then_reuse(server):
    interrupt(server)
    server.run()
    assert server.requests == [(None, None), (f"bytes={_CUT}-", '"original"')]
    assert not server.part.exists() and not server.state.exists()
    assert server.dest.read_bytes() == _DATA
    previous = server.dest.stat()
    server.run()
    assert len(server.requests) == 2 and server.metrics["network_bytes"] == len(_DATA)
    assert previous.st_mtime_ns == server.dest.stat().st_mtime_ns


@pytest.mark.parametrize("fault", ["changed", "range", "missing-range", "range-length", "412", "416", "ignore"])
def test_mismatched_range_never_spliced(server, fault):
    interrupt(server)
    server.fault = fault
    server.run()
    assert server.requests[1] == (f"bytes={_CUT}-", '"original"')
    if fault != "ignore":
        assert server.requests[2:] == [(None, None)]
    assert server.dest.read_bytes() == _DATA
    assert server.metrics["network_bytes"] == _CUT + len(_DATA)


@pytest.mark.parametrize("change", ["origin", "prefix", "offset", "state", "weak", "no-tag"])
def test_untrusted_checkpoint_restarts_from_zero(server, change):
    if change in ("weak", "no-tag"):
        server.etag = 'W/"weak"' if change == "weak" else None
    interrupt(server)
    if change == "prefix":
        server.part.write_bytes(b"!" * _CUT)
    elif change == "offset":
        server.part.write_bytes(_DATA[:_CUT - 1])
    elif change == "state":
        server.state.write_bytes(b"{")
    server.run(_HUB if change == "origin" else _URL)
    assert server.requests == [(None, None)] * 2
    assert server.dest.read_bytes() == _DATA
    assert server.metrics["network_bytes"] == _CUT + len(_DATA)


@pytest.mark.parametrize("fault", ["length", "corrupt", "encoding", "overrun", "denied"])
def test_bad_transfer_not_published(server, fault):
    server.fault = fault
    server.dest.write_bytes(b"?" * len(_DATA))
    with pytest.raises((OSError, ValueError)) as error:
        server.run()
    if fault == "denied":
        assert "403" in str(error.value)
    assert server.dest.read_bytes() == b"?" * len(_DATA)
    server.fault = None
    server.run()
    assert server.dest.read_bytes() == _DATA


@pytest.mark.parametrize("slot", ["part", "state", "dest"])
@pytest.mark.parametrize("kind", ["symlink", "hardlink", "directory"])
def test_reject_non_private_cache_entry(server, slot, kind):
    target = getattr(server, slot)
    original = target.parent / "untouched"
    original.write_bytes(b"private")
    if kind == "directory":
        target.mkdir()
    elif kind == "symlink":
        target.symlink_to(original)
    else:
        os.link(original, target)
    with pytest.raises((OSError, ValueError)):
        server.run()
    assert not server.requests and original.read_bytes() == b"private"


@pytest.mark.parametrize("url", ["http://github.com/a", "https://username@github.com/a",
                                 "https://github.com.evil.invalid/a", "https://github.com:80/a",
                                 "https://github.com/a?key=sentinel"])
def test_reject_unapproved_url(server, url):
    with pytest.raises(ValueError):
        server.run(url)
    assert not server.requests


@pytest.mark.parametrize("url,cdn", [(_HUB, "cas-bridge.xethub.hf.co"),
                                     (_URL, "release-assets.githubusercontent.com")])
def test_redirects_keep_range_but_not_token(monkeypatch, url, cdn):
    def fake_open(request, timeout):
        assert request.has_header("Authorization") == (url == _HUB)
        redirected = handler.redirect_request(request, None, 302, "", {}, "https://" + cdn + "/a")
        assert not redirected.has_header("Authorization")
        assert redirected.get_header("Range") == "bytes=30-"

    def fake_opener(guard):
        nonlocal handler
        handler = guard
        return SimpleNamespace(open=fake_open)

    handler = None
    monkeypatch.setenv("HF_TOKEN", "synthetic-test-value")
    monkeypatch.setattr(transfer, "build_opener", fake_opener)
    transfer._open(url, {"Range": "bytes=30-"})
    for redirect in ("http://" + cdn, "https://invalid.example/", "https://user@" + cdn):
        with pytest.raises(ValueError):
            handler.redirect_request(Request(url), None, 302, "", {}, redirect)


def test_errors_do_not_disclose_private_request_data(monkeypatch, tmp_path):
    def refused(url, headers):
        raise OSError("sensitive response or signed URL")

    monkeypatch.setattr(transfer, "_open", refused)
    with pytest.raises(OSError) as exc:
        transfer.fetch(_URL, tmp_path / "unit", _SPEC, {"network_bytes": 0})
    assert "sensitive" not in str(exc.value) and exc.value.__suppress_context__


@pytest.mark.parametrize("kind", ["symlink", "hardlink"])
def test_swapped_partial_not_followed(server, monkeypatch, kind):
    original = server.dest.parent / "untouched"
    original.write_bytes(b"private")
    local_open = transfer._open

    def swap_on_request(url, headers):
        if kind == "symlink":
            server.part.symlink_to(original)
        else:
            os.link(original, server.part)
        return local_open(url, headers)

    monkeypatch.setattr(transfer, "_open", swap_on_request)
    with pytest.raises(OSError):
        server.run()
    assert original.read_bytes() == b"private" and not server.dest.exists()
