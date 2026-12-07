"""Tests for todotxt — core parsing/formatting and the CLI.

The CLI is exercised in-process via todotxt.cli.main with a temporary
--db file, so the suite never touches the real ~/.todotxt/todo.txt and
never touches the network.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from todotxt.cli import main
from todotxt.core import Task, format_task, parse_date, parse_line

# ---------------------------------------------------------------- core


def test_parse_plain_task():
    t = parse_line("Buy groceries +home @store")
    assert t.text == "Buy groceries +home @store"
    assert not t.done and t.priority is None and t.created is None
    assert t.projects == ["home"] and t.contexts == ["store"]
    assert t.meta == {}


def test_parse_priority_and_created():
    t = parse_line("(A) 2026-12-07 Call the bank +personal @phone")
    assert t.priority == "A"
    assert t.created == date(2026, 12, 7)
    assert t.text == "Call the bank +personal @phone"


def test_parse_done_task():
    t = parse_line("x 2026-12-08 2026-12-05 Buy groceries +home")
    assert t.done and t.completed == date(2026, 12, 8)
    assert t.created == date(2026, 12, 5)
    assert t.text == "Buy groceries +home"


def test_parse_due_meta():
    t = parse_line("(B) 2026-12-01 Submit report due:2026-12-10")
    assert t.meta == {"due": "2026-12-10"}
    assert t.due == date(2026, 12, 10)
    assert not t.is_overdue(date(2026, 12, 9))
    assert t.is_overdue(date(2026, 12, 11))
    assert t.days_until_due(date(2026, 12, 9)) == 1


def test_overdue_ignores_done_tasks():
    t = parse_line("x 2026-12-08 2026-12-01 Old task due:2026-12-02")
    assert not t.is_overdue(date(2026, 12, 20))


def test_parse_malformed_line_keeps_text():
    # A hand-edited line with a bogus date never crashes the parser:
    # the bad date is ignored, the rest still parses.
    t = parse_line("(Z) 2026-13-40 Something weird")
    assert t.priority == "Z"
    assert t.created is None
    assert t.text == "2026-13-40 Something weird"


def test_parse_empty_line_raises():
    with pytest.raises(ValueError):
        parse_line("   ")


def test_format_round_trip():
    line = "(A) 2026-12-07 Call the bank +personal @phone due:2026-12-09"
    assert format_task(parse_line(line)) == line
    done = "x 2026-12-08 2026-12-05 Buy groceries +home"
    assert format_task(parse_line(done)) == done


def test_format_task_minimal():
    assert format_task(Task(text="Just do it")) == "Just do it"


def test_parse_date_validation():
    assert parse_date("2026-12-07") == date(2026, 12, 7)
    assert parse_date("2026-02-30") is None  # impossible date
    assert parse_date("not-a-date") is None
    assert parse_date("2026-12-7") is None  # not zero-padded


def test_url_in_text_is_not_meta():
    t = parse_line("Read https://example.com/guide for details")
    assert t.meta == {}


# ---------------------------------------------------------------- CLI helpers


@pytest.fixture
def db(tmp_path):
    return tmp_path / "todo.txt"


def run(db, *argv, **kw):
    try:
        return main(["--db", str(db), *argv], **kw)
    except SystemExit as e:
        return e.code


def flush(capsys):
    """Discard captured output (e.g. the 'added task' lines) before asserting."""
    capsys.readouterr()


def add(db, text, *extra):
    assert run(db, "add", text, *extra) == 0


def test_add_and_list(db, capsys):
    add(db, "Buy milk +home", "--priority", "A")
    add(db, "Read paper")
    assert run(db, "list") == 0
    out = capsys.readouterr().out
    assert "Buy milk +home" in out and "Read paper" in out
    assert "(A)" in out
    assert db.read_text().splitlines()[0].startswith("(A)")


def test_add_with_due_project_context(db):
    add(db, "File taxes", "--project", "personal", "--due", "2026-12-31")
    line = db.read_text().strip()
    assert "+personal" in line and "due:2026-12-31" in line


def test_add_rejects_bad_priority(db, capsys):
    assert run(db, "add", "X", "--priority", "Z") == 2
    assert "priority must be A, B or C" in capsys.readouterr().err


def test_add_rejects_bad_due(db, capsys):
    assert run(db, "add", "X", "--due", "Dec 31") == 2
    assert "--due must be YYYY-MM-DD" in capsys.readouterr().err


def test_done_marks_and_hides(db, capsys):
    add(db, "Task one")
    add(db, "Task two")
    assert run(db, "done", "1") == 0
    assert "done: Task one" in capsys.readouterr().out
    assert db.read_text().splitlines()[0].startswith("x ")
    run(db, "list")
    out = capsys.readouterr().out
    assert "Task two" in out and "Task one" not in out
    run(db, "list", "--all")
    assert "Task one" in capsys.readouterr().out


def test_done_twice_is_error(db, capsys):
    add(db, "Task one")
    assert run(db, "done", "1") == 0
    assert run(db, "done", "1") == 1
    assert "already done" in capsys.readouterr().out


def test_done_bad_id(db, capsys):
    add(db, "Only task")
    assert run(db, "done", "9") == 1
    assert "no task with id 9" in capsys.readouterr().err
    assert run(db, "done", "abc") == 2


def test_rm_deletes(db, capsys):
    add(db, "Keep me")
    add(db, "Drop me")
    assert run(db, "rm", "2") == 0
    assert "Drop me" in capsys.readouterr().out
    assert "Keep me" in db.read_text() and "Drop me" not in db.read_text()


def test_pri_and_depri(db, capsys):
    add(db, "Some task")
    assert run(db, "pri", "1", "B") == 0
    assert db.read_text().strip().startswith("(B)")
    assert run(db, "depri", "1") == 0
    assert not db.read_text().strip().startswith("(")


def test_list_filters(db, capsys):
    add(db, "Alpha task", "--project", "work", "--priority", "A")
    add(db, "Beta task", "--project", "home", "--context", "phone")
    add(db, "Gamma task", "--project", "work")
    flush(capsys)
    run(db, "list", "--project", "work")
    out = capsys.readouterr().out
    assert "Alpha task" in out and "Gamma task" in out and "Beta task" not in out
    run(db, "list", "--context", "phone")
    out = capsys.readouterr().out
    assert "Beta task" in out and "Alpha task" not in out
    run(db, "list", "--priority", "A")
    out = capsys.readouterr().out
    assert "Alpha task" in out and "Gamma task" not in out
    run(db, "list", "--search", "gamma")
    out = capsys.readouterr().out
    assert "Gamma task" in out and "Alpha task" not in out


def test_list_overdue(db, capsys):
    add(db, "Old task", "--due", "2000-01-01")
    add(db, "Future task", "--due", "2999-01-01")
    flush(capsys)
    run(db, "list", "--overdue")
    out = capsys.readouterr().out
    assert "Old task" in out and "Future task" not in out
    assert "OVERDUE" in out


def test_list_json(db, capsys):
    add(db, "JSON task", "--project", "work")
    flush(capsys)
    assert run(db, "list", "--json") == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 1
    assert rows[0]["text"] == "JSON task +work"
    assert rows[0]["projects"] == ["work"] and rows[0]["id"] == 1


def test_list_empty(db, capsys):
    assert run(db, "list") == 0
    assert "no tasks yet" in capsys.readouterr().out


def test_archive_moves_done_tasks(db, tmp_path, capsys):
    add(db, "Done one")
    add(db, "Open one")
    run(db, "done", "1")
    assert run(db, "archive") == 0
    assert "archived 1 done task" in capsys.readouterr().out
    assert "Open one" in db.read_text() and "Done one" not in db.read_text()
    done_file = tmp_path / "done.txt"
    assert "Done one" in done_file.read_text()


def test_archive_nothing_to_do(db, capsys):
    add(db, "Open one")
    assert run(db, "archive") == 0
    assert "nothing to archive" in capsys.readouterr().out


def test_stats(db, capsys):
    add(db, "A task", "--priority", "A", "--project", "work", "--due", "2000-01-01")
    add(db, "B task", "--priority", "B", "--project", "work")
    add(db, "Done task")
    run(db, "done", "3")
    assert run(db, "stats") == 0
    out = capsys.readouterr().out
    assert "total:     3" in out
    assert "open:      2" in out
    assert "done:      1" in out
    assert "overdue:   1" in out
    assert "(A) 1" in out and "+work 2" in out


def test_stats_json(db, capsys):
    add(db, "A task", "--priority", "A")
    flush(capsys)
    assert run(db, "stats", "--json") == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total"] == 1 and data["open"] == 1 and data["done"] == 0
    assert data["by_priority"] == {"A": 1}


def test_sort_by_due(db, capsys):
    add(db, "Later", "--due", "2999-06-01")
    add(db, "Sooner", "--due", "2999-01-01")
    flush(capsys)
    run(db, "list", "--sort", "due")
    out = capsys.readouterr().out
    assert out.index("Sooner") < out.index("Later")
