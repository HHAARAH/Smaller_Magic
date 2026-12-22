"""Camera capture + MediaPipe hand landmarks + gesture state machine + rune tracing (worker thread).

Casting model: every spell is a (prep gesture -> release gesture) combo declared in rooms.SPELLS.
  - Hold a "prep" gesture (Fist / Scissors / Palm / Point) to arm it.
  - Switch to the matching release gesture to cast. After a cast you must change gesture again
    (or keep holding the release gesture for HOLD_REARM seconds) before it can arm as a new prep.
  - In rune mode (entered with F near a rune lock) casting is suppressed and the index fingertip
    stroke is collected and classified against the rune templates.
"""
import contextlib
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from collections import deque

os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "magic_hand_mpl"))

import numpy as np

import rune
from rooms import GESTURE_LABEL, PREP_GESTURES, SPELL_BY_COMBO

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL = os.path.join(HERE, "assets", "models", "hand_landmarker.task")

# How long (seconds) a gesture must stay stable before it is confirmed.
STABLE_TIME = {"fist": 0.10, "scissors": 0.15, "palm": 0.15, "point": 0.20}
LOST_TIMEOUT = 0.35   # READY is cancelled if the hand stays out of frame longer than this
HOLD_REARM = 0.60     # holding a release gesture this long turns it into the next prep
TRACE_MIN_STEP = 0.004  # minimum fingertip movement (normalised) between recorded stroke points
TRACE_SMOOTH = 0.55     # EMA weight for new fingertip samples (higher = more responsive, less smooth)
TRACE_MAX_POINTS = 600

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]

PANEL_W, PANEL_H = 320, 240


def finger_flags(pts):
    """Return (index, middle, ring, pinky) extended flags from the 21 hand landmarks."""
    pts = np.asarray(pts, dtype=np.float32)
    wrist = pts[0]

    def d(i):
        return float(np.linalg.norm(pts[i] - wrist))

    return (d(8) > d(6) * 1.12, d(12) > d(10) * 1.12, d(16) > d(14) * 1.12, d(20) > d(18) * 1.12)


def classify_flags(flags):
    index, middle, ring, pinky = flags
    if not (index or middle or ring or pinky):
        return "fist"
    if index and middle and not ring and not pinky:
        return "scissors"
    if index and middle and ring:  # 3-4 extended fingers count as an open palm
        return "palm"
    if index and not middle and not ring and not pinky:
        return "point"
    return "other"


def classify_landmarks(pts):
    """Classify a hand pose from 21 MediaPipe landmarks (metric world landmarks preferred)."""
    return classify_flags(finger_flags(pts))


class GestureFSM:
    """Debounced prep -> release combo state machine with rune-mode suppression."""

    def __init__(self):
        self.present = False      # is a hand visible in the current frame
        self.raw = "none"         # instant classification of the current frame
        self.gesture = None       # confirmed gesture (None until something is stable)
        self.armed_prep = None    # prep gesture currently armed (Fist / Scissors / Palm / Point)
        self.spent = None         # release gesture just used to cast; locked until gesture changes
        self.spent_since = 0.0
        self.candidate = None
        self.cand_since = 0.0
        self.last_hand = -10.0
        self.last_cast = None
        self.last_cast_time = -10.0
        self._suppressed = False

    @property
    def armed(self):
        return self.armed_prep is not None

    def update(self, raw, t, allow_cast=True):
        """Feed one frame classification (raw=None when no hand is detected).

        Returns events: ("arm", prep_gesture) or ("cast", spell_id).
        """
        events = []
        if raw is None:
            self.present = False
            self.raw = "none"
            self.candidate = None
            if t - self.last_hand > LOST_TIMEOUT:
                self.gesture = None
                self.armed_prep = None
                self.spent = None
            return events

        self.present = True
        self.last_hand = t
        self.raw = raw

        if not allow_cast:
            self.armed_prep = None
            self.spent = None
            self._suppressed = True
        elif self._suppressed:
            self._suppressed = False
            if self.gesture in PREP_GESTURES:
                self.armed_prep = self.gesture
                events.append(("arm", self.gesture))

        if raw == "other" or raw not in GESTURE_LABEL:
            self.candidate = None
            return events
        if self.gesture == raw:
            self.candidate = None
            if allow_cast:
                self._maybe_rearm(t, events)
            return events
        if self.candidate != raw:
            self.candidate = raw
            self.cand_since = t
            return events
        if t - self.cand_since < STABLE_TIME.get(raw, 0.15):
            return events

        self.gesture = raw
        self.candidate = None
        if not allow_cast:
            self.armed_prep = None
            self.spent = None
            return events
        if raw == self.spent:
            return events
        self.spent = None
        if self.armed_prep is not None:
            if raw != self.armed_prep:
                spell = SPELL_BY_COMBO.get((self.armed_prep, raw))
                if spell is not None:
                    self.armed_prep = None
                    self.spent = raw
                    self.spent_since = t
                    self.last_cast = spell
                    self.last_cast_time = t
                    events.append(("cast", spell))
                    return events
                self.armed_prep = None
        if raw in PREP_GESTURES:
            self.armed_prep = raw
            events.append(("arm", raw))
        return events

    def _maybe_rearm(self, t, events):
        if self.spent is not None and self.spent == self.gesture and (t - self.spent_since) >= HOLD_REARM:
            g = self.spent
            self.spent = None
            if g in PREP_GESTURES and self.armed_prep is None:
                self.armed_prep = g
                events.append(("arm", g))


class RuneTracer:
    """Explicit rune drawing session.

    Holding the draw key (Space) starts collecting the (smoothed) index fingertip; releasing it
    submits the stroke to the recognizer. Nothing is recorded between sessions, so pointing at
    the screen or moving the hand before/after drawing never pollutes the rune.
    """

    def __init__(self):
        self.tracing = False
        self._hold_prev = False
        self._stroke = []
        self.done_stroke = None
        self._smooth_pt = None
        self.last_rune = None
        self.last_rune_t = -10.0

    def stroke_for_display(self):
        return list(self._stroke if self.tracing else (self.done_stroke or []))

    def update(self, rune_mode, hold, pointing, tip, t):
        """Feed one frame. Returns [("rune", name_or_None)] when a drawing session is submitted."""
        events = []
        if not rune_mode:
            if self.tracing:
                self.tracing = False
                self._stroke = []
                self._smooth_pt = None
            self._hold_prev = False
            return events
        if hold and not self._hold_prev:
            self.tracing = True
            self._stroke = []
            self.done_stroke = None
            self._smooth_pt = None
        elif self.tracing and not hold:
            events.extend(self._finalize(t))
        self._hold_prev = bool(hold)
        if self.tracing and hold and pointing and tip is not None:
            if self._smooth_pt is None:
                self._smooth_pt = (float(tip[0]), float(tip[1]))
            else:
                sx0, sy0 = self._smooth_pt
                self._smooth_pt = (sx0 + (float(tip[0]) - sx0) * TRACE_SMOOTH,
                                   sy0 + (float(tip[1]) - sy0) * TRACE_SMOOTH)
            if not self._stroke:
                self._stroke.append(self._smooth_pt)
            else:
                lx, ly = self._stroke[-1]
                dx = self._smooth_pt[0] - lx
                dy = self._smooth_pt[1] - ly
                if dx * dx + dy * dy >= TRACE_MIN_STEP * TRACE_MIN_STEP and \
                        len(self._stroke) < TRACE_MAX_POINTS:
                    self._stroke.append(self._smooth_pt)
        return events

    def _finalize(self, t):
        finished = self._stroke
        self.tracing = False
        self._stroke = []
        self.done_stroke = finished
        self._smooth_pt = None
        name, score, margin, attempted = rune.recognize(finished)
        self.last_rune = name
        self.last_rune_t = t
        # always report so the game can show feedback (None = not recognized / too small)
        return [("rune", name if attempted else None)]


def ensure_model(path):
    """Download the hand landmarker model into assets/models when it is missing."""
    if os.path.isfile(path) and os.path.getsize(path) > 1_000_000:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with urllib.request.urlopen(MODEL_URL, timeout=60) as resp, open(tmp, "wb") as f:
        shutil.copyfileobj(resp, f)
    os.replace(tmp, path)
    return path


@contextlib.contextmanager
def _suppress_native_stderr():
    """Temporarily silence C++ (MediaPipe/LiteRT) log noise written to fd 2."""
    saved = None
    devnull = None
    try:
        sys.stderr.flush()
        saved = os.dup(2)
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, 2)
    except Exception:
        saved = None
    try:
        yield
    finally:
        if saved is not None:
            try:
                os.dup2(saved, 2)
            finally:
                os.close(saved)
        if devnull is not None:
            os.close(devnull)


def _open_camera(index):
    import cv2
    # DSHOW opens fastest and most reliably on Windows; MSMF is the fallback
    for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY):
        try:
            cap = cv2.VideoCapture(index, backend)
        except Exception:
            continue
        if not cap.isOpened():
            cap.release()
            continue
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        # Warm-up: the first frames from a freshly opened webcam are often completely black
        t0 = time.time()
        warmed = False
        while time.time() - t0 < 2.5:
            ok, frame = cap.read()
            if ok and frame is not None and float(frame.mean()) > 1.0:
                warmed = True
                break
        if warmed:
            return cap
        cap.release()
    return None


class GestureCamera(threading.Thread):
    """Worker thread: camera -> hand landmarks -> gesture events + rune strokes.

    Read from the main thread via snapshot() / drain_events(); toggle rune mode with set_rune_mode().
    """

    def __init__(self, camera_index=0, model_path=DEFAULT_MODEL, enabled=True):
        super().__init__(daemon=True, name="gesture-camera")
        self.camera_index = camera_index
        self.model_path = model_path
        self.enabled = enabled
        self._stop_evt = threading.Event()
        self._lock = threading.Lock()
        self._frame = None
        self._events = deque()
        self._fsm = GestureFSM()
        self._rune_mode = False
        self._draw_hold = False        # set while Space is held in rune mode: explicit draw start/end
        self._tracer = RuneTracer()
        self._status = {
            "hand": False,
            "raw": "none",
            "armed": False,
            "prep": None,
            "confirmed": None,
            "error": None if enabled else "Gesture module disabled",
            "fps": 0.0,
            "rune_mode": False,
            "tracing": False,
            "stroke": [],
            "rune_result": None,
            "rune_ts": -10.0,
        }

    def snapshot(self):
        """Return (copy of the status dict, latest annotated RGB thumbnail or None)."""
        with self._lock:
            return dict(self._status), self._frame

    def drain_events(self):
        with self._lock:
            events = list(self._events)
            self._events.clear()
            return events

    def set_rune_mode(self, flag):
        self._rune_mode = bool(flag)

    def set_draw_hold(self, flag):
        """True while the draw key (Space) is held in rune mode: press starts, release submits."""
        self._draw_hold = bool(flag)

    def stop(self):
        self._stop_evt.set()

    def _publish(self, **kw):
        with self._lock:
            self._status.update(kw)

    def run(self):
        if not self.enabled:
            return
        try:
            model = ensure_model(self.model_path)
        except Exception as exc:
            self._publish(error="Model download failed")
            print("[gesture] failed to fetch model:", exc)
            return

        landmarker = None
        cap = None
        try:
            with _suppress_native_stderr():
                import mediapipe as mp
                from mediapipe.tasks.python import BaseOptions, vision
                options = vision.HandLandmarkerOptions(
                    base_options=BaseOptions(model_asset_path=model),
                    running_mode=vision.RunningMode.VIDEO,
                    num_hands=1,
                    min_hand_detection_confidence=0.5,
                    min_hand_presence_confidence=0.5,
                    min_tracking_confidence=0.5,
                )
                landmarker = vision.HandLandmarker.create_from_options(options)

            cap = _open_camera(self.camera_index)
            if cap is None:
                self._publish(error="Camera unavailable")
                print("[gesture] cannot open camera (index=%s); keys 1-6 still work as fallback"
                      % self.camera_index)
                return
            self._publish(error=None)
            import cv2

            t0 = time.perf_counter()
            last_ts = 0
            last_t = time.perf_counter()
            fps = 0.0
            while not self._stop_evt.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    time.sleep(0.02)
                    continue
                frame = cv2.flip(frame, 1)  # mirror the view so it feels like looking in a mirror
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w = rgb.shape[:2]
                now = time.perf_counter()
                ts_ms = int((now - t0) * 1000)
                if ts_ms <= last_ts:
                    ts_ms = last_ts + 1
                last_ts = ts_ms
                try:
                    mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
                    result = landmarker.detect_for_video(mp_img, ts_ms)
                except Exception:
                    result = None

                raw = None
                lm_px = None
                tip = None
                tracing_now = False
                if result is not None and result.hand_landmarks:
                    lm = result.hand_landmarks[0]
                    lm_px = [(p.x * w, p.y * h) for p in lm]
                    if result.hand_world_landmarks:
                        pts = np.array([(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]], dtype=np.float32)
                    else:
                        pts = np.array([(p.x * w, p.y * h, p.z * w) for p in lm], dtype=np.float32)
                    flags = finger_flags(pts)
                    raw = classify_flags(flags)
                    # rune drawing uses the index fingertip while the middle finger stays curled
                    tracing_now = bool(flags[0] and not flags[1])
                    tip = (lm[8].x, lm[8].y)

                t_now = time.perf_counter()
                events = self._fsm.update(raw, t_now, allow_cast=not self._rune_mode)
                # explicit rune drawing session: Space press starts collecting, release submits
                events += self._tracer.update(self._rune_mode, self._draw_hold, tracing_now, tip, t_now)

                # annotated camera thumbnail
                small = cv2.resize(rgb, (PANEL_W, PANEL_H), interpolation=cv2.INTER_AREA)
                if lm_px is not None:
                    k = PANEL_W / float(w)
                    for a, b in HAND_CONNECTIONS:
                        pa = (int(lm_px[a][0] * k), int(lm_px[a][1] * k))
                        pb = (int(lm_px[b][0] * k), int(lm_px[b][1] * k))
                        cv2.line(small, pa, pb, (120, 240, 255), 1, cv2.LINE_AA)
                    for i, (px, py) in enumerate(lm_px):
                        is_tip = i in (4, 8, 12, 16, 20)
                        col = (255, 220, 110) if is_tip else (255, 255, 255)
                        cv2.circle(small, (int(px * k), int(py * k)), 4 if is_tip else 2, col, -1, cv2.LINE_AA)
                stroke_show = self._tracer.stroke_for_display()
                if len(stroke_show) >= 2:
                    pts_px = [(int(x * PANEL_W), int(y * PANEL_H)) for x, y in stroke_show]
                    for a, b in zip(pts_px[:-1], pts_px[1:]):
                        cv2.line(small, a, b, (130, 235, 255), 2, cv2.LINE_AA)

                dtf = now - last_t
                last_t = now
                if dtf > 0:
                    fps = fps * 0.9 + (1.0 / dtf) * 0.1

                with self._lock:
                    self._frame = small
                    self._status.update(
                        hand=self._fsm.present,
                        raw=self._fsm.raw,
                        armed=self._fsm.armed,
                        prep=self._fsm.armed_prep,
                        confirmed=self._fsm.gesture,
                        error=None,
                        fps=round(fps, 1),
                        rune_mode=self._rune_mode,
                        tracing=self._tracer.tracing,
                        stroke=list(stroke_show),
                        rune_result=self._tracer.last_rune,
                        rune_ts=self._tracer.last_rune_t,
                    )
                    if events:
                        self._events.extend(events)
        except Exception as exc:
            print("[gesture] worker thread error:", repr(exc))
            self._publish(error="Gesture module error")
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
            if landmarker is not None:
                try:
                    with _suppress_native_stderr():
                        landmarker.close()
                except Exception:
                    pass
