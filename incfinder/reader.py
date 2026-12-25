"""Read one record at a time. Never use a sequence identifier as a key."""
import gzip
from codecs import BOM_UTF8
from itertools import chain
from pathlib import Path


def fasta(lines):
    pieces = []
    header = None
    for line in lines:
        if line.startswith(b">"):
            if header is not None:
                yield header, b"".join(pieces)
                pieces.clear()
            header = line[1:].rstrip(b"\r\n")
        else:
            pieces.append(line.rstrip(b"\r\n"))
    yield header, b"".join(pieces)


def fastq(lines):
    for line in lines:
        if not line.startswith(b"@"):
            raise ValueError("FASTQ expected @ header")
        bases = bytearray()
        for piece in lines:
            if piece.startswith(b"+"):
                break
            if piece.startswith(b"@"):
                raise ValueError("FASTQ missing + before next header")
            bases.extend(piece.rstrip(b"\r\n"))
        else:
            raise ValueError("FASTQ missing +")
        remaining = len(bases)
        while True:
            quality = next(lines, None)
            if quality is None:
                raise ValueError("FASTQ quality too short")
            remaining -= len(quality.rstrip(b"\r\n"))
            if not remaining:
                break
            if remaining < 0:
                raise ValueError("FASTQ quality too long")
        yield line[1:].rstrip(b"\r\n"), bytes(bases)


def records(path):
    with Path(path).open("rb") as raw:
        compressed = raw.peek(2)[:2] == b"\x1f\x8b"
        with gzip.GzipFile(fileobj=raw) if compressed else raw as handle:
            first = next(handle, b"").removeprefix(BOM_UTF8)
            start = next((s for s in chain([first], handle) if s.strip()), b"")
            parse = {b">": fasta, b"@": fastq}.get(start[:1])
            if parse is None:
                raise ValueError("empty input or unknown format")
            for header, bases in parse(chain([start], handle)):
                yield header.decode("utf-8"), bases.upper()
