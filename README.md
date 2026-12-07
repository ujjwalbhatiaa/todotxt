# todotxt — Plain-Text Todo Manager CLI

A small, dependency-free todo manager in the
[todo.txt](http://todotxt.org/) format: one task per line in a plain-text
file, so your tasks stay readable in any editor, grep-able, and safe to
sync or keep under version control.

```text
$ todo add "Call the bank about the card" -p A --project personal --due 2026-12-09
added task 1: (A) 2026-12-07 Call the bank about the card +personal due:2026-12-09

$ todo list
  1. (A) Call the bank about the card +personal due:2026-12-09

$ todo done 1
done: Call the bank about the card +personal due:2026-12-09
```

## Install

Requires Python 3.9+ and nothing else — pure standard library.

```bash
pip install .
# or run it straight from a checkout:
python -m todotxt list
```

## Usage

Tasks live in `~/.todotxt/todo.txt` by default; point at another file with
`--db PATH` (before the subcommand, e.g. `todo --db ~/work.txt list`).

| Command | What it does |
|---|---|
| `todo add "TEXT" [-p A\|B\|C] [--project NAME] [--context NAME] [--due YYYY-MM-DD] [--created YYYY-MM-DD]` | Add a task. `+project`, `@context` and `due:YYYY-MM-DD` can also be typed straight into the text. |
| `todo list [--all] [--project X] [--context X] [--priority A] [--overdue] [--search TEXT] [--sort priority\|due\|created] [--json]` | List open tasks (use `--all` to include done ones). Overdue tasks are flagged, tasks due today or within 3 days are annotated. |
| `todo done ID` | Mark a task done (records today's date). |
| `todo rm ID` | Delete a task. |
| `todo pri ID A\|B\|C` / `todo depri ID` | Set / remove a task's priority. |
| `todo archive` | Move done tasks into `done.txt` next to the task file. |
| `todo stats [--json]` | Totals plus counts by priority and project, overdue and due-today counts. |

Task ids are the numbers shown by `todo list` (1-based, in file order).

## File format

One task per line, todo.txt style:

```text
(A) 2026-12-07 Call the bank about the card +personal @phone due:2026-12-09
x 2026-12-08 2026-12-05 Buy groceries +home
Read the quarterly report +work
```

- `(A)`–`(C)` — priority; `x YYYY-MM-DD` — completed, with completion date.
- `+word` — project tag, `@word` — context tag, `key:value` — metadata
  (notably `due:YYYY-MM-DD`).
- Lines that don't parse cleanly are kept as plain text rather than
  dropped, so a hand-edited file always loads.

## Tests

```bash
python -m pytest -q
```

## License

MIT — see [LICENSE](LICENSE).
