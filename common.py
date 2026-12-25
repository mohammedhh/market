"""Helpers shared by every data source."""
import asyncio
import json
import ssl
import time
from pathlib import Path

import certifi

HOME = Path.home() / ".market-terminal"


def now_ms():
    return int(time.time() * 1000)


def sse(event, **data):
    data["at"] = now_ms()
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def windows_ca_file():
    """Write a trust list that includes the certificates Windows trusts.

    Antivirus web scanning (e.g. Avast) signs traffic with its own certificate.
    Windows knows it, Python's bundled list does not. Verification stays on.
    """
    pem = Path(certifi.where()).read_text(encoding="utf-8")
    for cert, encoding, trust in ssl.enum_certificates("ROOT"):
        if encoding == "x509_asn" and (trust is True or "1.3.6.1.5.5.7.3.1" in trust):
            pem += "\n" + ssl.DER_cert_to_PEM_cert(cert)
    HOME.mkdir(exist_ok=True)
    target = HOME / "ca.pem"
    target.write_text(pem, encoding="utf-8")
    return str(target)


class Cached:
    """Runs fn at most once per ttl seconds; callers in between share the result."""

    def __init__(self, ttl, fn, good=None, retry=20):
        """good(value) says whether the result is complete; if not, it is kept only retry seconds."""
        self.ttl, self.fn, self.good, self.retry = ttl, fn, good, retry
        self.hold = ttl
        self.lock = asyncio.Lock()
        self.value, self.when = None, 0.0

    async def get(self):
        async with self.lock:
            if time.time() - self.when > self.hold:
                self.value = await self.fn()
                self.hold = self.ttl if self.good is None or self.good(self.value) else self.retry
                self.when = time.time()
            return self.value

    def expire(self):
        self.when = 0.0
