"""CLI entry point for the image duplication checker."""

import argparse
import sys
from collections import Counter

from image_dup_checker.excel_io import read_urls
from image_dup_checker.fingerprint import group_duplicates
from image_dup_checker.head_fetcher import fetch_all
from image_dup_checker.report import print_console, write_xlsx


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="image_dup_checker",
        description=(
            "Check for duplicate images by comparing HTTP HEAD metadata "
            "(ETag, Content-Length, etc.) — no image downloading required."
        ),
    )
    parser.add_argument(
        "input_file",
        help="Path to an .xlsx file containing image URLs.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="duplicates_report.xlsx",
        help="Output .xlsx report path (default: duplicates_report.xlsx).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=10,
        help="Per-request timeout in seconds (default: 10).",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=50,
        help="Max concurrent HEAD requests (default: 50).",
    )
    parser.add_argument(
        "--column",
        default=None,
        help="Explicit column name for image URLs (auto-detected if omitted).",
    )
    parser.add_argument(
        "--min-confidence",
        choices=["high", "medium", "low"],
        default="low",
        help="Minimum confidence level to report (default: low).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)

    try:
        urls = read_urls(args.input_file, args.column)
    except (FileNotFoundError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if not urls:
        print("No URLs found in the input file.", file=sys.stderr)
        sys.exit(1)

    # Detect identical URLs in the input (same URL appearing multiple times)
    url_counts = Counter(urls)
    exact_dupes = {url: count for url, count in url_counts.items() if count > 1}
    unique_urls = list(url_counts.keys())

    print(f"Found {len(urls)} URLs ({len(unique_urls)} unique). Starting HEAD requests...", file=sys.stderr)

    results = fetch_all(unique_urls, args.timeout, args.concurrency)
    groups = group_duplicates(results, args.min_confidence)

    print_console(groups, results, exact_dupes)
    write_xlsx(groups, results, args.output, exact_dupes)

    print(f"Report saved to {args.output}")
