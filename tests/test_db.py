from pathlib import Path

from mplay.db import Database
from mplay.models import DownloadJob, QueueItem, Track


def test_db_creation_and_basic_operations(tmp_path: Path) -> None:
    db = Database(tmp_path / "mplay.db")

    track = db.upsert_track(Track(title="A", source_url="https://example.test/a"))
    assert db.get_track(track.id) is not None
    assert db.find_track_by_url("https://example.test/a") is not None

    db.replace_queue([QueueItem(url="one", title="One"), QueueItem(url="two", title="Two")])
    assert [item.title for item in db.load_queue()] == ["One", "Two"]

    job = db.create_download(DownloadJob(url="https://example.test/a"))
    db.update_download(job.id, status="done", progress=100.0)
    assert db.downloads()[0]["status"] == "done"

    db.add_history(track_id=track.id, url=track.source_url, title=track.title)
    assert db.history()[0]["title"] == "A"

    db.close()

