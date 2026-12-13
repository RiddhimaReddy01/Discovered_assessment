"""
Phase 2 emailer tests.

All tests will raise NotImplementedError until send_emails is implemented.
That is expected — classify as "expected failure, impl missing".
"""
import os
import smtplib
import tempfile
from unittest.mock import MagicMock, patch

import pytest

import pipeline.emailer as _emailer

# ── fixture helpers ──────────────────────────────────────────────────────────

SMTP_ENV = {
    "SMTP_HOST": "smtp.example.com",
    "SMTP_PORT": "587",
    "SMTP_USER": "user@example.com",
    "SMTP_PASS": "secret",
    "SMTP_FROM": "noreply@example.com",
}


def _set_smtp_env(monkeypatch):
    for k, v in SMTP_ENV.items():
        monkeypatch.setenv(k, v)


def _mgr(norm, display, email, role="hiring_manager"):
    return {norm: {"display_name": display, "email": email, "role": role}}


def _two_hiring_managers():
    mgrs = {}
    mgrs.update(_mgr("alice smith", "Alice Smith", "manager1@example.com"))
    mgrs.update(_mgr("bob jones", "Bob Jones", "manager2@example.com"))
    return mgrs


def _manager_files(tmp_dir, *norms):
    files = {}
    for norm in norms:
        p = os.path.join(tmp_dir, norm.replace(" ", "_") + ".xlsx")
        open(p, "wb").close()
        files[norm] = p
    return files


def _office_files(tmp_dir):
    a = os.path.join(tmp_dir, "unassigned_12-13-2026.xlsx")
    b = os.path.join(tmp_dir, "changes_this_week.xlsx")
    open(a, "wb").close()
    open(b, "wb").close()
    return [a, b]


# ── SMTP env validation ──────────────────────────────────────────────────────

def test_missing_smtp_env_raises_before_connection(monkeypatch):
    for k in SMTP_ENV:
        monkeypatch.delenv(k, raising=False)
    with patch("pipeline.emailer.smtplib.SMTP") as mock_smtp:
        with pytest.raises((SystemExit, ValueError, EnvironmentError, RuntimeError)):
            _emailer.send_emails({}, {}, [], "12-12-2026")
        mock_smtp.assert_not_called()


def test_missing_one_smtp_env_raises(monkeypatch):
    _set_smtp_env(monkeypatch)
    monkeypatch.delenv("SMTP_PASS")
    with patch("pipeline.emailer.smtplib.SMTP"):
        with pytest.raises((SystemExit, ValueError, EnvironmentError, RuntimeError)):
            _emailer.send_emails({}, {}, [], "12-12-2026")


# ── sending behaviour ────────────────────────────────────────────────────────

def test_sends_one_email_per_hiring_manager(monkeypatch):
    _set_smtp_env(monkeypatch)
    mgrs = _two_hiring_managers()
    with tempfile.TemporaryDirectory() as tmp:
        files = _manager_files(tmp, "alice smith", "bob jones")
        with patch("pipeline.emailer.smtplib.SMTP") as mock_cls:
            ctx = MagicMock()
            mock_cls.return_value.__enter__ = lambda s: ctx
            mock_cls.return_value.__exit__ = MagicMock(return_value=False)
            _emailer.send_emails(files, mgrs, _office_files(tmp), "12-12-2026")
    assert ctx.send_message.call_count >= 2


def test_manager_without_file_skipped(monkeypatch):
    _set_smtp_env(monkeypatch)
    mgrs = _two_hiring_managers()
    with tempfile.TemporaryDirectory() as tmp:
        # only alice has a file
        files = _manager_files(tmp, "alice smith")
        with patch("pipeline.emailer.smtplib.SMTP") as mock_cls:
            ctx = MagicMock()
            mock_cls.return_value.__enter__ = lambda s: ctx
            mock_cls.return_value.__exit__ = MagicMock(return_value=False)
            _emailer.send_emails(files, mgrs, _office_files(tmp), "12-12-2026")
    # bob skipped — at most 1 hiring send + possibly 1 office = 2 max
    assert ctx.send_message.call_count < 3


def test_office_manager_gets_email_b(monkeypatch):
    _set_smtp_env(monkeypatch)
    mgrs = {}
    mgrs.update(_mgr("alice smith", "Alice Smith", "manager1@example.com"))
    mgrs.update(_mgr("bob jones", "Bob Jones", "manager2@example.com"))
    mgrs.update(_mgr("carol admin", "Carol Admin", "office@example.com", role="office_manager"))
    with tempfile.TemporaryDirectory() as tmp:
        files = _manager_files(tmp, "alice smith", "bob jones")
        with patch("pipeline.emailer.smtplib.SMTP") as mock_cls:
            ctx = MagicMock()
            mock_cls.return_value.__enter__ = lambda s: ctx
            mock_cls.return_value.__exit__ = MagicMock(return_value=False)
            _emailer.send_emails(files, mgrs, _office_files(tmp), "12-12-2026")
    # 2 hiring + 1 office = 3
    assert ctx.send_message.call_count == 3


def test_no_office_manager_prints_warning(monkeypatch, capsys):
    _set_smtp_env(monkeypatch)
    mgrs = _two_hiring_managers()  # no office_manager role
    with tempfile.TemporaryDirectory() as tmp:
        files = _manager_files(tmp, "alice smith", "bob jones")
        with patch("pipeline.emailer.smtplib.SMTP") as mock_cls:
            ctx = MagicMock()
            mock_cls.return_value.__enter__ = lambda s: ctx
            mock_cls.return_value.__exit__ = MagicMock(return_value=False)
            _emailer.send_emails(files, mgrs, _office_files(tmp), "12-12-2026")
    out = capsys.readouterr().out
    assert "office_manager" in out.lower() or "office manager" in out.lower()
    assert ctx.send_message.call_count == 2  # only the two hiring managers


def test_smtp_failure_one_manager_continues(monkeypatch):
    _set_smtp_env(monkeypatch)
    mgrs = _two_hiring_managers()
    with tempfile.TemporaryDirectory() as tmp:
        files = _manager_files(tmp, "alice smith", "bob jones")
        with patch("pipeline.emailer.smtplib.SMTP") as mock_cls:
            ctx = MagicMock()
            # first send raises, second must still fire
            ctx.send_message.side_effect = [smtplib.SMTPException("fail"), None]
            mock_cls.return_value.__enter__ = lambda s: ctx
            mock_cls.return_value.__exit__ = MagicMock(return_value=False)
            # should not raise
            _emailer.send_emails(files, mgrs, _office_files(tmp), "12-12-2026")
    assert ctx.send_message.call_count >= 2


def test_subject_line_hiring_manager(monkeypatch):
    _set_smtp_env(monkeypatch)
    mgrs = _mgr("alice smith", "Alice Smith", "manager1@example.com")
    with tempfile.TemporaryDirectory() as tmp:
        files = _manager_files(tmp, "alice smith")
        with patch("pipeline.emailer.smtplib.SMTP") as mock_cls:
            ctx = MagicMock()
            mock_cls.return_value.__enter__ = lambda s: ctx
            mock_cls.return_value.__exit__ = MagicMock(return_value=False)
            _emailer.send_emails(files, mgrs, [], "12-12-2026")
    assert ctx.send_message.call_count == 1
    msg = ctx.send_message.call_args[0][0]
    assert "Your stuck candidates" in msg["Subject"]


def test_single_smtp_connection(monkeypatch):
    _set_smtp_env(monkeypatch)
    mgrs = _two_hiring_managers()
    mgrs.update(_mgr("carol admin", "Carol Admin", "office@example.com", role="office_manager"))
    with tempfile.TemporaryDirectory() as tmp:
        files = _manager_files(tmp, "alice smith", "bob jones")
        with patch("pipeline.emailer.smtplib.SMTP") as mock_cls:
            ctx = MagicMock()
            mock_cls.return_value.__enter__ = lambda s: ctx
            mock_cls.return_value.__exit__ = MagicMock(return_value=False)
            _emailer.send_emails(files, mgrs, _office_files(tmp), "12-12-2026")
    # SMTP() constructed exactly once regardless of manager count
    assert mock_cls.call_count == 1


# ── draft mode (--eml-dir) ───────────────────────────────────────────────────

def test_draft_mode_returns_staged_true():
    with tempfile.TemporaryDirectory() as tmp:
        files = _manager_files(tmp, "alice smith")
        mgrs = _mgr("alice smith", "Alice Smith", "manager1@example.com")
        eml_dir = os.path.join(tmp, "drafts")
        result = _emailer.send_emails(files, mgrs, [], "12-12-2026", eml_dir=eml_dir)
    assert result["staged"] is True
    assert result["sent"] == 1
    assert result["failed"] == 0


def test_draft_mode_writes_eml_files_not_smtp():
    with tempfile.TemporaryDirectory() as tmp:
        files = _manager_files(tmp, "alice smith", "bob jones")
        mgrs = _two_hiring_managers()
        eml_dir = os.path.join(tmp, "drafts")
        with patch("pipeline.emailer.smtplib.SMTP") as mock_smtp:
            _emailer.send_emails(files, mgrs, [], "12-12-2026", eml_dir=eml_dir)
        # SMTP must never be opened when eml_dir is set
        mock_smtp.assert_not_called()
        eml_files = [f for f in os.listdir(eml_dir) if f.endswith(".eml")]
        assert len(eml_files) >= 2
