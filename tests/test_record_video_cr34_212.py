"""CodeRabbit, PR #34 (2.1.2): a killed recording's recovery never deletes the only frame list of a saved video, never
writes a frame list it can't match to the video, and a recording killed on a still screen keeps its take."""
import json
import struct
from pathlib import Path

from test_record_video_212 import DEAD_PID, fake_part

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
