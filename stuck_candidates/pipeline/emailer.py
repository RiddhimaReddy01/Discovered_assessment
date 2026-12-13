"""Send per-manager and office-manager emails, or stage them as .eml files."""
import os
import smtplib
from email.encoders import encode_base64
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def _build_msgs(manager_files, managers, office_files, run_date, from_addr,
                manager_counts=None, office_counts=None):
    """Build (label, MIMEMultipart) list — one entry per email to send."""
    manager_counts = manager_counts or {}
    office_counts = office_counts or {}
    msgs = []

    for norm, path in manager_files.items():
        info = managers.get(norm)
        if not info or info.get("role", "hiring_manager") != "hiring_manager":
            continue
        first_name = info["display_name"].split()[0]
        counts = manager_counts.get(norm, {})
        stuck = counts.get("stuck", 0)
        data_issues = counts.get("data_issues", 0)
        parts = []
        if stuck:
            parts.append(f"{stuck} stuck candidate{'s' if stuck != 1 else ''}")
        if data_issues:
            parts.append(f"{data_issues} data quality issue{'s' if data_issues != 1 else ''}")
        summary = " and ".join(parts) if parts else "no items"
        body = (
            f"Hi {first_name},\n\n"
            f"You have {summary} this week. Please review the attached workbook "
            f"and update each candidate's stage in the ATS.\n\n"
            f"If a candidate's status looks wrong, reply to this email."
        )
        msg = MIMEMultipart()
        msg["From"] = from_addr
        msg["To"] = info["email"]
        msg["Subject"] = f"Your stuck candidates — {run_date}"
        msg.attach(MIMEText(body, "plain"))
        with open(path, "rb") as fh:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(fh.read())
            encode_base64(part)
            part.add_header("Content-Disposition", "attachment", filename=os.path.basename(path))
            msg.attach(part)
        msgs.append((f"hiring_{norm.replace(' ', '_')}", msg))

    office_mgr = next((info for info in managers.values() if info.get("role") == "office_manager"), None)
    if office_mgr is None:
        print("Warning: no office_manager in managers.csv — skipping office manager email")
    else:
        unassigned = office_counts.get("unassigned", 0)
        changes = office_counts.get("changes", 0)
        parts = []
        if unassigned:
            parts.append(f"{unassigned} candidate{'s' if unassigned != 1 else ''} need assignment")
        if changes:
            parts.append(f"{changes} candidate{'s' if changes != 1 else ''} changed status")
        summary = ". ".join(parts) if parts else "No new activity"
        body = (
            f"This week: {summary}.\n\n"
            f"To assign unassigned candidates, run:\n"
            f"  python stuck_candidates.py assign --out output/\n\n"
            f"Attached: unassigned candidates + weekly changes workbook."
        )
        msg = MIMEMultipart()
        msg["From"] = from_addr
        msg["To"] = office_mgr["email"]
        msg["Subject"] = f"Unassigned candidates + weekly changes — {run_date}"
        msg.attach(MIMEText(body, "plain"))
        for path in office_files:
            if not path or not os.path.exists(path):
                continue
            with open(path, "rb") as fh:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(fh.read())
                encode_base64(part)
                part.add_header("Content-Disposition", "attachment", filename=os.path.basename(path))
                msg.attach(part)
        msgs.append(("office_manager", msg))

    return msgs


def send_emails(manager_files, managers, office_files, run_date, eml_dir=None,
                manager_counts=None, office_counts=None):
    if eml_dir is None:
        missing = [k for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS", "SMTP_FROM")
                   if not os.environ.get(k)]
        if missing:
            raise RuntimeError(f"Missing SMTP env vars: {', '.join(missing)}")
        from_addr = os.environ["SMTP_FROM"]
    else:
        from_addr = os.environ.get("SMTP_FROM", "noreply@localhost")

    msgs = _build_msgs(manager_files, managers, office_files, run_date, from_addr,
                       manager_counts, office_counts)

    if eml_dir is not None:
        os.makedirs(eml_dir, exist_ok=True)
        for label, msg in msgs:
            with open(os.path.join(eml_dir, label + ".eml"), "wb") as fh:
                fh.write(msg.as_bytes())
        print(f"{len(msgs)} email(s) staged to {eml_dir}/")
        return {"sent": len(msgs), "failed": 0, "recipients": [msg["To"] for _, msg in msgs], "staged": True}

    # SMTP delivery
    host = os.environ["SMTP_HOST"]
    port = int(os.environ["SMTP_PORT"])
    sent = 0
    failed = 0
    recipients = []
    failed_recipients = []
    with smtplib.SMTP(host, port) as smtp:
        if port == 587:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        for _, msg in msgs:
            try:
                smtp.send_message(msg)
                sent += 1
                recipients.append(msg["To"])
            except smtplib.SMTPException as exc:
                print(f"Warning: failed to send to {msg['To']}: {exc}")
                failed += 1
                failed_recipients.append(msg["To"])
    print(f"{sent} email(s) sent, {failed} failed.")
    return {"sent": sent, "failed": failed, "recipients": recipients, "failed_recipients": failed_recipients}
