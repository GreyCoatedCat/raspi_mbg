import argparse
import io

from nutriscan.core.hold import (
    ACTION_CLOSE,
    ACTION_REPEAT,
    NON_TTY_NOTICE,
    add_hold_arguments,
    format_summary_banner,
    gui_display_available,
    is_interactive_tty,
    read_single_key,
    run_with_hold,
    wait_for_close,
)


class _FakeTty(io.StringIO):
    def __init__(self, data: str = "", tty: bool = True):
        super().__init__(data)
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


def test_gui_display_available_detects_x11_and_wayland():
    assert gui_display_available({"DISPLAY": ":0"}) is True
    assert gui_display_available({"WAYLAND_DISPLAY": "wayland-0"}) is True
    assert gui_display_available({"TERM": "xterm"}) is False
    assert gui_display_available({"DISPLAY": ""}) is False


def test_is_interactive_tty_requires_both_streams():
    assert is_interactive_tty(_FakeTty(tty=True), _FakeTty(tty=True)) is True
    assert is_interactive_tty(_FakeTty(tty=False), _FakeTty(tty=True)) is False
    assert is_interactive_tty(_FakeTty(tty=True), _FakeTty(tty=False)) is False


def test_is_interactive_tty_survives_broken_stream():
    class Broken:
        def isatty(self):
            raise OSError("detached stream")

    assert is_interactive_tty(Broken(), _FakeTty(tty=True)) is False


def test_read_single_key_falls_back_to_line_input_without_termios():
    # StringIO has no real file descriptor, so the termios path must degrade gracefully.
    assert read_single_key(io.StringIO("r\n")) == "r"


def test_wait_for_close_returns_close_on_enter_and_q():
    for key in ("", "\r", "\n", "q", "Q", "\x1b"):
        action = wait_for_close(output_fn=lambda _m: None, read_key_fn=lambda k=key: k)
        assert action == ACTION_CLOSE, f"key {key!r} harus menutup hasil"


def test_wait_for_close_returns_repeat_on_r():
    for key in ("r", "R"):
        action = wait_for_close(output_fn=lambda _m: None, read_key_fn=lambda k=key: k)
        assert action == ACTION_REPEAT, f"key {key!r} harus mengulangi pengecekan"


def test_wait_for_close_ignores_unrelated_keys_until_a_valid_one():
    keys = iter(["x", "7", " ", "q"])
    messages: list[str] = []

    action = wait_for_close(output_fn=messages.append, read_key_fn=lambda: next(keys))

    assert action == ACTION_CLOSE
    # Prompt is printed exactly once, not re-spammed per ignored keypress.
    assert len(messages) == 1


def test_run_with_hold_waits_then_preserves_exit_code():
    waited: list[bool] = []

    code = run_with_hold(
        lambda: 1,
        hold=True,
        output_fn=lambda _m: None,
        wait_fn=lambda: (waited.append(True), ACTION_CLOSE)[1],
        interactive_fn=lambda: True,
    )

    assert code == 1
    assert waited == [True]


def test_run_with_hold_repeats_check_until_closed():
    runs: list[int] = []
    actions = iter([ACTION_REPEAT, ACTION_REPEAT, ACTION_CLOSE])

    def check():
        runs.append(len(runs))
        return 0

    code = run_with_hold(
        check,
        hold=True,
        output_fn=lambda _m: None,
        wait_fn=lambda: next(actions),
        interactive_fn=lambda: True,
    )

    assert code == 0
    assert len(runs) == 3


def test_run_with_hold_skips_waiting_when_disabled():
    def boom() -> str:
        raise AssertionError("wait_fn must not be called when hold=False")

    assert (
        run_with_hold(lambda: 0, hold=False, output_fn=lambda _m: None, wait_fn=boom)
        == 0
    )


def test_run_with_hold_skips_waiting_without_a_tty():
    messages: list[str] = []

    def boom() -> str:
        raise AssertionError("wait_fn must not be called when stdout is piped")

    code = run_with_hold(
        lambda: 3,
        hold=True,
        output_fn=messages.append,
        wait_fn=boom,
        interactive_fn=lambda: False,
    )

    assert code == 3
    assert any(NON_TTY_NOTICE in msg for msg in messages)


def test_run_with_hold_treats_ctrl_c_as_close():
    def interrupted() -> str:
        raise KeyboardInterrupt

    code = run_with_hold(
        lambda: 0,
        hold=True,
        output_fn=lambda _m: None,
        wait_fn=interrupted,
        interactive_fn=lambda: True,
    )

    assert code == 0


def test_add_hold_arguments_defaults_to_holding():
    parser = add_hold_arguments(argparse.ArgumentParser())

    assert parser.parse_args([]).hold is True
    assert parser.parse_args(["--hold"]).hold is True
    assert parser.parse_args(["--no-hold"]).hold is False


def test_format_summary_banner_lists_tallies_and_verdict():
    banner = format_summary_banner("RINGKASAN", {"OK": 12, "MISS": 3}, "BELUM SIAP PRODUKSI")

    assert "12 OK / 3 MISS" in banner
    assert "BELUM SIAP PRODUKSI" in banner


def test_running_x_displays_reads_the_socket_directory(tmp_path):
    from nutriscan.core.hold import running_x_displays

    (tmp_path / "X0").touch()
    (tmp_path / "X1").touch()
    (tmp_path / "bukan-soket").touch()

    assert running_x_displays(str(tmp_path)) == [":0", ":1"]


def test_running_x_displays_handles_a_missing_directory():
    from nutriscan.core.hold import running_x_displays

    assert running_x_displays("/tidak/ada/direktori/ini") == []


def test_display_hint_names_the_running_display(monkeypatch):
    # Kasus nyata: desktop VNC berjalan, tapi shell SSH tidak menyetel DISPLAY.
    import nutriscan.core.hold as hold_mod

    monkeypatch.setattr(hold_mod, "running_x_displays", lambda *a, **k: [":0"])
    hint = hold_mod.display_hint()

    assert "DISPLAY=:0" in hint


def test_display_hint_explains_how_to_start_a_desktop(monkeypatch):
    import nutriscan.core.hold as hold_mod

    monkeypatch.setattr(hold_mod, "running_x_displays", lambda *a, **k: [])
    hint = hold_mod.display_hint()

    assert "startx" in hint
    assert "fb1" in hint
