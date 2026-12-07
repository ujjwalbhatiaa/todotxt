"""todotxt — a plain-text todo manager CLI in the todo.txt format.

Tasks live in one plain-text file (default ``~/.todotxt/todo.txt``), one
task per line, in the widely used todo.txt format::

    (A) 2026-12-07 Call the bank about the card +personal @phone due:2026-12-09
    x 2026-12-08 2026-12-05 Buy groceries +home

Done tasks are marked ``x`` plus a completion date. Priorities are
``(A)``–``(C)``. Projects are ``+word`` tags, contexts are ``@word`` tags,
and arbitrary ``key:value`` metadata (e.g. ``due:2026-12-09``) is kept
verbatim. Because the file is plain text, it stays readable and editable
with any editor, grep-able, and safe to sync or version-control.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

__all__ = ["Task", "parse_line", "format_task", "parse_date", "is_valid_date"]

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PRIORITY_RE = re.compile(r"^\(([A-Z])\)$")
_DONE_RE = re.compile(r"^x\s+(\d{4}-\d{2}-\d{2})\s+(.*)$")
_TAG_RE = re.compile(r"(?:^|\s)([+@][^\s]+)")
_META_RE = re.compile(r"(?:^|\s)([A-Za-z][A-Za-z0-9_-]*):([^\s/][^\s]*)")


def parse_date(value: str) -> date | None:
    """Parse a YYYY-MM-DD date, returning None for anything else."""
    if not _DATE_RE.match(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def is_valid_date(value: str) -> bool:
    return parse_date(value) is not None


@dataclass
class Task:
    """One todo.txt task line, parsed into its parts."""

    text: str
    done: bool = False
    priority: str | None = None
    created: date | None = None
    completed: date | None = None
    projects: list[str] = field(default_factory=list)
    contexts: list[str] = field(default_factory=list)
    meta: dict[str, str] = field(default_factory=dict)

    @property
    def due(self) -> date | None:
        raw = self.meta.get("due")
        return parse_date(raw) if raw else None

    def is_overdue(self, today: date | None = None) -> bool:
        """True if the task has a due date before today and is not done."""
        if self.done or self.due is None:
            return False
        return self.due < (today or date.today())

    def days_until_due(self, today: date | None = None) -> int | None:
        if self.due is None:
            return None
        return (self.due - (today or date.today())).days


def parse_line(line: str) -> Task:
    """Parse one todo.txt line into a Task.

    Malformed lines never raise: anything unparseable is kept as plain
    text with no structured fields, so a hand-edited file always loads.
    """
    raw = line.strip()
    if not raw:
        raise ValueError("empty line")

    done = False
    completed = None
    rest = raw
    m = _DONE_RE.match(raw)
    if m:
        done = True
        completed = parse_date(m.group(1))
        rest = m.group(2).strip()
        if completed is None:  # "x" followed by a non-date: not a done marker
            done = False
            rest = raw

    priority = None
    created = None
    tokens = rest.split()
    idx = 0
    if tokens:
        pm = _PRIORITY_RE.match(tokens[0])
        if pm:
            priority = pm.group(1)
            idx = 1
    if idx < len(tokens) and parse_date(tokens[idx]) is not None:
        created = parse_date(tokens[idx])
        idx += 1
    text = " ".join(tokens[idx:])

    projects = [t[1:] for t in _TAG_RE.findall(text) if t.startswith("+")]
    contexts = [t[1:] for t in _TAG_RE.findall(text) if t.startswith("@")]
    meta = {k: v for k, v in _META_RE.findall(text)}

    return Task(
        text=text,
        done=done,
        priority=priority,
        created=created,
        completed=completed,
        projects=projects,
        contexts=contexts,
        meta=meta,
    )


def format_task(task: Task) -> str:
    """Serialize a Task back to a todo.txt line (round-trips parse_line)."""
    parts: list[str] = []
    if task.done:
        parts.append("x")
        if task.completed is not None:
            parts.append(task.completed.isoformat())
    if task.priority:
        parts.append(f"({task.priority})")
    if task.created is not None:
        parts.append(task.created.isoformat())
    parts.append(task.text)
    return " ".join(parts)


def load_tasks(path) -> list[Task]:
    """Load all tasks from a file; a missing file means an empty list."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    tasks = []
    for line in lines:
        if line.strip():
            tasks.append(parse_line(line))
    return tasks


def save_tasks(path, tasks: list[Task]) -> None:
    """Write tasks back to the file, one todo.txt line each."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(format_task(t) + "\n" for t in tasks), encoding="utf-8"
    )
