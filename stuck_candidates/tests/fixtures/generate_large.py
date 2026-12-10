"""Run from fixtures/ to regenerate large_stub.csv (1 500 rows — crosses the 1 000-row chunk boundary)."""
import csv
import random

STATUSES = ["New Candidate", "Send Assessment", "Assessment Completed",
            "Interview Scheduled", "Offer Sent"]
MANAGERS = ["Dana Wu", "Mike Torres", "Sam Rivera"]
DATES    = ["2024-01-15", "2024-02-01", "2024-02-15", "2024-03-01", "2024-03-10"]
JOBS     = ["HVAC Technician", "Plumber", "Electrician"]

with open("large_stub.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["Candidate Name", "Email", "Job Title", "Status", "Status Date", "Hiring Manager"])
    for i in range(1, 1_501):
        w.writerow([
            f"Candidate {i}",
            f"candidate{i}@example.com",
            random.choice(JOBS),
            random.choice(STATUSES),
            random.choice(DATES),
            random.choice(MANAGERS),
        ])

print("Generated large_stub.csv — 1 500 rows.")
