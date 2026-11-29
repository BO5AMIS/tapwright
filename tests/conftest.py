"""Shared test setup."""
import pytest

from tapwright import repair


@pytest.fixture(autouse=True)
def no_signing_warning(monkeypatch):
    """The expiry warning reads the real ~/.tapwright; keep it out of every answer a test checks.
    Tests of the warning itself set their own."""
    monkeypatch.setattr(repair, "expiry_warning", lambda now=None: None)


@pytest.fixture(autouse=True)
def _no_ocr_extra(monkeypatch):
    """Tests behave the same whether or not the optional OCR extra is installed here: off unless a test fakes a reader."""
    from tapwright import ocr
    monkeypatch.setattr(ocr, "installed", lambda: False)


@pytest.fixture(autouse=True)
def _runner_build_current(monkeypatch):
    """The runner build is read from the real ~/.tapwright; tests see the installed build as the wanted one unless
    they say otherwise."""
    monkeypatch.setattr(repair, "builds", lambda: {"installed_build": "current", "wanted_build": "current"})


@pytest.fixture(autouse=True)
def _no_real_browser(monkeypatch):
    """No test opens a real browser tab. One test once called `viewer` without faking the browser, and every run of
    the suite opened http://127.0.0.1:8417/?token=SECRET on the owner's screen (two dozen tabs, 2026-11-12). A test
    that wants the browser fakes webbrowser.open itself, after this."""
    import webbrowser

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to open a real browser tab; fake webbrowser.open in it")
    monkeypatch.setattr(webbrowser, "open", refuse)
    monkeypatch.setattr(webbrowser, "open_new", refuse)
    monkeypatch.setattr(webbrowser, "open_new_tab", refuse)


@pytest.fixture(autouse=True)
def _network_marker_in_tmp(monkeypatch, tmp_path):
    """The daemon notes a `network` condition on disk, so a crashed daemon's is cleared at the next start: never the
    owner's real ~/.tapwright in a test."""
    from tapwright import store
    monkeypatch.setattr(store, "NETWORK_FILE", tmp_path / "network-marker" / "network.json")


@pytest.fixture(autouse=True)
def _phone_state_in_tmp(monkeypatch, tmp_path):
    """The phone's saved setup (udid, runner id, pairing port) is never the owner's real ~/.tapwright/state.json in a
    test. On 2026-11-18 that file was found overwritten with fake values ("iPhone 1337", a com.example runner, a 0000
    udid), and the daemon could no longer reach the phone until `setup --force` was run again."""
    from tapwright import store
    monkeypatch.setattr(store, "STATE", tmp_path / "phone-state.json")


@pytest.fixture(autouse=True)
def _no_journey_left_running():
    """`journey.running` is the module's registry of running journeys, held weakly: a daemon from an earlier test that
    isn't collected yet can still have one for agent "a", and a test that starts with "no journey running" fails now
    and then, depending on what ran before it."""
    from tapwright import journey
    journey.running.clear()
    yield
    journey.running.clear()


@pytest.fixture(autouse=True)
def _unlock_record_in_tmp(monkeypatch, tmp_path):
    """The passcode unlock's record of attempts (unlock.py) and the notification trigger's key (schedules.py) live in the
    real ~/.tapwright: never in a test."""
    from tapwright import schedules, unlock
    monkeypatch.setattr(unlock, "STATE_FILE", tmp_path / "unlock-record" / "unlock-state.json")
    monkeypatch.setattr(schedules, "TRIGGER_KEY_FILE", tmp_path / "trigger-key" / "notification-trigger.key")


@pytest.fixture(autouse=True)
def _otp_marks_in_tmp(monkeypatch, tmp_path):
    """A handed-over code's mark (otp.Codes, Codex PR #12 cycle 1 M4) is written to disk: never the owner's real
    ~/.tapwright in a test. One folder per test, shared by every daemon the test makes (a restart keeps it)."""
    from tapwright import otp
    monkeypatch.setattr(otp, "USED_DIR", tmp_path / "otp-used")


@pytest.fixture(autouse=True)
def _tool_home_in_tmp(monkeypatch, tmp_path):
    """(1.9.0) What the tool keeps under its home at call time (maps, routes that save themselves, reports, bugs) goes to
    a folder of the test's own, never the owner's real ~/.tapwright: a daemon test that opens an app and taps its way
    somewhere now saves a route there by itself (AGENT-TOOLS 1.17 §30)."""
    from tapwright import store
    monkeypatch.setattr(store, "HOME", tmp_path / "tapwright-home")


@pytest.fixture(autouse=True)
def _no_reuse_pause(monkeypatch):
    """(1.10.0) A running runner's /status is asked a few times before it is replaced (device.REUSE_ASKS); the pause
    between asks is a real second on the phone and none in a test."""
    from tapwright import device
    monkeypatch.setattr(device, "REUSE_GAP", 0.0)


@pytest.fixture
def paced(monkeypatch):
    """(2.1.0 round PF2d) Each agent call comes daemon.OWN_AGE seconds (6) after the one before, as far as the top's proof
    by sightings goes (Daemon._own_skew stands for the time): files whose subject is something else (typing, toggles, back,
    the o refs) take a top line seen by one call as proven by the next, as before the age rule. The age rule's own tests
    (test_veil_210d.py) don't use it."""
    from tapwright import daemon as daemon_module
    real = daemon_module.Daemon.run_tool

    async def run_tool(self, *args, **kwargs):
        if daemon_module._CALLER.get() is None:  # (an agent's own call: a run's steps are not paced)
            self._own_skew += daemon_module.OWN_AGE
        return await real(self, *args, **kwargs)
    monkeypatch.setattr(daemon_module.Daemon, "run_tool", run_tool)
