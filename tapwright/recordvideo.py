"""`tapwright record-video`: the live view's screen as an H.264 MP4, in real time, with a sidecar of frame times.

It reads the running daemon's `GET /stream?for=recording` (multipart MJPEG: each part has `X-Seq`, `X-Captured-At` in
epoch ms on this computer's clock, `X-Mono-Ms` on a clock a wall-clock step can't move, and `X-Coverage`) and encodes the
pictures with PyAV (`pip install "tapwright[video]"`).

Timing: variable frame rate. Each picture is shown from its own arrival time, so a still moment lasts as long as it
really did, and the last picture is held until the recording stops. Video time follows the monotonic clock (anchored to
the wall clock once, at the first frame), so a clock step during a recording can't squeeze or stretch it. The sidecar
`FILE.frames.json` lists every frame with its wall-clock time in epoch ms and in the action log's ISO UTC form, so a
frame lines up with a line of ~/.tapwright/log/actions-*.jsonl.

Privacy: it records what the live view shows and nothing more. It asks the daemon to leave out the frames of the moments
Notification Center may have been open for a read (`?for=recording`, which fails closed: center_tool.py), and refuses a
daemon that does not say it does. The token is read from the daemon's address file, goes only to a process that proved
it holds it (client._prove), and is never printed, logged, passed on a command line or written to the sidecar.

Safety: Ctrl+C only asks the loop to stop (the signal never lands inside the encoder), and so do SIGTERM, SIGBREAK,
SIGHUP and (Windows) the console closing (on Windows a SIGINT or SIGTERM another program sends ends the process at
once: only Ctrl+Break to its process group stops it cleanly from outside, which is all its start note offers there); the frames still queued are encoded, and the video and the sidecar are written
under temporary names and renamed together at the end. A file that can't be finished is deleted, with the reason; one
that was cut short by an error is finished with what it holds.

A run that is killed (2.1.2: the shell that started it ended) can't finish anything, so what it leaves is already usable:
the video is a fragmented MP4 (moov first, then a moof+mdat about every second, written out as each one closes, by an
encoder that holds no frames back; a still screen's picture is encoded again each second, so fragments keep closing),
so its `.part` plays up to the last whole fragment; the frames file is whole JSON
after every frame. The next run to the same --out (or `--recover`) finds the `.part` files of a run whose process is
gone and saves them as NAME.recovered.mp4 and NAME.recovered.frames.json; a `.part` of 2.1.1 or older has no index and is
left as it is, with a note. One killed before its first fragment closed (empty, or only its header) holds nothing to
keep: it is removed, and said.

Exit codes: 0 saved, 1 nothing was saved (no daemon, no frames, an error), 2 a mistake in the command or PyAV missing."""
from __future__ import annotations

import datetime
import errno
import http.client
import io
import json
import os
import queue
import re
import secrets
import signal
import socket
import struct
import sys
import threading
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Callable

from PIL import Image

from . import video

NEED_PYAV = 'tapwright record-video needs PyAV to write the MP4: pip install "tapwright[video]"'
MAX_SECONDS = 24 * 3600.0
MAX_FPS = 60
MAX_HEAD = 64 * 1024  # bytes: a part's header block is never this long
MAX_PART = 64 * 1024 * 1024  # bytes: nor a picture
QUEUE_MAX = 60  # parts waiting for the encoder; when it falls behind the oldest are dropped (and counted)
HIDES = "notification-center"  # the daemon's X-Hides answer: it leaves out the frames of a Notification Center read
SILENCE_LIMIT = 30.0  # seconds the line may give nothing, not even a keep-alive (every 5 s), before it counts as broken
NO_FRAME_NOTE = 20.0  # seconds without a first frame before a note is printed (the phone may not be connected)
TIME_BASE = Fraction(1, 1000)  # video time is in ms, as the stream's times are

# per encoder, for a file (the live view's own options in video.ENCODERS are for key frames on request). No look-ahead
# (2.1.2): a frame held inside the encoder is lost when the run is killed, and on a still screen ten held frames can be
# minutes of the recording.
FILE_OPTIONS: dict[str, dict[str, str]] = {
    "h264_nvenc": {"preset": "p4", "rc": "vbr", "cq": "21", "zerolatency": "1", "delay": "0"},
    "libx264": {"preset": "veryfast", "tune": "zerolatency", "crf": "20"},
    "h264_mf": {},
}
GOP = 60  # frames between key frames, so a player can seek
FRAGMENT_US = 1_000_000  # a fragment of the MP4 about every second (and at each key frame): a kill loses at most the last
# delay_moov: the moov is written (still first in the file) when the first fragment closes, so it can hold the edit list
# that keeps a first picture that came 100 ms in at 100 ms (empty_moov can't). flush_packets: each fragment goes to the
# disk as it closes, not when a buffer fills.
MUX_OPTIONS = {"movflags": "frag_keyframe+delay_moov+default_base_moof", "frag_duration": str(FRAGMENT_US),
               "flush_packets": "1"}
# (CodeRabbit, PR #34) ms a still screen's picture waits before it is encoded again: the newest packet is held until the
# next one comes and a fragment closes only when a later packet arrives, so without new packets a kill lost everything
# since the last picture. (2.1.3, review 212 L3) The repeat's packet is muxed at once (Mp4Writer._send_held), which
# closes the fragment before it: a kill on a still screen loses about the last second at most.
STILL_REPEAT_MS = 1000
STOP_SIGNALS = ("SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP")  # each only asks the loop to stop
CLOSE_GRACE = 4.5  # s: Windows ends a process 5 s after its console is closed; the file is finished before that
CTRL_CLOSE_EVENTS = (2, 5, 6)  # CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT


@dataclass
class Part:
    """One part of the stream: a picture, or (empty `jpeg`) a keep-alive."""
    jpeg: bytes
    seq: int | None
    at: int | None  # epoch ms, this computer's wall clock
    coverage: str | None
    mono_ms: int | None = None  # arrival on the daemon's monotonic clock
    keepalive: bool = False
    hidden: bool = False  # the daemon says it is leaving frames out (Notification Center may be open)


class StreamParser:
    """The stream's parts as they come: header lines, a blank line, `Content-Length` bytes of JPEG, the next boundary."""

    def __init__(self) -> None:
        self.buf = b""

    def feed(self, chunk: bytes) -> list[Part]:
        self.buf += chunk
        parts: list[Part] = []
        while True:
            end = self.buf.find(b"\r\n\r\n")
            if end < 0:
                if len(self.buf) > MAX_HEAD:
                    raise ValueError("the stream's header block is too long")
                return parts
            fields: dict[str, str] = {}
            for line in self.buf[:end].decode("latin-1").split("\r\n"):
                if ":" in line and not line.startswith("--"):
                    k, v = line.split(":", 1)
                    fields[k.strip().lower()] = v.strip()
            start = end + 4
            try:
                size = int(fields["content-length"])
            except (KeyError, ValueError):  # a block with no length (the preamble): nothing to read in it
                self.buf = self.buf[start:]
                continue
            if size < 0 or size > MAX_PART:
                raise ValueError("a picture of the stream is too big")
            if len(self.buf) < start + size:
                return parts
            jpeg = self.buf[start:start + size]
            self.buf = self.buf[start + size:]
            parts.append(Part(jpeg, _int(fields.get("x-seq")), _int(fields.get("x-captured-at")),
                              fields.get("x-coverage"), _int(fields.get("x-mono-ms")),
                              keepalive=fields.get("x-keepalive") == "1" or size == 0,
                              hidden=fields.get("x-hidden") == HIDES))


def _int(text: str | None) -> int | None:
    try:
        return int(text) if text is not None else None
    except ValueError:
        return None


def iso(ms: int) -> str:
    """Epoch ms as the action log writes its times: `2026-11-17T15:23:31.916Z`."""
    when = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(milliseconds=ms)
    return when.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Recorder:
    """Puts the stream's parts on the video's clock. `writer.write(jpeg, video_ms)` takes a picture at a video time and
    says whether it could be used. `sink(entry)` gets each frame's sidecar entry (without one they are kept in
    `entries`). `fps`: the most frames written per second (None: every frame); a frame that comes sooner than that after
    the last one waits, a newer one replaces it, and it is written when the gap has passed (or at the end), so the final
    picture of a burst is never lost."""

    def __init__(self, writer, start_ms: int, fps: int | None = None, sink: Callable[[dict], None] | None = None,
                 start_mono_ms: int | None = None) -> None:
        self.writer, self.start_ms, self.sink = writer, start_ms, sink
        self.start_mono_ms = start_mono_ms  # this computer's monotonic clock (ms) when the recording began
        self.gap = 1000 / fps if fps else 0.0
        self.entries: list[dict] = []
        self.count = 0
        self.last_ms: int | None = None
        self.pending: tuple[Part, int, int] | None = None  # part, video ms it would have, wall ms
        self.dropped = 0  # frames left out by --fps
        self.unreadable = 0  # parts that were not a picture
        self.hidden_seen = False  # the daemon has said it left frames out
        self.repeated_ms: int | None = None  # where the last picture was last encoded again (a still screen), if it was

    def _video_ms(self, part: Part, now_ms: int) -> int:
        """Where the part's picture goes in the video, before the zero clamp. With the daemon's monotonic arrival it is
        measured from the recording's own monotonic start, so no step of the wall clock, before the first picture or
        after, reaches video time; without it, from the wall clock."""
        if part.mono_ms is not None and self.start_mono_ms is not None:
            return part.mono_ms - self.start_mono_ms
        return (part.at if part.at is not None else now_ms) - self.start_ms

    def add(self, part: Part, now_ms: int) -> None:
        if part.hidden:
            self.hidden_seen = True
        if part.keepalive or not part.jpeg:
            return
        if part.coverage not in (None, "screen"):
            return  # only the screen's own pictures
        vms = max(0, self._video_ms(part, now_ms))  # a picture that was already there when the recording began starts it
        if self.repeated_ms is not None:
            vms = max(vms, self.repeated_ms + 1)  # (after the still picture's last repeat, which is in the video)
        if self.last_ms is not None:
            vms = max(vms, self.last_ms + 1)  # times only go forward
            if self.gap and vms < self.last_ms + self.gap:
                if self.pending is not None:
                    self.dropped += 1
                self.pending = (part, vms, 0)
                return
        if self.pending is not None:
            self.dropped += 1  # this one is newer and a whole gap after the last
            self.pending = None
        self._write(part, part.at if part.at is not None else self.start_ms + vms, vms)

    def _due(self) -> int:
        assert self.last_ms is not None
        return int(self.last_ms + self.gap + 0.999)

    def tick(self, now_ms: int, idle: bool = True) -> None:
        """A waiting frame is written once its gap has passed. (CodeRabbit, PR #34) With none waiting, a screen that stood
        still STILL_REPEAT_MS since the last picture (or its last repeat) has that picture encoded again now
        (`writer.repeat`, when the writer has it): it closes the fragments a kill would else lose. It is no frame of the
        list, and a live screen never waits that long, so its times are as they were."""
        if self.pending is not None and self.last_ms is not None:
            due = self._due()
            if now_ms - self.start_ms >= due:
                part, _, _ = self.pending
                self.pending = None
                self._write(part, part.at if part.at is not None else self.start_ms + due, due)
        # (last review 2.1.2 H1) only with no frame queued behind the encoder (`idle`): a backlog makes the newest
        # frame look old while the screen moves, and a repeat then would push every queued frame after it
        if idle and self.pending is None and self.last_ms is not None:
            now = now_ms - self.start_ms
            if now - max(self.last_ms, self.repeated_ms or 0) >= STILL_REPEAT_MS:
                again = getattr(self.writer, "repeat", None)
                if again is not None and again(now):
                    self.repeated_ms = now

    def finish(self, end_ms: int | None = None) -> None:
        """The waiting frame is written at its time, or at the end of the recording when that comes first, so it lasts
        until the end rather than 1 ms."""
        if self.pending is not None and self.last_ms is not None:
            part, _, _ = self.pending
            self.pending = None
            at = self._due()
            if end_ms is not None:
                at = min(at, end_ms)
            at = max(self.last_ms + 1, (self.repeated_ms or 0) + 1, at)
            self._write(part, part.at if part.at is not None else self.start_ms + at, at)

    @property
    def video_end(self) -> int:
        """Just past the video's newest picture: a frame's, or its repeat's (ms on the video's clock)."""
        return max(self.last_ms or 0, self.repeated_ms or 0) + 1

    def _write(self, part: Part, at: int, vms: int) -> None:
        if not self.writer.write(part.jpeg, vms):
            self.unreadable += 1
            return
        self.last_ms = vms
        entry = {"seq": part.seq, "captured_ms": at, "captured_at": iso(at), "video_ms": vms}
        self.count += 1
        if self.sink is not None:
            self.sink(entry)
        else:
            self.entries.append(entry)

    @property
    def pending_wait(self) -> bool:
        return self.pending is not None


def _fit(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """The picture at the video's size: as it is, or (a rotated screen) scaled to fit on black."""
    if image.size == size:
        return image
    scale = min(size[0] / image.width, size[1] / image.height)
    inner = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))))
    canvas = Image.new("RGB", size, (0, 0, 0))
    canvas.paste(inner, ((size[0] - inner.width) // 2, (size[1] - inner.height) // 2))
    return canvas


def part_name(path: Path) -> Path:
    """A temporary name of its own for this run, next to the file it becomes."""
    return path.with_name(f"{path.name}.{os.getpid()}-{secrets.token_hex(3)}.part")


class Mp4Writer:
    """H.264 in a fragmented MP4 with PyAV (MUX_OPTIONS: a kill leaves a file that plays up to the last whole fragment).
    The size is the first picture's (cut to even numbers); a later picture of another size (a rotation) is fitted into
    it. Written to a `.part` file; `commit()` copies it into a plain MP4 under the final name."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.part = part_name(path)
        self.container = None
        self.stream = None
        self.size: tuple[int, int] | None = None
        self.last_pts: int | None = None
        self.encoder: str | None = None
        self._held = None  # the newest packet: its duration is known only when the next one (or the end) comes
        self._picture: Image.Image | None = None  # the newest picture, at the video's size (repeat encodes it again)
        self.kept_fragmented: str | None = None  # (2.1.3) why commit kept the fragmented file as the take, if it did
        self.end_ms: int | None = None  # (2.1.3) where close said the video ends: the copy's last picture lasts until it

    def _open_with(self, name: str, size: tuple[int, int]) -> None:
        """One encoder, opened here with the file's own options. Raises when it can't be used for a file."""
        import av
        container = av.open(str(self.part), "w", format="mp4", options=dict(MUX_OPTIONS))
        try:
            stream = container.add_stream(name, rate=30)
            ctx = stream.codec_context
            ctx.width, ctx.height, ctx.pix_fmt = size[0], size[1], "yuv420p"
            ctx.time_base = TIME_BASE
            ctx.gop_size = GOP
            ctx.max_b_frames = 0
            ctx.options = dict(FILE_OPTIONS.get(name, {}))
            ctx.open()  # here, not at the first picture: an encoder that can't be opened is skipped
        except BaseException:
            container.close()
            raise
        self.container, self.stream, self.size, self.encoder = container, stream, size, name

    def _open(self, size: tuple[int, int]) -> None:
        errors = []
        for name in video.ENCODERS:  # the live view's order: hardware first
            try:
                self._open_with(name, size)
                return
            except Exception as e:  # noqa: BLE001 - any failure to open means: try the next one
                errors.append(f"{name}: {e}")
        raise RuntimeError("no H.264 encoder works for a file: " + "; ".join(errors))

    def write(self, jpeg: bytes, video_ms: int) -> bool:
        try:
            image = Image.open(io.BytesIO(jpeg))
            image.load()
        except (OSError, ValueError, Image.DecompressionBombError):
            return False
        image = image.convert("RGB")
        if self.size is None:
            self._open((max(2, image.width // 2 * 2), max(2, image.height // 2 * 2)))
        assert self.size is not None and self.stream is not None and self.container is not None
        picture = _fit(image, self.size)
        self._encode(picture, video_ms)
        self._picture = picture
        return True

    def repeat(self, video_ms: int) -> bool:
        """(CodeRabbit, PR #34) The newest picture encoded again at `video_ms` (a still screen, Recorder.tick): the packet
        held before it is muxed, so the fragments up to now close and reach the disk. False when there is none yet, or
        `video_ms` isn't past the newest."""
        if self.container is None or self._picture is None or (self.last_pts is not None and video_ms <= self.last_pts):
            return False
        self._encode(self._picture, video_ms)
        self._send_held()
        return True

    def _send_held(self) -> None:
        """(2.1.3, review 212 L3) A still screen's repeat is muxed at once instead of held, with a provisional duration
        (STILL_REPEAT_MS, when the next repeat comes if the screen stays still): it comes a second or more after the
        fragment before it began, so muxing it closes that fragment, which goes to the disk. Held, it closed the fragment
        only at the next repeat, and a kill lost about two seconds. The provisional duration is the last picture's length
        only in a `.part` a kill leaves: each fragment says where it starts, so the next picture is at its own time, and
        the finished copy takes each picture's length from the next one's time and the last one's from `end_ms`
        (remux)."""
        held, self._held = self._held, None
        if held is None:
            return
        if held.time_base:
            held.duration = max(1, int(STILL_REPEAT_MS / 1000 / held.time_base))
        self.container.mux(held)

    def _encode(self, picture: Image.Image, video_ms: int) -> None:
        import av
        assert self.stream is not None
        frame = av.VideoFrame.from_image(picture)
        frame.pts, frame.time_base = video_ms, TIME_BASE
        self._mux(self.stream.encode(frame))
        self.last_pts = video_ms

    def _mux(self, packets) -> None:
        for packet in packets:
            if self._held is not None:
                held = self._held
                if packet.pts is not None and held.pts is not None:
                    held.duration = max(1, int(packet.pts - held.pts))  # (in the stream's time base)
                self._held = packet
                self.container.mux(held)
            else:
                self._held = packet

    def close(self, end_ms: int) -> None:
        """Finish the file: the last picture lasts until `end_ms` on the video's clock."""
        if self.container is None:
            return
        self.end_ms = end_ms
        try:
            self._mux(self.stream.encode(None))
            if self._held is not None:
                held = self._held
                if self.last_pts is not None and end_ms > self.last_pts and held.time_base:
                    held.duration = max(1, int((end_ms - self.last_pts) / 1000 / held.time_base))
                self._held = None
                self.container.mux(held)
        finally:
            container, self.container = self.container, None
            container.close()

    def commit(self) -> None:
        """The finished take under its name. (2.1.3, review 212 L2) As a plain MP4: the fragments copied by stream copy
        (no encoding again) into one file whose index, with the length, is at its start (`+faststart`), so every player
        shows the length and seeks well; the fragmented form is only for the `.part` a kill may leave. When the copy
        fails the fragmented file is the take (it plays) and `kept_fragmented` says why: the take is never lost for it."""
        plain = plain_name(self.part)
        try:
            remux(self.part, plain, self.end_ms)
            os.replace(plain, self.path)
        except Exception as e:  # noqa: BLE001 - any failure of the copy: the fragmented file is kept
            _unlink(plain)
            self.kept_fragmented = _why(e)
            os.replace(self.part, self.path)
            return
        _unlink(self.part)

    def abandon(self) -> None:
        if self.container is not None:
            try:
                self.container.close()
            except Exception:  # noqa: BLE001 - already failing
                pass
            self.container = None
        try:
            self.part.unlink()
        except OSError:
            pass


def plain_name(part: Path) -> Path:
    """(2.1.3) Where a finished `.part` is copied into a plain MP4 before it takes the final name."""
    return part.with_name(part.name + ".plain")


def remux(src: Path, dst: Path, end_ms: int | None = None) -> None:
    """(2.1.3) `src`'s video copied into `dst` as a plain MP4 with its index first (`+faststart`): the packets as they
    are, with their times, so the pictures and where they are in the video don't change. Each picture lasts until the
    next one's time; the last one until `end_ms` (ms on the video's clock), when given and after it (a still screen's
    last repeat was muxed with a provisional duration, Mp4Writer._send_held)."""
    import av
    with av.open(str(src)) as given:
        stream = given.streams.video[0]
        with av.open(str(dst), "w", format="mp4", options={"movflags": "+faststart"}) as out:
            copy = out.add_stream_from_template(stream)
            last = None
            for packet in given.demux(stream):
                if packet.dts is None:
                    continue  # (the demuxer's empty packet at the end)
                if last is not None:
                    out.mux(last)
                packet.stream = copy
                last = packet
            if last is not None:
                tb = last.time_base
                if end_ms is not None and tb and last.pts is not None and Fraction(end_ms, 1000) > last.pts * tb:
                    last.duration = max(1, round((Fraction(end_ms, 1000) - last.pts * tb) / tb))
                out.mux(last)


def sidecar_path(out: Path) -> Path:
    return out.with_suffix(".frames.json")


class Sidecar:
    """`FILE.frames.json`, written a frame at a time to a `.part` file, so a long recording keeps no list in memory. The
    file is whole JSON after every frame (2.1.2): each write puts the frame where the list's end was and closes the list
    again, in one unbuffered write, so a run that is killed leaves every frame so far. Finished, it has the same form as
    before: the head, the frames, then the totals."""

    CLOCK = ("epoch ms on this computer's clock, the clock of ~/.tapwright/log/actions-*.jsonl; captured_at is the "
             "same moment in that log's form; video_ms is the place in the video")
    OPEN_END = b"\n ]\n}\n"  # what makes the file whole while frames are still coming

    def __init__(self, final: Path, video_name: str, started_ms: int) -> None:
        self.final, self.part, self.count = final, part_name(final), 0
        self.file = open(self.part, "wb", buffering=0)
        self.at = 0  # where the next frame goes: the start of the end that closes the list for now
        head = {"format": 1, "video": video_name, "clock": self.CLOCK, "started_ms": started_ms,
                "started_at": iso(started_ms)}
        self._put(json.dumps(head, indent=1)[:-2] + ',\n "frames": [', self.OPEN_END)

    def _put(self, text: str, end: bytes) -> None:
        """`text` where the end was, then an end that makes the file whole JSON again, in one write."""
        data = text.encode("utf-8")
        self.file.seek(self.at)
        rest = memoryview(data + end)
        while rest:
            rest = rest[self.file.write(rest):]
        self.at += len(data)

    def add(self, entry: dict) -> None:
        self._put(("," if self.count else "") + "\n  " + json.dumps(entry), self.OPEN_END)
        self.count += 1

    def close(self, ended_ms: int, duration_ms: int, size: tuple[int, int] | None, dropped: int = 0) -> None:
        tail = {"ended_ms": ended_ms, "ended_at": iso(ended_ms), "duration_ms": duration_ms, "frame_count": self.count,
                "frames_dropped_when_encoding_fell_behind": dropped,
                "width": size[0] if size else None, "height": size[1] if size else None}
        self._put("", ("\n ],\n " + json.dumps(tail, indent=1)[2:-2].strip() + "\n}\n").encode("utf-8"))
        self.file.truncate()
        self.file.close()

    def commit(self) -> None:
        os.replace(self.part, self.final)

    def abandon(self) -> None:
        try:
            self.file.close()
        except OSError:
            pass
        try:
            self.part.unlink()
        except OSError:
            pass


def now_ms() -> int:
    return int(time.time() * 1000)


# ---- a run that was killed ----
def read_frames(text: str) -> dict:
    """A frames file, finished or not. Whole JSON is read as it is; the `.part` a run of 2.1.1 or older left when it was
    killed (the head, then one frame a line, cut anywhere) gives its head and every whole frame. ValueError when it is
    neither."""
    try:
        whole = json.loads(text)
    except ValueError:
        whole = None
    if isinstance(whole, dict):
        return whole
    mark = text.find('"frames": [')
    if mark < 0:
        raise ValueError("not a frames file")
    head = json.loads(text[:mark].rstrip().rstrip(",") + "}")
    if not isinstance(head, dict):
        raise ValueError("not a frames file")
    frames: list[dict] = []
    for line in text[mark + len('"frames": ['):].split("\n"):
        line = line.strip().rstrip(",")
        if not line:
            continue
        try:
            frame = json.loads(line) if line.startswith("{") else None
        except ValueError:
            frame = None
        if not isinstance(frame, dict):
            break  # the line the kill cut, or the list's end
        frames.append(frame)
    return {**head, "frames": frames}


@dataclass
class Leftover:
    """The `.part` files of one run to the same --out whose process is gone."""
    pid: int
    video: Path | None
    frames: Path | None


def leftovers(path: Path) -> tuple[list[Leftover], int]:
    """The killed runs' `.part` files next to `path`, and how many runs to it are still going (theirs are never touched).
    A run's process is gone only on proof (pidlock.process_alive)."""
    from . import pidlock
    folder = path.parent
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return [], 0
    runs: dict[int, dict[str, Path]] = {}
    for target, kind in ((path, "video"), (sidecar_path(path), "frames")):
        pattern = re.compile(re.escape(target.name) + r"\.(\d+)-[0-9a-f]+\.part")
        for name in names:
            m = pattern.fullmatch(name)
            if m:
                runs.setdefault(int(m.group(1)), {})[kind] = folder / name
    dead, live = [], 0
    for pid, files in sorted(runs.items()):
        if pid == os.getpid() or pidlock.process_alive(pid):
            live += 1
        else:
            dead.append(Leftover(pid, files.get("video"), files.get("frames")))
    return dead, live


def mp4_fragments(part: Path) -> tuple[int, int] | None:
    """A killed run's MP4: (the bytes up to the end of its last whole fragment, how many whole fragments), or None when it
    has media (an mdat) with no moov before it (a file of 2.1.1 or older, or not one of ours). (0, 0) when nothing was
    written yet (review L1): empty, or only the ftyp and a cut moov (ffmpeg's delay_moov holds the ftyp back too until
    the first fragment closes, so a run killed in its first second leaves 0 bytes). Only the boxes' heads are read."""
    size = part.stat().st_size
    boxes: list[tuple[bytes, int]] = []  # (type, where it ends)
    with open(part, "rb") as f:
        at = 0
        while at + 8 <= size:
            f.seek(at)
            head = f.read(16)
            length, kind = struct.unpack(">I4s", head[:8])
            if length == 1:
                if len(head) < 16:
                    break
                length = struct.unpack(">Q", head[8:16])[0]
            elif length == 0:
                length = size - at
            if length < 8 or at + length > size:
                break  # the box the kill cut
            at += length
            boxes.append((kind, at))
    kinds = [k for k, _ in boxes]
    if kinds[:2] != [b"ftyp", b"moov"]:
        return None if b"mdat" in kinds else (0, 0)
    keep, count, i = boxes[1][1], 0, 2
    while i + 1 < len(boxes) and kinds[i] == b"moof" and kinds[i + 1] == b"mdat":
        keep, count, i = boxes[i + 1][1], count + 1, i + 2
    return keep, count


def _video_facts(path: Path) -> tuple[int | None, tuple[int, int] | None]:
    """Where the video ends (ms) and its size, from its packets (nothing is decoded); (None, None) without PyAV."""
    if not video.available():
        return None, None
    import av
    end = 0
    with av.open(str(path)) as c:
        stream = c.streams.video[0]
        for packet in c.demux(stream):
            if packet.pts is not None and packet.time_base:
                end = max(end, round((packet.pts + (packet.duration or 0)) * packet.time_base * 1000))
        return end, (stream.codec_context.width, stream.codec_context.height)


def _holds_frames(frames: Path) -> bool:
    """Does a killed run's frames `.part` hold anything to keep: a frame, or (unreadable but not empty) text that can't be
    told? Empty, or a head with no frame (a run killed before its first picture): nothing."""
    try:
        text = frames.read_text("utf-8", errors="replace")
    except OSError:
        return True
    if not text.strip():
        return False
    try:
        return bool(read_frames(text).get("frames"))
    except ValueError:
        return True


def recovered_name(path: Path) -> Path:
    """NAME.recovered.mp4, or NAME.recovered-2.mp4 and on when that (or its frame list) is taken."""
    n = 1
    while True:
        name = path.with_name(f"{path.stem}.recovered{'' if n == 1 else f'-{n}'}.mp4")
        if not name.exists() and not sidecar_path(name).exists():
            return name
        n += 1


def _save_leftover(path: Path, lo: Leftover, tell: Callable[[str], None]) -> bool | None:
    """One killed run's files as NAME.recovered.mp4 and its frame list. True saved, False left as they were, None when
    they held nothing to keep (they are removed)."""
    if lo.video is None and lo.frames is not None and _holds_frames(lo.frames):
        # (CodeRabbit, PR #34) frames with no video: the video was saved by an earlier recovery that couldn't write the
        # frame list (it said where this is), or the run was killed between the two. The only list of those frames
        tell(f"{lo.frames} is the frame list of a recording whose video isn't next to it (saved already as "
             f"{path.stem}.recovered*.mp4, or never written): it is left as it is; move or delete it to stop this note")
        return False
    found = mp4_fragments(lo.video) if lo.video is not None else (0, 0)
    if found is None:
        tell(f"{lo.video} is from a recording that was ended before it finished, by Tapwright 2.1.1 or older: it has "
             f"no index (moov), so it can't be rebuilt here; it is left as it is"
             + (f", with its frame list {lo.frames}" if lo.frames is not None else ""))
        return False
    keep, count = found
    if not count or lo.video is None:
        for p in (lo.video, lo.frames):
            if p is not None:
                _unlink(p)
        tell(f"a recording to {path} was ended before its first second was written: nothing to keep, so its unfinished "
             "files are removed")
        return None
    target = recovered_name(path)
    try:
        reserved = _reserve(target, sidecar_path(target))
    except OSError as e:
        tell(f"can't save {lo.video} as {target} ({_why(e)}); it is left as it is")
        return False
    try:
        os.replace(lo.video, target)
    except OSError as e:
        for p in reserved:
            _unlink(p)
        tell(f"can't save {lo.video} as {target} ({_why(e)}); it is left as it is")
        return False
    try:
        if target.stat().st_size > keep:
            os.truncate(target, keep)  # the fragment the kill cut
        end, size = _video_facts(target)
    except Exception as e:  # noqa: BLE001 - the video is saved; only its length is unknown
        end, size = None, None
        tell(f"{target}: couldn't read its length ({_why(e)})")
    if end is None and lo.frames is not None:
        # (CodeRabbit, PR #34) the video was cut to its whole fragments, but where it ends can't be told (no PyAV, or it
        # couldn't be read): a list made now could name frames it doesn't hold, so the frames file stays as it was
        _unlink(sidecar_path(target))
        tell(f"a recording to {path} was ended before it finished: what it had written is saved as {target}, but its "
             f"length couldn't be read, so its frame list is left as it was in {lo.frames}")
        return True
    try:
        data = read_frames(lo.frames.read_text("utf-8", errors="replace")) if lo.frames is not None else {}
    except (OSError, ValueError):
        data = {}
    frames = [f for f in data.get("frames", []) if isinstance(f, dict)
              and (end is None or (isinstance(f.get("video_ms"), int) and f["video_ms"] < end))]
    started = data.get("started_ms")
    ended = frames[-1].get("captured_ms") if frames else started
    side = {"format": data.get("format", 1), "video": target.name, "clock": data.get("clock", Sidecar.CLOCK),
            "started_ms": started, "started_at": data.get("started_at"), "frames": frames,
            "ended_ms": ended, "ended_at": iso(ended) if isinstance(ended, int) else None, "duration_ms": end,
            "frame_count": len(frames), "width": size[0] if size else None, "height": size[1] if size else None,
            "recovered": True}
    try:
        sidecar_path(target).write_text(json.dumps(side, indent=1) + "\n", "utf-8")
    except OSError as e:
        _unlink(sidecar_path(target))  # (its reserved name, empty or cut: never taken for the list)
        tell(f"{target} is saved, but not its frame list ({_why(e)}); that is left in {lo.frames}")
        return True
    if lo.frames is not None:
        _unlink(lo.frames)
    tell(f"a recording to {path} was ended before it finished: what it had written is saved as {target} "
         f"({len(frames)} frames" + (f", {end / 1000:.1f} s" if end else "") + f"; frame times in {sidecar_path(target)})")
    return True


def starting_name(path: Path, pid: int) -> Path:
    """(2.1.3, review 212 L5) The mark of a run to `path` that has made its placeholders but has no `.part` yet (it is
    still connecting): `NAME.<pid>.starting`."""
    return path.with_name(f"{path.name}.{pid}.starting")


def starting(path: Path) -> tuple[bool, int]:
    """Is a run to `path` starting (starting_name, its process alive)? And how many marks of runs killed while starting
    were there (each removed)?"""
    from . import pidlock
    pattern = re.compile(re.escape(path.name) + r"\.(\d+)\.starting")
    try:
        names = os.listdir(path.parent)
    except OSError:
        return False, 0
    going, dead = False, 0
    for name in names:
        m = pattern.fullmatch(name)
        if m is None:
            continue
        pid = int(m.group(1))
        if pid == os.getpid() or pidlock.process_alive(pid):
            going = True
        else:
            _unlink(path.parent / name)
            dead += 1
    return going, dead


def recover_leftovers(path: Path, tell: Callable[[str], None]) -> tuple[int, int, int, int]:
    """Save the killed runs' files next to `path` (_save_leftover). Their empty placeholders, `path` and its frame list,
    go too, unless a run to `path` is still going, or (2.1.3, review 212 L5) starting: those are its placeholders.
    Returns (saved, left as they were, removed with nothing to keep, runs still going)."""
    dead, live = leftovers(path)
    saved = left = emptied = 0
    for lo in dead:
        if lo.video is not None:
            _unlink(plain_name(lo.video))  # (2.1.3) a copy a kill cut short: its .part is whole and saved below
        done = _save_leftover(path, lo, tell)
        saved += done is True
        left += done is False
        emptied += done is None
    going, killed_starting = starting(path)
    if (dead or killed_starting) and not live and not going:
        for p in (path, sidecar_path(path)):
            try:
                if p.stat().st_size == 0:
                    p.unlink()
            except OSError:
                pass
        if killed_starting and not dead:
            # (2.1.3) a run killed while it connected: it had recorded nothing, only its empty placeholders were left
            emptied += 1
            tell(f"a recording to {path} was ended while it was starting: nothing to keep, so its empty files are "
                 "removed")
    return saved, left, emptied, live


# ---- stopping ----
def stop_words(pid: int, timed: bool, windows: bool) -> str:
    """(2.1.2) The start note's first part: only the ways that stop a recording cleanly here. (Review L4) On Windows a
    SIGINT or SIGTERM another program sends (os.kill) ends the process at once, as taskkill /F does, so neither is
    offered there: Ctrl+C or Ctrl+Break in its console, or Ctrl+Break sent to its process group (one of its own)."""
    seconds = " (or let --seconds end it)" if timed else ""
    if windows:
        return (f"to stop it and keep the file, press Ctrl+C or Ctrl+Break here{seconds}; from another program, send "
                f"Ctrl+Break to its process group (process {pid}, started in a process group of its own)")
    return f"to stop it and keep the file, press Ctrl+C here, or send SIGINT or SIGTERM to process {pid}{seconds}"


def close_handler(stop: threading.Event, finished: threading.Event,
                  grace: float = CLOSE_GRACE) -> Callable[[int], bool]:
    """Windows' console handler: the console closing (or a log-off, a shut-down) asks the loop to stop and waits until
    the file is finished, since Windows ends the process as soon as the handler returns. Ctrl+C and Ctrl+Break go on to
    the signal handlers."""
    def handler(kind: int) -> bool:
        if kind not in CTRL_CLOSE_EVENTS:
            return False
        stop.set()
        finished.wait(grace)
        return True
    return handler


def _guard_console_close(stop: threading.Event, finished: threading.Event) -> Callable[[], None] | None:
    """Puts close_handler first among this console's handlers (Windows only); returns what takes it away again."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        handler = close_handler(stop, finished)
        native = kind(lambda event: bool(handler(int(event))))
        kernel32.SetConsoleCtrlHandler.argtypes = (kind, wintypes.BOOL)
        kernel32.SetConsoleCtrlHandler.restype = wintypes.BOOL
        if not kernel32.SetConsoleCtrlHandler(native, True):
            return None
    except (OSError, AttributeError, ValueError):
        return None

    def undo() -> None:
        kernel32.SetConsoleCtrlHandler(native, False)
    return undo


def _catch_stops(stop: threading.Event) -> list[tuple[int, object]]:
    """Each stop signal only asks the loop to stop. A hang-up that was being ignored (nohup) stays ignored."""
    previous: list[tuple[int, object]] = []
    for name in STOP_SIGNALS:
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            if name != "SIGINT" and signal.getsignal(sig) == signal.SIG_IGN:
                continue
            previous.append((sig, signal.signal(sig, lambda *_: stop.set())))
        except (OSError, ValueError, RuntimeError):
            pass
    return previous


# ---- the connection ----
class Source:
    """The daemon's stream, read by a thread that puts the parts in a bounded queue: when the encoder falls behind, the
    oldest are dropped and counted (None at the end, an exception when the line broke)."""

    def __init__(self, conn: http.client.HTTPConnection, reply: http.client.HTTPResponse,
                 sock: socket.socket | None = None) -> None:
        self.conn, self.reply, self.sock = conn, reply, sock  # (conn.sock is None once a response took the line over)
        self.items: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self.dropped = 0
        self._stop = threading.Event()
        self.last_data = time.monotonic()  # when the line last gave anything, a keep-alive too
        self._thread = threading.Thread(target=self._run, name="record-video-reader", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _put(self, item) -> None:
        while True:
            try:
                self.items.put_nowait(item)
                return
            except queue.Full:
                try:
                    old = self.items.get_nowait()
                except queue.Empty:
                    continue
                if isinstance(old, Part) and old.jpeg:
                    self.dropped += 1

    def _run(self) -> None:
        parser = StreamParser()
        try:
            while not self._stop.is_set():
                chunk = self.reply.read1(65536)  # (no socket timeout: see connect)
                if not chunk:
                    break
                self.last_data = time.monotonic()
                for part in parser.feed(chunk):
                    self._put(part)
        except Exception as e:  # noqa: BLE001 - handed to the reader of the queue
            if not self._stop.is_set():
                self._put(e)
                return
        self._put(None)

    def close(self) -> None:
        """Stop reading, even a read that is blocked in the reader thread. A shutdown wakes it on Linux and macOS; on
        Windows only really closing the socket does, and socket.close() waits while the response's reader still holds it
        (hence the private _real_close)."""
        self._stop.set()
        if self.sock is not None:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                getattr(self.sock, "_real_close", self.sock.close)()
            except OSError:
                pass
        try:
            self.conn.close()
        except Exception:  # noqa: BLE001
            pass


def connect(timeout: float = 10.0) -> Source:
    """A proved connection to the daemon's `/stream?for=recording`. Raises RuntimeError with a plain message."""
    from . import client, store
    info = store.read_serve_info()
    if not isinstance(info.get("port"), int) or not isinstance(info.get("token"), str) or not info["token"]:
        raise RuntimeError("tapwright serve isn't running (or its address file is unreadable): start it with "
                           "`tapwright serve`.")
    try:
        conn = client._prove(info, timeout)
    except client.DaemonError as e:
        raise RuntimeError(str(e)) from None
    except (OSError, http.client.HTTPException) as e:
        raise RuntimeError(f"can't reach tapwright serve ({type(e).__name__}); start it with `tapwright serve`.") from None
    sock = conn.sock  # (kept: a response that ends with the line closing takes it from the connection)
    try:
        conn.request("GET", "/stream?for=recording", headers={"Authorization": f"Bearer {info['token']}"})
        reply = conn.getresponse()
    except (OSError, http.client.HTTPException) as e:
        conn.close()
        raise RuntimeError(f"tapwright serve closed the stream ({type(e).__name__})") from None
    if reply.status != 200:
        conn.close()
        raise RuntimeError(f"tapwright serve refused the stream (HTTP {reply.status})")
    if reply.getheader("X-Hides") != HIDES:
        conn.close()
        raise RuntimeError("this tapwright serve can't leave Notification Center out of a recording (it is older): "
                           "stop it with `tapwright serve --stop` and start it again, then record")
    if sock is not None:
        # No read timeout. On Python 3.10 a buffered HTTP response whose read timed out can never be read again, so a
        # timeout can't be used to poll: the daemon's keep-alives show the line is alive (Source.last_data, and the
        # silence limit in run), and closing the line stops a read that is blocked.
        sock.settimeout(None)
    return Source(conn, reply, sock)


# ---- the command ----
def check_args(out: str, seconds: float | None, fps: int | None) -> tuple[Path, str | None]:
    """The output path and a mistake in the arguments (None when there is none)."""
    path = Path(out).expanduser()
    problem = _value_problem(path, seconds, fps)
    if problem:
        return path, problem
    if path.exists():
        return path, f"{path} already exists: choose another name, or delete it"
    if sidecar_path(path).exists():
        return path, f"{sidecar_path(path)} already exists: choose another name, or delete it"
    return path, None


def _value_problem(path: Path, seconds: float | None, fps: int | None) -> str | None:
    if path.suffix.lower() != ".mp4":
        return "--out must end in .mp4"
    if seconds is not None and not (0 < seconds <= MAX_SECONDS):
        return f"--seconds must be more than 0 and at most {MAX_SECONDS:g}"
    if fps is not None and not (1 <= fps <= MAX_FPS):
        return f"--fps must be from 1 to {MAX_FPS}"
    return None


def _reserve(*paths: Path) -> list[Path]:
    """Make each path exist, exclusively: of two runs with the same name, only one gets it. Raises FileExistsError."""
    made: list[Path] = []
    try:
        for p in paths:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "x"):
                pass
            made.append(p)
    except BaseException:
        for p in made:
            _unlink(p)
        raise
    return made


def _unlink(p: Path) -> None:
    try:
        p.unlink()
    except OSError:
        pass


def _why(e: BaseException) -> str:
    if isinstance(e, OSError) and e.errno == errno.ENOSPC:
        return "the disk is full"
    return f"{type(e).__name__}: {e}"


def run(out: str, seconds: float | None = None, fps: int | None = None, *,
        connect_fn: Callable[[], Source] = connect, writer_factory: Callable[[Path], Mp4Writer] = Mp4Writer,
        clock: Callable[[], int] = now_ms, mono: Callable[[], float] = time.monotonic,
        say: Callable[[str], None] | None = None, recover: bool = False) -> int:
    say = say or (lambda text: print(text, flush=True))

    def tell(text: str) -> None:
        print(f"tapwright record-video: {text}", file=sys.stderr, flush=True)

    first = _value_problem(Path(out).expanduser(), None if recover else seconds, None if recover else fps)
    if first:
        tell(first)
        return 2
    # a killed run's take is saved first: it would be lost, and its empty files would keep the name taken
    saved, left, emptied, live = recover_leftovers(Path(out).expanduser(), tell)
    if recover:
        if not saved and not left and not emptied:
            tell(f"nothing to recover next to {Path(out).expanduser()}"
                 + (" (a recording to it is still going)" if live else ""))
            return 1
        return 0 if not left else 1
    path, problem = check_args(out, seconds, fps)
    if problem:
        print(f"tapwright record-video: {problem}", file=sys.stderr)
        return 2
    if not video.available():
        print(NEED_PYAV, file=sys.stderr)
        return 2
    side = sidecar_path(path)
    mark = starting_name(path, os.getpid())
    try:
        # (2.1.3, review 212 L5) the mark first: until this run's .part files exist, it tells another run's recovery
        # that the placeholders are this run's, not a killed run's
        path.parent.mkdir(parents=True, exist_ok=True)
        mark.touch()
        reserved = _reserve(path, side)
    except FileExistsError:
        _unlink(mark)
        print(f"tapwright record-video: {path} (or its frame list) was just made by another run: choose another name",
              file=sys.stderr)
        return 2
    except OSError as e:
        _unlink(mark)
        print(f"tapwright record-video: can't make {path} ({e.strerror or e})", file=sys.stderr)
        return 1
    committed = False
    closed = video_saved = False  # (2.1.3, review 213 L4) how far the finish got: a whole take is never deleted
    writer = sidecar = source = None
    previous: list[tuple[int, object]] = []
    undo_close = None
    stop, finished = threading.Event(), threading.Event()
    on_main = threading.current_thread() is threading.main_thread()
    try:
        try:
            source = connect_fn()
        except RuntimeError as e:
            print(f"tapwright record-video: {e}", file=sys.stderr)
            return 1
        started, started_mono = clock(), mono()

        def elapsed_ms() -> int:
            return max(0, round((mono() - started_mono) * 1000))

        try:
            writer = writer_factory(path)
            sidecar = Sidecar(side, path.name, started)
            _unlink(mark)  # (its frames .part shows the run is going now)
        except OSError as e:
            print(f"tapwright record-video: can't start the files ({_why(e)}); nothing was saved", file=sys.stderr)
            return 1
        recorder = Recorder(writer, started, fps, sink=sidecar.add, start_mono_ms=round(started_mono * 1000))
        if on_main:  # a stop only asks the loop to stop: it never lands inside the encoder, nor in the finishing
            previous = _catch_stops(stop)
            undo_close = _guard_console_close(stop, finished)
        source.start()
        say("Recording the live view" + (f" for {seconds:g} s" if seconds else "") + ". Press Ctrl+C to stop. "
            "It shows whatever is on the phone's screen, so use test data.")
        tell(stop_words(os.getpid(), bool(seconds), sys.platform == "win32")
             + ". A background shell with a time limit (an agent's "
             "command, a CI step) may end it first: give that limit more than --seconds, or run it in a terminal of its "
             f"own. If it is ended anyway, what it recorded up to about the last second stays in {path.name}.<id>.part: "
             f"`tapwright record-video --out {path} --recover` (or the next recording to {path.name}) saves it as "
             f"{recovered_name(path).name}.")
        first_note = mono() + NO_FRAME_NOTE
        told_hidden = told_none = False
        failure: BaseException | None = None
        try:
            while not stop.is_set():
                wait = 0.02 if recorder.pending_wait else 0.1
                if seconds:
                    left = seconds - elapsed_ms() / 1000
                    if left <= 0:
                        break
                    wait = min(wait, left)
                try:
                    item = source.items.get(timeout=wait)
                except queue.Empty:
                    recorder.tick(started + elapsed_ms())
                    heard = getattr(source, "last_data", None)
                    if heard is not None and time.monotonic() - heard > SILENCE_LIMIT:
                        failure = TimeoutError("the live view's stream went silent")
                        break
                    if not told_none and not recorder.count and mono() > first_note:
                        told_none = True
                        print("tapwright record-video: no picture yet (is the phone connected, and the screen shown?)",
                              file=sys.stderr, flush=True)
                    continue
                if item is None:
                    break
                if isinstance(item, Exception):
                    failure = item
                    break
                recorder.add(item, clock())
                recorder.tick(started + elapsed_ms(), idle=False)  # (H1: a frame just came; never a repeat here)
                if recorder.hidden_seen and not told_hidden:
                    told_hidden = True
                    print("tapwright record-video: the live view is leaving frames out (Notification Center may be "
                          "open, or the phone is being unlocked); the video holds the last picture until it is shown again", file=sys.stderr, flush=True)
        except KeyboardInterrupt:  # (a thread that can't take the signal handler)
            pass
        except Exception as e:  # noqa: BLE001 - an encoder or disk error: finish what is written
            failure = e
        source.close()
        ended = clock()
        end_ms = elapsed_ms()
        try:
            while True:  # the parts still queued arrived before the stop: they go in the video too
                try:
                    item = source.items.get_nowait()
                except queue.Empty:
                    break
                if isinstance(item, Part) and failure is None:
                    recorder.add(item, ended)
            recorder.finish(end_ms)
            if not recorder.count:
                print("tapwright record-video: nothing was recorded"
                      + (f" ({_why(failure)})" if failure is not None else " (no picture came from the live view)"),
                      file=sys.stderr)
                return 1
            end_ms = max(end_ms, recorder.video_end)
            writer.close(end_ms)
            sidecar.close(ended, end_ms, writer.size, source.dropped)
            closed = True
            writer.commit()
            video_saved = True
            sidecar.commit()
            committed = True
            kept = getattr(writer, "kept_fragmented", None)
            if kept is not None:
                print(f"tapwright record-video: {path} is kept as a fragmented MP4 (it couldn't be copied into a plain "
                      f"one: {kept}); it plays, but some players show no length or seek slowly", file=sys.stderr)
        except Exception as e:  # noqa: BLE001 - a file that can't be finished is deleted, never half-saved
            if video_saved:  # (review 213 L4) the video is whole under its name: only its frame list is missing
                print(f"tapwright record-video: {path} is saved, but its frame list couldn't be put under its name "
                      f"({_why(e)}); it is left as {sidecar.part}", file=sys.stderr)
            elif closed:  # the whole take is in its .part: kept, never deleted for a failed rename
                print(f"tapwright record-video: couldn't put the take under its name ({_why(e)}); it is kept whole as "
                      f"{writer.part}: run record-video --recover with the same --out to save it", file=sys.stderr)
            else:
                print(f"tapwright record-video: couldn't finish the file ({_why(e)}); nothing was saved", file=sys.stderr)
            return 1
        if failure is not None:
            print(f"tapwright record-video: stopped early ({_why(failure)}); what came before is saved", file=sys.stderr)
        say(f"Saved {path}")
        say(f"Frame times: {side}")
        say(f"Length {end_ms / 1000:.1f} s, {recorder.count} frames"
            + (f" ({recorder.dropped} left out by --fps)" if recorder.dropped else "")
            + (f" ({source.dropped} dropped because encoding fell behind)" if source.dropped else "") + ".")
        return 0
    finally:
        for sig, handler in reversed(previous):
            try:
                signal.signal(sig, handler if handler is not None else signal.SIG_DFL)
            except (OSError, ValueError, RuntimeError, TypeError):
                pass
        if source is not None:
            source.close()
        if not committed:
            if not closed:  # (review 213 L4) once both files were finished, their .part files are the take: kept
                for part in (writer, sidecar):
                    if part is not None:
                        part.abandon()
            for p in reserved:
                if not (video_saved and p == path):  # a video already under its name is the take itself
                    _unlink(p)
        _unlink(mark)
        if undo_close is not None:
            undo_close()
        finished.set()  # (a console that is closing may end the process now)


def main(a) -> int:
    if getattr(a, "recover", False):
        return run(a.out, a.seconds, a.fps, recover=True)
    return run(a.out, a.seconds, a.fps)
