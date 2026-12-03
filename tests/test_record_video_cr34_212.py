"""CodeRabbit, PR #34 (2.1.2): a killed recording's recovery never deletes the only frame list of a saved video, never
writes a frame list it can't match to the video, and a recording killed on a still screen keeps its take."""
import json
import struct
from pathlib import Path

from test_record_video_212 import DEAD_PID, decoded_times, fake_part, needs_av, run_and_kill

from tapwright import recordvideo


def _frames_only(tmp_path: Path, frames: bool) -> Path:
    """A dead run's frames .part with no video .part beside it (the video was saved by an earlier recovery, or never
    written)."""
    _, frames_part = fake_part(tmp_path, DEAD_PID, b"")
    (tmp_path / f"take.mp4.{DEAD_PID}-abc123.part").unlink()
    if not frames:
        frames_part.write_text(json.dumps({"format": 1, "video": "take.mp4", "started_ms": 1}, indent=1)[:-2]
                               + ',\n "frames": [\n ]\n}\n', "utf-8")
    return frames_part


def test_a_frame_list_whose_video_is_gone_is_kept(tmp_path, capsys):
    """CodeRabbit 4788813323: a recovery that saved the video but couldn't write its frame list left the frames .part
    (and said so); the next recovery took that frames-only leftover for an empty run and deleted the only frame list."""
    frames_part = _frames_only(tmp_path, frames=True)
    code = recordvideo.run(str(tmp_path / "take.mp4"), recover=True)
    err = capsys.readouterr().err
    assert frames_part.exists(), err
    assert code == 1 and str(frames_part) in err and "left as it is" in err


def test_an_empty_frame_list_with_no_video_is_still_removed(tmp_path, capsys):
    """(as before) a run killed before its first picture leaves a frames .part with no frame and no video: removed."""
    frames_part = _frames_only(tmp_path, frames=False)
    code = recordvideo.run(str(tmp_path / "take.mp4"), recover=True)
    err = capsys.readouterr().err
    assert code == 0 and not frames_part.exists() and "nothing to keep" in err, err


def _one_fragment() -> bytes:
    def box(kind: bytes, body: bytes = b"\0" * 8) -> bytes:
        return struct.pack(">I4s", 8 + len(body), kind) + body
    return box(b"ftyp") + box(b"moov") + box(b"moof") + box(b"mdat")


def test_a_video_whose_length_cant_be_read_keeps_its_frame_list_as_it_was(tmp_path, capsys, monkeypatch):
    """CodeRabbit 4788813340: with the video's end unknown (no PyAV, or it couldn't be read) every frame was written
    into the recovered frame list, though the saved video was cut to its whole fragments."""
    monkeypatch.setattr(recordvideo, "_video_facts", lambda path: (None, None))
    video_part, frames_part = fake_part(tmp_path, DEAD_PID, _one_fragment())
    code = recordvideo.run(str(tmp_path / "take.mp4"), recover=True)
    err = capsys.readouterr().err
    saved = tmp_path / "take.recovered.mp4"
    assert code == 0 and saved.exists() and not video_part.exists(), err
    assert not recordvideo.sidecar_path(saved).exists()  # no list that may name frames the video doesn't hold
    assert frames_part.exists() and str(frames_part) in err and "length" in err


KILLED_STILL = r"""
import io, os
from pathlib import Path
from PIL import Image
from tapwright import recordvideo
from tapwright.recordvideo import Part, Recorder

w = recordvideo.Mp4Writer(Path("take.mp4"))
r = Recorder(w, start_ms=0)
for i in range(2):
    out = io.BytesIO()
    Image.new("RGB", (64, 96), (i * 120, 9, 9)).save(out, "JPEG")
    r.add(Part(out.getvalue(), i, i * 100, "screen"), i * 100)
for now in range(200, 3600, 100):  # the screen stands still: no picture comes, the loop ticks
    r.tick(now)
print(w.part.name, flush=True)
os._exit(9)
"""


@needs_av
def test_a_run_killed_on_a_still_screen_keeps_its_take(tmp_path):
    """CodeRabbit 4788813309 (review L3): the newest packet is held until the next one comes, and a fragment closes only
    when a later packet arrives, so a still screen wrote nothing more: a run killed 3.5 s after its last picture left a
    .part with nothing to keep. A still screen's picture is now encoded again about every second."""
    done = run_and_kill(KILLED_STILL, tmp_path)
    assert done.returncode == 9, done.stderr
    part = tmp_path / done.stdout.strip()
    found = recordvideo.mp4_fragments(part)
    assert found is not None and found[1] >= 1, (found, part.stat().st_size)
    times = decoded_times(part)
    assert times[:2] == [0, 100] and times == sorted(times)  # the screen's last picture is kept
    end, _ = recordvideo._video_facts(part)
    assert end is not None and end >= 3500 - 2100, (end, times)  # all but about the last two seconds of the stillness


class Repeats:
    """A writer that keeps what is written, and what is encoded again (`repeat`)."""
    size = (64, 96)

    def __init__(self) -> None:
        self.written: list[int] = []
        self.repeated: list[int] = []

    def write(self, data: bytes, video_ms: int) -> bool:
        self.written.append(video_ms)
        return True

    def repeat(self, video_ms: int) -> bool:
        self.repeated.append(video_ms)
        return True


def test_a_still_screens_picture_is_encoded_again_every_second_and_a_live_one_never():
    from tapwright.recordvideo import Part, Recorder

    w = Repeats()
    r = Recorder(w, start_ms=0)
    for t in range(0, 3000, 100):  # a live screen: a picture every 100 ms, ticks between
        r.add(Part(b"x", t, t, "screen"), t)
        r.tick(t + 50)
    assert w.repeated == [] and w.written == list(range(0, 3000, 100))  # (its times as they were)
    for now in range(3000, 6000, 100):
        r.tick(now)
    assert w.repeated == [3900, 4900, 5900]  # a second after the last picture, then each second
    r.add(Part(b"x", 99, 5850, "screen"), 6000)  # taken before the last repeat, come after it: placed after it
    assert w.written[-1] == 5901 and r.count == 31  # (an encoded-again picture is no frame of the list)
    r.finish(7000)
    assert r.video_end == 5902
