"""Read image URLs from .xlsx files with auto-detection of the URL column."""

import os

from openpyxl import load_workbook

CANDIDATE_NAMES = {
    "url",
    "image url",
    "image_url",
    "imageurl",
    "img_url",
    "img url",
    "link",
    "image link",
    "image_link",
}


def read_urls(file_path: str, column_hint: str | None = None) -> list[str]:
    """Read image URLs from the first sheet of an .xlsx file.

    Args:
        file_path: Path to the .xlsx file.
        column_hint: Optional explicit column name to use.

    Returns:
        List of non-empty URL strings.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not .xlsx or no URL column is found.
    """
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    if not file_path.lower().endswith(".xlsx"):
        raise ValueError(f"Expected an .xlsx file, got: {file_path}")

    wb = load_workbook(file_path, read_only=True, data_only=True)
    ws = wb.active

    # Read header row
    headers = []
    for cell in next(ws.iter_rows(min_row=1, max_row=1)):
        headers.append(cell.value)

    # Find the URL column index
    url_col_idx = _find_url_column(headers, column_hint)

    # Extract URLs from all data rows
    urls = []
    for row in ws.iter_rows(min_row=2):
        cell_value = row[url_col_idx].value
        if cell_value is not None:
            url = str(cell_value).strip()
            if url:
                urls.append(url)

    wb.close()
    return urls


def _find_url_column(headers: list, column_hint: str | None) -> int:
    """Find the index of the URL column in the header row.

    Args:
        headers: List of header cell values.
        column_hint: Optional explicit column name.

    Returns:
        Zero-based column index.

    Raises:
        ValueError: If no matching column is found.
    """
    normalized = [
        str(h).strip().lower() if h is not None else "" for h in headers
    ]

    if column_hint:
        hint_lower = column_hint.strip().lower()
        for i, name in enumerate(normalized):
            if name == hint_lower:
                return i
        available = [str(h) for h in headers if h is not None]
        raise ValueError(
            f"Column '{column_hint}' not found. Available columns: {available}"
        )

    # Auto-detect from known candidate names
    for i, name in enumerate(normalized):
        if name in CANDIDATE_NAMES:
            return i

    available = [str(h) for h in headers if h is not None]
    raise ValueError(
        f"Could not auto-detect a URL column. "
        f"Available columns: {available}. "
        f"Use --column to specify the column name explicitly."
    )
