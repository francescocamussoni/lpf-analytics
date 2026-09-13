"""FR-021: live-corpus integration tests skip without ``LPF_DATA_ROOT``."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_REAL_NODE_IDS = (
    "tests/integration/test_analytics_quickstart.py",
    "tests/integration/test_quickstart_us2.py::test_scenario_2_shots_on_real_data",
    "tests/integration/test_quickstart_us3.py::test_scenario_4_shots_on_real_corpus_without_moving_files",
    "tests/integration/test_scrape_then_analyze.py::test_real_corpus_status_then_shots_without_repeating_path",
)
_FIXTURE_NODE_IDS = (
    "tests/integration/test_quickstart_us1.py::test_scenario_1_single_distribution_is_lpf",
    "tests/integration/test_quickstart_us2.py::test_scenario_2_shots_writes_figure_on_fixtures",
    "tests/integration/test_scrape_then_analyze.py::test_fixture_cycle_status_then_shots_without_repeating_path",
)


def _env_without_data_root() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("LPF_DATA_ROOT", None)
    return env


def _pytest(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", *args],
        cwd=str(_REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_requires_real_data_tests_are_collected() -> None:
    result = _pytest(
        "tests/integration",
        "-m",
        "requires_real_data",
        "--collect-only",
        "-q",
        env=_env_without_data_root(),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    collected = (result.stdout + result.stderr).replace("\\", "/")
    for nodeid in _REAL_NODE_IDS:
        assert nodeid in collected, f"missing marked test: {nodeid}\n{collected}"


def test_fixture_integration_tests_are_not_marked_requires_real_data() -> None:
    result = _pytest(
        "tests/integration",
        "-m",
        "not requires_real_data",
        "--collect-only",
        "-q",
        env=_env_without_data_root(),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    collected = (result.stdout + result.stderr).replace("\\", "/")
    for nodeid in _FIXTURE_NODE_IDS:
        assert nodeid in collected, f"fixture test was marked: {nodeid}\n{collected}"
    assert "test_scenario_2_shots_on_real_data" not in collected
    assert "test_scenario_4_shots_on_real_corpus_without_moving_files" not in collected
    assert "test_real_corpus_status_then_shots_without_repeating_path" not in collected
    assert "test_analytics_quickstart.py" not in collected


def test_requires_real_data_skipped_without_lpf_data_root() -> None:
    result = _pytest(
        "-q",
        "--tb=no",
        *_REAL_NODE_IDS,
        env=_env_without_data_root(),
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    lowered = output.lower()
    assert "skipped" in lowered
    assert "failed" not in lowered
    assert "error" not in lowered
