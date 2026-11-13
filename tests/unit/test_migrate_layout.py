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
