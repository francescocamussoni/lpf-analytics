"""Canonical fitted models under ``{data_root}/models``."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from lpf.core.config import get_data_root

_YES = frozenset({"s", "si", "sí"})
_NO = frozenset({"n", "no", ""})


@dataclass(frozen=True)
class _Spec:
    label: str
    command: str
    filename: str


_SPECS = {
    "xg": _Spec("xG", "lpf analyze xg-fit", "xg.joblib"),
    "xt": _Spec("xT por zonas", "lpf analyze xt-fit", "xt.json"),
    "action_xt": _Spec("action xT", "lpf analyze action-xt-fit", "action_xt.json"),
    "plus_minus": _Spec("plus-minus", "lpf analyze plus-minus-fit", "plus_minus.json"),
}


class ModelMissing(Exception):
    """The canonical file is absent, the version is wrong, or the user said no."""

    def __init__(self, label: str, command: str) -> None:
        self.label = label
        self.command = command
        super().__init__(f"No está el modelo de {label}. Entrenalo con: {command}")


class ModelUnreadable(Exception):
    """The file is there and cannot be parsed. Do not prompt and do not overwrite."""

    def __init__(self, path: Path) -> None:
        self.path = path
        super().__init__(f"No se puede leer el modelo: {path}")


def model_path(key: str) -> Path:
    spec = _SPECS[key]
    return get_data_root().path / "models" / spec.filename


def missing(key: str) -> ModelMissing:
    spec = _SPECS[key]
    return ModelMissing(spec.label, spec.command)


def confirm(key: str) -> bool:
    """Ask once or twice. No console means no."""
    if not sys.stdin.isatty():
        return False
    spec = _SPECS[key]
    prompt = (
        f"No está el modelo de {spec.label}. "
        "¿Lo entreno con los partidos de esta carpeta? "
    )
    answer = input(prompt).strip().lower()
    if answer in _YES:
        return True
    if answer in _NO:
        return False
    answer = input(prompt).strip().lower()
    return answer in _YES
