"""Every place jobs come from. Each file in this folder is loaded by itself: to support another job system, add one
file with a Board class. Nothing else has to change (docs/architecture.md has an example)."""
from __future__ import annotations

import importlib
import pkgutil

from .base import BOARDS, SOURCES, Board, Context, Source, SourceError  # noqa: F401

for _m in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{_m.name}")


def source_for(name):
    """The object that knows how to open a job from this source."""
    return SOURCES.get(name) or BOARDS.get(name)


def rank(name):
    """Which copy of a job to keep when two sources have it. Lower is better."""
    s = source_for(name)
    return s.rank if s else 9
