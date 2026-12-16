"""Local teaching desk. Run python -m rmo_chat.teach --demo for isolated examples."""
import argparse
import json
import math
from pathlib import Path
import socket
import tempfile
import time

from .imitation import DIRECTORY, LIBRARY, SOCKET, exclusive, fingerprint, packet, private_directory
from .imitation_engine import PEAK_DEGREES, Curve, Store, compile_move, retime


class Review:
    """The user must see an entire preview of this exact saved revision before replay."""

    def __init__(self, store):
        self.store = store
        self.discard()

    def discard(self):
        self.entry = self.curve = self.move = self.approved = None
        self.expiry = 0.

    def stage(self, curve, entry=None):
        move = compile_move(curve)
        self.discard()
        self.entry, self.curve, self.move = entry, curve, move
        self.expiry = time.monotonic() + 180.

    def select(self, key):
        entry = self.store.get(key)
        self.stage(entry.curve, entry)

    def previewed(self):
        if self.curve and time.monotonic() < self.expiry:
            self.approved = self.curve

    def save(self, name, confirmed=False):
        if not self.approved or self.approved != self.curve or time.monotonic() >= self.expiry:
            raise ValueError("Preview the whole movement first.")
        entry = self.entry
        if entry and not confirmed:
            raise ValueError("Confirm replacement first.")
        saved = self.store.save(name, self.curve, replace_id=entry.id if entry else None,
                                revision=entry.revision if entry else None)
        self.stage(saved.curve, saved)

    def replay(self):
        e = self.entry
        if (not self.approved or not e or self.approved != e.curve or self.curve != e.curve
                or time.monotonic() >= self.expiry or self.store.get(e.id) != e):
            raise ValueError("Select and preview the saved revision again.")
        if self.move.retime_hint:
            raise ValueError(self.move.retime_hint)
        self.approved = None
        return dict(action="replay", id=e.id, revision=e.revision, digest=fingerprint(e))

    def delete(self):
        self.store.delete(self.entry.id, self.entry.revision)
        self.discard()


def example(gesture):
    def pulse(t):
        return math.sin(math.pi * t / 1.2) ** 2 if 0. < t < 1.2 else 0.

    return Curve(gesture, 4., tuple(pulse(i/10 - .6) + {"nod": .65, "tilt": 0., "shake": -1.}[gesture]
                                    * pulse(i/10 - 2.1) for i in range(41)))


def draw(canvas, curve, move, t):
    """A front view, with positive yaw toward the viewer's right."""
    canvas.delete("all")
    ink, teal = "#163a45", "#08766f"
    dance = curve.gesture == "dance"
    columns = list(zip(*curve.shape)) if dance else [curve.shape]
    span = PEAK_DEGREES * max(max(c) - min(c) for c in columns)
    canvas.create_text(24, 23, text=f"{curve.gesture.title()}    {curve.duration:.1f} s    {span:.1f}° range", anchor="w",
                       fill=ink, font=("Helvetica", 16, "bold"))
    deg = move.degrees(t)
    label = " / ".join(f"{v:+.1f}°" for v in deg) if dance else f"{deg:+.1f}°"
    canvas.create_text(508, 23, text=label, anchor="e", fill=teal, font=("Helvetica", 15))
    roll, pitch, yaw = map(math.radians, reversed(deg)) if dance else [math.radians(deg) if curve.gesture == k else 0. for k in ("tilt", "nod", "shake")]

    def point(x, y, z=0.):
        xx = x*math.cos(yaw) + z*math.sin(yaw)
        yy = y*math.cos(pitch) + z*math.sin(pitch)
        return 266 + xx*math.cos(roll) + yy*math.sin(roll), 132 + yy*math.cos(roll) - xx*math.sin(roll)

    for side in (-1, 1):
        canvas.create_line(*point(side*49, -42), *point(side*70, -78), width=4, fill=teal)
    corners = [point(x, y, 28) for x, y in [(-88,-50), (88,-50), (88,50), (-88,50)]]
    canvas.create_polygon(*corners, fill="#f9fcfa", outline=ink, width=3)
    for side in (-1, 1):
        x, y = point(side*39, -2, 90)
        canvas.create_oval(x-21, y-21, x+21, y+21, fill=ink, outline="")
        canvas.create_oval(x-7, y-12, x+1, y-4, fill="white", outline="")
    canvas.create_line(*point(0, 7, 60), *point(0, 23, 122), width=6, fill=teal)
    canvas.create_text(266, 207, text={"nod": "Pitch  ·  positive down", "tilt": "Roll  ·  positive left on screen",
                                      "dance": "Yaw (teal), pitch (blue), roll (red)", "shake": "Yaw  ·  positive right on screen"}[curve.gesture], fill=ink)
    canvas.create_line(28, 279, 504, 279, fill="#92a8ab")
    values = [move.degrees(curve.duration*i/200) for i in range(201)]
    for track, color in zip(zip(*values) if dance else [values], (teal, "#3259cc", "#ba3729")):
        canvas.create_line([(28+476*i/200, 279-6*v) for i, v in enumerate(track)], fill=color, width=3)
    x = 28+476*t/curve.duration
    canvas.create_line(x, 229, x, 329, fill="#ba5b29", width=2)
    for i in range(5):
        canvas.create_text(28+119*i, 341, text=f"{curve.duration*i/4:.1f}s", fill=ink)


class Desk:
    def __init__(self, root, directory, demo=False):
        import tkinter as tk
        from tkinter import messagebox, ttk
        self.confirm = messagebox.askyesno
        self.root, self.demo = root, demo
        private_directory(directory)
        self.lock = exclusive(directory / "desk.lock")
        self.socket_path = directory / SOCKET
        self.review = Review(Store(directory / LIBRARY))
        self.conn = self.preview_start = None
        self.buffer = b""
        self.entries = {}
        self.replace = None
        self.status = tk.StringVar(value="Offline examples only" if demo else "Choose a saved move or teach a new one.")
        root.title("RMO   /   Movement studio" + ("   ·   Offline demo" if demo else ""))
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda _: self.cancel())
        box = ttk.Frame(root, padding=18)
        box.pack()
        ttk.Label(box, text="Movement studio", font=("Helvetica", 22, "bold")).grid(row=0, column=0, sticky="w")
        self.canvas = tk.Canvas(box, width=532, height=360, bg="#eaf3f1", highlightthickness=0)
        self.canvas.grid(row=1, column=0, columnspan=2, pady=10)
        ttk.Label(box, text="Mirror view  ·  Hold still at both ends. Move only your head. One face in view.").grid(
            row=2, column=0, columnspan=2)
        self.choice = ttk.Combobox(box, state="readonly", width=28)
        self.choice.grid(row=3, column=0, pady=9, sticky="w")
        self.choice.bind("<<ComboboxSelected>>", lambda _: self.run(self.select))
        self.name, self.seconds = tk.StringVar(), tk.StringVar()
        fields = ttk.Frame(box)
        fields.grid(row=4, column=0, columnspan=2, sticky="w")
        ttk.Label(fields, text="Name").pack(side="left")
        ttk.Entry(fields, textvariable=self.name, width=26).pack(side="left", padx=6)
        ttk.Label(fields, text="Seconds").pack(side="left")
        ttk.Entry(fields, textvariable=self.seconds, width=6).pack(side="left", padx=6)
        actions = ttk.Frame(box)
        actions.grid(row=5, column=0, columnspan=2, pady=10)
        bottom = ttk.Frame(box)
        bottom.grid(row=6, column=0, columnspan=2)
        self.buttons = {}
        for parent, title, fn in [
            (fields, "Retime", self.retime), (actions, "Teach new", self.capture),
            (actions, "Replace", lambda: self.capture(True)), (actions, "Preview", self.preview),
            (actions, "Save", self.save), (actions, "Delete", self.delete),
            (bottom, "Replay once on RMO", self.play), (bottom, "Stop / discard  Esc", self.cancel)]:
            button = ttk.Button(parent, text=title, command=lambda f=fn: self.run(f))
            button.pack(side="left", padx=2)
            self.buttons[title] = button
        ttk.Label(box, textvariable=self.status, wraplength=512, justify="center", anchor="center").grid(
            row=7, column=0, columnspan=2, pady=12)
        if demo:
            for kind in ("nod", "shake", "tilt"):
                self.review.store.save(kind.title(), example(kind))
        self.refresh()
        self.empty()
        self.tick()

    def empty(self):
        self.canvas.delete("all")
        self.canvas.create_text(266, 157, text="Nod   /   Shake   /   Tilt", font=("Helvetica", 22, "bold"), fill="#163a45")
        self.canvas.create_text(266, 197, text="Select a gesture to preview its timing.", fill="#08766f")
        self.name.set("")
        self.seconds.set("")
        self.choice.set("")

    def refresh(self):
        self.entries = {f"{e.name}   ·   v{e.revision}": e.id for e in self.review.store.list()}
        self.choice["values"] = tuple(self.entries)

    def run(self, fn):
        # Double clicks and queued widget events must not cross state transitions.
        if (self.conn or self.preview_start is not None) and fn != self.cancel:
            return
        try:
            fn()
        except ValueError as err:
            self.status.set(str(err))
        except (OSError, KeyError):
            self.cancel()
            self.status.set("Unavailable. Check the local app or library.")

    def select(self):
        self.review.select(self.entries[self.choice.get()])
        self.show()

    def show(self):
        r = self.review
        self.name.set(r.entry.name if r.entry else "")
        self.choice.set(f"{r.entry.name}   ·   v{r.entry.revision}" if r.entry else "")
        self.seconds.set(str(round(r.curve.duration, 4)))
        self.preview()

    def preview(self):
        if not self.review.curve:
            raise ValueError("Choose a movement first.")
        self.review.approved = None
        self.preview_start = self.last_frame = time.monotonic()
        self.status.set("Preview only. RMO stays still.")

    def retime(self):
        r = self.review
        try:
            duration = float(self.seconds.get())
        except ValueError:
            raise ValueError(f"Enter a duration from 2 to {r.curve.limit:g} seconds.") from None
        r.stage(retime(r.curve, duration), r.entry)
        self.preview()

    def save(self):
        r = self.review
        if not r.curve or self.seconds.get() != str(round(r.curve.duration, 4)):
            raise ValueError("Apply the new duration with Retime before saving.")
        if r.entry and not self.confirm("Replace movement", "Save over the selected revision?"):
            return
        r.save(self.name.get(), confirmed=True)
        self.refresh()
        self.show()

    def delete(self):
        if self.confirm("Delete movement", "Delete this movement and its saved timing?"):
            self.review.delete()
            self.refresh()
            self.cancel()

    def capture(self, replace=False):
        self.replace = self.review.entry if replace else None
        self.review.discard()
        self.preview_start = None
        self.empty()
        self.request(dict(action="capture"))

    def play(self):
        if self.confirm("Physical replay", "Is the space clear and someone at the stop control? Replay once?"):
            self.request(self.review.replay())

    def request(self, req):
        if self.demo or self.conn:
            raise ValueError("No robot connection in demo mode.")
        self.conn = socket.socket(socket.AF_UNIX)
        self.conn.settimeout(.15)
        self.conn.connect(str(self.socket_path))
        self.conn.sendall(packet(at=time.monotonic(), **req))
        self.conn.setblocking(False)
        self.deadline = time.monotonic() + 1.
        self.status.set("Waiting for idle RMO…")
        self.progress = None

    def disconnect(self):
        if self.conn:
            self.conn.close()
        self.conn = self.replace = None
        self.buffer = b""

    def cancel(self):
        self.disconnect()
        self.review.discard()
        self.preview_start = None
        self.empty()
        self.status.set("Stopped. No pending movement.")

    def close(self):
        self.cancel()
        self.lock.close()
        self.root.destroy()

    def receive(self, now):
        if now > self.deadline:
            raise OSError
        try:
            data = self.conn.recv(8192)
        except BlockingIOError:
            data = None
        if data == b"" or len(self.buffer) > 16384:
            raise OSError
        if data:
            self.buffer += data
        while b"\n" in self.buffer:
            raw, self.buffer = self.buffer.split(b"\n", 1)
            msg = json.loads(raw)
            if "error" in msg:
                self.cancel()
                self.status.set(msg["error"])
                return
            state = msg["state"]
            if state == "settling":
                self.deadline = now + 14.
                self.status.set("Settling. Wait for the countdown.")
            elif state in ("countdown", "playing"):
                if state == "playing":
                    self.deadline = msg["start"] + msg["duration"] + 1.
                self.progress = (state, msg["start"], msg["duration"])
            elif state == "review":
                row = msg["curve"]
                curve = Curve(row["gesture"], row["duration"], tuple(tuple(v) if isinstance(v, list) else v for v in row["shape"]))
                self.review.stage(curve, self.replace)
                self.disconnect()
                self.show()
                return
            elif state == "finished":
                self.disconnect()
                self.status.set("Replay ended. Preview again for another replay.")
                return
            else:
                raise OSError
        if self.progress:
            state, start, seconds = self.progress
            age = now - start
            if age < 0:
                self.status.set(f"Get ready   {math.ceil(-age)}")
            elif state == "playing":
                self.status.set("Physical replay   ·   Esc to stop")
            elif age < .5 or age >= seconds - .5:
                self.status.set("Hold still facing forward")
            else:
                self.status.set(f"Demonstrate now   ·   {seconds-.5-age:.1f} s left")

    def tick(self):
        now = time.monotonic()
        r = self.review
        if self.conn:
            try:
                self.receive(now)
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                self.cancel()
                self.status.set("Connection unavailable. Check the local app or try again when idle.")
        elif r.curve and now >= r.expiry:
            self.cancel()
        elif self.preview_start is not None:
            # A suspended window must not skip straight to replay approval.
            if now - self.last_frame > .25:
                self.preview_start = None
                self.status.set("Preview interrupted. Choose Preview to watch it again.")
            else:
                self.last_frame = now
                t = min(r.curve.duration, now - self.preview_start)
                draw(self.canvas, r.curve, r.move, t)
                if t >= r.curve.duration:
                    self.preview_start = None
                    r.previewed()
                    self.status.set(r.move.retime_hint or "Preview complete. Save changes or select another move.")
        busy = bool(self.conn or self.preview_start is not None)
        self.choice.configure(state="disabled" if busy else "readonly")
        for title, button in self.buttons.items():
            enabled = not busy
            if title in ("Replace", "Delete"):
                enabled &= bool(r.entry)
            if title in ("Preview", "Retime", "Save"):
                enabled &= bool(r.curve)
            if title in ("Teach new", "Replace", "Replay once on RMO"):
                enabled &= not self.demo
            if title == "Replay once on RMO":
                enabled &= bool(r.entry and not r.move.retime_hint and r.approved == r.entry.curve and self.name.get() == r.entry.name
                                and self.seconds.get() == str(round(r.entry.curve.duration, 4)))
            button.configure(state="normal" if enabled or title.startswith("Stop") else "disabled")
        self.root.after(30, self.tick)


def main():
    import tkinter as tk
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="temporary examples without app communication")
    options = parser.parse_args()
    root = tk.Tk()
    if options.demo:
        with tempfile.TemporaryDirectory() as tmp:
            Desk(root, Path(tmp), True)
            root.mainloop()
    else:
        Desk(root, DIRECTORY)
        root.mainloop()


if __name__ == "__main__":
    main()
