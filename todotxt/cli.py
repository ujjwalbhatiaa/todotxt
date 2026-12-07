"""Command-line interface for todotxt."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .core import Task, format_task, is_valid_date, load_tasks, parse_date, save_tasks

DEFAULT_DB = Path.home() / ".todotxt" / "todo.txt"
DONE_FILE = "done.txt"
PRIORITIES = ("A", "B", "C")


def _db_path(args) -> Path:
    return Path(args.db).expanduser()


def _today() -> date:
    return date.today()


def _parse_id(value: str, tasks: list[Task]) -> int:
    """Convert a 1-based task id to a 0-based index, or exit with usage error."""
    try:
        idx = int(value) - 1
    except ValueError:
        print(f"error: id must be a number, got {value!r}", file=sys.stderr)
        raise SystemExit(2)
    if idx < 0 or idx >= len(tasks):
        print(f"error: no task with id {value} (have {len(tasks)})", file=sys.stderr)
        raise SystemExit(1)
    return idx


def _show(task: Task, idx: int, today: date) -> str:
    """One display line: id, status/priority markers, text, overdue flag."""
    bits = [f"{idx + 1:>3}."]
    if task.done:
        bits.append("[x]")
    elif task.priority:
        bits.append(f"({task.priority})")
    else:
        bits.append("   ")
    bits.append(task.text)
    if task.is_overdue(today):
        bits.append(f"OVERDUE by {-task.days_until_due(today)}d")
    elif task.due is not None and not task.done:
        days = task.days_until_due(today)
        if days == 0:
            bits.append("due TODAY")
        elif days is not None and days <= 3:
            bits.append(f"due in {days}d")
    return " ".join(bits)


def cmd_add(args) -> int:
    if args.priority and args.priority not in PRIORITIES:
        print("error: priority must be A, B or C", file=sys.stderr)
        return 2
    if args.due and not is_valid_date(args.due):
        print("error: --due must be YYYY-MM-DD", file=sys.stderr)
        return 2
    created = _today()
    if args.created:
        if not is_valid_date(args.created):
            print("error: --created must be YYYY-MM-DD", file=sys.stderr)
            return 2
        created = parse_date(args.created)

    text = args.text
    if args.project:
        text += f" +{args.project}"
    if args.context:
        text += f" @{args.context}"
    if args.due:
        text += f" due:{args.due}"

    db = _db_path(args)
    tasks = load_tasks(db)
    task = Task(text=text, priority=args.priority, created=created)
    tasks.append(task)
    save_tasks(db, tasks)
    print(f"added task {len(tasks)}: {format_task(task)}")
    return 0


def cmd_list(args) -> int:
    db = _db_path(args)
    tasks = load_tasks(db)
    today = _today()
    visible = [(i, t) for i, t in enumerate(tasks) if args.all or not t.done]
    if args.project:
        visible = [(i, t) for i, t in visible if args.project in t.projects]
    if args.context:
        visible = [(i, t) for i, t in visible if args.context in t.contexts]
    if args.priority:
        visible = [(i, t) for i, t in visible if t.priority == args.priority]
    if args.overdue:
        visible = [(i, t) for i, t in visible if t.is_overdue(today)]
    if args.search:
        needle = args.search.lower()
        visible = [(i, t) for i, t in visible if needle in t.text.lower()]

    if args.sort == "priority":
        rank = lambda t: (t.done, t.priority or "Z")
        visible.sort(key=lambda p: rank(p[1]))
    elif args.sort == "due":
        visible.sort(key=lambda p: (p[1].done, p[1].due is None, p[1].due or date.max))
    elif args.sort == "created":
        visible.sort(key=lambda p: (p[1].done, p[1].created or date.max))

    if args.json:
        out = [
            {
                "id": i + 1,
                "text": t.text,
                "done": t.done,
                "priority": t.priority,
                "created": t.created.isoformat() if t.created else None,
                "completed": t.completed.isoformat() if t.completed else None,
                "projects": t.projects,
                "contexts": t.contexts,
                "due": t.due.isoformat() if t.due else None,
                "overdue": t.is_overdue(today),
            }
            for i, t in visible
        ]
        print(json.dumps(out, indent=2))
        return 0

    if not visible:
        print("no tasks match" if tasks else "no tasks yet — add one with: todo add \"...\"")
        return 0
    for i, t in visible:
        print(_show(t, i, today))
    return 0


def cmd_done(args) -> int:
    db = _db_path(args)
    tasks = load_tasks(db)
    idx = _parse_id(args.id, tasks)
    task = tasks[idx]
    if task.done:
        print(f"task {args.id} is already done")
        return 1
    task.done = True
    task.completed = _today()
    save_tasks(db, tasks)
    print(f"done: {task.text}")
    return 0


def cmd_rm(args) -> int:
    db = _db_path(args)
    tasks = load_tasks(db)
    idx = _parse_id(args.id, tasks)
    removed = tasks.pop(idx)
    save_tasks(db, tasks)
    print(f"removed task {args.id}: {removed.text}")
    return 0


def cmd_pri(args) -> int:
    if args.priority not in PRIORITIES:
        print("error: priority must be A, B or C", file=sys.stderr)
        return 2
    db = _db_path(args)
    tasks = load_tasks(db)
    idx = _parse_id(args.id, tasks)
    tasks[idx].priority = args.priority
    save_tasks(db, tasks)
    print(f"task {args.id} is now ({args.priority}): {tasks[idx].text}")
    return 0


def cmd_depri(args) -> int:
    db = _db_path(args)
    tasks = load_tasks(db)
    idx = _parse_id(args.id, tasks)
    tasks[idx].priority = None
    save_tasks(db, tasks)
    print(f"priority removed from task {args.id}: {tasks[idx].text}")
    return 0


def cmd_archive(args) -> int:
    db = _db_path(args)
    tasks = load_tasks(db)
    done = [t for t in tasks if t.done]
    if not done:
        print("nothing to archive")
        return 0
    done_path = db.parent / DONE_FILE
    existing = load_tasks(done_path)
    save_tasks(done_path, existing + done)
    save_tasks(db, [t for t in tasks if not t.done])
    print(f"archived {len(done)} done task(s) to {done_path}")
    return 0


def cmd_stats(args) -> int:
    db = _db_path(args)
    tasks = load_tasks(db)
    today = _today()
    open_tasks = [t for t in tasks if not t.done]
    done_tasks = [t for t in tasks if t.done]
    by_priority: dict[str, int] = {}
    by_project: dict[str, int] = {}
    for t in open_tasks:
        by_priority[t.priority or "-"] = by_priority.get(t.priority or "-", 0) + 1
        for p in t.projects:
            by_project[p] = by_project.get(p, 0) + 1
    overdue = [t for t in open_tasks if t.is_overdue(today)]
    due_today = [t for t in open_tasks if t.due == today]

    if args.json:
        print(json.dumps({
            "total": len(tasks),
            "open": len(open_tasks),
            "done": len(done_tasks),
            "overdue": len(overdue),
            "due_today": len(due_today),
            "by_priority": by_priority,
            "by_project": by_project,
        }, indent=2))
        return 0

    print(f"total:     {len(tasks)}")
    print(f"open:      {len(open_tasks)}")
    print(f"done:      {len(done_tasks)}")
    print(f"overdue:   {len(overdue)}")
    print(f"due today: {len(due_today)}")
    if by_priority:
        print("by priority: " + ", ".join(
            f"({k}) {v}" if k != "-" else f"none {v}"
            for k, v in sorted(by_priority.items())
        ))
    if by_project:
        print("by project:  " + ", ".join(
            f"+{k} {v}" for k, v in sorted(by_project.items())
        ))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="todo",
        description="Plain-text todo manager (todo.txt format). "
                    "Tasks live in ~/.todotxt/todo.txt by default.",
    )
    p.add_argument("--db", default=str(DEFAULT_DB),
                   help="task file to use (default: %(default)s)")
    sub = p.add_subparsers(dest="command", required=True)

    pa = sub.add_parser("add", help="add a task")
    pa.add_argument("text", help="task text (may include +project @context due:YYYY-MM-DD)")
    pa.add_argument("--priority", "-p", help="priority A, B or C")
    pa.add_argument("--project", help="project tag (without the +)")
    pa.add_argument("--context", help="context tag (without the @)")
    pa.add_argument("--due", help="due date YYYY-MM-DD")
    pa.add_argument("--created", help="creation date YYYY-MM-DD (default: today)")
    pa.set_defaults(func=cmd_add)

    pl = sub.add_parser("list", help="list tasks (open ones by default)")
    pl.add_argument("--all", action="store_true", help="include done tasks")
    pl.add_argument("--project", help="only tasks in +project")
    pl.add_argument("--context", help="only tasks in @context")
    pl.add_argument("--priority", help="only tasks with this priority")
    pl.add_argument("--overdue", action="store_true", help="only overdue tasks")
    pl.add_argument("--search", help="only tasks containing this text")
    pl.add_argument("--sort", choices=["priority", "due", "created"],
                    default="priority", help="sort order (default: priority)")
    pl.add_argument("--json", action="store_true", help="output JSON")
    pl.set_defaults(func=cmd_list)

    pd = sub.add_parser("done", help="mark a task done")
    pd.add_argument("id", help="task id from list")
    pd.set_defaults(func=cmd_done)

    pr = sub.add_parser("rm", help="delete a task")
    pr.add_argument("id", help="task id from list")
    pr.set_defaults(func=cmd_rm)

    pp = sub.add_parser("pri", help="set a task's priority")
    pp.add_argument("id", help="task id from list")
    pp.add_argument("priority", help="A, B or C")
    pp.set_defaults(func=cmd_pri)

    px = sub.add_parser("depri", help="remove a task's priority")
    px.add_argument("id", help="task id from list")
    px.set_defaults(func=cmd_depri)

    parch = sub.add_parser("archive", help="move done tasks to done.txt")
    parch.set_defaults(func=cmd_archive)

    ps = sub.add_parser("stats", help="show counts by priority/project and overdue totals")
    ps.add_argument("--json", action="store_true", help="output JSON")
    ps.set_defaults(func=cmd_stats)

    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
