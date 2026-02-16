"""Tiered metadata fingerprinting to detect duplicate images without downloading."""

from collections import defaultdict
from dataclasses import dataclass, field

from image_dup_checker.head_fetcher import HeadResult

CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}


@dataclass
class DuplicateGroup:
    """A group of URLs that share the same metadata fingerprint."""

    fingerprint: str
    match_basis: str
    confidence: str
    urls: list[str] = field(default_factory=list)


def group_duplicates(
    results: dict[str, HeadResult],
    min_confidence: str = "low",
) -> list[DuplicateGroup]:
    """Group URLs by metadata fingerprint using a tiered approach.

    Tiers (processed highest-confidence first):
        1. ETag match (high confidence)
        2. Content-MD5 match (high confidence)
        3. Content-Length + Last-Modified match (medium confidence)
        4. Content-Length + Content-Type match, >1000 bytes (low confidence)

    URLs already covered by a higher-confidence group are not repeated
    in lower-confidence groups.

    Args:
        results: Dict mapping URL -> HeadResult from HEAD requests.
        min_confidence: Minimum confidence level to include ("high", "medium", "low").

    Returns:
        List of DuplicateGroup objects sorted by confidence then group size.
    """
    tier_buckets: dict[str, list[str]] = defaultdict(list)
    tier_meta: dict[str, tuple[str, str]] = {}  # key -> (match_basis, confidence)

    for url, result in results.items():
        if not result.is_success:
            continue

        # Tier 1: ETag
        if result.etag:
            key = f"etag:{result.etag}"
            tier_buckets[key].append(url)
            tier_meta[key] = ("ETag", "high")

        # Tier 2: Content-MD5
        if result.content_md5:
            key = f"md5:{result.content_md5}"
            tier_buckets[key].append(url)
            tier_meta[key] = ("Content-MD5", "high")

        # Tier 3: Content-Length + Last-Modified
        if result.content_length and result.last_modified:
            key = f"len+mod:{result.content_length}|{result.last_modified}"
            tier_buckets[key].append(url)
            tier_meta[key] = ("Content-Length + Last-Modified", "medium")

        # Tier 4: Content-Length + Content-Type (only if > 1000 bytes)
        if result.content_length and result.content_type:
            try:
                size = int(result.content_length)
            except ValueError:
                size = 0
            if size > 1000:
                key = f"len+type:{result.content_length}|{result.content_type}"
                tier_buckets[key].append(url)
                tier_meta[key] = ("Content-Length + Content-Type", "low")

    min_rank = CONFIDENCE_RANK.get(min_confidence, 1)

    # Sort by confidence descending, then group size descending
    sorted_keys = sorted(
        tier_buckets.keys(),
        key=lambda k: (
            CONFIDENCE_RANK[tier_meta[k][1]],
            len(tier_buckets[k]),
        ),
        reverse=True,
    )

    seen_urls: set[str] = set()
    groups: list[DuplicateGroup] = []

    for key in sorted_keys:
        urls = tier_buckets[key]
        if len(urls) < 2:
            continue

        match_basis, confidence = tier_meta[key]
        if CONFIDENCE_RANK[confidence] < min_rank:
            continue

        # Skip if all URLs are already in higher-confidence groups
        new_urls = [u for u in urls if u not in seen_urls]
        if not new_urls:
            continue

        groups.append(
            DuplicateGroup(
                fingerprint=key,
                match_basis=match_basis,
                confidence=confidence,
                urls=urls,
            )
        )
        seen_urls.update(urls)

    return groups
