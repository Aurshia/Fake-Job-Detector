"""Immutable investigation revisions in the existing local SQLite database."""

import sqlite3
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel

from backend.investigation import InvestigationReport
from backend.spoken_report import sign_narration
from backend.storage import database

MAX_REPORT_BYTES = 2 * 1024 * 1024


class CaseSummary(BaseModel):
    id: str
    revision: int
    created_at: str
    company: str | None
    title: str | None
    classification: str
    risk: str
    input_type: Literal["Text", "Image", "Audio"]
    has_media: bool


class SavedCase(BaseModel):
    summary: CaseSummary
    revisions: list[CaseSummary]
    report: InvestigationReport


def prepare(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS investigation_revisions (
            investigation_id TEXT PRIMARY KEY,
            case_id TEXT NOT NULL,
            revision INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            company TEXT,
            title TEXT,
            classification TEXT NOT NULL,
            risk TEXT NOT NULL,
            input_type TEXT NOT NULL,
            payload TEXT NOT NULL,
            media_type TEXT,
            media BLOB,
            UNIQUE (case_id, revision)
        )
    """)


COLUMNS = """case_id AS id, revision, created_at, company, title, classification, risk, input_type,
             media_type IS NOT NULL AS has_media"""


def save_case(report, *, case_id=None, media=None, media_type=None):
    if not report.investigation_id or not report.investigated_at or not report.submitted:
        raise ValueError("Run a new investigation before saving this report.")
    if report.investigated_at.utcoffset() is None:
        raise ValueError("The investigation date must include a time zone.")
    review = report.submitted.input_review
    if review != report.input_review or (review and report.corrected_text != report.submitted.text):
        raise ValueError("The original and reviewed inputs do not match this investigation.")
    with database() as connection:
        connection.row_factory = sqlite3.Row
        prepare(connection)
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(f"SELECT {COLUMNS} FROM investigation_revisions WHERE investigation_id = ?",
                                      (report.investigation_id,)).fetchone()
        if existing:
            if case_id and existing["id"] != case_id:
                raise ValueError("This investigation is already saved in a different case.")
            return CaseSummary.model_validate(dict(existing)), False
        revision = 1
        if case_id:
            newest = connection.execute("SELECT MAX(revision) FROM investigation_revisions WHERE case_id = ?",
                                        (case_id,)).fetchone()[0]
            if newest is None:
                raise LookupError("Case no longer exists.")
            revision = newest + 1
        else:
            case_id = str(uuid4())
        job = report.extraction.job
        summary = CaseSummary(id=case_id, revision=revision, created_at=report.investigated_at.isoformat(),
                              company=job.company_name, title=job.job_title,
                              classification=report.decision.assessment, risk=report.content.content_risk,
                              input_type=review.kind.capitalize() if review else "Text", has_media=media is not None)
        connection.execute("""
            INSERT INTO investigation_revisions
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (report.investigation_id, summary.id, summary.revision, summary.created_at, summary.company, summary.title,
              summary.classification, summary.risk, summary.input_type,
              report.model_dump_json(exclude={"narration_token", "archive_signature"}), media_type, media))
    return summary, True


def list_cases():
    with database() as connection:
        connection.row_factory = sqlite3.Row
        prepare(connection)
        rows = connection.execute(f"""
            SELECT {COLUMNS} FROM investigation_revisions AS entry
            WHERE revision = (SELECT MAX(revision) FROM investigation_revisions WHERE case_id = entry.case_id)
            ORDER BY created_at DESC, case_id
        """).fetchall()
    return [CaseSummary.model_validate(dict(row)) for row in rows]


def read_case(case_id, revision=None):
    with database() as connection:
        connection.row_factory = sqlite3.Row
        prepare(connection)
        connection.execute("BEGIN")
        rows = connection.execute(f"""SELECT {COLUMNS} FROM investigation_revisions
                                      WHERE case_id = ? ORDER BY revision DESC""", (case_id,)).fetchall()
        summaries = [CaseSummary.model_validate(dict(row)) for row in rows]
        selected = next((item for item in summaries if revision is None or item.revision == revision), None)
        if selected is None:
            raise LookupError("Saved case or revision not found.")
        payload = connection.execute("""SELECT payload FROM investigation_revisions WHERE case_id = ? AND revision = ?""",
                                     (case_id, selected.revision)).fetchone()[0]
    report = InvestigationReport.model_validate_json(payload)
    if report.narration:
        report.narration_token = sign_narration(report.narration)
    return SavedCase(summary=selected, revisions=summaries, report=report)


def read_media(case_id, revision):
    with database() as connection:
        prepare(connection)
        row = connection.execute("""SELECT media, media_type FROM investigation_revisions
                                    WHERE case_id = ? AND revision = ? AND media IS NOT NULL""",
                                 (case_id, revision)).fetchone()
    if row is None:
        raise LookupError("No original media was retained for this revision.")
    return row


def delete_case(case_id):
    with database() as connection:
        prepare(connection)
        if not connection.execute("DELETE FROM investigation_revisions WHERE case_id = ?", (case_id,)).rowcount:
            raise LookupError("Saved case not found.")
