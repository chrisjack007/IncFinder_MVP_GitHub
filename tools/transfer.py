"""Stream one pinned object into an exclusive installer cache. No model loading."""

import hashlib
import json
import os
import re
import stat
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


_CHUNK = 2 ** 20
_HOSTS = {
    "github.com": {"github.com", "objects.githubusercontent.com",
                   "release-assets.githubusercontent.com", "github-releases.githubusercontent.com"},
    "huggingface.co": {"huggingface.co", "cdn-lfs.huggingface.co", "cdn-lfs.hf.co",
                       "cdn-lfs-us-1.hf.co", "cdn-lfs-eu-1.hf.co", "cas-bridge.xethub.hf.co"},
}


def _host(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != parsed.hostname or "\\" in url:
        raise ValueError("Expected an HTTPS distribution URL")
    return parsed.hostname


class _Redirect(HTTPRedirectHandler):
    def __init__(self, origin):
        self.allowed = _HOSTS[origin]

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if _host(newurl) not in self.allowed:
            raise ValueError("Unapproved distribution host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, headers):
    origin = _host(url)
    request = Request(url, headers=headers)
    if origin == "huggingface.co" and (token := os.environ.get("HF_TOKEN")):
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        return build_opener(_Redirect(origin)).open(request, timeout=60)
    except HTTPError as error:
        return error  # inspect only status, then close like a normal response


class _StatusError(OSError):
    """Only numeric HTTP status, without the signed URL or server message."""


def _size(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Unsafe cache entry")
    return info.st_size


def _writer(path, offset=0):
    # Recheck the open descriptor after the network wait and before truncation.
    flags = os.O_WRONLY | os.O_CREAT | os.O_NONBLOCK | os.O_NOFOLLOW
    stream = os.fdopen(os.open(path, flags, 0o600), "wb")
    try:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Unsafe cache entry")
        if offset and info.st_size != offset:
            raise ValueError("Cache length changed")
        stream.truncate(offset)
        stream.seek(offset)
        return stream
    except BaseException:
        stream.close()
        raise


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256")


def _strong(tag):
    return isinstance(tag, str) and re.fullmatch(r'"[!\x23-\x7e]{1,256}"', tag)


def _checkpoint(part, state, identity, size):
    """A source, validator, byte offset and local prefix must all agree."""
    length, metadata_size = _size(part), _size(state)
    if length and length < size and metadata_size and metadata_size <= 2048:
        try:
            data = json.loads(state.read_text(encoding="ascii"))
        except (ValueError, RecursionError):
            data = None
        if (isinstance(data, dict) and data.get("identity") == identity
                and data.get("offset") == length and _strong(data.get("etag"))):
            digest = _digest(part)
            if data.get("prefix") == digest.hexdigest():
                return length, data["etag"], digest
    return 0, None, hashlib.sha256()


def _header(response, name):
    if not hasattr(response.headers, "get_all"):
        return response.headers.get(name)
    values = response.headers.get_all(name, [])
    if len(values) > 1:
        raise ValueError("Duplicate HTTP header")
    return values[0] if values else None


def _receive(response, part, state, identity, size, offset, digest, metrics):
    tag = _header(response, "ETag")
    length = _header(response, "Content-Length")
    if length is not None and length != str(size - offset):
        raise ValueError("Unexpected HTTP length")
    if _header(response, "Content-Encoding") not in (None, "identity"):
        raise ValueError("Unexpected HTTP encoding")
    if not offset and _size(state) is not None:
        state.unlink()
    with _writer(part, offset) as out:
        while block := response.read(min(_CHUNK, size - offset + 1)):
            metrics["network_bytes"] += len(block)
            offset += len(block)
            if offset > size:
                raise ValueError("Oversize response")
            out.write(block)
            digest.update(block)
            if offset < size and _strong(tag):
                out.flush()
                checkpoint = {"identity": identity, "etag": tag, "offset": offset,
                              "prefix": digest.hexdigest()}
                with _writer(state) as marker:
                    marker.write(json.dumps(checkpoint).encode("ascii"))
    if offset != size:
        raise OSError("Truncated download")


def _download(url, part, state, identity, size, metrics):
    offset, tag, digest = _checkpoint(part, state, identity, size)
    while True:
        headers = {"Accept-Encoding": "identity"}
        if offset:
            headers.update({"Range": f"bytes={offset}-", "If-Range": tag})
        # A cache hit never reaches this point. Keep HTTP outcomes distinct from file integrity.
        if "access" in metrics:
            metrics["access"]["rf"] = "failed"
        with _open(url, headers) as response:
            status = response.status
            if offset and status in (206, 412, 416):
                if (status != 206 or _header(response, "ETag") != tag
                        or _header(response, "Content-Length") not in (None, str(size - offset))
                        or _header(response, "Content-Range") != f"bytes {offset}-{size - 1}/{size}"):
                    # Retry once without Range. Never append to an unconfirmed prefix.
                    offset, digest = 0, hashlib.sha256()
                    continue
            elif status == 200 and _header(response, "Content-Range") is None:
                offset, digest = 0, hashlib.sha256()
            else:
                raise _StatusError(f"HTTP {int(status)}; check source and access")
            _receive(response, part, state, identity, size, offset, digest, metrics)
            if "access" in metrics:
                metrics["access"]["rf"] = "success"
            return


def fetch(url, dest, expected, metrics):
    """Verify or fetch one file. The caller owns the locked cache directory."""
    size, checksum = expected.get("size_bytes"), expected.get("sha256")
    if (type(size) is not int or size < 1 or not isinstance(checksum, str)
            or not re.fullmatch("[a-f0-9]{64}", checksum)):
        raise ValueError("Invalid object size or SHA-256")
    if _host(url) not in _HOSTS or urlsplit(url).query or urlsplit(url).fragment:
        raise ValueError("Unapproved object origin")
    if ".." in dest.parts or any(parent.is_symlink() for parent in dest.absolute().parents):
        raise ValueError("Unsafe cache path")
    prior_size = _size(dest)
    if prior_size == size and _digest(dest).hexdigest() == checksum:
        return
    part = dest.with_name(dest.name + ".part")
    state = dest.with_name(dest.name + ".part.json")
    _size(state)
    identity = hashlib.sha256(json.dumps([url, dest.name, size, checksum]).encode()).hexdigest()
    try:
        if _size(part) != size or _digest(part).hexdigest() != checksum:
            _download(url, part, state, identity, size, metrics)
    except _StatusError:
        raise
    except (OSError, ValueError, HTTPException):
        # Signed redirect URLs, proxy details and headers must never enter receipts.
        raise OSError("Transfer failed; check access, source and cache, then retry") from None
    if _size(part) != size or _digest(part).hexdigest() != checksum:
        raise ValueError("Downloaded file failed SHA-256 verification")
    if _size(dest) != prior_size:
        raise ValueError("Cache changed during transfer")
    state.unlink(missing_ok=True)
    part.replace(dest)
