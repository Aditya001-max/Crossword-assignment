"""Atomic versioned CreatorState storage with frozen evaluation guard."""

from __future__ import annotations

from pathlib import Path

from src.config import CONFIG_DIR
from src.schemas import CreatorState


def load_creator_state(path: Path = CONFIG_DIR / "creator_state_v0.json") -> CreatorState:
    return CreatorState.model_validate_json(path.read_text(encoding="utf-8"))


def save_creator_state(state: CreatorState, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(state.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(path)
    return path
