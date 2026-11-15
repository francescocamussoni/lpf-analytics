"""Canonical fitted models under ``{data_root}/models``."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lpf.core.config import get_data_root

_YES = frozenset({"s", "si", "sí"})
_NO = frozenset({"n", "no", ""})
XG_VERSION = 1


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


def _commit(destination: Path, dump: Callable[[Path], None]) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        dump(temporary)
        os.replace(temporary, destination)
    except Exception:
        if temporary.exists():
            temporary.unlink()
        raise
    return destination


def save_xg(model: Any) -> Path:
    import joblib

    destination = model_path("xg")

    def dump(temporary: Path) -> None:
        joblib.dump({"version": XG_VERSION, "model": model}, temporary)

    return _commit(destination, dump)


def load_xg() -> Any:
    import joblib

    path = model_path("xg")
    if not path.is_file():
        raise missing("xg")
    try:
        payload = joblib.load(path)
    except Exception as exc:
        raise ModelUnreadable(path) from exc
    if not isinstance(payload, dict) or "version" not in payload:
        raise missing("xg")
    if int(payload["version"]) != XG_VERSION:
        raise missing("xg")
    model = payload.get("model")
    if model is None:
        raise ModelUnreadable(path)
    return model


def ensure_xg(fit: Callable[[], Any]) -> Any:
    try:
        return load_xg()
    except ModelMissing as exc:
        if not confirm("xg"):
            raise exc
        model = fit()
        save_xg(model)
        return model
