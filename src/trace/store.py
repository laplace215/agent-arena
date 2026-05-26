from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import RunRecord, StepRecord


_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    architecture TEXT NOT NULL,
    backend TEXT NOT NULL,
    started_at REAL NOT NULL,
    ended_at REAL NOT NULL,
    latency_s REAL NOT NULL,
    llm_call_count INTEGER NOT NULL,
    tool_call_count INTEGER NOT NULL,
    tool_failure_count INTEGER NOT NULL,
    total_input_tokens INTEGER NOT NULL,
    total_output_tokens INTEGER NOT NULL,
    total_cost_usd REAL NOT NULL,
    step_count INTEGER NOT NULL,
    final_answer TEXT NOT NULL,
    completed INTEGER NOT NULL,
    success INTEGER NOT NULL,
    error TEXT NOT NULL,
    extra TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS steps (
    run_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    started_at REAL NOT NULL,
    ended_at REAL NOT NULL,
    latency_s REAL NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    output_preview TEXT NOT NULL,
    error TEXT NOT NULL,
    PRIMARY KEY (run_id, idx),
    FOREIGN KEY (run_id) REFERENCES runs(id)
);

CREATE INDEX IF NOT EXISTS idx_runs_task ON runs(task_id);
CREATE INDEX IF NOT EXISTS idx_runs_arch_backend ON runs(architecture, backend);
"""


class SQLiteStore:
    """Thin sqlite3 wrapper for RunRecord / StepRecord persistence."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.row_factory = sqlite3.Row
        return conn

    def insert_run(self, run: RunRecord, steps: list[StepRecord]) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO runs (
                    id, task_id, architecture, backend, started_at, ended_at, latency_s,
                    llm_call_count, tool_call_count, tool_failure_count,
                    total_input_tokens, total_output_tokens, total_cost_usd,
                    step_count, final_answer, completed, success, error, extra
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    run.id, run.task_id, run.architecture, run.backend,
                    run.started_at, run.ended_at, run.latency_s,
                    run.llm_call_count, run.tool_call_count, run.tool_failure_count,
                    run.total_input_tokens, run.total_output_tokens, run.total_cost_usd,
                    run.step_count, run.final_answer,
                    int(run.completed), int(run.success), run.error,
                    json.dumps(run.extra),
                ),
            )
            if steps:
                conn.executemany(
                    """INSERT INTO steps (
                        run_id, idx, kind, name, started_at, ended_at, latency_s,
                        input_tokens, output_tokens, cost_usd, output_preview, error
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    [
                        (
                            s.run_id, s.idx, s.kind, s.name,
                            s.started_at, s.ended_at, s.latency_s,
                            s.input_tokens, s.output_tokens, s.cost_usd,
                            s.output_preview, s.error,
                        )
                        for s in steps
                    ],
                )

    def fetch_runs(self) -> list[RunRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM runs ORDER BY started_at").fetchall()
        return [_row_to_run(r) for r in rows]

    def fetch_steps(self, run_id: str) -> list[StepRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM steps WHERE run_id = ? ORDER BY idx",
                (run_id,),
            ).fetchall()
        return [_row_to_step(r) for r in rows]


def _row_to_run(row: sqlite3.Row) -> RunRecord:
    return RunRecord(
        id=row["id"],
        task_id=row["task_id"],
        architecture=row["architecture"],
        backend=row["backend"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
        latency_s=row["latency_s"],
        llm_call_count=row["llm_call_count"],
        tool_call_count=row["tool_call_count"],
        tool_failure_count=row["tool_failure_count"],
        total_input_tokens=row["total_input_tokens"],
        total_output_tokens=row["total_output_tokens"],
        total_cost_usd=row["total_cost_usd"],
        step_count=row["step_count"],
        final_answer=row["final_answer"],
        completed=bool(row["completed"]),
        success=bool(row["success"]),
        error=row["error"],
        extra=json.loads(row["extra"]) if row["extra"] else {},
    )


def _row_to_step(row: sqlite3.Row) -> StepRecord:
    return StepRecord(
        run_id=row["run_id"],
        idx=row["idx"],
        kind=row["kind"],
        name=row["name"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
        latency_s=row["latency_s"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        cost_usd=row["cost_usd"],
        output_preview=row["output_preview"],
        error=row["error"],
    )

