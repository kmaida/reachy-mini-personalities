"""RMO's camera: the frames it reads, and the one picture it sends when asked to look.

The daemon owns the camera and runs it the whole time; an app reads its frames
through the SDK (`mini.media`, a local socket, 1920x1080 on the Lite). `Camera`
keeps that reader open while RMO is awake and closed while it naps, so a
napping RMO reads nothing.

Two things use a frame, and neither keeps it:

  a picture   when someone asks RMO to look: a small JPEG held in memory, made
              here, handed to brain.py for the one request that needs it, and
              dropped. Nothing writes it to disk or to the log; the log says
              only that a picture was taken and how big it is.
  a face      when a line reaches Claude, faces.py checks the frame on this
              Mac for faces RMO was asked to learn. The frame goes nowhere.

The picture is
  small    960 pixels wide, so the request stays quick (see the README for
           the sizes tried)
  lifted   a frame that is still dark is brightened before it is packed. A
           frame that is already bright enough is left as it is.

The house is dim, and as it ships the camera must keep 60 frames a second, so
no frame gets more than a sixtieth of a second of light and a dim room comes
out almost black. `slow_in_dim_light` tells the camera it may take longer over
each frame; the app calls it once when it starts (the camera forgets it when
it loses power). The brightening is left for whatever is still dark after that.

When a picture is taken is not decided here: gate.py's `asks_to_look` and
brain.py's LOOK_MARKER decide that, and app.py holds the head still first.
"""

from __future__ import annotations

import logging
import math
import subprocess
import time
from pathlib import Path

import numpy as np

log = logging.getLogger("rmo.camera")

WIDTH = 960  # pixels across; the height follows the frame's shape
QUALITY = 80  # JPEG quality
PICTURE_WAIT_S = 1.0  # how long a picture waits for a frame; anything else takes what is there

# Brightening. The brightest pixels are stretched up to WHITE (never by more
# than MAX_GAIN, which would only be noise), then the middle of the picture is
# raised toward MIDDLE with a gamma curve, never steeper than MIN_GAMMA.
WHITE, MIDDLE = 235.0, 100.0
MAX_GAIN, MIN_GAMMA = 8.0, 0.45

DIM_TOOL = Path(__file__).resolve().parent.parent / "camera_dim"  # built from camera_dim.c, which says how


def slow_in_dim_light(tool: Path = DIM_TOOL) -> None:
    """Tell the camera it may slow its frame rate in a dim room, so that each
    frame gets more light. If that can't be done RMO sees as it did before,
    and the log says why."""
    try:
        done = subprocess.run([str(tool), "1"], capture_output=True, text=True, errors="replace", timeout=3)
    except (OSError, subprocess.TimeoutExpired) as e:
        problem = str(e)
    else:
        if done.returncode == 0 and done.stdout.strip() == "1":
            log.info("the camera may slow down in dim light")
            return
        problem = done.stderr.strip() or f"camera_dim answered {done.stdout.strip()!r} and ended with {done.returncode}"
    log.warning("couldn't let the camera slow down in dim light, so dark rooms stay dark: %s", problem)


def lift_table(frame: np.ndarray) -> np.ndarray | None:
    """The table that brightens this frame (new value = table[old value]), or
    None if the frame is bright enough as it is."""
    sample = frame[::8, ::8] if frame.shape[1] > 960 else frame[::3, ::3]  # a few thousand pixels are plenty
    sample = sample.max(axis=2).astype(np.float32)
    top, middle = max(1.0, float(np.percentile(sample, 99))), max(1.0, float(np.median(sample)))
    gain = min(MAX_GAIN, max(1.0, WHITE / top))
    lit = min(0.99, middle * gain / 255.0)
    gamma = 1.0 if lit * 255.0 >= MIDDLE else max(MIN_GAMMA, math.log(MIDDLE / 255.0) / math.log(lit))
    if gain == 1.0 and gamma == 1.0:
        return None
    return (255.0 * np.clip(np.arange(256) * gain / 255.0, 0.0, 1.0) ** gamma).astype(np.uint8)


def lift(frame: np.ndarray) -> tuple[np.ndarray, bool]:
    """The frame, brightened if it is dark, and whether it was."""
    table = lift_table(frame)
    return (frame, False) if table is None else (table[frame], True)


def to_jpeg(frame: np.ndarray) -> tuple[bytes, int, int]:
    """A BGR frame as a JPEG WIDTH pixels across, in memory, with its size.
    GStreamer does the scaling and packing: the SDK already brings it, and
    RMO's environment has no other image library. (It reads the frame's rows
    back to back, which is right for widths that divide by four, as the
    camera's do.)"""
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    h, w = frame.shape[:2]
    width = min(WIDTH, w)
    height = max(2, round(h * width / w / 2) * 2)
    pipeline = Gst.parse_launch(
        f"appsrc name=src caps=video/x-raw,format=BGR,width={w},height={h},framerate=1/1 ! videoconvert ! videoscale"
        f" ! video/x-raw,width={width},height={height} ! jpegenc quality={QUALITY} ! appsink name=sink sync=false")
    try:
        pipeline.set_state(Gst.State.PLAYING)
        src = pipeline.get_by_name("src")
        src.emit("push-buffer", Gst.Buffer.new_wrapped(np.ascontiguousarray(frame).tobytes()))
        src.emit("end-of-stream")
        sample = pipeline.get_by_name("sink").emit("try-pull-sample", Gst.SECOND)
        if sample is None:
            raise RuntimeError("the JPEG encoder gave nothing")
        buffer = sample.get_buffer()
        return buffer.extract_dup(0, buffer.get_size()), width, height
    finally:
        pipeline.set_state(Gst.State.NULL)


class Camera:
    def __init__(self, media):
        """`media` is the robot's `mini.media`. The SDK opens its camera
        reader when the app connects; it is closed here until `open`."""
        self.media = media
        self.is_open = True
        self.close()

    def open(self) -> None:
        """RMO is awake: read the camera."""
        if self.is_open or self.media.camera is None:
            return
        try:
            self.media.camera.open()
            self.is_open = True
        except Exception as e:
            log.warning("couldn't open the camera reader: %s", e)

    def close(self) -> None:
        """RMO naps (or stops): read nothing."""
        try:
            if self.is_open and self.media.camera is not None:
                self.media.camera.close()
        except Exception as e:
            log.warning("couldn't close the camera reader: %s", e)
        self.is_open = False

    def frame(self, wait: float = 0.05) -> np.ndarray | None:
        """What the camera sees now (BGR), or None: the reader is closed, or
        no frame came within `wait` seconds. The wait is short unless asked:
        an ordinary line must not stand waiting for a camera that is stuck."""
        if not self.is_open:
            return None
        try:
            t0 = time.monotonic()
            frame = self.media.get_frame()
            while frame is None and time.monotonic() - t0 < wait:
                time.sleep(0.01)
                frame = self.media.get_frame()
            return None if frame is None else np.asarray(frame)
        except Exception as e:
            log.warning("couldn't read the camera: %s", e)
            return None

    def teaching_frame(self):
        """Pull from the same open SDK 1.16 reader, retaining presentation time.

        Camera.frame drops timestamps. Reject unsupported readers, late or
        unclocked frames instead of assuming the poll time is capture time.
        """
        if not self.is_open:
            raise ValueError("Camera is asleep.")
        reader = self.media.camera
        sink = getattr(reader, "_appsink_video", None)
        sample = sink.try_pull_sample(20_000_000) if sink is not None else None
        if sample is None:
            raise ValueError("No timestamped frame available.")
        buf = sample.get_buffer()
        pipeline = reader.pipeline
        now = pipeline.get_clock().get_time() - pipeline.get_base_time()
        if buf is None or not -20_000_000 <= now - buf.pts <= 200_000_000:
            raise ValueError("Camera frame is stale.")
        w, h = reader.resolution
        if buf.get_size() != w * h * 3:
            raise ValueError("Unsupported camera layout.")
        data = buf.extract_dup(0, buf.get_size())
        return buf.pts / 1e9, np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)

    def picture(self) -> bytes | None:
        """One picture, taken now: a small JPEG in memory. None if the camera
        gave no frame; the log says why."""
        t0 = time.monotonic()
        frame = self.frame(PICTURE_WAIT_S)
        if frame is None:
            log.warning("couldn't take a picture: no frame from the camera")
            return None
        try:
            frame, dark = lift(frame)
            jpeg, width, height = to_jpeg(frame)
        except Exception as e:
            log.warning("couldn't take a picture: %s", e)
            return None
        log.info("took a picture: %dx%d JPEG, %d bytes%s, in %.2fs", width, height, len(jpeg),
                 ", dark so brightened" if dark else "", time.monotonic() - t0)
        return jpeg
