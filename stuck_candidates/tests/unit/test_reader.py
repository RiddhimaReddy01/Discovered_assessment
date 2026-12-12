import os, tempfile
import openpyxl

from pipeline.reader import read_csv


def _base_xlsx(tmp, leading_blank_rows=0):
    path = os.path.join(tmp, "t.xlsx")
    wb = openpyxl.Workbook(); ws = wb.active
    for _ in range(leading_blank_rows):
        ws.append([None] * 6)
    ws.append(["Candidate Name", "Email", "Job Title", "Status", "Status Date", "Hiring Manager"])
    ws.append(["Alice", "a@x.com", "Eng", "New Candidate", "2024-03-01", "dana"])
    wb.save(path)
    return path


def test_excel_leading_blank_rows_skipped():
    with tempfile.TemporaryDirectory() as tmp:
        path = _base_xlsx(tmp, leading_blank_rows=3)
        headers, row_iter = read_csv(path)
        rows = list(row_iter)
        assert headers[0] == "Candidate Name", f"expected real headers, got {headers}"
        assert len(rows) == 1
        assert rows[0]["Candidate Name"] == "Alice"


def test_excel_no_blank_rows_still_works():
    with tempfile.TemporaryDirectory() as tmp:
        path = _base_xlsx(tmp, leading_blank_rows=0)
        headers, row_iter = read_csv(path)
        rows = list(row_iter)
        assert headers[0] == "Candidate Name"
        assert len(rows) == 1
