"""Canonical fitted-model files live under the data root."""

from __future__ import annotations

from pathlib import Path

import pytest

from lpf.core.config import configure


def test_model_path_is_under_data_root(tmp_path: Path) -> None:
    configure(data_root=tmp_path)
    from lpf.analytics.models.store import model_path

    assert model_path("xg") == tmp_path / "models" / "xg.joblib"
    assert model_path("xt") == tmp_path / "models" / "xt.json"
    assert model_path("plus_minus") == tmp_path / "models" / "plus_minus.json"
    assert model_path("action_xt") == tmp_path / "models" / "action_xt.json"


def test_confirm_yes_no_and_blank(monkeypatch: pytest.MonkeyPatch) -> None:
    from lpf.analytics.models import store

    monkeypatch.setattr(store.sys.stdin, "isatty", lambda: True)
    answers = iter(["s", "si", "sí", "n", "no", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    assert store.confirm("xg") is True
    assert store.confirm("xg") is True
    assert store.confirm("xg") is True
    assert store.confirm("xg") is False
    assert store.confirm("xg") is False
    assert store.confirm("xg") is False


def test_confirm_asks_twice_then_treats_garbage_as_no(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lpf.analytics.models import store

    monkeypatch.setattr(store.sys.stdin, "isatty", lambda: True)
    seen: list[str] = []

    def _answer(prompt: str) -> str:
        seen.append(prompt)
        return "quizas"

    monkeypatch.setattr("builtins.input", _answer)
    assert store.confirm("xt") is False
    assert seen == [
        "No está el modelo de xT por zonas. ¿Lo entreno con los partidos de esta carpeta? ",
        "No está el modelo de xT por zonas. ¿Lo entreno con los partidos de esta carpeta? ",
    ]


def test_confirm_without_a_console_does_not_call_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lpf.analytics.models import store

    monkeypatch.setattr(store.sys.stdin, "isatty", lambda: False)

    def _boom(_prompt: str) -> str:
        raise AssertionError("input was called")

    monkeypatch.setattr("builtins.input", _boom)
    assert store.confirm("action_xt") is False


def test_model_missing_names_the_command() -> None:
    from lpf.analytics.models.store import ModelMissing, missing

    exc = missing("plus_minus")
    assert isinstance(exc, ModelMissing)
    assert exc.label == "plus-minus"
    assert exc.command == "lpf analyze plus-minus-fit"
    assert str(exc) == "No está el modelo de plus-minus. Entrenalo con: lpf analyze plus-minus-fit"
