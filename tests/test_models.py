from mplay.models import PlayerStatus, PlaybackState, QueueItem, Track


def test_track_defaults_are_serializable() -> None:
    track = Track(title="Song", source_url="https://example.test")
    data = track.to_dict()

    assert data["id"].startswith("trk_")
    assert data["title"] == "Song"
    assert data["liked"] == 0


def test_queue_defaults() -> None:
    item = QueueItem(url="file:///tmp/song.m4a")

    assert item.id.startswith("q_")
    assert item.status == "queued"


def test_player_status_serializes_state() -> None:
    status = PlayerStatus(state=PlaybackState.PAUSED)

    assert status.to_dict()["state"] == "paused"

