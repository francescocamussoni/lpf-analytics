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


def test_xg_roundtrip_predicts_the_same(tmp_path: Path) -> None:
    configure(data_root=tmp_path)
    import pandas as pd
    from sklearn.pipeline import Pipeline

    from lpf.analytics.analysis.xg_model import FEATURE_COLUMNS, _pipeline
    from lpf.analytics.models.store import load_xg, save_xg

    frame = pd.DataFrame(
        [
            {
                "distance_m": 12.0,
                "angle_deg": 15.0,
                "minute": 20,
                "is_home": 1,
                "situation": "open_play",
                "body_part_detail": "right_foot",
                "last_action": "pass",
                "goal": 1,
            },
            {
                "distance_m": 30.0,
                "angle_deg": 40.0,
                "minute": 70,
                "is_home": 0,
                "situation": "open_play",
                "body_part_detail": "head",
                "last_action": "cross",
                "goal": 0,
            },
        ]
    )
    fitted = _pipeline(0)
    fitted.fit(frame[list(FEATURE_COLUMNS)], frame["goal"])
    path = save_xg(fitted)
    assert path == tmp_path / "models" / "xg.joblib"
    loaded = load_xg()
    assert isinstance(loaded, Pipeline)
    row = frame[list(FEATURE_COLUMNS)].iloc[[0]]
    assert loaded.predict_proba(row)[0, 1] == pytest.approx(fitted.predict_proba(row)[0, 1])


def test_load_xg_missing_and_wrong_version(tmp_path: Path) -> None:
    configure(data_root=tmp_path)
    import joblib

    from lpf.analytics.models.store import ModelMissing, load_xg, model_path

    with pytest.raises(ModelMissing):
        load_xg()

    path = model_path("xg")
    path.parent.mkdir(parents=True)
    joblib.dump({"version": 0, "model": object()}, path)
    with pytest.raises(ModelMissing):
        load_xg()


def test_load_xg_unreadable_does_not_delete(tmp_path: Path) -> None:
    configure(data_root=tmp_path)
    from lpf.analytics.models.store import ModelUnreadable, load_xg, model_path

    path = model_path("xg")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not-a-joblib")
    with pytest.raises(ModelUnreadable) as excinfo:
        load_xg()
    assert excinfo.value.path == path
    assert path.read_bytes() == b"not-a-joblib"


def test_ensure_fit_failure_leaves_no_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure(data_root=tmp_path)
    from lpf.analytics.models import store

    monkeypatch.setattr(store.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt: "s")

    def _fit():
        raise RuntimeError("few shots")

    with pytest.raises(RuntimeError, match="few shots"):
        store.ensure_xg(_fit)
    assert list(tmp_path.rglob("*.tmp")) == []
    assert not store.model_path("xg").exists()


def test_ensure_xg_yes_writes_and_no_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure(data_root=tmp_path)
    from lpf.analytics.models import store

    monkeypatch.setattr(store.sys.stdin, "isatty", lambda: True)
    calls = {"n": 0}

    def _fit():
        calls["n"] += 1
        from sklearn.dummy import DummyClassifier

        model = DummyClassifier(strategy="constant", constant=0)
        model.fit([[0], [1]], [0, 1])
        return model

    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    with pytest.raises(store.ModelMissing):
        store.ensure_xg(_fit)
    assert calls["n"] == 0
    assert not store.model_path("xg").exists()

    monkeypatch.setattr("builtins.input", lambda _prompt: "s")
    loaded = store.ensure_xg(_fit)
    assert calls["n"] == 1
    assert store.model_path("xg").is_file()
    assert loaded.predict([[0]])[0] == 0


def test_model_missing_names_the_command() -> None:
    from lpf.analytics.models.store import ModelMissing, missing

    exc = missing("plus_minus")
    assert isinstance(exc, ModelMissing)
    assert exc.label == "plus-minus"
    assert exc.command == "lpf analyze plus-minus-fit"
    assert str(exc) == "No está el modelo de plus-minus. Entrenalo con: lpf analyze plus-minus-fit"
