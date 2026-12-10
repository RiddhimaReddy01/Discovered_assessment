import csv
from pathlib import Path
from typing import Iterator, List, Tuple

CHUNK_SIZE = 1_000


def read_csv(path: str) -> Tuple[List[str], Iterator[dict]]:
    """Returns (headers, lazy_row_iterator). Accepts .csv, .xlsx, or .xls."""
    if Path(path).suffix.lower() in {".xlsx", ".xls"}:
        return _read_excel(path)
    return _read_csv(path)


def _read_csv(path: str) -> Tuple[List[str], Iterator[dict]]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        headers = list(csv.DictReader(fh).fieldnames or [])
    return headers, _stream_csv(path)


def _stream_csv(path: str) -> Iterator[dict]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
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
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    headers = [str(c) if c is not None else "" for c in next(rows)]
    return headers, _stream_excel(headers, rows)


def _stream_excel(headers: List[str], rows) -> Iterator[dict]:
    from datetime import datetime as _dt
    chunk: List[dict] = []
    for row in rows:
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
