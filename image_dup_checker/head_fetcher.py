"""Async HTTP HEAD request engine for fetching image metadata without downloading."""

import asyncio
import sys
from dataclasses import dataclass

import aiohttp


@dataclass
class HeadResult:
    """Metadata collected from a single HTTP HEAD request."""

    url: str
    status_code: int | None = None
    etag: str | None = None
    content_length: str | None = None
    content_md5: str | None = None
    last_modified: str | None = None
    content_type: str | None = None
    error: str | None = None

    @property
    def is_success(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 400

    @property
    def has_useful_metadata(self) -> bool:
        """True if at least one fingerprint-worthy header is present."""
        return any([self.etag, self.content_length, self.content_md5])


def _normalize_etag(value: str | None) -> str | None:
    """Strip weak-validator prefix and surrounding quotes for consistent comparison."""
    if value is None:
        return None
    value = value.strip()
    if value.upper().startswith("W/"):
        value = value[2:]
    value = value.strip('"').strip("'")
    return value if value else None


async def _fetch_one(
    session: aiohttp.ClientSession,
    semaphore: asyncio.Semaphore,
    url: str,
    counter: dict,
    total: int,
) -> HeadResult:
    """Fetch HEAD metadata for a single URL."""
    async with semaphore:
        try:
            async with session.head(url, allow_redirects=True) as resp:
                result = HeadResult(
                    url=url,
                    status_code=resp.status,
                    etag=_normalize_etag(resp.headers.get("ETag")),
                    content_length=resp.headers.get("Content-Length"),
                    content_md5=resp.headers.get("Content-MD5"),
                    last_modified=resp.headers.get("Last-Modified"),
                    content_type=resp.headers.get("Content-Type"),
                )
                if resp.status >= 400:
                    result.error = f"HTTP {resp.status}"
                return result
        except aiohttp.ClientError as e:
            return HeadResult(url=url, error=f"Connection error: {e}")
        except asyncio.TimeoutError:
            return HeadResult(url=url, error="Request timed out")
        except Exception as e:
            return HeadResult(url=url, error=f"Unexpected error: {e}")
        finally:
            counter["done"] += 1
            print(
                f"\rFetching... {counter['done']}/{total}",
                end="",
                file=sys.stderr,
                flush=True,
            )


async def _fetch_all_async(
    urls: list[str],
    timeout_seconds: int = 10,
    max_concurrency: int = 50,
) -> dict[str, HeadResult]:
    """Perform concurrent HEAD requests for all URLs."""
    semaphore = asyncio.Semaphore(max_concurrency)
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)
    connector = aiohttp.TCPConnector(limit=max_concurrency)
    counter = {"done": 0}

    async with aiohttp.ClientSession(
        connector=connector, timeout=timeout
    ) as session:
        tasks = [
            _fetch_one(session, semaphore, url, counter, len(urls))
            for url in urls
        ]
        results = await asyncio.gather(*tasks)

    print(file=sys.stderr)  # newline after progress
    return {r.url: r for r in results}


def fetch_all(
    urls: list[str],
    timeout_seconds: int = 10,
    max_concurrency: int = 50,
) -> dict[str, HeadResult]:
    """Synchronous wrapper to fetch HEAD metadata for all URLs.

    Args:
        urls: List of image URLs to check.
        timeout_seconds: Per-request timeout.
        max_concurrency: Maximum simultaneous requests.

    Returns:
        Dict mapping URL -> HeadResult.
    """
    return asyncio.run(
        _fetch_all_async(urls, timeout_seconds, max_concurrency)
    )
