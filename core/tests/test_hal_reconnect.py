"""Body must survive unplugging and replugging the ESP32 USB cable (2026-12-12 voice crash)."""
import termios
import time

import pytest
import serial

from elonman import hal

PORT = "/dev/serial/by-id/fake-esp32"


class FakeSerial:
    instances = []
    fail_open = False

    def __init__(self, port, baud, timeout=1.0):
        if FakeSerial.fail_open:
            raise serial.SerialException(f"could not open port {port}: No such file or directory")
        self.port = port
        self.closed = False
        self.stale = False
        self.sent = []
        FakeSerial.instances.append(self)

    def _check(self):
        if self.closed or self.stale:
            raise termios.error(5, "Input/output error")

    def reset_input_buffer(self):
        self._check()

    def write(self, data):
        self._check()
        self.sent.append(data)

    def readline(self):
        self._check()
        return b'{"ok": true, "fw": "fake"}\n'

    def close(self):
        self.closed = True


class Clock:
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    FakeSerial.instances = []
    FakeSerial.fail_open = False
    c = Clock()
    monkeypatch.setattr(serial, "Serial", FakeSerial)
    monkeypatch.setattr(hal.time, "sleep", lambda s: None)
    monkeypatch.setattr(hal.time, "monotonic", c.monotonic)
    return c


def test_normal_commands_still_work(clock):
    body = hal.Body(PORT)
    assert body.face("listen")["ok"] is True
    assert body.look(1, 2)["ok"] is True
    assert body.ping()["ok"] is True


def test_disconnect_closes_stale_handle_and_does_not_crash(clock, capsys):
    body = hal.Body(PORT)
    stale = body.ser
    stale.stale = True  # cable unplugged, fd kept open
    assert body.face("listen")["ok"] is False  # voice calls this; must not raise
    assert body.ser is None
    assert stale.closed
    assert body.look(0, 0)["ok"] is False
    with pytest.raises(hal.BodyDisconnected):
        body.ping()
    assert "USB serial lost" in capsys.readouterr().out


def test_oserror_on_write_is_handled(clock):
    body = hal.Body(PORT)

    def boom(data):
        raise OSError(5, "Input/output error")

    body.ser.write = boom
    assert body.face("idle")["ok"] is False
    assert body.ser is None


def test_repeated_calls_while_disconnected_do_not_block_or_reopen(clock):
    body = hal.Body(PORT)
    body.ser.stale = True
    body.face("listen")
    FakeSerial.fail_open = True
    opened_before = len(FakeSerial.instances)
    t0 = time.perf_counter()
    for _ in range(50):
        assert body.face("listen")["ok"] is False
        assert body.look(0, 0)["ok"] is False
    assert time.perf_counter() - t0 < 0.5
    assert len(FakeSerial.instances) == opened_before  # inside the cooldown: no open attempt
    clock.now += hal.RECONNECT_COOLDOWN_S + 0.1
    assert body.face("idle")["ok"] is False  # tries once, fails, still no crash
    assert body.ser is None


def test_replug_reconnects_on_next_call_after_cooldown(clock, capsys):
    body = hal.Body(PORT)
    body.ser.stale = True
    body.face("listen")
    FakeSerial.fail_open = True
    clock.now += hal.RECONNECT_COOLDOWN_S + 0.1
    assert body.face("idle")["ok"] is False  # still unplugged
    FakeSerial.fail_open = False  # cable plugged back in
    assert body.face("idle")["ok"] is False  # cooldown not over yet
    clock.now += hal.RECONNECT_COOLDOWN_S + 0.1
    assert body.face("listen")["ok"] is True
    assert body.ser is not None and body.ser is not FakeSerial.instances[0]
    assert body.ping()["ok"] is True
    assert "reconnected" in capsys.readouterr().out


def test_missing_port_at_startup_does_not_stop_the_core(clock):
    FakeSerial.fail_open = True
    body = hal.Body(PORT)  # used to raise and kill the daemon
    assert body.ser is None
    assert body.face("idle")["ok"] is False
    FakeSerial.fail_open = False
    clock.now += hal.RECONNECT_COOLDOWN_S + 0.1
    assert body.face("idle")["ok"] is True


def test_voice_set_face_path_survives_disconnect(clock, monkeypatch, tmp_path):
    """Same call chain as the crash: core.set_face -> body.face."""
    from elonman.daemon import Core

    monkeypatch.setenv("ELONMAN_PORT", PORT)
    core = Core()
    core.body.ser.stale = True
    core.set_face("listen")  # must not raise
    core.look(0, 0)
