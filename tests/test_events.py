from pathlib import Path

from voxlab.events import EventLog


def test_event_log_redacts_secrets_and_supports_cursor(tmp_path: Path) -> None:
    path = tmp_path / "events.db"
    events = EventLog(path)
    first = events.emit("tool", "git status", data={"api_key": "ne-pas-journaliser"})
    second = events.emit("message", "Terminé", data={"nested": {"token": "ne-pas-journaliser"}})
    assert first["data"]["api_key"] == "***"
    assert second["data"]["nested"]["token"] == "***"
    assert events.after(first["id"])[0]["id"] == second["id"]
    assert b"ne-pas-journaliser" not in path.read_bytes()
    events.close()
