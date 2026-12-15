"""2.1.3: the 2.1.2 reviews' deferred Lows. Every unanswered question of a session's start marks the runner; ..."""
import asyncio
import os

import pytest
from test_session import Recorder

from tapwright import session as session_module
from tapwright.device import AppNotAnswering, ConnectionLost
from tapwright import video
from tapwright.session import Session

needs_av_213 = pytest.mark.skipif(not video.available(), reason="PyAV is not installed")


@pytest.fixture
def phone(monkeypatch):
    monkeypatch.setattr(session_module.store, "load_state", lambda: {"runner_id": "runner"})
    return Recorder()


@pytest.mark.parametrize("suffix", ["/window/size", "/appium/settings"])
def test_an_unanswered_start_read_after_post_session_marks_the_runner(phone, suffix):
    """REVIEW-LAST-212 L1: only POST /session and /wda/locked set unanswered_at. window/size (the read most likely to hang
    behind a frozen app) and the settings POST left it unset, so the next session's POST queued behind the stuck one."""
    phone.locked, phone.in_front = False, ["com.example.lab"]
    phone.fail[suffix] = ConnectionLost(f"WebDriverAgent didn't answer GET /session/S{suffix} within 10 s")
    s = Session(phone)
    with pytest.raises((AppNotAnswering, ConnectionLost)):
        asyncio.run(s.ensure())
    assert s.sid is None and s.unanswered_at is not None
    phone.requests.clear()
    asyncio.run(s.ensure())
    paths = [path for _, path, _ in phone.requests]
    assert s.sid == "S" and paths.index("/wda/locked") < paths.index("/session")  # the heartbeat first


def test_a_dropped_line_at_window_size_doesnt_mark_the_runner(phone):
    """A dead line is not a question still held by the runner: no heartbeat wait on the next start."""
    phone.fail["/window/size"] = ConnectionLost("the line to the phone dropped")
    s = Session(phone)
    with pytest.raises(ConnectionLost):
        asyncio.run(s.ensure())
    assert s.unanswered_at is None


def test_a_wait_longer_than_the_recheck_window_on_a_frozen_app_keeps_its_banner_check():
    """REVIEW-LAST-212 L2: a `wait` on a stuck app sleeps first and makes the top touch's check after; its age was
    measured from the touch to after the sleep, so `wait 10` dropped it and the agent never heard a banner took its
    touch. The age is measured to the call's start now."""
    from fakes import FakeSession
    from test_daemon import finish, make, started, until_stuck

    from tapwright import daemon as daemon_module

    async def go():
        s = FakeSession()
        s.stuck = AppNotAnswering("com.example.lab", "Lab")
        d = make(s, ready_wait=2.0)
        stop, task = await started(d, until=())
        await until_stuck(d)
        d._recheck["a"] = (("Lab", "com.example.lab"), d.control.clock(), d.control.person_generation)
        taken: list[tuple] = []

        async def taken_away(view, before, read=None, top=None, generation=None):
            taken.append(before)
            return "Mail came to the front after your touch; Lab was opened again."
        d._taken_away = taken_away
        fake_sleep = d.control.sleep

        async def sleep(seconds):
            await fake_sleep(seconds)
            if seconds == 10.0:  # the app answers again during the wait
                s.stuck = None
                for _ in range(300):
                    if d.state == "live":
                        break
                    await asyncio.sleep(0.01)
        d.control.sleep = sleep
        assert 10.0 > daemon_module.RECHECK_WITHIN
        r = await d.run_tool("a", "wait", {"seconds": 10.0, "screenshot": False})
        assert taken == [("Lab", "com.example.lab")]
        assert "Mail came to the front after your touch" in r["text"], r["text"]
        await finish(stop, task)
    asyncio.run(go())


def test_a_frame_list_kept_without_its_video_says_how_to_stop_the_note(tmp_path, capsys):
    """REVIEW-LAST-212 L3: a frame list kept without its video is never removed, so every later run to that --out repeats
    the note: it says how to stop it."""
    from test_record_video_cr34_212 import _frames_only

    from tapwright import recordvideo

    frames_part = _frames_only(tmp_path, frames=True)
    assert recordvideo.run(str(tmp_path / "take.mp4"), recover=True) == 1
    err = capsys.readouterr().err
    assert frames_part.exists() and "left as it is; move or delete it to stop this note" in err, err


def _take(tmp_path, name="take.mp4"):
    """A finished recording by the real writer: five pictures from 100 ms, a still screen to 3.55 s."""
    from test_record_video_212 import jpeg

    from tapwright import recordvideo
    from tapwright.recordvideo import Part, Recorder

    out = tmp_path / name
    out.write_bytes(b"")  # (run's reserved name)
    w = recordvideo.Mp4Writer(out)
    r = Recorder(w, start_ms=0)
    for i in range(1, 6):
        r.add(Part(jpeg(i), i, i * 100, "screen"), i * 100)
    for now in range(600, 3550, 100):
        r.tick(now)
    r.finish(3550)
    w.close(max(3550, r.video_end))
    fragmented = __import__("test_record_video_212").decoded_times(w.part)
    return out, w, fragmented


def _plays(path):
    import av
    with av.open(str(path)) as c:
        s = c.streams.video[0]
        times = [int(f.pts * f.time_base * 1000) for f in c.decode(s)]
        return times, c.duration


@needs_av_213
def test_a_finished_recording_is_a_plain_mp4_with_its_index_first(tmp_path):
    """REVIEW-212 L2: the finished file was the fragmented MP4 itself, with no length in its header (some players show
    none, or seek poorly). It is copied (no encoding again) into a plain MP4, its index first; the pictures and their
    places in the video are the same."""
    from test_record_video_212 import boxes

    from tapwright import recordvideo

    out, w, fragmented = _take(tmp_path)
    w.commit()
    kinds = [k for k, _, _ in boxes(out.read_bytes())]
    assert "moof" not in kinds and kinds.index("moov") < kinds.index("mdat"), kinds
    times, duration = _plays(out)
    assert times == fragmented and times[0] == 100 and duration is not None and abs(duration / 1e6 - 3.45) < 0.01
    assert w.kept_fragmented is None and not w.part.exists()
    assert not recordvideo.plain_name(w.part).exists()


@needs_av_213
def test_a_copy_that_fails_keeps_the_fragmented_take(tmp_path, monkeypatch):
    """If the copy into a plain MP4 fails, the fragmented file is the take (it plays): never lost for it."""
    from test_record_video_212 import boxes

    from tapwright import recordvideo

    def broken(src, dst, end_ms=None):
        dst.write_bytes(b"half")
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(recordvideo, "remux", broken)
    out, w, fragmented = _take(tmp_path)
    w.commit()
    assert "moof" in [k for k, _, _ in boxes(out.read_bytes())]
    assert _plays(out)[0] == fragmented and w.kept_fragmented == "the disk is full"
    assert not w.part.exists() and not recordvideo.plain_name(w.part).exists()


def test_a_copy_left_by_a_run_killed_while_finishing_is_removed_and_its_part_saved(tmp_path, capsys):
    """A kill during the copy leaves its .plain beside the whole .part: the .part is saved as any killed run's, the
    cut copy removed."""
    from test_record_video_212 import DEAD_PID, fake_part
    from test_record_video_cr34_212 import _one_fragment

    from tapwright import recordvideo

    video_part, _ = fake_part(tmp_path, DEAD_PID, _one_fragment())
    cut = recordvideo.plain_name(video_part)
    cut.write_bytes(b"\0\0\0\x08ftyp")
    assert recordvideo.run(str(tmp_path / "take.mp4"), recover=True) == 0, capsys.readouterr().err
    assert not cut.exists() and (tmp_path / "take.recovered.mp4").exists()


def test_a_take_kept_fragmented_is_said(tmp_path, monkeypatch, capsys):
    from test_record_video import FakeSource, FakeWriter, Now

    from tapwright import recordvideo
    from tapwright.recordvideo import Part

    monkeypatch.setattr(video, "available", lambda: True)
    w = FakeWriter()
    w.kept_fragmented = "the disk is full"
    out = tmp_path / "k.mp4"
    assert recordvideo.run(str(out), connect_fn=lambda: FakeSource([Part(b"a", 1, 5, "screen")]),
                           writer_factory=lambda p: w, clock=Now(0), mono=Now(0.0)) == 0
    err = capsys.readouterr().err
    assert f"{out} is kept as a fragmented MP4" in err and "the disk is full" in err, err


@needs_av_213
def test_a_run_killed_on_a_still_screen_loses_about_the_last_second_at_most(tmp_path):
    """REVIEW-212 L3: a still screen's repeat was held, and a fragment closed only when the next repeat came, so a kill
    there lost about two seconds (3.5 s run: the video on the disk ended at 2.1 s). The repeat is muxed at once now:
    each repeat closes the fragment before it, and the kill loses about the last second at most."""
    from test_record_video_212 import decoded_times, run_and_kill
    from test_record_video_cr34_212 import KILLED_STILL

    from tapwright import recordvideo

    done = run_and_kill(KILLED_STILL, tmp_path)
    assert done.returncode == 9, done.stderr
    part = tmp_path / done.stdout.strip()
    times = decoded_times(part)
    assert times[:2] == [0, 100] and times == sorted(times)
    end, _ = recordvideo._video_facts(part)
    assert end is not None and end >= 3500 - 1100, (end, times)


@needs_av_213
def test_a_take_stopped_just_after_a_repeat_ends_where_it_was_stopped(tmp_path):
    """The repeat muxed at once has a provisional length (a second); the finished copy's last picture lasts until the
    stop, not a second past it."""
    from test_record_video_212 import jpeg

    from tapwright import recordvideo
    from tapwright.recordvideo import Part, Recorder

    out = tmp_path / "end.mp4"
    out.write_bytes(b"")
    w = recordvideo.Mp4Writer(out)
    r = Recorder(w, start_ms=0)
    r.add(Part(jpeg(1), 1, 0, "screen"), 0)
    for now in range(100, 2200, 100):
        r.tick(now)
    assert r.repeated_ms == 2000
    r.finish(2001)
    w.close(max(2001, r.video_end))
    w.commit()
    times, duration = _plays(out)
    assert times == [0, 1000, 2000] and duration is not None and abs(duration / 1e6 - 2.001) < 0.002, (times, duration)


def test_a_starting_runs_placeholders_survive_another_runs_recovery(tmp_path, monkeypatch, capsys):
    """REVIEW-212 L5: a run that has reserved take.mp4 and take.frames.json (0 bytes) but is still connecting has no .part
    yet. Another run to the same --out with a killed run's leftover beside them deleted those placeholders, passed its
    own check and recorded to the same name. The starting run's mark keeps them."""
    from test_record_video import FakeSource, FakeWriter, Now
    from test_record_video_212 import DEAD_PID, fake_part

    from tapwright import recordvideo
    from tapwright.recordvideo import Part

    monkeypatch.setattr(video, "available", lambda: True)
    out = tmp_path / "take.mp4"
    seen: dict[str, object] = {}

    def connect():  # while the first run connects, a killed run's leftover is there and a second run starts
        video_part, frames_part = fake_part(tmp_path, DEAD_PID, b"")
        seen["second"] = recordvideo.run(str(out), connect_fn=lambda: FakeSource([]), writer_factory=lambda p: FakeWriter(),
                                         clock=Now(0), mono=Now(0.0))
        seen["placeholders"] = out.exists() and recordvideo.sidecar_path(out).exists()
        seen["leftover"] = video_part.exists() or frames_part.exists()
        return FakeSource([Part(b"a", 1, 5, "screen")])

    w = FakeWriter()
    assert recordvideo.run(str(out), connect_fn=connect, writer_factory=lambda p: w, clock=Now(0), mono=Now(0.0)) == 0
    err = capsys.readouterr().err
    assert seen == {"second": 2, "placeholders": True, "leftover": False}, (seen, err)  # (the leftover is dealt with)
    assert f"{out} already exists" in err and w.committed
    assert not recordvideo.starting_name(out, os.getpid()).exists()  # (gone once the run's .part files exist)


def test_a_killed_starting_runs_mark_is_removed_and_the_placeholders_go(tmp_path, capsys):
    """A run killed while connecting leaves its mark (its pid is gone): the next recovery removes it, and the dead run's
    placeholders go as before."""
    from test_record_video_212 import DEAD_PID, fake_part

    from tapwright import recordvideo

    out = tmp_path / "take.mp4"
    fake_part(tmp_path, DEAD_PID, b"")
    mark = recordvideo.starting_name(out, DEAD_PID)
    mark.write_bytes(b"")
    assert recordvideo.run(str(out), recover=True) == 0, capsys.readouterr().err
    assert not mark.exists() and not out.exists() and not recordvideo.sidecar_path(out).exists()


def test_an_unplugged_phone_is_said_gone_after_the_grace_not_half_a_minute_later():
    """REVIEW-212 L6: after a real unplug ("no-device") the process list had answered within CHANNEL_FRESH (30 s), so the
    state counted as answering: held as not answering, its gone time reset, and "gone" said about 30 s after GRACE."""
    from tapwright import watchdog

    said, now = [], [0.0]
    w = watchdog.Watchdog(lambda kind, text: said.append((kind, text)), clock=lambda: now[0], grace=60)
    w.state("live", "USB")
    for t in range(1, 31, 5):  # the channel's last answer, from before the unplug, is still fresh
        now[0] = t
        w.state("no-device", answering=True)
    for t in range(31, 61, 5):
        now[0] = t
        w.state("no-device")
    assert said == []
    now[0] = 61
    w.state("no-device")
    assert said == [("gone", watchdog.GONE_USB)]


def test_the_daemons_watchdog_never_takes_a_fresh_channel_for_a_phone_found_gone():
    import time

    from test_daemon import finish, make, started

    from tapwright import watchdog

    async def go():
        logged: list = []
        d = make(log=logged.append)
        now = [0.0]
        d.watchdog = watchdog.Watchdog(d._watchdog_say, clock=lambda: now[0], grace=60)
        stop, task = await started(d)
        await d.run_tool("a", "look", {"screenshot": False})
        asked: list[int] = []

        async def foreground_apps():
            asked.append(1)
            return ["com.example.shop"]
        d.session.device.foreground_apps = foreground_apps
        d.session.device.channel_at = time.monotonic()  # (answered just before the unplug)
        now[0] = 1.0
        d._set_state("no-device", "phone not found: plug it in and unlock it")
        now[0] = 61.0
        await d.watch_once()
        assert [line for line in logged if line.startswith("Watchdog:")] == [watchdog.GONE_USB] and asked == []
        await finish(stop, task)
    asyncio.run(go())


def test_a_run_killed_while_starting_leaves_only_what_the_next_recovery_removes(tmp_path, capsys):
    """A run killed while it connected had made its mark and its empty placeholders, no .part: the next recovery removes
    them (its pid is gone) and says so, instead of leaving a stale mark and names taken."""
    from test_record_video_212 import DEAD_PID

    from tapwright import recordvideo

    out = tmp_path / "take.mp4"
    out.write_bytes(b"")
    recordvideo.sidecar_path(out).write_bytes(b"")
    mark = recordvideo.starting_name(out, DEAD_PID)
    mark.write_bytes(b"")
    assert recordvideo.run(str(out), recover=True) == 0
    err = capsys.readouterr().err
    assert "ended while it was starting" in err, err
    assert not mark.exists() and not out.exists() and not recordvideo.sidecar_path(out).exists()


def test_a_live_starting_runs_mark_is_never_removed(tmp_path):
    from tapwright import recordvideo

    out = tmp_path / "take.mp4"
    mark = recordvideo.starting_name(out, os.getpid())
    mark.write_bytes(b"")
    assert recordvideo.starting(out) == (True, 0) and mark.exists()


@needs_av_213
def test_a_take_whose_rename_fails_is_kept_whole_for_recover(tmp_path, monkeypatch, capsys):
    """REVIEW-213 L4: when the finished take couldn't take its name (a sharing violation on Windows), the cleanup deleted
    its .part, the take's only copy. Once both files are finished, their .part files are the take: kept."""
    import errno

    from test_record_video import FakeSource, Now, jpeg, stream_bytes

    from tapwright import recordvideo
    from tapwright.recordvideo import StreamParser

    def busy(self):
        raise PermissionError(errno.EACCES, "The process cannot access the file because it is being used")

    monkeypatch.setattr(recordvideo.Mp4Writer, "commit", busy)
    out = tmp_path / "take.mp4"
    items = StreamParser().feed(stream_bytes([(jpeg(), 1, 100), (jpeg((5, 5, 5)), 2, 300)]))
    assert recordvideo.run(str(out), connect_fn=lambda: FakeSource(items), clock=Now(0), mono=Now(0.5)) == 1
    err = capsys.readouterr().err
    assert "kept whole" in err and "--recover" in err and "nothing was saved" not in err, err
    parts = sorted(p.name for p in tmp_path.iterdir())
    video_part = [p for p in tmp_path.iterdir() if p.name.endswith(".part") and ".frames." not in p.name]
    assert len(video_part) == 1 and video_part[0].stat().st_size > 0, parts
    assert not out.exists(), parts  # (the empty placeholder goes; recover reserves the name again)
    # (REVIEW-LAST-213 L4) the kept pair then recovers into a playable take: the run's process is taken as gone, as a
    # killed run's (its pid in the names is no process's)
    from test_record_video import read_back
    from test_record_video_212 import DEAD_PID
    for p in list(tmp_path.iterdir()):
        if p.name.endswith(".part"):
            p.rename(p.with_name(p.name.replace(f".{os.getpid()}-", f".{DEAD_PID}-")))
    assert recordvideo.run(str(out), recover=True) == 0, capsys.readouterr().err
    saved = tmp_path / "take.recovered.mp4"
    assert saved.exists() and not [p for p in tmp_path.iterdir() if p.name.endswith(".part")]
    import json
    times = read_back(saved)[2]
    frames = json.loads((tmp_path / "take.recovered.frames.json").read_text("utf-8"))["frames"]
    assert times == [100, 300] and [f["video_ms"] for f in frames] == times, (times, frames)


@needs_av_213
def test_a_saved_video_whose_frame_list_cant_take_its_name_is_never_deleted(tmp_path, monkeypatch, capsys):
    """REVIEW-213 L4: a frame list that failed its rename after the video was saved made the cleanup delete the saved
    take.mp4. The video stays; the list stays in its .part, and the message says where."""
    import errno

    from test_record_video import FakeSource, Now, jpeg, read_back, stream_bytes

    from tapwright import recordvideo
    from tapwright.recordvideo import StreamParser

    def busy(self):
        raise PermissionError(errno.EACCES, "The process cannot access the file because it is being used")

    monkeypatch.setattr(recordvideo.Sidecar, "commit", busy)
    out = tmp_path / "take.mp4"
    items = StreamParser().feed(stream_bytes([(jpeg(), 1, 100), (jpeg((5, 5, 5)), 2, 300)]))
    assert recordvideo.run(str(out), connect_fn=lambda: FakeSource(items), clock=Now(0), mono=Now(0.5)) == 1
    err = capsys.readouterr().err
    assert f"{out} is saved" in err and "frame list" in err, err
    assert len(read_back(out)[2]) == 2
    lists = [x for x in tmp_path.iterdir() if x.name.startswith("take.frames.json") and x.name.endswith(".part")]
    assert len(lists) == 1 and lists[0].stat().st_size > 0
