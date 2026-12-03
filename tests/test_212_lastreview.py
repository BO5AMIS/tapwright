"""Tapwright 2.1.2, the last review's H1: the still-screen repeat (5360a7b) never fires while frames wait behind a
slow encoder, so their times stay as they came."""
import io

from PIL import Image

from tapwright import recordvideo
from tapwright.recordvideo import Part, Recorder


class FakeWriter:
    def __init__(self):
        self.calls = []  # ("write"|"repeat", ms)

    def write(self, jpeg, ms):
        self.calls.append(("write", ms))
        return True

    def repeat(self, ms):
        self.calls.append(("repeat", ms))
        return True


def test_a_backlog_of_more_than_a_second_keeps_each_frames_time():
    """The encoder fell 1.2 s behind a live stream (frames 33 ms apart, all still queued): each frame keeps the place
    its arrival gave it. Expected as before 5360a7b; a repeat at the recorder's `now` would push them past it."""
    writer, entries = FakeWriter(), []
    rec = Recorder(writer, start_ms=0, sink=entries.append, start_mono_ms=0)
    lag = 1200
    for i in range(60):
        mono = i * 33
        rec.add(Part(b"x", i, mono, None, mono_ms=mono), mono + lag)
        rec.tick(mono + lag, idle=False)  # as the run loop does after each add (started + elapsed_ms())
    got = [e["video_ms"] for e in entries]
    assert got == [i * 33 for i in range(60)], (got[:10], [c for c in writer.calls if c[0] == "repeat"][:5])


def _jpeg(color):
    buf = io.BytesIO()
    Image.new("RGB", (1170, 2532), color).save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _record(tmp_path, name, repeats: bool, still_s: int):
    out = tmp_path / name
    w = recordvideo.Mp4Writer(out)
    if not repeats:
        w.repeat = None  # the recorder sees no repeat: as before 5360a7b
    entries = []
    rec = Recorder(w, start_ms=0, sink=entries.append, start_mono_ms=0)
    rec.add(Part(_jpeg((200, 30, 30)), 1, 0, None, mono_ms=0), 0)
    for t in range(100, still_s * 1000, 100):
        rec.tick(t)
    rec.add(Part(_jpeg((30, 200, 30)), 2, still_s * 1000, None, mono_ms=still_s * 1000), still_s * 1000)
    rec.finish(still_s * 1000 + 1000)
    end = max(still_s * 1000 + 1000, rec.video_end)
    w.close(end)
    w.commit()
    return out, entries, end


def test_still_screen_size_timing_and_playback(tmp_path):
    import av
    still = 300
    with_rep, e1, end1 = _record(tmp_path, "rep.mp4", True, still)
    without, e2, end2 = _record(tmp_path, "norep.mp4", False, still)
    s1, s2 = with_rep.stat().st_size, without.stat().st_size
    print(f"\nsize with repeats {s1} B, without {s2} B, extra per still minute {(s1 - s2) * 60 / still:.0f} B")
    assert e1 == e2  # the frame list is the same
    assert [e["video_ms"] for e in e1] == [0, still * 1000]
    with av.open(str(with_rep)) as c:
        st = c.streams.video[0]
        # (PIL, not numpy: CI has no numpy)
        frames = [(f.pts * f.time_base, list(f.to_image().getpixel((500, 1000)))) for f in c.decode(st)]
        dur = float(c.duration / 1e6) if c.duration else None
    print(f"decoded {len(frames)} frames, container duration {dur}, last at {float(frames[-1][0])}, "
          f"colors first {frames[0][1]} last {frames[-1][1]}")
    assert abs(float(frames[-1][0]) - still) < 0.01
    assert frames[-1][1][1] > 150 and frames[0][1][0] > 150
    assert dur is not None and abs(dur - (still + 1)) < 0.2
