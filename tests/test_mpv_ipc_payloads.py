from mplay.mpv_ipc import mpv_command


def test_mpv_command_payload() -> None:
    assert mpv_command("set_property", "pause", True) == {
        "command": ["set_property", "pause", True]
    }

