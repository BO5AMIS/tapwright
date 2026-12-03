"""2.1.2 round 2: a recorder that is stopped any way leaves what it recorded. A killed run's video is a fragmented MP4
(moov up front, a moof+mdat about every second), its frames file is valid JSON after every frame, a stop by SIGTERM (or
SIGBREAK, SIGHUP, the console closing) finishes the file as Ctrl+C does, the start says how to stop it cleanly, and a
killed run's `.part` files are saved as NAME.recovered.mp4 at the next start (or with --recover)."""
import io
import json
import os
import queue
import signal
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from tapwright import cli, recordvideo, video
from tapwright.recordvideo import StreamParser

needs_av = pytest.mark.skipif(not video.available(), reason="PyAV is not installed")
ROOT = Path(recordvideo.__file__).resolve().parents[1]
DEAD_PID = 99_999_999  # no process has this id


def jpeg(i: int, size=(64, 96)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, ((i * 37) % 256, (i * 91) % 256, (i * 13) % 256)).save(out, "JPEG")
    return out.getvalue()


def boxes(data: bytes) -> list[tuple[str, int, bool]]:
    """The file's top-level boxes: (type, size, whole)."""
    out, off = [], 0
    while off + 8 <= len(data):
        size, kind = struct.unpack(">I4s", data[off:off + 8])
        if size == 1:
            size = struct.unpack(">Q", data[off + 8:off + 16])[0]
        elif size == 0:
            size = len(data) - off
        whole = size >= 8 and off + size <= len(data)
        out.append((kind.decode("latin-1"), size, whole))
        if not whole:
            break
        off += size
    return out


def assert_fragmented(data: bytes, at_least: int) -> int:
    """ftyp, moov, then whole moof+mdat pairs; returns how many fragments."""
    found = boxes(data)
    kinds = [k for k, _, _ in found]
    assert kinds[:2] == ["ftyp", "moov"], kinds[:6]
    assert all(whole for _, _, whole in found), found[-3:]
    frags = [i for i, k in enumerate(kinds) if k == "moof"]
    assert len(frags) >= at_least, kinds
    assert all(kinds[i + 1] == "mdat" for i in frags), kinds
    return len(frags)


def decoded_times(path: Path) -> list[int]:
    import av
    with av.open(str(path)) as c:
        return [int(f.pts * f.time_base * 1000) for f in c.decode(c.streams.video[0])]


def run_and_kill(script: str, tmp_path: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    env.pop("TAPWRIGHT_TRACE", None)
    return subprocess.run([sys.executable, "-c", script], cwd=str(tmp_path), env=env, capture_output=True, text=True,
                          timeout=120)


KILLED_WRITER = r"""
import io, os, sys
from pathlib import Path
from PIL import Image
from tapwright import recordvideo
w = recordvideo.Mp4Writer(Path("take.mp4"))
for i in range(60):
    out = io.BytesIO()
    Image.new("RGB", (64, 96), ((i * 37) % 256, (i * 91) % 256, (i * 13) % 256)).save(out, "JPEG")
    assert w.write(out.getvalue(), i * 100)
print(w.part.name, flush=True)
os._exit(9)  # killed: no close, no trailer, no rename
"""


@needs_av
def test_a_killed_writer_leaves_a_playable_fragmented_mp4(tmp_path):
    """Fails on 73db0be: the .part was ftyp + an mdat of H.264 with no moov (unplayable)."""
    done = run_and_kill(KILLED_WRITER, tmp_path)
    assert done.returncode == 9, done.stderr
    part = tmp_path / done.stdout.strip()
    data = part.read_bytes()
    assert_fragmented(data, at_least=3)
    times = decoded_times(part)
    assert times == sorted(times) and times[0] == 0
    assert times[-1] >= 5900 - 1100  # all but the fragment that was still open (about a second)


def test_the_frames_file_is_valid_json_after_every_frame(tmp_path):
    """Fails on 73db0be: the frames .part was buffered and its list never closed until the end."""
    side = recordvideo.Sidecar(tmp_path / "take.frames.json", "take.mp4", 1_700_000_000_000)
    try:
        assert json.loads(side.part.read_bytes())["frames"] == []
        for i in range(3):
            side.add({"seq": i, "captured_ms": 1_700_000_000_000 + i, "captured_at": "x", "video_ms": i})
            seen = json.loads(side.part.read_bytes())  # what a kill right now would leave
            assert [f["seq"] for f in seen["frames"]] == list(range(i + 1)) and seen["video"] == "take.mp4"
    finally:
        side.close(1_700_000_000_010, 10, (64, 96))
    final = json.loads(side.part.read_bytes())
    assert final["frame_count"] == 3 and final["duration_ms"] == 10 and final["width"] == 64


def test_a_frames_part_of_an_older_run_cut_anywhere_is_read():
    """The old .part form (2.1.1 and before): the head, then frames, cut mid-line by the kill."""
    head = json.dumps({"format": 1, "video": "take.mp4", "started_ms": 5}, indent=1)[:-2] + ',\n "frames": ['
    frames = [{"seq": i, "captured_ms": 10 + i, "captured_at": "x", "video_ms": i * 100} for i in range(4)]
    text = head + ",".join("\n  " + json.dumps(f) for f in frames)
    for cut in (len(text), len(text) - 7):
        got = recordvideo.read_frames(text[:cut])
        assert got["video"] == "take.mp4" and got["started_ms"] == 5
        assert [f["seq"] for f in got["frames"]] == ([0, 1, 2, 3] if cut == len(text) else [0, 1, 2])
    finished = json.dumps({"format": 1, "video": "a.mp4", "frames": frames, "frame_count": 4})
    assert recordvideo.read_frames(finished)["frame_count"] == 4  # a finished file reads as it is


KILLED_RUN = r"""
import io, os, queue, sys
from pathlib import Path
from PIL import Image
from tapwright import recordvideo, video
from tapwright.recordvideo import Part

class Source:
    def __init__(self):
        self.items, self.dropped = queue.Queue(), 0
        for i in range(60):
            out = io.BytesIO()
            Image.new("RGB", (64, 96), ((i * 37) % 256, 9, 9)).save(out, "JPEG")
            self.items.put(Part(out.getvalue(), i, 1_700_000_000_000 + i * 100, "screen"))
    def start(self): pass
    def close(self): pass

class Dies(recordvideo.Mp4Writer):
    def write(self, jpeg, video_ms):
        if video_ms >= 5_000:
            os._exit(127)  # the shell that ran it ended
        return super().write(jpeg, video_ms)

recordvideo.run("take.mp4", connect_fn=Source, writer_factory=Dies, clock=lambda: 1_700_000_000_000,
                mono=lambda: 0.0)
"""


class OneShot:
    """A source with a few pictures and an end."""

    def __init__(self, n: int = 2, t0: int = 1_800_000_000_000) -> None:
        self.items: queue.Queue = queue.Queue()
        for p in StreamParser().feed(b"--frame\r\n" + b"".join(
                (f"Content-Length: {len(jpeg(i))}\r\nX-Seq: {i}\r\nX-Captured-At: {t0 + i * 100}\r\n"
                 f"X-Coverage: screen\r\n\r\n").encode() + jpeg(i) + b"\r\n--frame\r\n" for i in range(n))):
            self.items.put(p)
        self.items.put(None)
        self.dropped = 0

    def start(self) -> None:
        pass

    def close(self) -> None:
        pass


@needs_av
def test_a_killed_run_is_saved_as_recovered_at_the_next_start(tmp_path, capsys):
    """Fails on 73db0be: the killed run left take.mp4 and take.frames.json empty and its .part files; the next run with
    the same --out refused (`already exists`), and nothing turned the .part into a video."""
    done = run_and_kill(KILLED_RUN, tmp_path)
    assert done.returncode == 127, done.stderr
    out = tmp_path / "take.mp4"
    assert out.exists() and out.stat().st_size == 0 and len(list(tmp_path.glob("*.part"))) == 2
    code = recordvideo.run(str(out), connect_fn=OneShot, clock=lambda: 1_800_000_000_000, mono=lambda: 0.0)
    err = capsys.readouterr().err
    assert code == 0, err
    saved = tmp_path / "take.recovered.mp4"
    assert str(saved) in err
    assert_fragmented(saved.read_bytes(), at_least=3)
    times = decoded_times(saved)
    assert times[0] == 0 and times[-1] >= 4900 - 1100
    side = json.loads((tmp_path / "take.recovered.frames.json").read_text("utf-8"))
    assert side["recovered"] is True and side["video"] == "take.recovered.mp4"
    assert side["frame_count"] == len(side["frames"]) >= len(times)
    assert [f["video_ms"] for f in side["frames"]][:len(times)] == times  # the list matches the video it goes with
    assert all(f["video_ms"] <= times[-1] for f in side["frames"])
    assert not list(tmp_path.glob("*.part"))
    assert len(decoded_times(out)) == 2  # and the new take is recorded as asked
    assert json.loads(recordvideo.sidecar_path(out).read_text("utf-8"))["frame_count"] == 2


def fake_part(tmp_path: Path, pid: int, data: bytes) -> tuple[Path, Path]:
    video_part = tmp_path / f"take.mp4.{pid}-abc123.part"
    frames_part = tmp_path / f"take.frames.json.{pid}-def456.part"
    video_part.write_bytes(data)
    frames_part.write_text(json.dumps({"format": 1, "video": "take.mp4", "started_ms": 1}, indent=1)[:-2]
                           + ',\n "frames": [\n  {"seq": 1, "captured_ms": 2, "captured_at": "x", "video_ms": 0}',
                           "utf-8")
    (tmp_path / "take.mp4").write_bytes(b"")
    (tmp_path / "take.frames.json").write_bytes(b"")
    return video_part, frames_part


def test_an_older_runs_part_without_an_index_is_left_and_said(tmp_path, capsys):
    """A .part from before 2.1.2 (ftyp + mdat, no moov) can't be rebuilt here: it is left as it is, and said."""
    data = struct.pack(">I4s", 16, b"ftyp") + b"isom\0\0\2\0" + struct.pack(">I4s", 24, b"mdat") + b"\0" * 16
    video_part, frames_part = fake_part(tmp_path, DEAD_PID, data)
    code = recordvideo.run(str(tmp_path / "take.mp4"), recover=True)
    err = capsys.readouterr().err
    assert code == 1 and video_part.exists() and frames_part.exists() and str(video_part) in err
    assert "no index" in err and not (tmp_path / "take.recovered.mp4").exists()


def test_a_live_runs_part_is_never_touched(tmp_path, capsys):
    video_part, frames_part = fake_part(tmp_path, os.getpid(), b"")
    assert recordvideo.run(str(tmp_path / "take.mp4"), recover=True) == 1
    assert video_part.exists() and frames_part.exists() and (tmp_path / "take.mp4").exists()
    assert "nothing to recover" in capsys.readouterr().err


def test_recover_is_an_option_of_the_command(monkeypatch):
    seen = {}
    monkeypatch.setattr(recordvideo, "run", lambda out, seconds, fps, recover=False: seen.update(out=out, r=recover) or 0)
    monkeypatch.setattr("sys.argv", ["tapwright", "record-video", "--out", "take.mp4", "--recover"])
    assert cli.main() == 0 and seen == {"out": "take.mp4", "r": True}


# ---- stopping cleanly ----
class Endless:
    def __init__(self) -> None:
        self.items: queue.Queue = queue.Queue()
        for p in OneShot(2).items.queue:
            if p is not None:
                self.items.put(p)
        self.dropped, self.closed = 0, False

    def start(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


class SignalWriter:
    size = (64, 96)

    def __init__(self, sig: int) -> None:
        self.sig, self.n, self.committed, self.abandoned = sig, 0, False, False

    def write(self, data: bytes, video_ms: int) -> bool:
        self.n += 1
        if self.n == 2:
            signal.raise_signal(self.sig)
        return True

    def close(self, end_ms: int) -> None:
        pass

    def commit(self) -> None:
        self.committed = True

    def abandon(self) -> None:
        self.abandoned = True


STOP_SIGNALS = [s for s in ("SIGTERM", "SIGBREAK", "SIGHUP") if hasattr(signal, s)]


@pytest.mark.parametrize("name", STOP_SIGNALS)
def test_a_stop_signal_finishes_the_file_as_ctrl_c_does(name, tmp_path, monkeypatch, capsys):
    """Fails on 73db0be: only SIGINT asked the loop to stop; SIGTERM (an agent's shell ending it) killed the process
    and left the .part files. (Here the test's own handler stands in for that death, and --seconds ends the run.)"""
    monkeypatch.setattr(video, "available", lambda: True)
    sig = getattr(signal, name)
    died: list[int] = []
    before = signal.signal(sig, lambda *_: died.append(1))
    try:
        w = SignalWriter(sig)
        began = time.monotonic()
        code = recordvideo.run(str(tmp_path / "sig.mp4"), seconds=6, connect_fn=Endless, writer_factory=lambda p: w)
        assert code == 0 and w.committed and not died and time.monotonic() - began < 4
    finally:
        signal.signal(sig, before)


def test_the_console_closing_waits_for_the_file_to_be_finished():
    """Windows ends a process when its console-close handler returns: the handler asks the loop to stop and waits (up to
    the grace) until the file is finished. Ctrl+C and Ctrl+Break go on to the signal handlers."""
    stop, finished = threading.Event(), threading.Event()
    handler = recordvideo.close_handler(stop, finished, grace=5.0)
    assert handler(0) is False and handler(1) is False and not stop.is_set()  # CTRL_C, CTRL_BREAK
    answers: list[bool] = []
    t = threading.Thread(target=lambda: answers.append(handler(2)))  # CTRL_CLOSE
    t.start()
    assert stop.wait(2) and t.is_alive()
    finished.set()
    t.join(2)
    assert answers == [True]
    quick = recordvideo.close_handler(threading.Event(), threading.Event(), grace=0.05)
    assert quick(6) is True  # CTRL_SHUTDOWN: never waits past the grace


def test_the_start_says_how_to_stop_cleanly(tmp_path, monkeypatch, capsys):
    """Fails on 73db0be: only "Press Ctrl+C to stop" on stdout; nothing about a background shell's time limit."""
    monkeypatch.setattr(video, "available", lambda: True)
    w = SignalWriter(0)
    w.write = lambda data, video_ms: True
    assert recordvideo.run(str(tmp_path / "s.mp4"), connect_fn=lambda: OneShot(1), writer_factory=lambda p: w) == 0
    err = capsys.readouterr().err
    assert "Ctrl+C" in err and str(os.getpid()) in err
    # (round 3, review L4) SIGINT/SIGTERM only where they stop it cleanly: on Windows another program's ends it at once
    assert ("SIGTERM" in err) is (sys.platform != "win32") and ("Ctrl+Break" in err) is (sys.platform == "win32")
    assert "background" in err and "time limit" in err and "--recover" in err


def test_the_windows_start_note_offers_only_clean_stops():
    """Review L4: the Windows note said "send SIGINT or SIGTERM to process N", then that only Ctrl+Break stops it cleanly
    there (os.kill's SIGINT or SIGTERM from another program ends it at once)."""
    win = recordvideo.stop_words(4242, True, windows=True)
    assert "SIGINT" not in win and "SIGTERM" not in win and "taskkill" not in win
    assert "Ctrl+C" in win and "Ctrl+Break to its process group (process 4242" in win and "--seconds" in win
    other = recordvideo.stop_words(4242, False, windows=False)
    assert "send SIGINT or SIGTERM to process 4242" in other and "Ctrl+Break" not in other and "--seconds" not in other


# ---- (round 3, review L1) a run killed before its first fragment closed: nothing to keep ----

@pytest.mark.parametrize("data", [
    b"",  # (delay_moov: ffmpeg holds the ftyp back too until the first fragment closes)
    struct.pack(">I4s", 16, b"ftyp") + b"isom\0\0\2\0",
    struct.pack(">I4s", 16, b"ftyp") + b"isom\0\0\2\0" + struct.pack(">I4s", 900, b"moov") + b"\0" * 40,  # (cut)
], ids=["empty", "ftyp", "ftyp+cut moov"])
def test_a_part_with_nothing_written_yet_is_removed_and_recover_exits_0(tmp_path, capsys, data):
    """Fails on e25f8ac: a 0-byte or header-only .part was called a 2.1.1 file ("no index ... left as it is"), kept
    forever, and --recover exited 1."""
    video_part, frames_part = fake_part(tmp_path, DEAD_PID, data)
    assert recordvideo.mp4_fragments(video_part) == (0, 0)
    code = recordvideo.run(str(tmp_path / "take.mp4"), recover=True)
    err = capsys.readouterr().err
    assert code == 0, err
    assert "nothing to keep" in err and "2.1.1" not in err and "no index" not in err
    assert not video_part.exists() and not frames_part.exists()
    assert not (tmp_path / "take.mp4").exists() and not (tmp_path / "take.frames.json").exists()
    assert not (tmp_path / "take.recovered.mp4").exists()


KILLED_AT_ONCE = r"""
import io, os
from pathlib import Path
from PIL import Image
from tapwright import recordvideo
w = recordvideo.Mp4Writer(Path("take.mp4"))
for i in range(3):
    out = io.BytesIO()
    Image.new("RGB", (64, 96), (i * 60, 9, 9)).save(out, "JPEG")
    assert w.write(out.getvalue(), i * 100)
print(w.part.name, flush=True)
os._exit(9)
"""


@needs_av
def test_a_writer_killed_in_its_first_second_leaves_nothing_to_recover(tmp_path, capsys):
    """The review's proof, as a test: a writer killed after 3 frames at 100 ms leaves its .part with nothing to keep;
    --recover removes it and exits 0."""
    done = run_and_kill(KILLED_AT_ONCE, tmp_path)
    assert done.returncode == 9, done.stderr
    part = tmp_path / done.stdout.strip()
    assert part.exists() and recordvideo.mp4_fragments(part) == (0, 0), part.stat().st_size
    (tmp_path / "take.mp4").write_bytes(b"")
    assert recordvideo.run(str(tmp_path / "take.mp4"), recover=True) == 0, capsys.readouterr().err
    assert not part.exists() and not (tmp_path / "take.mp4").exists()
