"""Report generation for console output and .xlsx export."""

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from image_dup_checker.fingerprint import DuplicateGroup
from image_dup_checker.head_fetcher import HeadResult


def print_console(
    groups: list[DuplicateGroup],
    results: dict[str, HeadResult],
    exact_dupes: dict[str, int] | None = None,
) -> None:
    """Print a formatted duplication report to the console."""
    total = len(results)
    successful = sum(1 for r in results.values() if r.is_success)
    failed = total - successful
    errors = {url: r for url, r in results.items() if r.error}
    dup_url_count = sum(len(g.urls) for g in groups)

    print("\n=== Image Duplication Report ===\n")

    # Report identical URLs found in the input
    if exact_dupes:
        print(f"=== Identical URLs in Input ({len(exact_dupes)} URLs) ===")
        for url, count in exact_dupes.items():
            print(f"  - {url}  (appears {count} times)")
        print()

    if not groups:
        print(f"No metadata-based duplicates found across {total} unique URLs.\n")
    else:
        print(
            f"Found {len(groups)} duplicate group(s) "
            f"across {total} unique URLs ({failed} errors skipped)\n"
        )
        for i, group in enumerate(groups, 1):
            print(
                f"--- Group {i} "
                f"[{group.confidence.upper()} confidence | "
                f"Matched by: {group.match_basis}] ---"
            )
            for j, url in enumerate(group.urls, 1):
                print(f"  {j}. {url}")
            print()

    if errors:
        print(f"=== Errors ({len(errors)} URLs) ===")
        for url, result in errors.items():
            print(f"  - {url} -> {result.error}")
        print()

    # URLs with no useful metadata (successful but insufficient headers)
    insufficient = [
        url
        for url, r in results.items()
        if r.is_success and not r.has_useful_metadata
    ]
    if insufficient:
        print(
            f"=== URLs with Insufficient Metadata "
            f"({len(insufficient)} URLs) ==="
        )
        for url in insufficient:
            print(f"  - {url}")
        print()

    print("=== Summary ===")
    print(f"  Total URLs processed:    {total}")
    print(f"  Successful HEAD requests:{successful}")
    print(f"  Failed HEAD requests:    {failed}")
    print(f"  Duplicate groups found:  {len(groups)}")
    print(f"  URLs involved in dupes:  {dup_url_count}")
    if exact_dupes:
        print(f"  Identical URLs in input: {len(exact_dupes)}")
    print(f"  Unique (non-dup) URLs:   {successful - dup_url_count}")
    print()


def write_xlsx(
    groups: list[DuplicateGroup],
    results: dict[str, HeadResult],
    output_path: str,
    exact_dupes: dict[str, int] | None = None,
) -> None:
    """Write the duplication report to an .xlsx file with three/four sheets."""
    wb = Workbook()

    _write_duplicates_sheet(wb.active, groups, results)
    if exact_dupes:
        _write_exact_dupes_sheet(wb.create_sheet("Identical URLs"), exact_dupes)
    _write_errors_sheet(wb.create_sheet("Errors"), results)
    _write_summary_sheet(wb.create_sheet("Summary"), groups, results, exact_dupes)

    wb.save(output_path)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
_ALT_ROW_FILL = PatternFill(start_color="D9E2F3", end_color="D9E2F3", fill_type="solid")


def _style_header(ws, col_count: int) -> None:
    """Apply bold white-on-blue styling to the header row and freeze it."""
    for col in range(1, col_count + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="left")
    ws.freeze_panes = "A2"


def _auto_width(ws) -> None:
    """Set column widths based on content (capped at 80 chars)."""
    for col_cells in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col_cells[0].column)
        for cell in col_cells:
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max_len + 2, 80)


def _write_duplicates_sheet(
    ws,
    groups: list[DuplicateGroup],
    results: dict[str, HeadResult],
) -> None:
    ws.title = "Duplicate Groups"
    headers = [
        "Group",
        "Confidence",
        "Match Basis",
        "URL",
        "ETag",
        "Content-Length",
        "Content-MD5",
        "Last-Modified",
        "Content-Type",
    ]
    ws.append(headers)
    _style_header(ws, len(headers))

    row_num = 2
    for i, group in enumerate(groups, 1):
        for url in group.urls:
            r = results.get(url)
            ws.append([
                i,
                group.confidence.upper(),
                group.match_basis,
                url,
                r.etag if r else "",
                r.content_length if r else "",
                r.content_md5 if r else "",
                r.last_modified if r else "",
                r.content_type if r else "",
            ])
            # Alternate row coloring per group
            if i % 2 == 0:
                for col in range(1, len(headers) + 1):
                    ws.cell(row=row_num, column=col).fill = _ALT_ROW_FILL
            row_num += 1

    _auto_width(ws)


def _write_exact_dupes_sheet(ws, exact_dupes: dict[str, int]) -> None:
    headers = ["URL", "Occurrences in Input"]
    ws.append(headers)
    _style_header(ws, len(headers))

    for url, count in exact_dupes.items():
        ws.append([url, count])

    _auto_width(ws)


def _write_errors_sheet(ws, results: dict[str, HeadResult]) -> None:
    headers = ["URL", "Error"]
    ws.append(headers)
    _style_header(ws, len(headers))

    for url, r in results.items():
        if r.error:
            ws.append([url, r.error])

    _auto_width(ws)


def _write_summary_sheet(
    ws,
    groups: list[DuplicateGroup],
    results: dict[str, HeadResult],
    exact_dupes: dict[str, int] | None = None,
) -> None:
    total = len(results)
    successful = sum(1 for r in results.values() if r.is_success)
    failed = total - successful
    dup_url_count = sum(len(g.urls) for g in groups)

    headers = ["Metric", "Value"]
    ws.append(headers)
    _style_header(ws, len(headers))

    rows = [
        ("Total Unique URLs Processed", total),
        ("Successful HEAD Requests", successful),
        ("Failed HEAD Requests", failed),
        ("Duplicate Groups Found (by metadata)", len(groups)),
        ("URLs Involved in Duplicates", dup_url_count),
        ("Identical URLs in Input", len(exact_dupes) if exact_dupes else 0),
        ("Unique (Non-Duplicate) URLs", successful - dup_url_count),
    ]
    for metric, value in rows:
        ws.append([metric, value])

    _auto_width(ws)
