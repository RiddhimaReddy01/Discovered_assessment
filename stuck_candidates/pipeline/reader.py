import csv
from pathlib import Path
from typing import Iterator, List, Tuple

CHUNK_SIZE = 1_000


def read_csv(path: str) -> Tuple[List[str], Iterator[dict]]:
    """Returns (headers, lazy_row_iterator). Accepts .csv, .xlsx, or .xls."""
    if Path(path).suffix.lower() in {".xlsx", ".xls"}:
        return _read_excel(path)
    return _read_csv(path)


def _detect_encoding(path: str) -> str:
    try:
        with open(path, encoding="utf-8-sig") as fh:
            fh.read(4096)
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "latin-1"  # latin-1 accepts all byte values; handles Windows-1252 exports


def _read_csv(path: str) -> Tuple[List[str], Iterator[dict]]:
    enc = _detect_encoding(path)
    with open(path, newline="", encoding=enc) as fh:
        headers = list(csv.DictReader(fh).fieldnames or [])
    return headers, _stream_csv(path, enc)


def _stream_csv(path: str, enc: str) -> Iterator[dict]:
    with open(path, newline="", encoding=enc) as fh:
        reader = csv.DictReader(fh)
        chunk: List[dict] = []
        for row in reader:
            chunk.append(dict(row))
            if len(chunk) >= CHUNK_SIZE:
                yield from chunk
                chunk.clear()
        if chunk:
            yield from chunk


def _read_excel(path: str) -> Tuple[List[str], Iterator[dict]]:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.active
        raw_rows = ws.iter_rows(values_only=True)
        # skip leading all-None rows (Excel files often have blank rows above the data table)
        headers = None
        for row in raw_rows:
            if not all(v is None for v in row):
                headers = [str(c) if c is not None else "" for c in row]
                break
        if headers is None:
            return [], iter([])  # empty file — validator handles it
        records = list(_stream_excel(headers, raw_rows))
    finally:
        wb.close()
    return headers, iter(records)


def _stream_excel(headers: List[str], rows) -> Iterator[dict]:
    from datetime import datetime as _dt
    chunk: List[dict] = []
    for row in rows:
        if all(v is None for v in row):  # skip trailing empty rows from Excel
            continue
        record = {}
        for h, v in zip(headers, row):
            if isinstance(v, _dt):
                record[h] = v.strftime("%Y-%m-%d")
            elif v is None:
                record[h] = ""
            else:
                record[h] = str(v)
        chunk.append(record)
        if len(chunk) >= CHUNK_SIZE:
            yield from chunk
            chunk.clear()
    if chunk:
        yield from chunk
