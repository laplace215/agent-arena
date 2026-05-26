from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Task:
    id: str
    question: str
    category: str = ""
    ground_truth: Any = None
    expected_steps: str = ""
    required_tools: list[str] = field(default_factory=list)
    scoring: str = "judge"


def load_tasks(path: str | Path) -> list[Task]:
    p = Path(path)
    tasks: list[Task] = []
    with p.open() as f:
        for lineno, raw in enumerate(f, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            data = json.loads(line)
            if "id" not in data or "question" not in data:
                raise ValueError(f"{p}:{lineno}: task missing 'id' or 'question'")
            tasks.append(
                Task(
                    id=data["id"],
                    question=data["question"],
                    category=data.get("category", ""),
                    ground_truth=data.get("ground_truth"),
                    expected_steps=data.get("expected_steps", ""),
                    required_tools=list(data.get("required_tools", [])),
                    scoring=data.get("scoring", "judge"),
                )
            )
    return tasks
