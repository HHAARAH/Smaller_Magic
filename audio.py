"""Procedurally synthesized sound effects (waveforms generated with numpy; no audio asset files)."""
import numpy as np
import pygame

SR = 44100
_RNG = np.random.default_rng(7)


def _tone(f0, f1=None, dur=0.2, vol=0.4, wave="sine", decay=8.0):
    n = int(SR * dur)
    t = np.arange(n) / SR
    if f1 is None or f1 == f0:
        f = np.full(n, float(f0))
    else:
        f = np.geomspace(f0, f1, n)
    ph = 2 * np.pi * np.cumsum(f) / SR
    if wave == "square":
        w = np.tanh(2.5 * np.sin(ph)) * 0.8
    elif wave == "saw":
        w = 2.0 * ((ph / (2 * np.pi)) % 1.0) - 1.0
    elif wave == "tri":
        w = 2.0 / np.pi * np.arcsin(np.sin(ph))
    else:
        w = np.sin(ph)
    sig = w * np.exp(-decay * t) * vol
    k = min(n, int(SR * 0.004))
    if k > 0:
        sig[:k] *= np.linspace(0.0, 1.0, k)
    return sig


def _noise(dur=0.2, vol=0.4, decay=10.0, lp=0, hp=0, am_hz=0.0, am_depth=0.0):
    n = int(SR * dur)
    sig = _RNG.uniform(-1.0, 1.0, n)
    if lp and lp > 1:
        sig = np.convolve(sig, np.ones(lp) / lp, mode="same")
    if hp and hp > 1:
        sig = sig - np.convolve(sig, np.ones(hp) / hp, mode="same")
    t = np.arange(n) / SR
    env = np.exp(-decay * t)
    if am_hz:
        env = env * (1.0 - am_depth + am_depth * np.sin(2 * np.pi * am_hz * t) ** 2)
    sig = sig * env
    peak = float(np.max(np.abs(sig))) or 1.0
    sig = sig / peak * vol
    k = min(n, int(SR * 0.004))
    if k > 0:
        sig[:k] *= np.linspace(0.0, 1.0, k)
    return sig


def _mix(dur, *parts):
    buf = np.zeros(int(SR * dur))
    for off, sig in parts:
        i = int(SR * off)
        j = min(len(buf), i + len(sig))
        if j > i:
            buf[i:j] += sig[: j - i]
    return buf


def _arp(freqs, step, dur_each, vol=0.28, wave="sine", decay=14.0, start=0.0):
    return [(start + i * step, _tone(f, None, dur_each, vol, wave, decay)) for i, f in enumerate(freqs)]


class Audio:
    """Falls back to silent mode if the mixer cannot be initialized, so the game keeps running."""

    def __init__(self):
        self.enabled = False
        self.sounds = {}
        self.vol = 0.8
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=SR, size=-16, channels=1, buffer=512)
            pygame.mixer.set_num_channels(16)
            self._build()
            self.enabled = True
        except Exception as exc:  # silent mode when there is no audio device / driver error
            print("[audio] sound disabled:", exc)

    def _add(self, name, mono):
        mono = np.clip(mono, -1.0, 1.0)
        data = (mono * 32767.0).astype(np.int16).tobytes()
        self.sounds[name] = pygame.mixer.Sound(buffer=data)

    def _build(self):
        add = self._add
        add("arm", _mix(0.10, (0, _tone(720, 980, 0.09, 0.30, "sine", 26.0))))
        add("fireball", _mix(0.34,
                             (0, _noise(0.30, 0.35, 7.0, lp=10)),
                             (0, _tone(520, 150, 0.32, 0.32, "saw", 8.0)),
                             (0.02, _tone(1100, 420, 0.20, 0.18, "sine", 12.0))))
        add("explode", _mix(0.42,
                            (0, _tone(130, 42, 0.40, 0.75, "sine", 8.0)),
                            (0, _noise(0.40, 0.55, 10.0, lp=14)),
                            (0, _noise(0.09, 0.25, 30.0, hp=2, am_hz=60.0, am_depth=0.9))))
        add("lightning", _mix(0.50,
                              (0, _noise(0.46, 0.50, 11.0, hp=4, am_hz=47.0, am_depth=0.85)),
                              (0, _tone(1700, 170, 0.40, 0.34, "saw", 7.0)),
                              (0, _tone(95, 55, 0.42, 0.32, "square", 5.0)),
                              (0.03, _tone(2900, 900, 0.22, 0.16, "sine", 14.0))))
        add("missile", _mix(0.34,
                            (0.00, _tone(480, 1250, 0.10, 0.26, "tri", 15.0)),
                            (0.09, _tone(540, 1420, 0.10, 0.26, "tri", 15.0)),
                            (0.18, _tone(620, 1650, 0.12, 0.26, "tri", 13.0))))
        add("missile_hit", _mix(0.14,
                                (0, _tone(920, 260, 0.12, 0.45, "sine", 18.0)),
                                (0, _noise(0.06, 0.20, 30.0, lp=8))))
        add("hit", _mix(0.09,
                        (0, _tone(240, 110, 0.08, 0.34, "square", 22.0)),
                        (0, _noise(0.05, 0.18, 40.0, lp=16))))
        add("enemy_die", _mix(0.24,
                              (0, _tone(330, 70, 0.20, 0.30, "square", 11.0)),
                              (0, _noise(0.20, 0.30, 12.0, lp=10))))
        add("boss_die", _mix(1.25,
                             (0, _tone(150, 32, 0.95, 0.80, "sine", 4.0)),
                             (0, _noise(0.95, 0.65, 4.5, lp=9)),
                             *_arp([523, 659, 784, 1047], 0.11, 0.32, 0.22, "sine", 8.0, start=0.50)))
        add("boss_roar", _mix(0.90,
                              (0, _tone(115, 52, 0.85, 0.50, "saw", 3.2)),
                              (0, _tone(58, 40, 0.85, 0.35, "square", 3.0)),
                              (0, _noise(0.60, 0.35, 5.0, lp=18))))
        add("spit", _mix(0.18,
                         (0, _tone(360, 110, 0.16, 0.32, "sine", 13.0)),
                         (0, _noise(0.08, 0.18, 30.0, lp=12))))
        add("hurt", _mix(0.30,
                         (0, _tone(260, 85, 0.28, 0.45, "saw", 9.0)),
                         (0, _noise(0.12, 0.30, 22.0, lp=12))))
        add("jump", _mix(0.10, (0, _tone(300, 560, 0.09, 0.22, "tri", 15.0))))
        add("thud", _mix(0.22,
                         (0, _tone(95, 45, 0.20, 0.55, "sine", 13.0)),
                         (0, _noise(0.10, 0.30, 24.0, lp=16))))
        add("deny", _mix(0.13, (0, _tone(170, 130, 0.12, 0.22, "square", 16.0))))
        add("heal", _mix(0.42, *_arp([523, 784, 1047], 0.10, 0.24, 0.24, "sine", 11.0)))
        add("wave", _mix(0.52, *_arp([523, 784, 1047], 0.11, 0.28, 0.28, "sine", 10.0)))
        add("victory", _mix(1.60,
                            *_arp([523, 659, 784, 1047, 1319], 0.12, 0.34, 0.26, "sine", 9.0),
                            (0.66, _tone(1047, None, 0.80, 0.20, "sine", 4.5)),
                            (0.66, _tone(1319, None, 0.80, 0.16, "sine", 4.5)),
                            (0.66, _tone(1568, None, 0.80, 0.14, "sine", 4.5))))
        add("defeat", _mix(1.30,
                           *_arp([392, 330, 262, 196], 0.20, 0.42, 0.32, "tri", 6.0),
                           (0.80, _tone(98, 62, 0.60, 0.40, "sine", 3.5))))
        # ---- dungeon expansion sounds ----
        add("door", _mix(0.45,
                         (0, _noise(0.30, 0.25, 8.0, lp=18, hp=3)),
                         (0.05, _tone(392, 784, 0.30, 0.25, "sine", 9.0))))
        add("rune_ok", _mix(0.55, *_arp([660, 880, 1320], 0.09, 0.30, 0.26, "sine", 9.0)))
        add("rune_fail", _mix(0.28,
                              (0, _tone(220, 165, 0.20, 0.30, "square", 12.0)),
                              (0.11, _tone(165, 110, 0.16, 0.28, "square", 14.0))))
        add("chest_open", _mix(0.60,
                               (0, _tone(180, 300, 0.18, 0.25, "saw", 10.0)),
                               (0.12, _noise(0.20, 0.20, 12.0, hp=2)),
                               *_arp([784, 1047, 1319], 0.10, 0.26, 0.24, "sine", 10.0, start=0.16)))
        add("spell_get", _mix(0.75, *_arp([523, 659, 784, 1047], 0.09, 0.32, 0.26, "tri", 8.0, start=0.05)))
        add("big_explode", _mix(0.65,
                                (0, _tone(100, 34, 0.60, 0.85, "sine", 6.0)),
                                (0, _noise(0.60, 0.65, 7.0, lp=10)),
                                (0, _noise(0.12, 0.30, 26.0, hp=2, am_hz=55.0, am_depth=0.9))))
        add("water_jet", _mix(0.42,
                              (0, _noise(0.38, 0.42, 9.0, lp=24, hp=3)),
                              (0, _tone(520, 240, 0.36, 0.22, "tri", 8.0))))
        add("fire_rocket", _mix(0.42,
                                (0, _noise(0.34, 0.40, 7.0, lp=12)),
                                (0, _tone(220, 880, 0.30, 0.30, "saw", 7.0)),
                                (0.05, _noise(0.20, 0.20, 16.0, hp=3))))
        add("frost", _mix(0.42,
                          (0, _tone(2400, 1500, 0.30, 0.20, "sine", 11.0)),
                          (0, _tone(3100, 2100, 0.26, 0.16, "sine", 12.0)),
                          (0, _noise(0.36, 0.25, 12.0, hp=2))))
        add("freeze_pool", _mix(0.60,
                                (0, _tone(900, 1500, 0.28, 0.20, "tri", 10.0)),
                                (0, _noise(0.45, 0.30, 10.0, hp=2, am_hz=70.0, am_depth=0.6)),
                                *_arp([1319, 1568, 2093], 0.07, 0.25, 0.18, "sine", 11.0, start=0.12)))
        add("burn", _mix(0.42,
                         (0, _noise(0.40, 0.40, 8.0, lp=28, am_hz=33.0, am_depth=0.7)),
                         (0, _tone(300, 120, 0.35, 0.18, "saw", 8.0))))
        add("extinguish", _mix(0.50,
                               (0, _noise(0.46, 0.45, 8.0, lp=5, hp=2)),
                               (0, _tone(700, 180, 0.30, 0.16, "sine", 9.0))))
        add("rubble_break", _mix(0.45,
                                 (0, _noise(0.40, 0.50, 9.0, lp=14)),
                                 (0, _tone(120, 50, 0.35, 0.50, "sine", 9.0)),
                                 (0.08, _noise(0.25, 0.35, 12.0, lp=22))))
        add("golem_shatter", _mix(0.45,
                                  (0, _tone(140, 50, 0.40, 0.60, "sine", 8.0)),
                                  (0, _noise(0.35, 0.45, 10.0, lp=20)),
                                  (0.04, _tone(900, 300, 0.18, 0.18, "square", 16.0))))
        add("golem_soften", _mix(0.36,
                                 (0, _tone(300, 120, 0.32, 0.30, "sine", 7.0)),
                                 (0, _noise(0.28, 0.25, 10.0, lp=18))))
        add("respawn", _mix(0.62,
                            (0, _tone(330, 660, 0.40, 0.22, "sine", 7.0)),
                            *_arp([523, 784], 0.12, 0.30, 0.20, "sine", 8.0, start=0.20)))

    def play(self, name, vol=1.0):
        if not self.enabled:
            return
        snd = self.sounds.get(name)
        if snd is None:
            return
        ch = snd.play()
        if ch is not None:
            ch.set_volume(max(0.0, min(1.0, vol * self.vol)))
