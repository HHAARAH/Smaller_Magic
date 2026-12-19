"""Camera capture + MediaPipe hand landmarks + gesture state machine (runs in a worker thread).

Gesture rules:
  Fist                              -> READY (arm)
  Fist, then Scissors (V sign)      -> fireball
  Fist, then open Palm              -> lightning
  Fist, then Index finger (point)   -> missile
After each cast the hand must return to a fist to re-arm; losing the hand cancels READY.
"""
import contextlib
import math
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

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL = os.path.join(HERE, "assets", "models", "hand_landmarker.task")

GESTURE_LABEL = {"fist": "Fist", "scissors": "Scissors", "palm": "Palm", "point": "Point", "other": "Other"}
SKILL_BY_GESTURE = {"scissors": "fireball", "palm": "lightning", "point": "missile"}

# How long (seconds) a gesture must stay stable before it is confirmed.
# "point" gets a slightly longer window because it tends to flash briefly while opening the hand.
STABLE_TIME = {"fist": 0.10, "scissors": 0.15, "palm": 0.15, "point": 0.20}
LOST_TIMEOUT = 0.35  # READY is cancelled if the hand stays out of frame longer than this

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]

PANEL_W, PANEL_H = 320, 240


def classify_landmarks(pts):
    """Classify a hand gesture from the 21 MediaPipe hand landmarks.

    pts: (21, 3) coordinates (metric world landmarks are preferred; they are rotation invariant).
    A finger counts as extended when its tip is clearly farther from the wrist than its PIP joint.
    """
    pts = np.asarray(pts, dtype=np.float32)
    wrist = pts[0]

    def dist(i):
        return float(np.linalg.norm(pts[i] - wrist))

    index = dist(8) > dist(6) * 1.12
    middle = dist(12) > dist(10) * 1.12
    ring = dist(16) > dist(14) * 1.12
    pinky = dist(20) > dist(18) * 1.12
    if not (index or middle or ring or pinky):
        return "fist"
    if index and middle and not ring and not pinky:
        return "scissors"
    if index and middle and ring:  # 3-4 extended fingers are treated as an open palm (pinky detection is noisy)
        return "palm"
    if index and not middle and not ring and not pinky:
        return "point"
    return "other"


class GestureFSM:
    """Debounced state machine: fist to arm, then switch to a gesture to cast."""

    def __init__(self):
        self.present = False      # is a hand visible in the current frame
        self.raw = "none"         # instant classification of the current frame
        self.gesture = None       # confirmed gesture (None until something is stable)
        self.armed = False        # currently in READY state (fist held)
        self.candidate = None
        self.cand_since = 0.0
        self.last_hand = -10.0
        self.last_cast = None
        self.last_cast_time = -10.0

    def update(self, raw, t):
        """Feed one frame classification (raw=None when no hand is detected); return [(kind, value)] events."""
        events = []
        if raw is None:
            self.present = False
            self.raw = "none"
            self.candidate = None
            if t - self.last_hand > LOST_TIMEOUT:
                self.gesture = None
                self.armed = False
            return events

        self.present = True
        self.last_hand = t
        self.raw = raw
        if raw == "other":
            self.candidate = None
            return events
        if self.gesture == raw:
            self.candidate = None
            return events
        if self.candidate != raw:
            self.candidate = raw
            self.cand_since = t
            return events
        if t - self.cand_since < STABLE_TIME.get(raw, 0.15):
            return events

        prev = self.gesture
        self.gesture = raw
        self.candidate = None
        if raw == "fist":
            if not self.armed:
                self.armed = True
                events.append(("arm", None))
        elif prev == "fist" and self.armed:
            skill = SKILL_BY_GESTURE.get(raw)
            self.armed = False
            if skill is not None:
                self.last_cast = skill
                self.last_cast_time = t
                events.append(("cast", skill))
        else:
            self.armed = False
        return events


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
    """Worker thread: camera -> hand landmarks -> gesture events; read via snapshot()/drain_events()."""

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
        self._status = {
            "hand": False,
            "raw": "none",
            "armed": False,
            "confirmed": None,
            "error": None if enabled else "Gesture module disabled",
            "fps": 0.0,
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
                print("[gesture] cannot open camera (index=%s); keys 1/2/3 still work as fallback"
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
                if result is not None and result.hand_landmarks:
                    lm = result.hand_landmarks[0]
                    lm_px = [(p.x * w, p.y * h) for p in lm]
                    if result.hand_world_landmarks:
                        pts = np.array([(p.x, p.y, p.z) for p in result.hand_world_landmarks[0]], dtype=np.float32)
                    else:
                        pts = np.array([(p.x * w, p.y * h, p.z * w) for p in lm], dtype=np.float32)
                    raw = classify_landmarks(pts)

                events = self._fsm.update(raw, time.perf_counter())

                small = cv2.resize(rgb, (PANEL_W, PANEL_H), interpolation=cv2.INTER_AREA)
                if lm_px is not None:
                    k = PANEL_W / float(w)
                    for a, b in HAND_CONNECTIONS:
                        pa = (int(lm_px[a][0] * k), int(lm_px[a][1] * k))
                        pb = (int(lm_px[b][0] * k), int(lm_px[b][1] * k))
                        cv2.line(small, pa, pb, (120, 240, 255), 1, cv2.LINE_AA)
                    for i, (px, py) in enumerate(lm_px):
                        tip = i in (4, 8, 12, 16, 20)
                        col = (255, 220, 110) if tip else (255, 255, 255)
                        cv2.circle(small, (int(px * k), int(py * k)), 4 if tip else 2, col, -1, cv2.LINE_AA)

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
                        confirmed=self._fsm.gesture,
                        error=None,
                        fps=round(fps, 1),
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
