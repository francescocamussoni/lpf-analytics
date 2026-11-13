# Eventos por año, torneo y jornada — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Guardar cada partido en `events/{año}/{torneo}/{equipo}/{rival}/{jornada}/{match_id}.events.json` y hacer que scrape, analyze y las funciones `plot_*` / `analyze_*` lo pidan con `anio`, `torneo` (`apertura` o `clausura`) y `fecha` de jornada.

**Architecture:** `raw/` no se conserva: duplicaba `events/` y `players/`. Un módulo puro clasifica `stage.name` y `week`. La captura escribe solo el `.events.json` (dos copias, una por club) y el catálogo marca `complete` si ese archivo existe; con eso no se vuelve a abrir Scoresway. El loader de analítica solo lee ese árbol y no abre el SQLite. La migración es la única pasada que lee los `.matchevent.json` ya bajados, porque el `.events.json` viejo no tiene `stage.name` ni `week`, y después los borra.

**Tech Stack:** Python 3.12, Typer, pytest, SQLite catalog, Playwright para la captura en vivo. Rama existente: `feature/refactor_data_pathing`. No crear otra rama ni un worktree.

## Global Constraints

- Ruta: `events/{año}/{torneo}/{equipo}/{rival}/{jornada}/{match_id}.events.json`
- Dos copias por partido, una por club. El contenido de eventos es el mismo. Cambia `storage_perspective`.
- No se escribe `{match_id}.matchevent.json` en capturas nuevas.
- `raw/` fue un error de diseño. No se escribe más. Para no volver a bajar un partido alcanzan `catalog.sqlite` y el `.events.json`. La migración es la única lectura de los `.matchevent.json` ya guardados, y los borra al escribir el archivo nuevo. Los planteles viven en `players/players_{año}.json`. `lpf scrape migrate` borra `data/raw/squads/` aunque algún partido quede sin mover. Analítica no abre el SQLite: lee `events/` y `players/`.
- `año` sale de `tournamentCalendar.name`. El `.events.json` también guarda `stage_name` y `week` tal como llegan de Scoresway. La analítica y el dibujo no los leen.
- Prefijo `Apertura` o `1st Phase` → carpeta `apertura`. Prefijo `Clausura` o `2nd Phase` → carpeta `clausura`.
- Sin sufijo y con `week` numérico → `fecha-NN` (dos dígitos). `8th Finals` → `octavos`. `Quarter-finals` → `cuartos`. `Semi-finals` → `semifinal`. `Final` → `final`.
- Stage fuera de la tabla, sufijo desconocido, o fase regular sin `week` numérico: no se escribe. La corrida anota el id y el `stage.name` y sigue.
- JSON de Scoresway sin lista de eventos: se escribe igual, cobertura `partial`.
- `complete` significa que el `.events.json` está en disco. `raw_path` y `raw_sha256` no se consultan.
- `--torneo` sin `--anio` es un error. `--torneo` vale `apertura` o `clausura`.
- `--partido` no se combina con `--rival` ni con `--fecha`.
- Sin `--fecha`, un solo cruce de fase regular contra ese rival se usa solo. Cero cruces: error que lista las rondas. Más de una jornada regular: error que pide `--fecha`. Carpeta ausente o con más de un `match_id`: error, no se elige uno.
- En un análisis de equipo, las eliminatorias entran siempre.
- Analítica no lee `events/liga-profesional-argentina-{año}/…`.
- `kickoff_date` queda dentro del JSON y no se usa para encontrar el archivo. Un título que mostraba el día muestra la jornada (`fecha 14`, `octavos`).
- El dibujo de la cancha, colores y formas no se reescribe.
- La migración borra el par viejo solo después de escribir el archivo nuevo. Si el nuevo ya está `complete`, no se reescribe y el par viejo igual se borra. Un fallo deja el par viejo y no frena al resto.
- No migrar los 2010 pares hasta que los 10 partidos de prueba cierren.
- No revertir los cambios ya presentes en el working tree (`docs/cli.md`, `src/lpf/cli/scraping.py`, `src/lpf/scraping/capture/birthdays.py`, `src/lpf/scraping/settings.py`, `tests/unit/test_birthdays_capture.py`) si no son parte de la tarea. Al editar esos archivos, conservar el diff ajeno.

## File structure

- Create `src/lpf/scraping/domain/stage.py` — clasifica `stage.name` + `week` + nombre del calendario. No escribe disco.
- Modify `src/lpf/core/paths.py` — arma y reconoce la ruta de 6 segmentos. No conoce Scoresway.
- Modify `src/lpf/scraping/normalize/events.py` — el `.events.json` lleva `anio`, `torneo`, `jornada`. `provenance` no lleva ruta ni hash del matchevent.
- Modify `src/lpf/scraping/store/json_layout.py` — escribe y copia solo `.events.json`.
- Modify `src/lpf/scraping/catalog/db.py` — `complete` si existe el `.events.json`.
- Modify `src/lpf/scraping/capture/process.py` — clasifica en memoria y persiste las dos perspectivas sin archivo crudo.
- Modify `src/lpf/cli/scraping.py` — `--anio` y `--torneo apertura|clausura`. Comando `migrate`.
- Create `src/lpf/scraping/store/migrate_layout.py` — lee matchevents locales y mueve el par viejo.
- Modify `src/lpf/analytics/data/loader.py` — único lector del árbol nuevo. Resuelve la jornada.
- Modify `src/lpf/analytics/__init__.py` y los `analyze_*` / `viz/*` que hoy reciben `torneo` + día — pasan `anio`, `torneo`, `fecha` de jornada al loader. El dibujo no cambia.
- Modify `src/lpf/cli/analytics.py` — mismos flags que scrape.
- Modify `docs/storage-layout.md` y `docs/cli.md`.
- Modify `src/lpf/scraping/store/players_layout.py`, `src/lpf/scraping/capture/birthdays.py` y `src/lpf/scraping/capture/crests.py`. No queda una segunda copia del plantel bajo `raw/`.
- Tests nuevos: `tests/unit/test_stage_classification.py`, `tests/unit/test_migrate_layout.py`. Los fixtures `tests/fixtures/events/**/YYYY-MM-DD/` pasan al árbol nuevo.

---

### Task 1: Clasificar stage.name

**Files:**
- Create: `src/lpf/scraping/domain/stage.py`
- Test: `tests/unit/test_stage_classification.py`

**Interfaces:**
- Consumes: nada
- Produces: `StageClassificationError`, `placement_from_match_info(match_info: dict) -> MatchPlacement`. `MatchPlacement` es un dataclass congelado con `anio: str`, `torneo: str`, `jornada: str`.

- [ ] **Step 1: Write the failing test**

```python
import pytest

from lpf.scraping.domain.stage import (
    MatchPlacement,
    StageClassificationError,
    placement_from_match_info,
)


def _info(stage: str, week: str | None, year: str = "2025") -> dict:
    info: dict = {
        "tournamentCalendar": {"name": year},
        "stage": {"name": stage},
    }
    if week is not None:
        info["week"] = week
    return info


def test_2025_regular_and_rounds():
    assert placement_from_match_info(_info("1st Phase", "10")) == MatchPlacement(
        "2025", "apertura", "fecha-10"
    )
    assert placement_from_match_info(_info("2nd Phase", "1")) == MatchPlacement(
        "2025", "clausura", "fecha-01"
    )
    assert placement_from_match_info(_info("1st Phase - 8th Finals", None)) == MatchPlacement(
        "2025", "apertura", "octavos"
    )
    assert placement_from_match_info(_info("2nd Phase - Quarter-finals", None)) == MatchPlacement(
        "2025", "clausura", "cuartos"
    )
    assert placement_from_match_info(_info("1st Phase - Semi-finals", None)) == MatchPlacement(
        "2025", "apertura", "semifinal"
    )
    assert placement_from_match_info(_info("2nd Phase - Final", None)) == MatchPlacement(
        "2025", "clausura", "final"
    )


def test_2026_names_and_week_padding():
    assert placement_from_match_info(_info("Apertura", "5", "2026")) == MatchPlacement(
        "2026", "apertura", "fecha-05"
    )
    assert placement_from_match_info(_info("Clausura", "16", "2026")) == MatchPlacement(
        "2026", "clausura", "fecha-16"
    )
    assert placement_from_match_info(_info("Apertura - 8th Finals", None, "2026")) == MatchPlacement(
        "2026", "apertura", "octavos"
    )
    assert placement_from_match_info(_info("Clausura - 8th Finals", None, "2026")) == MatchPlacement(
        "2026", "clausura", "octavos"
    )


def test_unknown_stage_raises():
    with pytest.raises(StageClassificationError) as exc:
        placement_from_match_info(_info("Group Stage", "1"))
    assert exc.value.stage_name == "Group Stage"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_stage_classification.py -v`
Expected: FAIL with `ModuleNotFoundError` or `ImportError` for `lpf.scraping.domain.stage`.

- [ ] **Step 3: Write minimal implementation**

```python
"""Classify a Scoresway matchInfo into year, tournament folder, and jornada."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

_TORNEO = {
    "1st Phase": "apertura",
    "2nd Phase": "clausura",
    "Apertura": "apertura",
    "Clausura": "clausura",
}
_RONDAS = {
    "8th Finals": "octavos",
    "Quarter-finals": "cuartos",
    "Semi-finals": "semifinal",
    "Final": "final",
}


class StageClassificationError(ValueError):
    def __init__(self, stage_name: str) -> None:
        self.stage_name = stage_name
        super().__init__(f"stage no clasificado: {stage_name}")


@dataclass(frozen=True)
class MatchPlacement:
    anio: str
    torneo: str
    jornada: str


def placement_from_match_info(match_info: dict[str, Any]) -> MatchPlacement:
    calendar = match_info.get("tournamentCalendar") or {}
    anio = str(calendar.get("name") or "")
    if len(anio) != 4 or not anio.isdigit():
        raise StageClassificationError(anio or "<sin año>")
    stage = match_info.get("stage") or {}
    stage_name = str(stage.get("name") or "")
    if " - " in stage_name:
        prefix, suffix = stage_name.split(" - ", 1)
    else:
        prefix, suffix = stage_name, None
    torneo = _TORNEO.get(prefix)
    if torneo is None:
        raise StageClassificationError(stage_name)
    if suffix is None:
        week = match_info.get("week")
        week_text = str(week) if week is not None else ""
        if not week_text.isdigit():
            raise StageClassificationError(stage_name)
        return MatchPlacement(anio, torneo, f"fecha-{int(week_text):02d}")
    jornada = _RONDAS.get(suffix)
    if jornada is None:
        raise StageClassificationError(stage_name)
    return MatchPlacement(anio, torneo, jornada)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_stage_classification.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/scraping/domain/stage.py tests/unit/test_stage_classification.py
git commit -m "Classify Scoresway stage names into tournament and matchday."
```

---

### Task 2: Ruta canónica de 6 segmentos

**Files:**
- Modify: `src/lpf/core/paths.py`
- Test: `tests/unit/test_paths_layout.py` (crear si no existe; si existe, agregar estos tests)

**Interfaces:**
- Consumes: nada de Task 1
- Produces: `canonical_events_path(data_root, anio, torneo, team, rival, jornada, match_id) -> Path` y `is_year_layout(relative_parts) -> bool` verdadero solo para `(año, torneo, equipo, rival, jornada, archivo)`.

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path

from lpf.core.paths import canonical_events_path, is_year_layout


def test_events_path_uses_year_tournament_and_jornada(tmp_path: Path):
    path = canonical_events_path(
        tmp_path, "2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc"
    )
    assert path == (
        tmp_path / "events" / "2025" / "apertura" / "san-lorenzo"
        / "deportivo-riestra" / "fecha-14" / "abc.events.json"
    )


def test_year_layout_is_six_segments():
    assert is_year_layout(
        ("2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc.events.json")
    )
    assert is_year_layout(
        ("2025", "clausura", "estudiantes", "racing-club", "final", "abc.events.json")
    )
    assert not is_year_layout(
        ("liga-profesional-argentina-2025", "san-lorenzo", "riestra", "2025-04-20", "abc.events.json")
    )
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_paths_layout.py -v`
Expected: FAIL con `ImportError` porque `canonical_events_path` e `is_year_layout` todavía no existen.

- [ ] **Step 3: Write minimal implementation**

Agregar estas dos funciones en `src/lpf/core/paths.py`. No cambiar `events_path` ni `is_canonical_layout` en esta tarea: los callers viejos siguen verdes. `is_canonical_layout` pasa a delegar en `is_year_layout` en la Task 6, cuando los fixtures se mueven.

```python
def canonical_events_path(
    data_root: Path,
    anio: str,
    torneo: str,
    team: str,
    rival: str,
    jornada: str,
    match_id: str,
) -> Path:
    return (
        events_dir(data_root) / anio / torneo / team / rival / jornada
        / f"{match_id}.events.json"
    )


def is_year_layout(relative_parts: tuple[str, ...]) -> bool:
    if len(relative_parts) != 6:
        return False
    anio, torneo, _team, _rival, jornada, filename = relative_parts
    if len(anio) != 4 or not anio.isdigit():
        return False
    if torneo not in {"apertura", "clausura"}:
        return False
    if not filename.endswith(".events.json"):
        return False
    if jornada in {"octavos", "cuartos", "semifinal", "final"}:
        return True
    return len(jornada) == 8 and jornada.startswith("fecha-") and jornada[6:].isdigit()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_paths_layout.py tests/unit/test_stage_classification.py -v`
Expected: PASS. La suite completa sigue verde porque el layout viejo sigue reconocido.

- [ ] **Step 5: Commit**

```bash
git add src/lpf/core/paths.py tests/unit/test_paths_layout.py
git commit -m "Add the year, tournament, and matchday events path."
```

---

### Task 3: El JSON de entrega guarda año, torneo y jornada

**Files:**
- Modify: `src/lpf/scraping/normalize/events.py` (`build_delivery_document`)
- Test: `tests/unit/test_normalize_events.py`

**Interfaces:**
- Consumes: `MatchPlacement` de Task 1
- Produces: `build_delivery_document(..., placement: MatchPlacement, stage_name: str, week: str | None) -> dict` con claves `anio`, `torneo`, `jornada`, `kickoff_date`, `stage_name` y `week`. `week` es `null` cuando el JSON de Scoresway no lo trae. `provenance` tiene `match_url` y `extracted_at`. No tiene `raw_relpath` ni `raw_sha256`.

- [ ] **Step 1: Write the failing test**

Agregar en `tests/unit/test_normalize_events.py`:

```python
def test_delivery_records_placement_without_raw_path():
    from lpf.scraping.domain.stage import MatchPlacement
    from lpf.scraping.normalize.events import build_delivery_document

    payload = {
        "matchInfo": {
            "contestant": [
                {"name": "San Lorenzo", "position": "home"},
                {"name": "Deportivo Riestra", "position": "away"},
            ]
        },
        "liveData": {"event": [{"id": 1, "typeId": 1}]},
    }
    doc = build_delivery_document(
        payload,
        match_url="https://www.scoresway.com/match/abc",
        season_slug="unused",
        kickoff_date="2025-04-20",
        source_match_id="abc",
        placement=MatchPlacement("2025", "apertura", "fecha-14"),
        stage_name="1st Phase",
        week="14",
    )
    assert doc["anio"] == "2025"
    assert doc["torneo"] == "apertura"
    assert doc["jornada"] == "fecha-14"
    assert doc["stage_name"] == "1st Phase"
    assert doc["week"] == "14"
    assert doc["kickoff_date"] == "2025-04-20"
    assert "raw_relpath" not in doc["provenance"]
    assert "raw_sha256" not in doc["provenance"]
    assert doc["provenance"]["match_url"].endswith("/abc")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_normalize_events.py::test_delivery_records_placement_without_raw_path -v`
Expected: FAIL con `TypeError` por el argumento `placement` inesperado.

- [ ] **Step 3: Write minimal implementation**

En `build_delivery_document`, agregar los argumentos `placement: MatchPlacement`, `stage_name: str` y `week: str | None`, y estas claves al dict que ya devuelve:

```python
"anio": placement.anio,
"torneo": placement.torneo,
"jornada": placement.jornada,
"stage_name": stage_name,
"week": week,
"kickoff_date": kickoff_date,
```

En `provenance`, dejar `match_url`, `feed`, `extracted_at`. Quitar `raw_relpath` y `raw_sha256` de ese dict. Quitar los parámetros `raw_relpath` y `raw_sha256` de la firma. Actualizar los callers de `build_delivery_document` en `src/lpf/scraping/capture/process.py` para que pasen un `MatchPlacement` fijo de prueba solo si el test existente lo exige; la clasificación real entra en la Task 4. Si un caller todavía no tiene placement, construir `MatchPlacement` desde `placement_from_match_info(payload["matchInfo"])` y, si lanza `StageClassificationError`, no llamar a `build_delivery_document`.

Los tests viejos que esperan `raw_relpath` se actualizan en este mismo paso para esperar su ausencia.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_normalize_events.py tests/unit/test_normalize_delivery_scores.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/scraping/normalize/events.py src/lpf/scraping/capture/process.py tests/unit/test_normalize_events.py tests/unit/test_normalize_delivery_scores.py
git commit -m "Store year, tournament, and matchday on the delivered events file."
```

---

### Task 4: Captura sin archivo matchevent

**Files:**
- Modify: `src/lpf/scraping/store/json_layout.py`
- Modify: `src/lpf/scraping/catalog/db.py` (`_artifact_paths_exist`, `record_capture_success`, `record_perspective_success`, `is_skippable`, `is_perspective_skippable`)
- Modify: `src/lpf/scraping/capture/process.py`
- Test: `tests/unit/test_catalog_skip.py`, `tests/unit/test_catalog_perspectives.py`

**Interfaces:**
- Consumes: `placement_from_match_info`, `canonical_events_path`, `build_delivery_document(..., placement=)`
- Produces: `write_perspective_events(settings, *, anio, torneo, team_slug, rival_slug, jornada, source_match_id, delivery_document, allow_overwrite=False) -> Path`. `copy_perspective_events(...)` copia solo ese JSON y reescribe `storage_perspective`. El catálogo considera `complete` cuando `events_path` existe, aunque `raw_path` sea `None`.

- [ ] **Step 1: Write the failing test**

En `tests/unit/test_catalog_skip.py`, un caso nuevo:

```python
def test_complete_when_events_file_exists_without_raw(catalog, settings):
    events = settings.events_dir / "2025/apertura/rosario-central/platense/fecha-14/abc.events.json"
    events.parent.mkdir(parents=True)
    events.write_text("{}", encoding="utf-8")
    rel = events.relative_to(settings.data_dir).as_posix()
    catalog.record_perspective_success(
        source_match_id="abc",
        team_slug="rosario-central",
        rival_slug="platense",
        coverage=Coverage.COMPLETE,
        events_path=rel,
        event_count=1,
    )
    assert catalog.is_perspective_skippable("abc", "rosario-central", "platense")
```

Usar los fixtures `catalog` y `settings` que ya define `tests/unit/test_catalog_skip.py`. La llamada no pasa `raw_path` ni `raw_sha256`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_catalog_skip.py::test_complete_when_events_file_exists_without_raw -v`
Expected: FAIL porque `record_perspective_success` exige `raw_path` y un archivo crudo.

- [ ] **Step 3: Write minimal implementation**

`_artifact_paths_exist` pasa a recibir solo `events_path`:

```python
def _artifact_paths_exist(self, events_path: str | None) -> bool:
    if not events_path:
        return False
    return (self.settings.data_dir / events_path).is_file()
```

`record_perspective_success` y `record_capture_success` dejan de exigir un archivo crudo. Guardan `raw_path` y `raw_sha256` como `NULL`. `is_skippable` e `is_perspective_skippable` llaman `_artifact_paths_exist(events_path)`.

`write_perspective_events` escribe únicamente `canonical_events_path(...)`. Si `coverage == "complete"` y el archivo ya existe y `allow_overwrite` es falso, lanza `CompleteFileExistsError`.

`copy_perspective_events` lee el JSON fuente, setea `storage_perspective` a `{team_slug, rival_slug}` de destino, y escribe el destino. No copia un matchevent.

En `process.py`, después de tener el payload en memoria:

```python
from lpf.scraping.domain.stage import StageClassificationError, placement_from_match_info

try:
    placement = placement_from_match_info(payload.get("matchInfo") or {})
except StageClassificationError as exc:
    logger.error(
        f"FAIL {source_match_id} stage no clasificado: {exc.stage_name}",
        phase="classify",
        source_match_id=source_match_id,
    )
    return
```

Pasar `placement` a `build_delivery_document` y a `write_perspective_events`. No llamar `write` del matchevent. El filtro `--torneo apertura` (Task 5) compara `placement.torneo` y no escribe si no coincide; en esta tarea todavía se escriben las dos fases.

Actualizar los tests de catálogo que crean un `.matchevent.json` para poder saltear: el skip tiene que pasar con solo el `.events.json`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_catalog_skip.py tests/unit/test_catalog_perspectives.py tests/unit/test_process_one_match.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/scraping/store/json_layout.py src/lpf/scraping/catalog/db.py src/lpf/scraping/capture/process.py tests/unit/test_catalog_skip.py tests/unit/test_catalog_perspectives.py tests/unit/test_process_one_match.py
git commit -m "Mark a match complete from the events file alone."
```

---

### Task 5: Flags de scrape

**Files:**
- Modify: `src/lpf/cli/scraping.py`
- Test: `tests/unit/test_cli_scraping.py`

**Interfaces:**
- Consumes: `placement.torneo` de la captura
- Produces: `lpf scrape events --anio 2025` captura el calendario `liga-profesional-argentina-2025` y escribe ambas fases. `lpf scrape events --anio 2025 --torneo apertura` escribe solo `placement.torneo == "apertura"`. `--torneo` sin `--anio` sale con código distinto de 0 y el texto `torneo requiere anio`. `--torneo` distinto de `apertura` o `clausura` sale con código distinto de 0.

- [ ] **Step 1: Write the failing test**

```python
from typer.testing import CliRunner

from lpf.cli.app import app

runner = CliRunner()


def test_torneo_without_anio_is_an_error():
    result = runner.invoke(app, ["scrape", "events", "--torneo", "apertura"])
    assert result.exit_code != 0
    assert "torneo requiere anio" in result.stderr + result.stdout


def test_torneo_must_be_apertura_or_clausura():
    result = runner.invoke(
        app, ["scrape", "events", "--anio", "2025", "--torneo", "liga-profesional-argentina-2025"]
    )
    assert result.exit_code != 0
```

Usar el objeto `app` que `tests/unit/test_cli_scraping.py` ya importa. Si el comando intenta abrir el browser, mockear la función de corrida como hacen los tests vecinos y assertar que no se llamó cuando el flag es inválido.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_cli_scraping.py::test_torneo_without_anio_is_an_error tests/unit/test_cli_scraping.py::test_torneo_must_be_apertura_or_clausura -v`
Expected: FAIL porque `--anio` no existe y `--torneo apertura` hoy se acepta como slug.

- [ ] **Step 3: Write minimal implementation**

En el comando `events` (y en `discover` y `full`, que también filtran torneo):

```python
anio: Annotated[int | None, typer.Option("--anio")] = None,
torneo: Annotated[str | None, typer.Option("--torneo")] = None,
```

Antes de descubrir:

```python
if torneo is not None and anio is None:
    raise typer.BadParameter("torneo requiere anio")
if torneo is not None and torneo not in {"apertura", "clausura"}:
    raise typer.BadParameter("torneo debe ser apertura o clausura")
season_slug = f"liga-profesional-argentina-{anio}" if anio is not None else None
```

Pasar `season_slug` al discover como filtro de calendario, y `torneo` a la captura como filtro de `placement.torneo`. Un partido cuyo torneo no coincide no se escribe y no es un error de clasificación.

`--match-url` sigue bajando esa ficha. Si además se pasó `--torneo` y el partido es la otra fase, no se escribe.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_cli_scraping.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/cli/scraping.py tests/unit/test_cli_scraping.py
git commit -m "Ask scrape for a year and an apertura or clausura."
```

---

### Task 6: Loader del árbol nuevo

**Files:**
- Modify: `src/lpf/analytics/data/loader.py`
- Modify: `src/lpf/core/paths.py` (`is_canonical_layout` pasa a ser `is_year_layout`)
- Test: `tests/unit/test_loader.py`

**Interfaces:**
- Consumes: `is_year_layout`, `canonical_events_path`
- Produces: `MatchMeta` con `anio`, `torneo`, `team`, `rival`, `jornada`, `kickoff_date`, `match_id`, `file_path`, `coverage`, `coverage_reason`. Sin `season_slug`. `DataLoader.resolve_fixture(anio: str, torneo: str, equipo: str, rival: str, fecha: str | None = None) -> MatchMeta`. `DataLoader.find_matches(anio: str | None = None, torneo: str | None = None, team: str | None = None, rival: str | None = None, jornada: str | None = None) -> list[MatchMeta]`. `normalize_jornada(fecha: str) -> str`.

- [ ] **Step 1: Write the failing test**

```python
import json
from pathlib import Path

import pytest

from lpf.analytics.data.loader import DataLoader, data_root_error


def _write(root: Path, anio, torneo, equipo, rival, jornada, match_id, kickoff):
    path = root / "events" / anio / torneo / equipo / rival / jornada / f"{match_id}.events.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "anio": anio,
                "torneo": torneo,
                "jornada": jornada,
                "kickoff_date": kickoff,
                "source_match_id": match_id,
                "coverage": "complete",
                "events": [],
            }
        ),
        encoding="utf-8",
    )


def test_resolve_unique_regular_without_fecha(tmp_path, monkeypatch):
    _write(tmp_path, "2025", "apertura", "san-lorenzo", "deportivo-riestra", "fecha-14", "abc", "2025-04-20")
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    DataLoader.get_instance().clear_cache()
    meta = DataLoader.get_instance().resolve_fixture(
        anio="2025", torneo="apertura", equipo="san-lorenzo", rival="deportivo-riestra"
    )
    assert meta.jornada == "fecha-14"
    assert meta.match_id == "abc"


def test_two_regular_jornadas_require_fecha(tmp_path, monkeypatch):
    _write(tmp_path, "2025", "apertura", "aa", "bb", "fecha-01", "m1", "2025-02-01")
    _write(tmp_path, "2025", "apertura", "aa", "bb", "fecha-02", "m2", "2025-02-08")
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    DataLoader.get_instance().clear_cache()
    with pytest.raises(data_root_error) as exc:
        DataLoader.get_instance().resolve_fixture(
            anio="2025", torneo="apertura", equipo="aa", rival="bb"
        )
    assert "fecha" in str(exc.value)


def test_no_regular_lists_rounds(tmp_path, monkeypatch):
    _write(tmp_path, "2025", "apertura", "aa", "bb", "octavos", "m1", "2025-05-10")
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    DataLoader.get_instance().clear_cache()
    with pytest.raises(data_root_error) as exc:
        DataLoader.get_instance().resolve_fixture(
            anio="2025", torneo="apertura", equipo="aa", rival="bb"
        )
    assert "octavos" in str(exc.value)


def test_anio_includes_both_tournaments_and_playoffs(tmp_path, monkeypatch):
    _write(tmp_path, "2025", "apertura", "aa", "bb", "fecha-01", "m1", "2025-02-01")
    _write(tmp_path, "2025", "clausura", "aa", "bb", "octavos", "m2", "2025-12-01")
    _write(tmp_path, "2026", "apertura", "aa", "bb", "fecha-01", "m3", "2026-02-01")
    monkeypatch.setenv("LPF_DATA_ROOT", str(tmp_path))
    DataLoader.get_instance().clear_cache()
    matches = DataLoader.get_instance().find_matches(anio="2025")
    assert {m.match_id for m in matches} == {"m1", "m2"}


def test_torneo_without_anio_raises():
    with pytest.raises(ValueError, match="torneo requiere anio"):
        DataLoader.get_instance().find_matches(torneo="apertura")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_loader.py::test_resolve_unique_regular_without_fecha tests/unit/test_loader.py::test_anio_includes_both_tournaments_and_playoffs -v`
Expected: FAIL con `AttributeError` en `resolve_fixture` o `TypeError` en `find_matches`.

- [ ] **Step 3: Write minimal implementation**

```python
_RONDAS = frozenset({"octavos", "cuartos", "semifinal", "final"})


def normalize_jornada(fecha: str) -> str:
    if fecha.isdigit():
        return f"fecha-{int(fecha):02d}"
    return fecha


def is_regular_jornada(jornada: str) -> bool:
    return jornada.startswith("fecha-") and jornada[6:].isdigit()
```

`MatchMeta.season_slug` se elimina. Los campos nuevos son `anio: str` y `torneo: str`. `jornada` reemplaza el uso de la carpeta de día. `kickoff_date` se lee del JSON.

`_build_index` trata como canónico solo `is_year_layout`. Un `*.events.json` que no cumple eso va a `others` y no se devuelve en `find_matches`.

`find_matches`: si `torneo` y no `anio`, `raise ValueError("torneo requiere anio")`. Filtra `meta.anio`, `meta.torneo`, `meta.team` (el equipo puede estar en `team` o en `rival` de la perspectiva), `meta.rival`, `meta.jornada`. Deduplica por `(anio, torneo, match_id)`.

`resolve_fixture`:

```python
def resolve_fixture(self, *, anio: str, torneo: str, equipo: str, rival: str, fecha: str | None = None) -> MatchMeta:
    matches = self.find_matches(anio=anio, torneo=torneo, team=equipo, rival=rival)
    if fecha is not None:
        jornada = normalize_jornada(fecha)
        chosen = [m for m in matches if m.jornada == jornada]
        if len(chosen) != 1:
            raise data_root_error(
                f"jornada '{jornada}' no resuelve un único partido "
                f"({len(chosen)} archivos)"
            )
        return chosen[0]
    regular = [m for m in matches if is_regular_jornada(m.jornada)]
    if len(regular) == 1:
        return regular[0]
    if len(regular) == 0:
        rounds = sorted({m.jornada for m in matches})
        raise data_root_error(
            "no hay fase regular contra ese rival. Rondas: " + (", ".join(rounds) or "ninguna")
        )
    found = ", ".join(sorted(m.jornada for m in regular))
    raise data_root_error(f"hay más de una jornada regular ({found}). Indicá fecha")
```

`load_match` arma la ruta con `canonical_events_path`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_loader.py::test_resolve_unique_regular_without_fecha tests/unit/test_loader.py::test_two_regular_jornadas_require_fecha tests/unit/test_loader.py::test_no_regular_lists_rounds tests/unit/test_loader.py::test_anio_includes_both_tournaments_and_playoffs tests/unit/test_loader.py::test_torneo_without_anio_raises -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics/data/loader.py src/lpf/core/paths.py tests/unit/test_loader.py
git commit -m "Resolve matches from year, tournament, and matchday folders."
```

La suite completa puede quedar roja acá porque los callers todavía pasan `season_slug`. La Task 7 los actualiza y es el commit en el que `python -m pytest tests/unit/test_loader.py` de los tests viejos también pasa. No empujar la rama entre Task 6 y Task 7.

---

### Task 7: API de analítica y viz, y fixtures

**Files:**
- Modify: `src/lpf/analytics/__init__.py`
- Modify: `src/lpf/analytics/viz/pass_map.py`, `shot_map.py`, `pass_network.py`, `pass_heatmap.py`, `action_xt.py`, `xt.py`
- Modify: `src/lpf/analytics/analysis/action_xt_chains.py`, `action_xt_rating.py`, `xt_rating.py`, `player_radar.py`, `passes.py`, `radar.py`, `plus_minus.py`, `xt_surface.py`
- Modify: `examples/player_radar/liga_2026_por_posicion.py`
- Modify: fixtures bajo `tests/fixtures/events/`
- Test: `tests/unit/test_pass_map_load_scope.py`, `tests/unit/test_shot_map_load_scope.py`, `tests/unit/test_pass_network_load_scope.py`, `tests/unit/test_pass_heatmap_load_scope.py`

**Interfaces:**
- Consumes: `DataLoader.resolve_fixture` y `DataLoader.find_matches(anio=, torneo=, team=)`
- Produces: las firmas públicas de abajo. `fecha` es opcional en los cruces. Un entero `"5"` se normaliza a `fecha-05` dentro de `resolve_fixture`.

Firmas. El cuerpo de cada función sigue igual después de obtener el `MatchMeta`. Reemplazar `loader.find_matches(season_slug=torneo, ...)` y `kickoff_date=fecha` por `resolve_fixture` cuando hay rival, o por `find_matches(anio=str(anio), torneo=torneo, team=equipo)` cuando el alcance es el equipo o el torneo.

```python
def plot_pass_map_player(equipo: str, *, anio: int, torneo: str, rival: str, fecha: str | None = None, jugador: str) -> PassMapResultDict:
    meta = DataLoader.get_instance().resolve_fixture(
        anio=str(anio), torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )
    return PassMap().player(meta=meta, jugador=jugador)


def plot_shot_map_vs_rival(equipo: str, *, anio: int, torneo: str, rival: str, fecha: str | None = None) -> ShotMapResultDict:
    meta = DataLoader.get_instance().resolve_fixture(
        anio=str(anio), torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )
    return ShotMap().vs_rival(meta=meta)


def plot_shot_map_player(equipo: str, *, anio: int, torneo: str, jugador: str) -> ShotMapResultDict:
    return ShotMap().player(anio=anio, torneo=torneo, equipo=equipo, jugador=jugador)


def plot_pass_network(equipo: str, *, anio: int, torneo: str, rival: str, fecha: str | None = None, umbral: int = 1) -> PassNetworkResultDict:
    meta = DataLoader.get_instance().resolve_fixture(
        anio=str(anio), torneo=torneo, equipo=equipo, rival=rival, fecha=fecha
    )
    return PassNetwork().club(meta=meta, umbral=umbral)


def plot_pass_heatmap(equipo: str, *, anio: int, torneo: str, rival: str | None = None, fecha: str | None = None, bins_x: int = 6, bins_y: int = 5, jugadores: bool = False) -> PassHeatmapResultDict:
    return PassHeatmap().club(
        anio=anio, torneo=torneo, equipo=equipo, rival=rival, fecha=fecha,
        bins_x=bins_x, bins_y=bins_y, kind="passes", jugadores=jugadores,
    )


def plot_danger_pass_heatmap(equipo: str, *, anio: int, torneo: str, rival: str | None = None, fecha: str | None = None, bins_x: int = 6, bins_y: int = 5, jugadores: bool = False) -> PassHeatmapResultDict:
    return PassHeatmap().club(
        anio=anio, torneo=torneo, equipo=equipo, rival=rival, fecha=fecha,
        bins_x=bins_x, bins_y=bins_y, kind="danger_passes", jugadores=jugadores,
    )
```

`plot_pass_heatmap` y `plot_danger_pass_heatmap`: si `rival` es `None`, `find_matches(anio=str(anio), torneo=torneo, team=equipo)` (fase regular y eliminatorias). Si `rival` está, `resolve_fixture`. `rival` y `fecha` ya no tienen que venir juntos: `fecha` solo acota el cruce.

Las mismas reglas para `analyze_shots`, `analyze_passes`, `analyze_pass_network`, `analyze_pass_heatmap`, `analyze_radar`, `analyze_radar_player`, `plot_radar_player`, `analyze_xt_rating`, `plot_xt_surface`, `plot_xt_bars`, `analyze_action_xt_chains`, `analyze_action_xt_rating`, `plot_action_xt_chain`, `plot_action_xt_chain_ranks`, `plot_action_xt_bars`. Donde hoy el parámetro se llama `torneo: str` y es obligatorio para un cruce, agregar `anio: int` obligatorio y dejar `torneo: str` como `apertura` o `clausura`. `analyze_plus_minus_player` y `analyze_plus_minus_ranking` no ganan `--torneo`: siguen leyendo los partidos que el loader devuelve sin filtro de torneo, que ahora son solo el árbol nuevo.

En títulos, reemplazar el uso de `meta.kickoff_date` como etiqueta visible por la jornada: `fecha 14` si `meta.jornada` empieza con `fecha-`, o `octavos` / `cuartos` / `semifinal` / `final` tal cual. `format_fixture_line` recibe esa etiqueta.

- [ ] **Step 1: Write the failing test**

Reescribir `tests/unit/test_pass_map_load_scope.py` para construir el fixture en `2026/apertura/home-fc/away-fc/fecha-01/{id}.events.json` y llamar:

```python
plot_pass_map_player(
    "home-fc",
    anio=2026,
    torneo="apertura",
    rival="away-fc",
    jugador="Test Player",
)
```

Sin `fecha`, porque ese rival tiene una sola jornada regular. Assertar que el resultado corresponde a ese `match_id`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_pass_map_load_scope.py -v`
Expected: FAIL con `TypeError` por `anio` inesperado, o porque el fixture viejo no es canónico.

- [ ] **Step 3: Move fixtures and update callers**

Script de una corrida, desde la raíz del repo:

```python
import json
from pathlib import Path

root = Path("tests/fixtures/events")
for path in list(root.rglob("*.events.json")):
    parts = path.relative_to(root).parts
    if len(parts) != 5:
        continue
    _torneo, team, rival, day, filename = parts
    year = day[:4]
    dest = root / year / "apertura" / team / rival / "fecha-01" / filename
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["anio"] = year
    payload["torneo"] = "apertura"
    payload["jornada"] = "fecha-01"
    payload["kickoff_date"] = day
    dest.write_text(json.dumps(payload), encoding="utf-8")
    path.unlink()
```

Los fixtures de test usan un solo partido por rival, así que `fecha-01` los hace resolubles sin `fecha`. Borrar los directorios de día que queden vacíos.

Actualizar cada firma listada arriba. `PassMap.player` recibe `meta` y deja de llamar al loader con `kickoff_date`. Lo mismo `ShotMap.vs_rival`, `PassNetwork.club` y `PassHeatmap` en modo cruce.

`examples/player_radar/liga_2026_por_posicion.py` pasa `anio=2026, torneo="apertura"` o el torneo que el ejemplo quiera mostrar. No deja un slug `liga-profesional-argentina-2026`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_pass_map_load_scope.py tests/unit/test_shot_map_load_scope.py tests/unit/test_pass_network_load_scope.py tests/unit/test_pass_heatmap_load_scope.py tests/unit/test_loader.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/analytics tests/fixtures/events tests/unit examples/player_radar/liga_2026_por_posicion.py
git commit -m "Load analytics matches by year, tournament, and matchday."
```

---

### Task 8: Flags de analyze

**Files:**
- Modify: `src/lpf/cli/analytics.py`
- Test: `tests/unit/test_cli_analytics.py`, `tests/contract/test_pass_map_cli.py`, `tests/contract/test_shot_map_cli.py`, `tests/contract/test_pass_network_cli.py`

**Interfaces:**
- Consumes: las firmas de Task 7
- Produces: `lpf analyze pass-map --anio 2025 --torneo apertura --equipo san-lorenzo --rival deportivo-riestra --jugador "..."` llama `plot_pass_map_player(anio=2025, torneo="apertura", ...)`. `--torneo` sin `--anio` sale distinto de 0 con `torneo requiere anio`. `--partido` junto con `--rival` o `--fecha` sale distinto de 0.

- [ ] **Step 1: Write the failing test**

```python
def test_analyze_torneo_requires_anio():
    result = runner.invoke(
        app,
        ["analyze", "pass-map", "--torneo", "apertura", "--equipo", "aa", "--rival", "bb", "--jugador", "x"],
    )
    assert result.exit_code != 0
    assert "torneo requiere anio" in result.stderr + result.stdout
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_cli_analytics.py::test_analyze_torneo_requires_anio -v`
Expected: FAIL porque `--anio` no existe.

- [ ] **Step 3: Write minimal implementation**

En cada comando de analyze que hoy tiene `--torneo`, agregar `--anio` entero opcional salvo en los cruces y en los que el spec marca `torneo` obligatorio (`pass-map`, `pass-network`, `shot-map`, `pass-heatmap`, `danger-pass-heatmap`, `player-radar`, `radar`). Esos exigen `--anio` y `--torneo`. Validar antes de llamar a la función:

```python
if torneo is not None and anio is None:
    raise ValueError("torneo requiere anio")
if partido and (rival or fecha):
    raise ValueError("partido no se combina con rival ni fecha")
```

Pasar `anio=anio`, `torneo=torneo`, `fecha=fecha` a la función de Task 7. `--fecha 5` se pasa tal cual; `resolve_fixture` lo normaliza.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_cli_analytics.py tests/contract/test_pass_map_cli.py tests/contract/test_shot_map_cli.py tests/contract/test_pass_network_cli.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/cli/analytics.py tests/unit/test_cli_analytics.py tests/contract/test_pass_map_cli.py tests/contract/test_shot_map_cli.py tests/contract/test_pass_network_cli.py
git commit -m "Use year and tournament flags in analyze commands."
```

---

### Task 9: Migración local

**Files:**
- Create: `src/lpf/scraping/store/migrate_layout.py`
- Modify: `src/lpf/cli/scraping.py` (comando `migrate`)
- Test: `tests/unit/test_migrate_layout.py`

**Interfaces:**
- Consumes: `placement_from_match_info`, `canonical_events_path`, `build_delivery_document`
- Produces: `migrate_data_root(data_root: Path) -> MigrateReport` con `moved: int`, `skipped_existing: int`, `failed: list[tuple[str, str]]` (id, stage_name o mensaje). Comando `lpf scrape migrate`. No abre Scoresway. Al final borra `data_root / "raw" / "squads"` entero. Un matchevent de un partido que quedó en `failed` no se borra.

- [ ] **Step 1: Write the failing test**

```python
import json
from pathlib import Path

from lpf.scraping.store.migrate_layout import migrate_data_root


def test_migrate_moves_pair_and_deletes_old(tmp_path: Path):
    match_id = "abc"
    old_events = tmp_path / "events/liga-profesional-argentina-2025/san-lorenzo/deportivo-riestra/2025-04-20" / f"{match_id}.events.json"
    old_raw = tmp_path / "raw/liga-profesional-argentina-2025/san-lorenzo/deportivo-riestra/2025-04-20" / f"{match_id}.matchevent.json"
    old_events.parent.mkdir(parents=True)
    old_raw.parent.mkdir(parents=True)
    old_raw.write_text(
        json.dumps(
            {
                "matchInfo": {
                    "id": match_id,
                    "localDate": "2025-04-20",
                    "week": "14",
                    "tournamentCalendar": {"name": "2025"},
                    "stage": {"name": "1st Phase"},
                    "contestant": [
                        {"name": "San Lorenzo", "position": "home"},
                        {"name": "Deportivo Riestra", "position": "away"},
                    ],
                },
                "liveData": {"event": [{"id": 1, "typeId": 1}]},
            }
        ),
        encoding="utf-8",
    )
    old_events.write_text(json.dumps({"events": [{"id": 1}], "coverage": "complete"}), encoding="utf-8")
    report = migrate_data_root(tmp_path)
    dest = tmp_path / "events/2025/apertura/san-lorenzo/deportivo-riestra/fecha-14" / f"{match_id}.events.json"
    assert dest.is_file()
    body = json.loads(dest.read_text(encoding="utf-8"))
    assert body["jornada"] == "fecha-14"
    assert body["stage_name"] == "1st Phase"
    assert body["week"] == "14"
    assert not old_events.exists()
    assert not old_raw.exists()
    assert report.moved == 1
    assert report.failed == []


def test_migrate_leaves_pair_when_stage_is_unknown(tmp_path: Path):
    match_id = "zzz"
    old_events = tmp_path / "events/liga-profesional-argentina-2025/aa/bb/2025-01-01" / f"{match_id}.events.json"
    old_raw = tmp_path / "raw/liga-profesional-argentina-2025/aa/bb/2025-01-01" / f"{match_id}.matchevent.json"
    old_events.parent.mkdir(parents=True)
    old_raw.parent.mkdir(parents=True)
    old_raw.write_text(
        json.dumps({"matchInfo": {"tournamentCalendar": {"name": "2025"}, "stage": {"name": "Group Stage"}, "week": "1", "contestant": []}}),
        encoding="utf-8",
    )
    old_events.write_text("{}", encoding="utf-8")
    report = migrate_data_root(tmp_path)
    assert old_events.is_file() and old_raw.is_file()
    assert report.moved == 0
    assert report.failed[0][0] == match_id


def test_migrate_skips_rewrite_when_new_file_is_complete(tmp_path: Path):
    match_id = "abc"
    dest = tmp_path / "events/2025/apertura/aa/bb/fecha-14" / f"{match_id}.events.json"
    dest.parent.mkdir(parents=True)
    dest.write_text(json.dumps({"coverage": "complete", "events": [1]}), encoding="utf-8")
    old_events = tmp_path / "events/liga-profesional-argentina-2025/aa/bb/2025-04-20" / f"{match_id}.events.json"
    old_raw = tmp_path / "raw/liga-profesional-argentina-2025/aa/bb/2025-04-20" / f"{match_id}.matchevent.json"
    old_events.parent.mkdir(parents=True)
    old_raw.parent.mkdir(parents=True)
    old_events.write_text("{}", encoding="utf-8")
    old_raw.write_text("{}", encoding="utf-8")
    report = migrate_data_root(tmp_path)
    assert json.loads(dest.read_text())["events"] == [1]
    assert not old_events.exists() and not old_raw.exists()
    assert report.skipped_existing == 1


def test_migrate_deletes_raw_squads_even_if_a_match_fails(tmp_path: Path):
    squads = tmp_path / "raw" / "squads"
    squads.mkdir(parents=True)
    (squads / "players_2025.json").write_text("{}", encoding="utf-8")
    (squads / "club").mkdir()
    report = migrate_data_root(tmp_path)
    assert not squads.exists()
    assert report.moved == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_migrate_layout.py -v`
Expected: FAIL con `ImportError`.

- [ ] **Step 3: Write minimal implementation**

Recorrer `data_root / "events" / "liga-profesional-argentina-*" / equipo / rival / YYYY-MM-DD / *.events.json`. El matchevent hermano es la misma ruta relativa bajo `raw/` con sufijo `.matchevent.json`. No recorrer `raw/squads` como si fueran partidos. Al terminar el recorrido, borrar `data_root / "raw" / "squads"` con `shutil.rmtree` si existe.

Si el destino de `placement_from_match_info` ya existe y su JSON tiene `coverage == "complete"`, no reescribirlo, borrar el par viejo, sumar `skipped_existing`. Si no, construir el delivery con `build_delivery_document` desde el matchevent, escribir el destino, y solo entonces borrar el par viejo. Si falta el matchevent o `placement_from_match_info` lanza, append a `failed` y no borrar. Actualizar `catalog.sqlite` cuando exista: `events_path` del `source_match_id` y de la perspectiva `(team, rival)` pasa a la ruta nueva relativa; `raw_path` queda `NULL`.

El comando:

```python
@scrape_app.command("migrate")
def migrate(ctx: typer.Context) -> None:
    report = migrate_data_root(settings.data_dir)
    typer.echo(f"moved={report.moved} skipped={report.skipped_existing} failed={len(report.failed)}")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_migrate_layout.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/scraping/store/migrate_layout.py src/lpf/cli/scraping.py tests/unit/test_migrate_layout.py
git commit -m "Migrate stored matches into the year and matchday tree."
```

No correr `lpf scrape migrate` sobre `data/` en esta tarea.

---

### Task 9b: No escribir raw/squads

**Files:**
- Modify: `src/lpf/scraping/store/players_layout.py`
- Modify: `src/lpf/scraping/capture/birthdays.py`
- Modify: `src/lpf/scraping/capture/crests.py`
- Test: `tests/unit/test_players_layout.py` (crear si no existe)

**Interfaces:**
- Consumes: `players_file` de `lpf.core.paths`
- Produces: `persist_squads_year` escribe solo `players/players_{año}.json`. `persist_birthdays_year` sigue enriqueciendo ese archivo. `persist_club_squad_raw` se elimina. `load_local_squads` lee solo `players_file`.

- [ ] **Step 1: Write the failing test**

```python
import json
from pathlib import Path

from lpf.scraping.store.players_layout import persist_squads_year


def test_persist_squads_does_not_write_raw(tmp_path: Path):
    payload = {"squad": [{"contestantId": "abc", "person": [{"id": "1", "type": "player"}]}]}
    status = persist_squads_year(tmp_path, 2025, payload)
    assert status == "written"
    assert (tmp_path / "players" / "players_2025.json").is_file()
    assert not (tmp_path / "raw").exists()
```

Si `_require_squads` exige más campos, usar un payload que los tests de squads ya aceptan en `tests/unit`. El assert que importa es que `raw/` no se crea.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/unit/test_players_layout.py::test_persist_squads_does_not_write_raw -v`
Expected: FAIL porque `persist_squads_year` escribe `raw/squads/players_2025.json`.

- [ ] **Step 3: Write minimal implementation**

En `persist_squads_year`, borrar el bloque que calcula `raw_path` y llama `_atomic_write_text` sobre `raw/squads/players_{year}.json`. Dejar la escritura de `players_file`.

Borrar `persist_club_squad_raw`. En `birthdays.py`, borrar la llamada y el import. Las fechas siguen yendo a `players/players_{año}.json` por `persist_birthdays_year`.

En `load_local_squads`, dejar una sola ruta:

```python
def load_local_squads(data_root: Path, year: int) -> dict[str, Any] | None:
    path = players_file(data_root, year)
    if not path.is_file():
        return None
    try:
        return parse_squads_payload(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/unit/test_players_layout.py tests/unit/test_birthdays_capture.py tests/unit/test_migrate_layout.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/lpf/scraping/store/players_layout.py src/lpf/scraping/capture/birthdays.py src/lpf/scraping/capture/crests.py tests/unit/test_players_layout.py
git commit -m "Stop writing a second copy of squads under raw."
```

---

### Task 10: Documentación

**Files:**
- Modify: `docs/storage-layout.md`
- Modify: `docs/cli.md`

**Interfaces:**
- Consumes: las rutas y flags de las tareas anteriores
- Produces: la documentación describe el árbol nuevo, la ausencia del matchevent de partido, y los flags `--anio` / `--torneo apertura|clausura`.

- [ ] **Step 1: Write the failing test**

No hay test de docs. El chequeo es este paso de lectura: `docs/storage-layout.md` todavía muestra `events/{torneo}/{equipo}/{rival}/{fecha}/{match_id}.events.json` y `docs/cli.md` muestra `--torneo liga-profesional-argentina-2026` y `--fecha 2026-04-10`.

- [ ] **Step 2: Update the docs**

En `docs/storage-layout.md`, reemplazar el patrón canónico por:

```text
events/{año}/{torneo}/{equipo}/{rival}/{jornada}/{match_id}.events.json
```

Sacar la fila del matchevent por partido y la de `raw/squads/`. El plantel queda documentado solo en `players/players_{año}.json`. Decir que analítica no lee el árbol `liga-profesional-argentina-{año}`.

En `docs/cli.md`, reemplazar la tabla de selectores: `--anio` es el año, `--torneo` es `apertura` o `clausura` y exige `--anio`, `--fecha` es `fecha-05` u `octavos` / `cuartos` / `semifinal` / `final`. Actualizar los ejemplos de `shot-map`, `pass-map`, `pass-network` y `pass-heatmap` a `--anio 2025 --torneo apertura --equipo rosario-central --rival river-plate`. Donde el ejemplo no necesita fecha porque el cruce de fase regular es único, omitir `--fecha`.

- [ ] **Step 3: Commit**

```bash
git add docs/storage-layout.md docs/cli.md
git commit -m "Document the year, tournament, and matchday selectors."
```

---

### Task 11: Suite y puerta de los 10 partidos

**Files:**
- Ningún archivo nuevo. Corre pytest y, si está verde, la captura en vivo.

**Interfaces:**
- Consumes: `lpf scrape events --match-url` de Task 5 y el loader de Task 6
- Produces: los 10 `.events.json` en las carpetas del spec, más la copia con los clubes invertidos. Cero `.matchevent.json` nuevos. Un analyze encuentra el cruce sin `--fecha`.

- [ ] **Step 1: Run the suite**

Run: `python -m pytest tests -q`
Expected: PASS. Si falla, no bajar los 10 partidos.

- [ ] **Step 2: Re-scrape the ten matches**

Leer `provenance.match_url` del `.events.json` viejo de cada id y bajarlo. El árbol viejo no se borra en este paso.

Ids y carpetas esperadas:

| Id | Carpeta |
|---|---|
| `1tkkqc5e0on0nsl1yiltzzmz8` | `events/2025/apertura/san-lorenzo/deportivo-riestra/fecha-14/` |
| `3l0m678e98a8ts4szmqxtwopg` | `events/2025/clausura/san-lorenzo/deportivo-riestra/fecha-14/` |
| `38asd6qkymrl48k9bscte5444` | `events/2025/apertura/san-lorenzo/tigre/octavos/` |
| `cwjm90bsgj1u34u12pcgqjwno` | `events/2025/clausura/barracas-central/gimnasia-la-plata/cuartos/` |
| `8g7n5p912po4xx7tpyko4ig44` | `events/2025/apertura/san-lorenzo/platense/semifinal/` |
| `19dgxfj1l7x2tl64zf0grf5sk` | `events/2025/clausura/estudiantes/racing-club/final/` |
| `i7ar1dkhvcwpxmkyks65ib6c` | `events/2026/apertura/san-lorenzo/deportivo-riestra/fecha-12/` |
| `2655sdqcgg45aeeyv8dp7alg4` | `events/2026/clausura/san-lorenzo/deportivo-riestra/fecha-12/` |
| `bj2mtv5f0b2h14qflx6xdruvo` | `events/2026/apertura/san-lorenzo/river-plate/octavos/` |
| `bp0ccrxqxu5redr643xbsa9ec` | `events/2026/apertura/belgrano/river-plate/final/` |

```bash
python - <<'PY'
import json
from pathlib import Path
ids = ["1tkkqc5e0on0nsl1yiltzzmz8","3l0m678e98a8ts4szmqxtwopg","38asd6qkymrl48k9bscte5444","cwjm90bsgj1u34u12pcgqjwno","8g7n5p912po4xx7tpyko4ig44","19dgxfj1l7x2tl64zf0grf5sk","i7ar1dkhvcwpxmkyks65ib6c","2655sdqcgg45aeeyv8dp7alg4","bj2mtv5f0b2h14qflx6xdruvo","bp0ccrxqxu5redr643xbsa9ec"]
for path in Path("data/events").rglob("*.events.json"):
    if path.name.removesuffix(".events.json") in ids and "liga-profesional" in path.parts:
        doc = json.loads(path.read_text(encoding="utf-8"))
        print(doc["provenance"]["match_url"])
PY
```

Correr `lpf scrape events --match-url <url>` una vez por URL impresa.

- [ ] **Step 3: Check folders, the mirror, and one analyze**

Para cada carpeta de la tabla, el `{id}.events.json` existe, y también existe con `equipo` y `rival` invertidos. `find data/raw -name '*.matchevent.json' -newer <marca anterior a este paso>` no lista archivos nuevos. Comando:

```bash
lpf analyze pass-network --anio 2025 --torneo apertura --equipo san-lorenzo --rival deportivo-riestra
```

Expected: termina en 0 y no pide `--fecha`. Si una carpeta no coincide, parar. No correr `lpf scrape migrate`.

- [ ] **Step 4: Migrate only after the ten match**

```bash
lpf scrape migrate
```

Expected: `failed=0`. Los `.events.json` bajo `events/liga-profesional-argentina-2025/` y `events/liga-profesional-argentina-2026/` ya no están. Los `.matchevent.json` de partidos ya no están. `data/raw/squads/` tampoco. Un archivo de los 10 que ya estaba `complete` no fue reescrito (`skipped` mayor a 0).

- [ ] **Step 5: Commit**

Esta tarea no cambia código si el paso 1 ya estaba verde. No hay commit de datos: `data/` está en `.gitignore`.
