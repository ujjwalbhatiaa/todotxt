"""todotxt — plain-text todo manager CLI (todo.txt format)."""

from .core import Task, format_task, parse_line

__all__ = ["Task", "format_task", "parse_line"]
__version__ = "1.0.0"
