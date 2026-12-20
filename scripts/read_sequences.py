"""Read FASTA or wrapped FASTQ and hash the original byte stream exactly once per pass."""

import gzip
import hashlib
import io
import zlib
from dataclasses import dataclass
from pathlib import Path

from common import Error, digest, require


@dataclass(frozen=True, slots=True)
class Record:
    row_index: int
    record_id: str
    header: str
    sequence: str | None
    undecodable_digest: str | None = None

    @property
    def sha256(self):
        return self.undecodable_digest or digest(self.sequence.encode("utf-8"))


class HashedReader(io.RawIOBase):
    def __init__(self, source):
        self.source = source
        self.hash = hashlib.sha256()
        self.size = 0

    def readable(self):
        return True

    def readinto(self, buf):
        n = self.source.readinto(buf)
        self.hash.update(memoryview(buf)[:n])
        self.size += n
        return n


def source_info(path, code=10):
    try:
        st = Path(path).stat()
        require(Path(path).is_file(), f"Not a file: {path}", code)
        return {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    except OSError as exc:
        raise Error(code, f"Cannot open input {path}: {exc}") from exc


def _line(blob):
    return blob.rstrip(b"\r\n")


def _record(i, head, body):
    title = _line(head)[1:].decode("utf-8")
    first = title.split(maxsplit=1)
    raw = b"".join(body)
    try:
        sequence = raw.decode("utf-8")
    except UnicodeDecodeError:
        # The boundary is known, but a byte count is not a reliable base count.
        return Record(i, first[0] if first else "", title, None, digest(raw))
    return Record(
        i, first[0] if first else "", title, sequence.translate(str.maketrans("acgtn", "ACGTN"))
    )


def parse(stream):
    head = stream.readline().removeprefix(b"\xef\xbb\xbf")
    require(head, "empty_file", 10)
    require(head[:1] in (b">", b"@"), "missing_initial_header", 10)
    index = 0
    if head.startswith(b">"):
        parts = []
        for line in stream:
            if line.startswith(b">"):
                yield _record(index, head, parts)
                head, parts = line, []
                index += 1
            else:
                parts.append(_line(line))
        yield _record(index, head, parts)
        return
    while head:
        require(
            head.startswith(b"@"), f"quality_length_mismatch: next header after {index - 1}", 10
        )
        parts = []
        for line in stream:
            if line.startswith(b"+"):
                break
            require(not line.startswith(b"@"), f"missing_plus row={index}", 10)
            parts.append(_line(line))
        else:
            raise Error(10, f"missing_plus row={index}")
        length = sum(map(len, parts))
        count = 0
        # Even an empty record has one physical quality line. Quality content is opaque.
        while True:
            line = stream.readline()
            require(line, f"quality_length_mismatch row={index}", 10)
            count += len(_line(line))
            require(count <= length, f"quality_length_mismatch row={index}", 10)
            if count == length:
                break
        yield _record(index, head, parts)
        head = stream.readline()
        index += 1


def iter_records(path, facts=None, progress=None):
    path = Path(path)
    before = source_info(path)
    facts = {} if facts is None else facts
    count = 0
    try:
        with path.open("rb") as raw:
            meter = HashedReader(raw)
            buffered = io.BufferedReader(meter, 1024 * 1024)
            zipped = buffered.peek(2)[:2] == b"\x1f\x8b" or path.suffix.lower() == ".gz"
            stream = gzip.GzipFile(fileobj=buffered) if zipped else buffered
            with stream:
                for record in parse(stream):
                    count += 1
                    if progress:
                        progress.tick(meter.size, f"records={count}")
                    yield record
            require(
                before == source_info(path, 20) and meter.size == before["size"],
                "Input changed during read",
            )
            facts.update(before, sha256=meter.hash.hexdigest(), records=count, gzip=zipped)
    except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
        raise Error(10, "gzip_corrupt") from exc
    except UnicodeError as exc:
        raise Error(10, "Input header/sequence must be UTF-8") from exc


def inspect_input(path, row_index=None, progress=None):
    facts = {}
    if progress:
        progress.begin("read", source_info(path)["size"])
    for rec in iter_records(path, facts, progress):
        if row_index is None or rec.row_index == row_index:
            print(
                rec.row_index,
                repr(rec.header),
                len(rec.sequence) if rec.sequence is not None else "NA",
                rec.sha256,
                sep="\t",
            )
            if row_index is not None:
                return {"preview": row_index, "complete_check": False}
    require(row_index is None, "row-index outside input", 10)
    return facts
