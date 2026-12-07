"""RMO's eyes: one picture from the robot's camera, when someone asks it to look.

The daemon owns the camera and runs it the whole time; an app reads its frames
through the SDK (`mini.media`, a local socket, 1920x1080 on the Lite). The SDK
starts reading as soon as the app connects. RMO has no use for the feed between
looks, so `Camera` closes that reader at once and opens it only for the moment
of a picture: measured on 2026-12-06, opening it, taking a frame and closing it
again takes about 0.18 seconds, 40 times out of 40.

A picture is a small JPEG held in memory: made here, handed to brain.py for the
one request that needs it, and dropped. Nothing in this file writes it to disk
or to the log; the log says only that a picture was taken and how big it is.

  small    960 pixels wide, so the request stays quick (see the README for
           the sizes tried)
  lifted   a dim room comes out almost black (the camera doesn't turn its own
           exposure up far enough), so a dark frame is brightened before it is
           packed. A frame that is already bright enough is left as it is.

When a picture is taken is not decided here: gate.py's `asks_to_look` and
brain.py's LOOK_MARKER decide that, and app.py holds the head still first.
"""

from __future__ import annotations

import logging
import math
import time

import numpy as np

log = logging.getLogger("rmo.camera")

WIDTH = 960  # pixels across; the height follows the frame's shape
QUALITY = 80  # JPEG quality
FRAME_WAIT_S = 1.0  # how long to wait for a frame once the reader is open

# Brightening. The brightest pixels are stretched up to WHITE (never by more
# than MAX_GAIN, which would only be noise), then the middle of the picture is
# raised toward MIDDLE with a gamma curve, never steeper than MIN_GAMMA.
WHITE, MIDDLE = 235.0, 100.0
MAX_GAIN, MIN_GAMMA = 8.0, 0.45


def lift(frame: np.ndarray) -> tuple[np.ndarray, float]:
    """The frame brightened if it is dark, and by how much its middle rose
    (1.0: it was left alone)."""
    sample = frame[::8, ::8].max(axis=2).astype(np.float32)  # every eighth pixel is plenty
    top, middle = max(1.0, float(np.percentile(sample, 99))), max(1.0, float(np.median(sample)))
    gain = min(MAX_GAIN, max(1.0, WHITE / top))
    lit = min(0.99, middle * gain / 255.0)
    gamma = 1.0 if lit * 255.0 >= MIDDLE else max(MIN_GAMMA, math.log(MIDDLE / 255.0) / math.log(lit))
    if gain == 1.0 and gamma == 1.0:
        return frame, 1.0
    table = (255.0 * np.clip(np.arange(256) * gain / 255.0, 0.0, 1.0) ** gamma).astype(np.uint8)
    return table[frame], float(table[int(middle)]) / middle


def to_jpeg(frame: np.ndarray, width: int = WIDTH, quality: int = QUALITY) -> tuple[bytes, int, int]:
    """A BGR frame as a JPEG `width` pixels across, in memory, with its size.
    GStreamer does the scaling and packing: the SDK already brings it, and
    RMO's environment has no other image library."""
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    h, w = frame.shape[:2]
    width = min(width, w)
    height = max(2, round(h * width / w / 2) * 2)
    pipeline = Gst.parse_launch(
        f"appsrc name=src caps=video/x-raw,format=BGR,width={w},height={h},framerate=1/1 ! videoconvert ! videoscale"
        f" ! video/x-raw,width={width},height={height} ! jpegenc quality={quality} ! appsink name=sink sync=false")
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
        """`media` is the robot's `mini.media`. Its camera reader is closed
        here and stays closed except while `picture` runs."""
        self.media = media
        self._closed()

    def _closed(self) -> None:
        try:
            if self.media.camera is not None:
                self.media.camera.close()
        except Exception as e:
            log.warning("couldn't close the camera reader: %s", e)

    def picture(self) -> bytes | None:
        """One picture, taken now: a small JPEG in memory. None if the camera
        gave no frame; the log says why."""
        t0 = time.monotonic()
        try:
            if self.media.camera is None:
                raise RuntimeError("this robot has no camera the app can read")
            self.media.camera.open()
            try:
                frame = self.media.get_frame()
                while frame is None and time.monotonic() - t0 < FRAME_WAIT_S:
                    time.sleep(0.01)
                    frame = self.media.get_frame()
            finally:
                self._closed()
            if frame is None:
                raise RuntimeError("no frame came")
            frame, lifted = lift(np.asarray(frame))
            jpeg, width, height = to_jpeg(frame)
        except Exception as e:
            log.warning("couldn't take a picture: %s", e)
            return None
        log.info("took a picture: %dx%d JPEG, %d bytes%s, in %.2fs", width, height, len(jpeg),
                 f", dark so brightened {lifted:.1f}x" if lifted > 1.0 else "", time.monotonic() - t0)
        return jpeg
