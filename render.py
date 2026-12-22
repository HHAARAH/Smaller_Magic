"""All rendering for the dungeon exploration demo.

Scene, rooms (platforms, ladders, doors, chests, obstacles, springs), characters, effects,
HUD with right-side dock (camera PiP, score, minimap), rune drawing pad, codex overlay,
menu and victory screens.
"""
import math
import random

import pygame

from game import Player, enemy_center
from gesture import GESTURE_LABEL
from rooms import (CODEX, CODEX_TOTAL, GROUND_Y, PLAY_W, ROOM_GRID_COLS, ROOM_GRID_ROWS, ROOMS,
                   RUNE_LABEL, SKILL_ORDER, SPELLS)
from rune import RUNES

HUD_X = 1032
HUD_W = 236
DOCK_X = 1020

RUNE_COLOR = {
    "triangle": (190, 160, 255),
    "circle": (120, 222, 255),
    "zigzag": (255, 222, 128),
}

RUNE_PAD_PANEL = pygame.Rect(320, 96, 360, 332)
RUNE_PAD_CANVAS = pygame.Rect(392, 178, 216, 156)


def _fit_stroke(stroke, canvas):
    """Auto-centre and auto-scale a normalised stroke so it fills the pad canvas.

    The hand position in the camera frame does not matter: wherever and however large the
    rune was drawn, the preview is centred and fitted into the canvas with true 4:3 aspect.
    """
    if not stroke or len(stroke) < 2:
        return []
    pts = [(u * 4.0 / 3.0, v) for u, v in stroke]
    minx = min(p[0] for p in pts)
    maxx = max(p[0] for p in pts)
    miny = min(p[1] for p in pts)
    maxy = max(p[1] for p in pts)
    w = max(maxx - minx, 1e-4)
    h = max(maxy - miny, 1e-4)
    hw = canvas.w * 0.5 - 10.0
    hh = canvas.h * 0.5 - 10.0
    scale = min((2.0 * hw) / w, (2.0 * hh) / h, 620.0)
    cx0 = (minx + maxx) * 0.5
    cy0 = (miny + maxy) * 0.5
    ccx, ccy = canvas.centerx, canvas.centery
    return [(ccx + (px - cx0) * scale, ccy + (py - cy0) * scale) for px, py in pts]


ROBE = (66, 78, 214)
ROBE_DARK = (43, 50, 150)
ROBE_LIGHT = (98, 110, 240)
GOLD = (255, 209, 102)
SKIN = (255, 216, 178)
HAT = (46, 48, 146)
HAT_DARK = (30, 32, 100)
SCARF = (255, 93, 115)
SCARF_DARK = (214, 62, 88)
BOOT = (60, 42, 86)
WOOD = (150, 100, 60)
PANEL_BG = (23, 16, 46)
PANEL_BORDER = (88, 64, 142)
INK = (12, 7, 26)


# ---------------------------------------------------------------- drawing helpers
def _clamp(v, a, b):
    return a if v < a else b if v > b else v


def _ell(surf, color, cx, cy, rx, ry, width=0):
    rx = max(1, int(round(rx)))
    ry = max(1, int(round(ry)))
    pygame.draw.ellipse(surf, color, pygame.Rect(int(round(cx - rx)), int(round(cy - ry)), rx * 2, ry * 2), width)


def _circ(surf, color, cx, cy, r, width=0):
    pygame.draw.circle(surf, color, (int(round(cx)), int(round(cy))), max(0, int(round(r))), width)


def _poly(surf, color, pts):
    pygame.draw.polygon(surf, color, [(float(x), float(y)) for x, y in pts])


def _line(surf, color, a, b, width=1):
    pygame.draw.line(surf, color, (float(a[0]), float(a[1])), (float(b[0]), float(b[1])), int(width))


def _rr(surf, color, x, y, w, h, radius=6, width=0):
    pygame.draw.rect(surf, color, pygame.Rect(int(round(x)), int(round(y)), int(round(w)), int(round(h))),
                     width, border_radius=radius)


def _tower(surf, x, base_y, w, h, color):
    pygame.draw.rect(surf, color, pygame.Rect(int(x - w / 2), int(base_y - h), int(w), int(h)))
    _poly(surf, color, [(x - w / 2 - 3, base_y - h), (x + w / 2 + 3, base_y - h), (x, base_y - h - w * 1.25)])


def _lock_icon(surf, x, y, color, scale=1.0):
    """Small padlock glyph centred around (x, y), used on combat-sealed doors."""
    w = 14.0 * scale
    h = 11.0 * scale
    _rr(surf, color, x - w / 2, y - h / 2 + 2 * scale, w, h, max(2, int(3 * scale)))
    r = 5.0 * scale
    rect = pygame.Rect(int(x - r), int(y - h / 2 - r + 3 * scale), int(2 * r), int(2 * r))
    pygame.draw.arc(surf, color, rect, 0.0, math.pi, max(1, int(2.5 * scale)))
    _circ(surf, (30, 20, 40), x, y + 2.5 * scale, max(1.0, 1.8 * scale))


def _rune_points(rune_name, cx, cy, size):
    """Polyline / shape points for drawing a rune glyph."""
    if rune_name == "triangle":
        return [(cx, cy - size), (cx - size * 0.92, cy + size * 0.74), (cx + size * 0.92, cy + size * 0.74)], True
    if rune_name == "circle":
        return [(cx + math.cos(a) * size * 0.92, cy + math.sin(a) * size * 0.92)
                for a in [i / 28.0 * math.tau for i in range(28)]], True
    # zigzag
    s = size * 0.82
    return [(cx - s, cy - s), (cx + s, cy - s), (cx - s, cy + s), (cx + s, cy + s)], False


def _chill_blend(col, amt=0.5):
    return tuple(int(c * (1.0 - amt) + i * amt) for c, i in zip(col, (150, 222, 255)))


class Renderer:
    def __init__(self, screen):
        self.screen = screen
        self.W, self.H = screen.get_size()
        self.fpath = self._find_font(False)
        self.fpath_b = self._find_font(True)
        self._fonts = {}
        self._glow = {}
        self._shadows = {}
        self.fx = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        self.bg = self._make_bg()
        self._fireflies = [(random.random(), random.random(), random.random(), random.random())
                           for _ in range(22)]

    # ------------------------------------------------------------ fonts and text
    @staticmethod
    def _find_font(bold):
        cands = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simhei.ttf"] if bold else \
                ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"]
        for p in cands:
            try:
                with open(p, "rb"):
                    return p
            except OSError:
                continue
        return None

    def font(self, size, bold=False):
        key = (size, bold)
        f = self._fonts.get(key)
        if f is None:
            path = self.fpath_b if bold else self.fpath
            if path:
                f = pygame.font.Font(path, size)
            else:
                f = pygame.font.SysFont("segoeui,microsoftyahei,simhei,arial", size, bold=bold)
            self._fonts[key] = f
        return f

    def _text(self, surf, text, size, color, pos, anchor="topleft", bold=False, alpha=255,
              shadow=False, shadow_off=(2, 2)):
        f = self.font(size, bold)
        img = f.render(text, True, color)
        if alpha < 255:
            img.set_alpha(max(0, alpha))
        rect = img.get_rect(**{anchor: (int(round(pos[0])), int(round(pos[1])))})
        if shadow:
            sh = f.render(text, True, INK)
            if alpha < 255:
                sh.set_alpha(max(0, int(alpha * 0.8)))
            surf.blit(sh, rect.move(shadow_off[0], shadow_off[1]))
        surf.blit(img, rect)
        return rect

    # ------------------------------------------------------------ cached primitives
    def glow(self, radius, color, alpha=120):
        radius = max(2, int(radius))
        key = (radius, color, alpha)
        surf = self._glow.get(key)
        if surf is None:
            surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            steps = 16
            for i in range(steps, 0, -1):
                rr = max(1, int(radius * i / steps))
                a = int(alpha * (1.0 - i / steps) ** 1.5) + 3
                pygame.draw.circle(surf, (color[0], color[1], color[2], min(255, a)), (radius, radius), rr)
            self._glow[key] = surf
        return surf

    def _blit_glow(self, surf, cx, cy, radius, color, alpha=120):
        g = self.glow(radius, color, alpha)
        r = g.get_width() // 2
        surf.blit(g, (int(round(cx)) - r, int(round(cy)) - r))

    def shadow(self, w, h):
        w = max(4, int(w))
        h = max(3, int(h))
        key = (w, h)
        surf = self._shadows.get(key)
        if surf is None:
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.ellipse(surf, (0, 0, 0, 95), pygame.Rect(0, 0, w, h))
            self._shadows[key] = surf
        return surf

    def _blit_shadow(self, cx, cy, w, h):
        sh = self.shadow(w, h)
        self.screen.blit(sh, (int(round(cx)) - sh.get_width() // 2, int(round(cy)) - sh.get_height() // 2))

    def _draw_rune_glyph(self, surf, rune_name, cx, cy, size, color, width=3):
        pts, closed = _rune_points(rune_name, cx, cy, size)
        if closed and len(pts) > 2:
            pygame.draw.lines(surf, color, True, [(float(x), float(y)) for x, y in pts], int(width))
        elif len(pts) > 1:
            pygame.draw.lines(surf, color, False, [(float(x), float(y)) for x, y in pts], int(width))

    # ------------------------------------------------------------ pre-rendered background
    def _make_bg(self):
        W, H = self.W, self.H
        bg = pygame.Surface((W, H))
        stops = [(0.0, (11, 9, 34)), (0.32, (34, 19, 78)), (0.60, (92, 40, 112)),
                 (0.78, (178, 78, 106)), (0.834, (236, 132, 102))]
        for y in range(601):
            u = y / 600.0
            col = stops[-1][1]
            for i in range(len(stops) - 1):
                u0, c0 = stops[i]
                u1, c1 = stops[i + 1]
                if u0 <= u <= u1:
                    k = (u - u0) / max(1e-6, u1 - u0)
                    col = tuple(int(c0[j] + (c1[j] - c0[j]) * k) for j in range(3))
                    break
            pygame.draw.line(bg, col, (0, y), (W, y))

        rng = random.Random(20241220)
        # stars
        for _ in range(140):
            x = rng.uniform(0, W)
            y = 440.0 * (rng.random() ** 1.5)
            r = rng.choice([1, 1, 1, 2, 2, 3])
            b = rng.uniform(0.55, 1.0)
            pygame.draw.circle(bg, (int(225 * b), int(220 * b), int(255 * b)), (int(x), int(y)), r)

        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        # moon and halo
        mx, my = 1010, 112
        for rr, aa in ((150, 10), (118, 16), (92, 24), (74, 34)):
            pygame.draw.circle(ov, (255, 236, 190, aa), (mx, my), rr)
        pygame.draw.circle(ov, (255, 240, 208), (mx, my), 56)
        for cx, cy, rx, ry in ((mx - 20, my - 12, 12, 9), (mx + 16, my + 10, 16, 11),
                               (mx + 4, my - 26, 7, 6), (mx - 14, my + 20, 8, 6)):
            pygame.draw.ellipse(ov, (240, 224, 184, 190), pygame.Rect(cx - rx, cy - ry, rx * 2, ry * 2))
        # clouds
        for cx, cy, cw, ch in ((210, 330, 260, 26), (520, 250, 200, 18), (880, 360, 300, 26), (1130, 260, 170, 16)):
            pygame.draw.ellipse(ov, (58, 34, 100, 105), pygame.Rect(cx - cw // 2, cy - ch // 2, cw, ch))
            pygame.draw.ellipse(ov, (90, 52, 128, 70),
                                pygame.Rect(cx - cw // 3, cy - ch // 2 - ch // 3, cw * 2 // 3, ch))
        bg.blit(ov, (0, 0))

        # far mountains + castle silhouette
        far = [(0, 512), (120, 442), (260, 505), (420, 405), (590, 498), (760, 420),
               (930, 502), (1090, 446), (1280, 512), (1280, 612), (0, 612)]
        _poly(bg, (42, 26, 82), far)
        _tower(bg, 420, 452, 26, 72, (30, 18, 62))
        _tower(bg, 454, 466, 18, 46, (30, 18, 62))
        _tower(bg, 388, 460, 16, 40, (30, 18, 62))
        for wx in (413, 425):
            pygame.draw.rect(bg, (255, 214, 130), pygame.Rect(wx - 2, 390, 4, 6), border_radius=1)
        # near hills
        near = [(0, 560), (130, 522), (290, 556), (450, 512), (620, 558), (790, 516),
                (960, 560), (1120, 524), (1280, 556), (1280, 612), (0, 612)]
        _poly(bg, (27, 17, 54), near)

        # ground
        pygame.draw.rect(bg, (25, 17, 46), pygame.Rect(0, 600, W, H - 600))
        pygame.draw.rect(bg, (40, 28, 72), pygame.Rect(0, 600, W, 10))
        pygame.draw.line(bg, (214, 122, 108), (0, 600), (W, 600), 2)
        for _ in range(26):
            x = rng.uniform(0, W)
            y = rng.uniform(624, 714)
            w = rng.uniform(24, 70)
            h = rng.uniform(4, 9)
            pygame.draw.rect(bg, (33, 23, 58), pygame.Rect(int(x), int(y), int(w), int(h)), border_radius=3)
        for _ in range(74):
            x = rng.uniform(4, W - 4)
            h = rng.uniform(5, 12)
            lean = rng.uniform(-4, 4)
            c = rng.choice([(56, 168, 132), (44, 128, 116), (72, 196, 150)])
            _poly(bg, c, [(x - 3, 601), (x + 3, 601), (x + lean, 601 - h)])

        # faint magic circle on the ground (playfield center)
        mc = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, cy = int(PLAY_W // 2), 652
        for rx, ry, a in ((300, 66, 46), (220, 50, 60), (140, 32, 78)):
            pygame.draw.ellipse(mc, (168, 140, 255, a), pygame.Rect(cx - rx, cy - ry, rx * 2, ry * 2), 2)
        for i in range(12):
            ang = i / 12.0 * math.tau
            px = cx + math.cos(ang) * 262
            py = cy + math.sin(ang) * 58
            pygame.draw.circle(mc, (190, 170, 255, 80), (int(px), int(py)), 3)
        bg.blit(mc, (0, 0))
        return bg

    # ------------------------------------------------------------ ambient
    def _draw_fireflies(self, t):
        s = self.screen
        for i, (a, b, c, d) in enumerate(self._fireflies):
            x = (a * PLAY_W + math.sin(t * 0.35 + b * 6.28) * 70.0) % PLAY_W
            y = 180.0 + b * 330.0 + math.sin(t * 0.6 + c * 6.28) * 40.0
            k = 0.5 + 0.5 * math.sin(t * 1.7 + i * 1.3)
            r = int(7 + 5 * k)
            col = (190, 255, 170) if i % 3 else (255, 240, 170)
            self._blit_glow(s, x, y, r, col, 80)

    # ------------------------------------------------------------ room decor
    def _draw_room(self, game, t):
        s = self.screen
        room = game.room
        # right boundary pillar + HUD dock
        _rr(s, (24, 17, 46), PLAY_W, 0, 22, self.H, 0)
        _line(s, (112, 84, 168), (PLAY_W, 0), (PLAY_W, self.H), 2)
        _line(s, (52, 38, 92), (PLAY_W + 10, 0), (PLAY_W + 10, self.H), 2)
        for yy in (150, 320, 470):
            _rr(s, (58, 42, 100), PLAY_W + 2, yy, 10, 16, 3)
        _rr(s, (17, 12, 36), DOCK_X, 0, self.W - DOCK_X, self.H, 0)
        _line(s, (86, 64, 142), (DOCK_X, 0), (DOCK_X, self.H), 2)

        # wall torches
        for tx in (250, 580, 760):
            flick = 0.5 + 0.5 * math.sin(t * 9.0 + tx)
            self._blit_glow(s, tx, 392, int(34 + flick * 6), (255, 150, 60), 95)
            _rr(s, (70, 50, 40), tx - 4, 400, 8, 34, 3)
            _rr(s, (110, 80, 56), tx - 9, 394, 18, 8, 3)
            _ell(s, (255, 120, 40), tx, 382 - flick * 3, 9, 15)
            _ell(s, (255, 196, 80), tx, 385 - flick * 2, 5, 9)
            _ell(s, (255, 240, 180), tx, 387, 2.5, 4)

        # platforms
        for x1, x2, top in room["platforms"]:
            _rr(s, (58, 44, 94), x1, top, x2 - x1, 15, 4)
            _rr(s, (92, 70, 140), x1, top, x2 - x1, 5, 2)
            _line(s, (156, 124, 214), (x1 + 4, top + 1), (x2 - 4, top + 1), 2)
            for bx in range(int(x1) + 18, int(x2) - 12, 46):
                _rr(s, (44, 32, 76), bx, top + 6, 26, 6, 2)
            _poly(s, (38, 26, 66), [(x1 + 10, top + 15), (x1 + 30, top + 15), (x1 + 18, top + 30)])
            _poly(s, (38, 26, 66), [(x2 - 10, top + 15), (x2 - 30, top + 15), (x2 - 18, top + 30)])

        # ladders
        for lx, ltop, lbot in room["ladders"]:
            _line(s, (58, 40, 30), (lx - 11, ltop + 2), (lx - 11, lbot), 5)
            _line(s, (58, 40, 30), (lx + 11, ltop + 2), (lx + 11, lbot), 5)
            _line(s, (168, 122, 74), (lx - 11, ltop + 4), (lx - 11, lbot), 3)
            _line(s, (168, 122, 74), (lx + 11, ltop + 4), (lx + 11, lbot), 3)
            yy = ltop + 16
            while yy < lbot - 6:
                _line(s, (58, 40, 30), (lx - 11, yy + 2), (lx + 11, yy + 2), 5)
                _line(s, (188, 140, 88), (lx - 11, yy), (lx + 11, yy), 3)
                yy += 22

        # floor hatch (down door)
        hatch = room.get("hatch")
        sealed = game.combat_locked()
        if hatch and any(d["side"] == "D" for d in room["doors"]):
            hx = hatch["x"]
            pulse = 0.5 + 0.5 * math.sin(t * 3.5)
            gcol = (255, 120, 110) if sealed else (150, 120, 255)
            self._blit_glow(s, hx, GROUND_Y + 2, int(42 + pulse * 8), gcol, 80)
            _rr(s, (86, 64, 142) if not sealed else (126, 70, 80), hx - 36, GROUND_Y - 12, 72, 16, 6)
            _rr(s, (12, 8, 26), hx - 30, GROUND_Y - 10, 60, 12, 5)
            _rr(s, (30, 20, 60) if not sealed else (70, 28, 40), hx - 24, GROUND_Y - 6, 48, 8, 4)
            if sealed:
                _lock_icon(s, hx, GROUND_Y - 20, (255, 160, 140), 0.85)
            else:
                for k in range(3):
                    a = 150 + 80 * math.sin(t * 5.0 - k * 0.9)
                    _poly(s, (min(255, a), min(255, a), 255), [
                        (hx - 14 + k * 11, GROUND_Y - 4), (hx - 7 + k * 11, GROUND_Y + 2), (hx + k * 11, GROUND_Y - 4)])
            p = game.player
            if not p.dead and p.on_ground and abs(p.x - hx) <= 46.0:
                if sealed:
                    self._text(s, "Sealed - defeat all enemies", 13, (255, 160, 140), (hx, GROUND_Y - 34),
                               "midbottom", bold=True, shadow=True)
                else:
                    self._text(s, "Hold S / ↓ to descend", 14, (255, 236, 170), (hx, GROUND_Y - 34),
                               "midbottom", bold=True, shadow=True)

        # upper portal (up door)
        upper = room.get("upper")
        if upper and any(d["side"] == "U" for d in room["doors"]):
            ux, uy = upper["x"], upper["y"]
            pulse = 0.5 + 0.5 * math.sin(t * 3.2)
            gcol = (255, 120, 110) if sealed else (150, 120, 255)
            bcol = (240, 110, 110) if sealed else (150, 120, 235)
            icol = (60, 26, 38) if sealed else (24, 16, 52)
            self._blit_glow(s, ux, uy - 46, int(62 + pulse * 10), gcol, 110)
            _rr(s, bcol, ux - 27, uy - 92, 54, 92, 22)
            _rr(s, icol, ux - 21, uy - 86, 42, 86, 18)
            if sealed:
                _lock_icon(s, ux, uy - 52, (255, 170, 150), 1.2)
            else:
                for k in range(3):
                    yy = uy - 30 - k * 16
                    c = (170 + 40 * pulse, 150 + 30 * pulse, 255)
                    _line(s, c, (ux - 9, yy + 7), (ux, yy), 3)
                    _line(s, c, (ux + 9, yy + 7), (ux, yy), 3)

        # horizontal doors (left / right) with optional rune barrier
        for door in room["doors"]:
            self._draw_door(game, door, t)

        # springs
        for sp in game.springs:
            self._draw_spring(sp, t)

    def _draw_door(self, game, door, t):
        s = self.screen
        side = door["side"]
        if side == "L":
            x0, cx = 0, 14
        elif side == "R":
            x0, cx = PLAY_W - 28, PLAY_W - 14
        else:
            return
        barrier = game._door_barrier(door)
        pulse = 0.5 + 0.5 * math.sin(t * 4.0)
        if barrier is not None:
            # locked rune barrier
            rcol = RUNE_COLOR.get(door.get("rune"), (190, 160, 255))
            self._blit_glow(s, cx, 510, int(52 + pulse * 8), rcol, 100)
            _rr(s, (*[int(c * 0.45) for c in rcol],), x0 + 1, 420, 30, 180, 6)
            _rr(s, rcol, x0 + 1, 420, 30, 180, 6, 2)
            for yy in range(438, 592, 26):
                _line(s, (*[int(c * 0.75) for c in rcol],), (x0 + 4, yy), (x0 + 28, yy), 2)
            self._draw_rune_glyph(s, door["rune"], cx, 510, 11, (245, 240, 255), 2)
            return
        if game.combat_locked():
            # sealed while enemies are still alive in this room
            self._blit_glow(s, cx, 510, int(46 + pulse * 8), (255, 110, 100), 90)
            _rr(s, (70, 28, 40), x0 + 1, 448, 26, 152, 8)
            _rr(s, (248, 120, 110), x0 + 1, 448, 26, 152, 8, 2)
            for yy in range(470, 592, 24):
                _line(s, (170, 76, 78), (x0 + 5, yy), (x0 + 23, yy), 3)
            _lock_icon(s, cx, 520, (255, 170, 150), 1.0)
            return
        # open portal
        self._blit_glow(s, cx, 520, int(46 + pulse * 8), (150, 120, 255), 95)
        _rr(s, (26, 18, 54), x0 + 1, 448, 26, 152, 8)
        _rr(s, (150, 120, 235), x0 + 1, 448, 26, 152, 8, 2)
        for k in range(3):
            cyy = 500 + k * 20
            a = 160 + 80 * math.sin(t * 4.0 - k * 0.8)
            cc = (min(255, a), min(255, int(a * 0.85)), 255)
            if side == "L":
                _line(s, cc, (x0 + 16, cyy - 7), (x0 + 8, cyy), 3)
                _line(s, cc, (x0 + 8, cyy), (x0 + 16, cyy + 7), 3)
            else:
                _line(s, cc, (x0 + 8, cyy - 7), (x0 + 16, cyy), 3)
                _line(s, cc, (x0 + 16, cyy), (x0 + 8, cyy + 7), 3)

    def _draw_spring(self, sp, t):
        s = self.screen
        ready = sp.cd <= 0.0
        pulse = 0.5 + 0.5 * math.sin(t * 3.0)
        base_col = (70, 200, 140) if ready else (70, 100, 110)
        if ready:
            self._blit_glow(s, sp.x, GROUND_Y - 16, int(46 + pulse * 10), (110, 240, 160), 110)
        _ell(s, (70, 58, 100), sp.x, GROUND_Y - 2, 36, 11)
        _ell(s, (104, 88, 144), sp.x, GROUND_Y - 5, 32, 8)
        _ell(s, base_col, sp.x, GROUND_Y - 5, 25, 5.5)
        if ready:
            for i in range(5):
                ph = (t * 0.8 + i * 0.23) % 1.0
                px = sp.x + math.sin(t * 2.0 + i * 2.1) * 14
                py = GROUND_Y - 10 - ph * 40
                _circ(s, (190, 255, 210), px, py, 2.6 * (1.0 - ph * 0.6))
            _ell(s, (220, 255, 235), sp.x, GROUND_Y - 6, 9, 2.2)

    # ------------------------------------------------------------ chests
    def _draw_chest(self, ch, t):
        s = self.screen
        x, y = ch.x, ch.y
        rcol = RUNE_COLOR.get(ch.rune, (255, 220, 130))
        pulse = 0.5 + 0.5 * math.sin(t * 3.6)
        if ch.opened:
            self._blit_glow(s, x, y - 26, 40, (255, 226, 150), 70)
            _rr(s, (120, 78, 44), x - 26, y - 24, 52, 24, 5)
            _rr(s, (92, 58, 34), x - 26, y - 8, 52, 8, 4)
            for bx in (x - 21, x + 15):
                _rr(s, GOLD, bx, y - 24, 6, 24, 2)
            _rr(s, (255, 226, 150), x - 22, y - 25, 44, 5, 2)
            _rr(s, (196, 140, 80), x - 28, y - 46, 56, 14, 6)
            _rr(s, GOLD, x - 28, y - 34, 56, 4, 2)
            for i in range(4):
                ph = (t * 0.9 + i * 0.27) % 1.0
                py = y - 34 - ph * 34
                px = x - 16 + i * 11 + math.sin(t * 3 + i) * 4
                _circ(s, (255, 240, 180), px, py, max(1.0, 2.4 * (1.0 - ph)))
        else:
            self._blit_glow(s, x, y - 26, int(42 + pulse * 8), rcol, 105)
            _rr(s, (120, 78, 44), x - 26, y - 24, 52, 24, 5)
            _rr(s, (92, 58, 34), x - 26, y - 8, 52, 8, 4)
            for bx in (x - 21, x + 15):
                _rr(s, GOLD, bx, y - 24, 6, 24, 2)
            _rr(s, (170, 114, 64), x - 28, y - 44, 56, 22, 10)
            _rr(s, (200, 142, 82), x - 28, y - 44, 56, 8, 6)
            _rr(s, GOLD, x - 28, y - 26, 56, 4, 2)
            _rr(s, GOLD, x - 8, y - 30, 16, 16, 4)
            _circ(s, (40, 26, 40), x, y - 22, 8)
            self._draw_rune_glyph(s, ch.rune, x, y - 22, 4.6, rcol, 2)

    # ------------------------------------------------------------ obstacles
    def _draw_obstacles(self, game, t):
        s = self.screen
        for ob in game.obstacles:
            if not ob.alive:
                continue
            if ob.kind == "magma_pool":
                if ob.frozen:
                    _rr(s, (140, 212, 238), ob.x, ob.y, ob.w, ob.h, 4)
                    _rr(s, (214, 246, 255), ob.x, ob.y, ob.w, 6, 3)
                    _rr(s, (90, 170, 205), ob.x, ob.y + ob.h - 5, ob.w, 5, 2)
                    for i, off in enumerate((34, 92, 150, 210, 262)):
                        if off < ob.w - 10:
                            a = 0.5 + 0.5 * math.sin(t * 4.0 + i * 1.3)
                            _line(s, (236, 252, 255), (ob.x + off, ob.y + 8), (ob.x + off + 12, ob.y + 15), 2)
                            _circ(s, (255, 255, 255), ob.x + off + 16, ob.y + 5, 1.2 + a * 1.4)
                    for i in range(5):
                        tw = 0.5 + 0.5 * math.sin(t * 5.0 + i * 2.2)
                        _circ(s, (255, 255, 255), ob.x + 24 + i * 66, ob.y - 3 + math.sin(t * 2 + i) * 2, 1.5 + tw * 1.5)
                else:
                    self._blit_glow(s, ob.cx, ob.y + 4, 80, (255, 110, 40), 100)
                    _rr(s, (120, 34, 18), ob.x, ob.y + 2, ob.w, ob.h - 2, 0)
                    _rr(s, (176, 56, 22), ob.x, ob.y + 4, ob.w, ob.h - 6, 0)
                    step = 16
                    xx = ob.x + 4
                    while xx < ob.x + ob.w:
                        yy = ob.y + 6 + math.sin(t * 3.2 + xx * 0.05) * 3.0
                        _ell(s, (255, 126, 40), xx, yy, 10, 6)
                        _ell(s, (255, 190, 80), xx + 2, yy - 1, 5, 3)
                        xx += step
                    for i in range(7):
                        ph = (t * 0.55 + i * 0.143) % 1.0
                        bx = ob.x + 16 + ((i * 47 + 23) % max(20, int(ob.w) - 30))
                        by = ob.y + 8 - ph * 20
                        if ph < 0.8:
                            _circ(s, (255, 214, 120), bx, by, 2.2 + (1 - ph) * 2)
            elif ob.kind == "vines":
                self._draw_vines(ob, t)
            elif ob.kind == "flame_wall":
                self._draw_flame_wall(ob, t)
            else:  # cracked_wall
                self._draw_cracked_wall(ob, t)

    def _draw_vines(self, ob, t):
        s = self.screen
        cx = ob.cx
        flash = ob.hit_flash > 0.0
        _rr(s, (46, 30, 26), cx - 22, GROUND_Y - 6, 44, 10, 4)
        for k in range(4):
            xk = cx + (k - 1.5) * (ob.w * 0.24)
            pts = []
            yy = GROUND_Y
            while yy >= ob.y:
                px = xk + math.sin(t * 2.0 + yy * 0.045 + k * 1.7) * 8.0
                pts.append((px, yy))
                yy -= 22
            col_d = (120, 230, 140) if flash else (28, 84, 44)
            col_m = (200, 255, 210) if flash else (66, 156, 78)
            col_l = (240, 255, 240) if flash else (112, 204, 116)
            if len(pts) >= 2:
                pygame.draw.lines(s, col_d, False, pts, 9)
                pygame.draw.lines(s, col_m, False, pts, 5)
                pygame.draw.lines(s, col_l, False, pts, 2)
            for i, (px, py) in enumerate(pts[1:-1:2]):
                side = 1 if (i + k) % 2 == 0 else -1
                _ell(s, col_m, px + side * 11, py - 4, 10, 5)
                _poly(s, col_d, [(px + side * 3, py + 2), (px + side * 13, py + 4), (px + side * 6, py + 9)])
        for k in range(3):
            fx = cx + (k - 1) * 15 + math.sin(t * 2.4 + k) * 3
            fy = ob.y + 26 + k * 44
            _circ(s, (196, 130, 240), fx, fy, 5.5)
            _circ(s, (255, 220, 140), fx, fy, 2.2)

    def _draw_flame_wall(self, ob, t):
        s = self.screen
        cx = ob.cx
        flash = ob.hit_flash > 0.0
        yy = ob.y
        i = 0
        while yy < GROUND_Y:
            sway = math.sin(t * 7.0 + yy * 0.045) * 7.0
            rx = 20.0 + math.sin(t * 11.0 + i * 1.3) * 3.5
            col_o = (255, 180, 170) if flash else (255, 96, 34)
            col_m = (255, 220, 200) if flash else (255, 168, 56)
            col_c = (255, 255, 240) if flash else (255, 236, 150)
            _ell(s, col_o, cx + sway * 0.5, yy + 16, rx, 21)
            _ell(s, col_m, cx + sway * 0.7, yy + 14, rx * 0.66, 15)
            _ell(s, col_c, cx + sway * 0.85, yy + 12, rx * 0.34, 8)
            yy += 24
            i += 1
        self._blit_glow(s, cx, 380, 72, (255, 140, 50), 95)
        for k in range(4):
            ph = (t * 0.9 + k * 0.25) % 1.0
            _circ(s, (255, 210, 120), cx + math.sin(t * 5 + k * 2) * 16, 380 - ph * 140, 2.5 * (1 - ph * 0.6))

    def _draw_cracked_wall(self, ob, t):
        s = self.screen
        flash = ob.hit_flash > 0.0
        c_main = (236, 228, 244) if flash else (132, 122, 148)
        c_light = (255, 255, 255) if flash else (172, 160, 190)
        c_dark = (60, 50, 78)
        n = 4
        bh = ob.h / n
        _rr(s, c_dark, ob.x - 3, ob.y - 3, ob.w + 6, ob.h + 6, 8)
        for i in range(n):
            yy = ob.y + i * bh
            off = (-2 if i % 2 == 0 else 2)
            _rr(s, c_main, ob.x + off, yy, ob.w - 4, bh - 5, 7)
            _rr(s, c_light, ob.x + off, yy, ob.w - 4, 5, 3)
        # crack
        cx = ob.cx
        pts = [(cx - 4, ob.y + 8), (cx + 9, ob.y + bh * 0.9), (cx - 8, ob.y + bh * 1.8),
               (cx + 7, ob.y + bh * 2.6), (cx - 3, ob.y + bh * 3.2), (cx + 5, ob.y + ob.h - 10)]
        pygame.draw.lines(s, c_dark, False, pts, 4)
        pygame.draw.lines(s, (30, 22, 44), False, pts, 2)
        # dust hints
        for i in range(3):
            ph = (t * 0.5 + i * 0.3) % 1.0
            _circ(s, (150, 140, 165), ob.x + 8 + i * 12, GROUND_Y - 4 - ph * 14, 2.2 * (1 - ph))

    # ------------------------------------------------------------ player
    def _draw_mage(self, p, t, ox, oy, armed):
        s = self.screen
        if p.invuln > 0.0 and int(t * 18) % 2 == 0:
            return
        x = p.x + ox
        y = p.y + oy
        f = p.facing
        hs = 0.66 if p.crouch else 1.0
        moving = abs(p.vx) > 20.0 and p.on_ground
        run_phase = t * 13.0
        if p.climbing:
            bob = math.sin(t * 11.0) * 1.6
        elif not p.on_ground:
            bob = -2.0 if p.vy < 0 else 2.0
        elif moving:
            bob = -abs(math.sin(run_phase)) * 3.5
        else:
            bob = math.sin(t * 3.2) * 2.0
        yb = y + bob * hs
        sway = math.sin(t * 3.6) * 2.0 - (p.vx / 300.0) * 3.0

        # robe
        sh_y = yb - 56.0 * hs
        _poly(s, ROBE, [(x - 15, sh_y), (x + 15, sh_y), (x + 24 + sway, yb), (x - 24 + sway, yb)])
        _poly(s, ROBE_DARK, [(x + 3, sh_y), (x + 15, sh_y), (x + 24 + sway, yb), (x + 8 + sway, yb)])
        _poly(s, ROBE_LIGHT, [(x - 15, sh_y), (x - 7, sh_y), (x - 14 + sway, yb), (x - 24 + sway, yb)])
        _poly(s, GOLD, [(x - 24 + sway, yb), (x + 24 + sway, yb),
                        (x + 21 + sway, yb - 6.0 * hs), (x - 21 + sway, yb - 6.0 * hs)])
        pygame.draw.rect(s, GOLD, pygame.Rect(int(x - 15), int(yb - 36 * hs), 30, int(5 * hs) + 2), border_radius=2)

        # boots
        if p.climbing:
            s1 = math.sin(t * 11.0) * 4.0
            _ell(s, BOOT, x - 7, yb - 6 - s1 * 0.6, 8, 5)
            _ell(s, BOOT, x + 7, yb - 6 + s1 * 0.6, 8, 5)
        elif moving:
            s1 = math.sin(run_phase) * 6.0
            _ell(s, BOOT, x - 7 + s1, yb - 4 * hs, 8, 5)
            _ell(s, BOOT, x + 7 - s1, yb - 4 * hs, 8, 5)
        else:
            _ell(s, BOOT, x - 7, yb - 4 * hs, 8, 5)
            _ell(s, BOOT, x + 7, yb - 4 * hs, 8, 5)

        # head
        hy = yb - 68.0 * hs
        _circ(s, SKIN, x, hy, 11)
        look = f * 2.5
        _circ(s, (32, 26, 66), x - 4 + look, hy - 1, 2.2)
        _circ(s, (32, 26, 66), x + 4 + look, hy - 1, 2.2)
        _circ(s, (255, 170, 170), x - 7 + look, hy + 4, 2)
        _circ(s, (255, 170, 170), x + 7 + look, hy + 4, 2)

        # scarf
        _poly(s, SCARF_DARK, [(x - f * 8, yb - 54 * hs),
                              (x - f * (24 + math.sin(t * 7.0) * 5.0), yb - 48 * hs),
                              (x - f * 22, yb - 40 * hs),
                              (x - f * 6, yb - 46 * hs)])
        _poly(s, SCARF, [(x - 13, yb - 58 * hs), (x + 13, yb - 58 * hs),
                         (x + 16, yb - 50 * hs), (x - 15, yb - 50 * hs)])

        # pointed hat
        _ell(s, HAT_DARK, x, hy - 10 * hs, 21, 6)
        _poly(s, HAT, [(x - 13, hy - 10 * hs), (x + 13, hy - 10 * hs), (x + f * 12 + sway * 0.4, hy - 44 * hs)])
        _line(s, GOLD, (x - 12, hy - 10 * hs), (x + 12, hy - 10 * hs), 3)
        _circ(s, GOLD, x + f * 2, hy - 26 * hs, 2.2)

        # arm and staff
        casting = p.cast_anim > 0.0
        hand_x = x + f * (30.0 if casting else 21.0)
        hand_y = yb - (72.0 if casting else 38.0) * hs
        _line(s, ROBE_DARK, (x + f * 9, yb - 50 * hs), (hand_x - f * 3, hand_y + 4 * hs), 6)
        _circ(s, SKIN, hand_x - f * 3, hand_y + 4 * hs, 4)
        top_x = hand_x + f * 4
        top_y = hand_y - 34.0 * hs
        _line(s, WOOD, (hand_x - f * 2, hand_y + 16 * hs), (top_x, top_y), 4)

        # staff orb: READY = pulsing gold, casting = spell color
        orb_col = (110, 231, 255)
        glow_col = (110, 231, 255)
        glow_a = 110
        orb_r = 7.0
        if casting:
            glow_col = SPELLS[p.cast_skill]["color"] if p.cast_skill in SPELLS else GOLD
            glow_a = 185
            orb_r = 9.5
            orb_col = glow_col
        elif armed:
            glow_col = GOLD
            glow_a = 175
            orb_r = 8.6 + math.sin(t * 10.0) * 1.2
            orb_col = (255, 236, 170)
        self._blit_glow(s, top_x, top_y, int(22 + orb_r * 2.2), glow_col, glow_a)
        _circ(s, orb_col, top_x, top_y, orb_r)
        _circ(s, (255, 255, 255), top_x - 2, top_y - 2, orb_r * 0.38)

    # ------------------------------------------------------------ enemies
    def _draw_slime(self, e, t, ox, oy, look):
        s = self.screen
        x = e.x + ox
        y = e.y + oy
        r = e.radius
        boss = e.kind == "boss"
        if boss:
            sq = 1.0 + math.sin(e.age * 4.2) * 0.03
            if not e.on_ground:
                sq = 1.0 + min(0.16, abs(e.vy) / 3200.0)
            elif e.land > 0:
                sq = 1.0 - 0.2 * (e.land / 0.16)
            rx = r * 1.16 * sq
            ry = r * 0.92 / sq
            cy = y - ry + 2
            if e.enraged:
                c_dark, c_main, c_light = (127, 29, 29), (220, 70, 70), (252, 165, 165)
            else:
                c_dark, c_main, c_light = (22, 101, 52), (52, 211, 153), (167, 243, 208)
        else:
            sq = 1.0 + math.sin(e.age * 6.0 + e.phase) * 0.045
            if not e.on_ground:
                sq = 1.0 + min(0.22, abs(e.vy) / 1800.0)
            elif e.land > 0:
                sq = 1.0 - 0.26 * (e.land / 0.16)
            rx = r * 1.14 * sq
            ry = r * 1.0 / sq
            cy = y - ry + 2
            c_dark, c_main, c_light = (22, 101, 52), (74, 222, 128), (187, 247, 208)
        if e.chill > 0.0:
            c_dark, c_main, c_light = _chill_blend(c_dark), _chill_blend(c_main), _chill_blend(c_light)

        _ell(s, c_dark, x, cy, rx + 2.5, ry + 2.5)
        _ell(s, c_main, x, cy, rx, ry)
        _ell(s, c_light, x - rx * 0.34, cy - ry * 0.42, rx * 0.26, ry * 0.2)

        ey = cy - ry * 0.12
        ex_off = rx * 0.32
        for side in (-1, 1):
            ex = x + side * ex_off + look * 2.5
            if boss:
                _ell(s, (255, 255, 255), ex, ey, 9, 10)
                _circ(s, (20, 20, 30), ex + look * 2.5, ey + 1.5, 4.2)
            else:
                _circ(s, (255, 255, 255), ex, ey, 5.4)
                _circ(s, (20, 20, 30), ex + look * 1.6, ey + 0.6, 2.6)

        if boss:
            mxm = x + look * 6
            mym = cy + ry * 0.32
            _ell(s, (20, 20, 30), mxm, mym, 15, 7)
            _poly(s, (255, 255, 255), [(mxm - 9, mym - 5), (mxm - 3, mym - 5), (mxm - 6, mym + 2)])
            _poly(s, (255, 255, 255), [(mxm + 3, mym - 5), (mxm + 9, mym - 5), (mxm + 6, mym + 2)])
            # angry eyebrows
            _line(s, (20, 20, 30), (x - ex_off - 15 + look * 2.5, ey - 15), (x - ex_off + 9 + look * 2.5, ey - 21), 5)
            _line(s, (20, 20, 30), (x + ex_off + 15 + look * 2.5, ey - 15), (x + ex_off - 9 + look * 2.5, ey - 21), 5)
            # crown
            top = cy - ry + 2
            crown = [(x - 28, top), (x - 32, top - 22), (x - 15, top - 10), (x, top - 30),
                     (x + 15, top - 10), (x + 32, top - 22), (x + 28, top)]
            _poly(s, (30, 20, 40), [(px, py + 3) for px, py in crown])
            _poly(s, GOLD, crown)
            _circ(s, (255, 90, 120), x, top - 17, 4)
            _circ(s, (110, 231, 255), x - 21, top - 14, 3)
            _circ(s, (110, 231, 255), x + 21, top - 14, 3)
            if e.spit_anim > 0.0:
                self._blit_glow(s, mxm, mym, 20, (190, 240, 90), 150)
                _circ(s, (190, 240, 90), mxm, mym, 9)
        else:
            _circ(s, (20, 60, 40), x + look * 1.5, cy + ry * 0.3, 3.2)

        if e.hit_flash > 0.0:
            _ell(s, (255, 255, 255), x, cy, rx, ry)

    def _draw_bat(self, e, t, ox, oy, look):
        s = self.screen
        x = e.x + ox
        y = e.y + oy
        flap = math.sin(t * 15.0 + e.phase)
        body = (192, 132, 252)
        dark = (126, 58, 234)
        wing = (147, 90, 230)
        wing_l = (196, 150, 250)
        if e.chill > 0.0:
            body, dark, wing, wing_l = _chill_blend(body), _chill_blend(dark), _chill_blend(wing), _chill_blend(wing_l)
        for side in (-1, 1):
            tipx = x + side * (30.0 + 4.0 * abs(flap))
            tipy = y - 12.0 + flap * 14.0
            pts = [(x + side * 8, y - 4), (x + side * 17, y - 14 + flap * 5), (tipx, tipy),
                   (x + side * 25, y + 2 + flap * 6), (x + side * 15, y + 8 + flap * 2), (x + side * 7, y + 4)]
            _poly(s, wing, pts)
            _poly(s, wing_l, [(x + side * 8, y - 4), (x + side * 17, y - 14 + flap * 5),
                              (x + side * 22, y - 8 + flap * 8), (x + side * 12, y - 1)])
        _poly(s, dark, [(x - 10, y - 10), (x - 5, y - 22), (x - 1, y - 11)])
        _poly(s, dark, [(x + 10, y - 10), (x + 5, y - 22), (x + 1, y - 11)])
        _circ(s, dark, x, y, 15)
        _circ(s, body, x, y, 13)
        _circ(s, (253, 224, 71), x - 5 + look * 1.5, y - 1, 3.2)
        _circ(s, (253, 224, 71), x + 5 + look * 1.5, y - 1, 3.2)
        _circ(s, (30, 20, 40), x - 5 + look * 2.2, y - 1, 1.5)
        _circ(s, (30, 20, 40), x + 5 + look * 2.2, y - 1, 1.5)
        _poly(s, (255, 255, 255), [(x - 3, y + 4), (x - 1, y + 8), (x + 1, y + 4)])
        _poly(s, (255, 255, 255), [(x + 2, y + 4), (x + 4, y + 8), (x + 6, y + 4)])
        if e.hit_flash > 0.0:
            _circ(s, (255, 255, 255), x, y, 14)

    def _draw_golem(self, e, t, ox, oy, look):
        s = self.screen
        x = e.x + ox
        y = e.y + oy
        soft = e.softened > 0.0
        clay = (178, 122, 78)
        clay_d = (118, 78, 50)
        clay_l = (214, 166, 116)
        if soft:
            clay, clay_d, clay_l = _chill_blend(clay, 0.45), _chill_blend(clay_d, 0.45), _chill_blend(clay_l, 0.45)
        if e.chill > 0.0:
            clay, clay_d, clay_l = _chill_blend(clay, 0.3), _chill_blend(clay_d, 0.3), _chill_blend(clay_l, 0.3)
        sway = math.sin(t * 4.0 + e.phase) * 2.0
        # legs
        _ell(s, clay_d, x - 14, y - 6, 11, 9)
        _ell(s, clay_d, x + 14, y - 6, 11, 9)
        # arms
        _rr(s, clay_d, x - 40, y - 66 + sway * 0.4, 15, 40, 7)
        _rr(s, clay_d, x + 25, y - 66 - sway * 0.4, 15, 40, 7)
        # torso
        _rr(s, clay_d, x - 29, y - 76, 58, 72, 16)
        _rr(s, clay, x - 26, y - 74, 52, 66, 14)
        _rr(s, clay_l, x - 18, y - 62, 36, 30, 10)
        # cracks
        _line(s, clay_d, (x - 12, y - 56), (x - 2, y - 44), 2)
        _line(s, clay_d, (x - 2, y - 44), (x - 10, y - 32), 2)
        _line(s, clay_d, (x + 12, y - 36), (x + 6, y - 26), 2)
        # head
        _rr(s, clay_d, x - 17 + look * 2, y - 104, 34, 30, 9)
        _rr(s, clay, x - 14 + look * 2, y - 102, 28, 26, 8)
        if soft:
            # melting drips
            for k in (-16, -2, 12, 22):
                drop = (t * 18.0 + k * 3) % 22.0
                _ell(s, _chill_blend(clay_l, 0.4), x + k, y - 40 + drop, 3.2, 5.0)
            _ell(s, _chill_blend(clay_d, 0.3), x, y - 2, 30, 5)
        # eyes
        ey = y - 90
        ecol = (255, 220, 110) if not soft else (150, 200, 230)
        _circ(s, (30, 20, 20), x - 7 + look * 3, ey, 4.2)
        _circ(s, (30, 20, 20), x + 7 + look * 3, ey, 4.2)
        _circ(s, ecol, x - 7 + look * 3.6, ey, 2.2)
        _circ(s, ecol, x + 7 + look * 3.6, ey, 2.2)
        if e.hit_flash > 0.0:
            _rr(s, (255, 255, 255), x - 28, y - 76, 56, 72, 16)
            _rr(s, (255, 255, 255), x - 16 + look * 2, y - 103, 32, 28, 9)

    # ------------------------------------------------------------ world
    def _draw_world(self, game, t, state, codex_open):
        s = self.screen
        W, H = self.W, self.H
        s.blit(self.bg, (0, 0))
        self._draw_fireflies(t)

        ox = oy = 0.0
        if game.shake_t > 0.0:
            mag = game.shake_mag * (game.shake_t / max(game.shake_dur, 1e-6))
            ox = random.uniform(-mag, mag)
            oy = random.uniform(-mag, mag) * 0.7

        self._draw_room(game, t)

        p = game.player
        # shadows
        if not p.dead and not p.climbing:
            k = max(0.45, min(1.0, 1.0 - (GROUND_Y - p.y) / 520.0))
            self._blit_shadow(p.x + ox, GROUND_Y + oy + 2.0, 54 * k, 13 * k)
        for e in game.enemies:
            if not e.alive:
                continue
            if e.kind == "bat":
                k = max(0.35, min(0.85, 1.0 - (GROUND_Y - e.y) / 700.0))
                self._blit_shadow(e.x + ox, GROUND_Y + oy + 2.0, 36 * k, 9 * k)
            else:
                k = max(0.4, min(1.0, 1.0 - (GROUND_Y - e.y) / 520.0))
                w = e.radius * 2.3 * k
                self._blit_shadow(e.x + ox, GROUND_Y + oy + 2.0, w, w * 0.24)

        # chests on the floor / platforms (behind characters)
        for ch in game.chests:
            self._draw_chest(ch, t)

        self._draw_obstacles(game, t + 0.0)

        # enemies
        for e in game.enemies:
            if not e.alive:
                continue
            look = 1 if p.x >= e.x else -1
            if e.kind == "bat":
                self._draw_bat(e, t, ox, oy, look)
            elif e.kind == "golem":
                self._draw_golem(e, t, ox, oy, look)
            else:
                self._draw_slime(e, t, ox, oy, look)

        # player
        if not p.dead:
            self._draw_mage(p, t, ox, oy, game.armed)

        # projectiles
        for pr in game.projectiles:
            if pr.age < 0.0 or pr.dead:
                continue
            x = pr.x + ox
            y = pr.y + oy
            if pr.kind == "fireball":
                self._blit_glow(s, x, y, 30, (255, 130, 40), 170)
                _circ(s, (255, 120, 40), x, y, 9)
                _circ(s, (255, 175, 70), x, y, 7)
                _circ(s, (255, 244, 200), x - 1, y - 1, 4)
            elif pr.kind == "missile":
                self._blit_glow(s, x, y, 20, (244, 114, 182), 160)
                _circ(s, (244, 114, 182), x, y, 6.5)
                _circ(s, (255, 228, 244), x, y, 3.2)
            elif pr.kind == "water_jet":
                self._blit_glow(s, x, y, 46, (70, 180, 250), 140)
                ang = math.atan2(pr.vy, pr.vx)
                nx, ny = -math.sin(ang), math.cos(ang)
                for side in (-1, 0, 1):
                    off = side * 12.0
                    px = x + nx * off
                    py = y + ny * off
                    _ell(s, (56, 189, 248), px, py, 17, 15)
                    _ell(s, (140, 220, 255), px, py - 1, 11, 10)
                    _ell(s, (236, 250, 255), px - 2, py - 2, 5, 4)
            elif pr.kind == "rocket":
                self._blit_glow(s, x, y, 26, (255, 110, 60), 170)
                _circ(s, (255, 86, 76), x, y, 8)
                _circ(s, (255, 170, 110), x - 1, y - 1, 5)
                _circ(s, (255, 245, 220), x - 3, y - 3, 2.6)
            else:  # glob
                self._blit_glow(s, x, y, 20, (163, 230, 53), 130)
                _circ(s, (101, 163, 13), x, y, 9)
                _circ(s, (163, 230, 53), x, y, 7)
                _circ(s, (230, 252, 180), x - 2, y - 2, 2.6)

        # target reticle on nearest enemy while a prep gesture is armed
        e = game.nearest
        if state == "playing" and not codex_open and game.armed and e is not None and e.alive:
            cx, cy = enemy_center(e)
            cx += ox
            cy += oy
            rr = e.radius + 12.0 + math.sin(t * 6.0) * 2.0
            col = (255, 214, 120)
            for sx in (-1, 1):
                for sy in (-1, 1):
                    px = cx + sx * rr
                    py = cy + sy * rr
                    _line(s, col, (px, py), (px - sx * 9, py), 2)
                    _line(s, col, (px, py), (px, py - sy * 9), 2)

        # effect layer
        fx = self.fx
        fx.fill((0, 0, 0, 0))
        for rg in game.rings:
            a = max(0, min(255, int(255 * (rg.life / rg.max_life))))
            w = max(1, int(rg.width * (0.45 + 0.55 * rg.life / rg.max_life)))
            pygame.draw.circle(fx, (rg.color[0], rg.color[1], rg.color[2], a),
                               (int(rg.x + ox), int(rg.y + oy)), max(1, int(rg.r)), w)
        for pt in game.particles:
            u = max(0.0, min(1.0, pt.life / pt.max_life))
            a = int(255 * min(1.0, u * 1.6))
            rr = max(1.0, pt.size * (0.35 + 0.65 * u))
            pygame.draw.circle(fx, (pt.color[0], pt.color[1], pt.color[2], a),
                               (int(pt.x + ox), int(pt.y + oy)), int(round(rr)))
        for b in game.bolts:
            u = max(0.0, b.life / b.max_life)
            a = int(255 * min(1.0, u * 2.0))
            pts = [(int(px + ox), int(py + oy)) for px, py in b.points]
            if len(pts) >= 2:
                pygame.draw.lines(fx, (255, 224, 110, int(a * 0.55)), False, pts, max(2, int(10 * u)))
                pygame.draw.lines(fx, (255, 250, 224, a), False, pts, max(1, int(4 * u)))
        s.blit(fx, (0, 0))

        if game.flash_t > 0.0:
            a = int(game.flash_alpha * (game.flash_t / max(game.flash_dur, 1e-6)))
            if a > 0:
                fx.fill((game.flash_color[0], game.flash_color[1], game.flash_color[2], a))
                s.blit(fx, (0, 0))

        # floating texts
        for fl in game.floaters:
            u = max(0.0, min(1.0, fl.life / fl.max_life))
            a = int(255 * min(1.0, u * 2.2))
            self._text(s, fl.text, fl.size, fl.color, (fl.x + ox, fl.y + oy), "center",
                       bold=True, alpha=a, shadow=True)

        # rune prompt near a lock / drawing pad in rune mode
        if state == "playing" and not codex_open:
            if game.rune_mode:
                self._draw_rune_pad(game, t)
            elif game.rune_target is not None and not game.result:
                self._draw_rune_prompt(game, t)

        # banner
        if game.banner is not None and not codex_open:
            self._draw_banner(game.banner)

        # HUD dock (camera panel, score, minimap) + playfield HUD
        self._draw_hud(game, t)
        self._draw_hud_dock(game, t)

    def _draw_rune_prompt(self, game, t):
        s = self.screen
        target = game.rune_target
        rune_name = target["rune"]
        rcol = RUNE_COLOR.get(rune_name, (186, 156, 255))
        pulse = 0.5 + 0.5 * math.sin(t * 4.0)
        txt = f"Press F to draw: {RUNE_LABEL[rune_name]}"
        f = self.font(14, True)
        tw = f.size(txt)[0]
        w = tw + 54
        cx = _clamp(target["x"], w // 2 + 8, PLAY_W - w // 2 - 8)
        cy = max(190.0, target["y"] - 74.0)
        rect = pygame.Rect(int(cx - w / 2), int(cy - 17), int(w), 34)
        self._blit_glow(s, cx, cy, int(46 + pulse * 6), rcol, 80)
        _rr(s, (22, 15, 46), rect.x, rect.y, rect.w, rect.h, 12)
        _rr(s, rcol, rect.x, rect.y, rect.w, rect.h, 12, 2)
        self._draw_rune_glyph(s, rune_name, rect.x + 20, cy, 8, (245, 240, 255), 2)
        self._text(s, txt, 14, (255, 240, 200), (rect.x + 36, cy), "midleft", bold=True)

    def _draw_rune_pad(self, game, t):
        s = self.screen
        target = game.rune_target
        rune_name = target["rune"] if target is not None else "circle"
        rcol = RUNE_COLOR.get(rune_name, (186, 156, 255))
        panel = RUNE_PAD_PANEL
        canvas = RUNE_PAD_CANVAS
        cx = panel.centerx
        self.fx.fill((8, 5, 20, 150))
        s.blit(self.fx, (0, 0))
        _rr(s, (20, 14, 42), panel.x, panel.y, panel.w, panel.h, 18)
        _rr(s, rcol, panel.x, panel.y, panel.w, panel.h, 18, 3)
        self._text(s, "RUNE MODE", 18, GOLD, (cx, panel.y + 10), "midtop", bold=True)
        self._text(s, f"Draw: {RUNE_LABEL[rune_name]}", 17, rcol, (cx, panel.y + 34), "midtop", bold=True)

        status = self._last_status or {}
        mouse_stroke = getattr(game, "mouse_stroke", None)
        drawing = bool(status.get("tracing")) or mouse_stroke is not None
        if status.get("error"):
            self._text(s, "Camera unavailable: hold the mouse button on this pad, or press 7/8/9", 12,
                       (255, 200, 140), (cx, panel.y + 58), "midtop", bold=True)
        elif drawing:
            self._text(s, "Drawing... release SPACE / mouse button to submit", 13, (130, 235, 255),
                       (cx, panel.y + 57), "midtop", bold=True)
        else:
            self._text(s, "Hold SPACE and trace the rune in the air with your index finger", 12,
                       (206, 198, 236), (cx, panel.y + 53), "midtop")
            self._text(s, "or hold the left mouse button and draw right here", 12,
                       (206, 198, 236), (cx, panel.y + 68), "midtop")

        # ghost glyph shows the target shape
        self._draw_rune_glyph(s, rune_name, canvas.centerx, canvas.centery, 44, (52, 42, 86), 6)
        self._draw_rune_glyph(s, rune_name, canvas.centerx, canvas.centery, 44, (88, 74, 138), 2)
        # live stroke: auto-centred and auto-scaled into the canvas (hand position does not matter)
        stroke = mouse_stroke if mouse_stroke else (status.get("stroke") or [])
        if len(stroke) >= 2:
            pts = _fit_stroke(stroke, canvas)
            if len(pts) >= 2:
                pygame.draw.lines(s, (36, 110, 190), False, pts, 9)
                pygame.draw.lines(s, (110, 220, 255), False, pts, 5)
                pygame.draw.lines(s, (236, 252, 255), False, pts, 2)
                _circ(s, (255, 255, 255), pts[-1][0], pts[-1][1], 4)

        fb = game.rune_feedback
        if fb is not None:
            self._text(s, fb[0], 17, fb[1], (cx, panel.y + 248), "center", bold=True, shadow=True)
        hint = "F / ESC cancel  ·  Fallback keys: 7 Triangle · 8 Circle · 9 Zigzag"
        self._text(s, hint, 12, (176, 168, 210), (cx, panel.bottom - 26), "center")

    def _draw_banner(self, banner):
        title, sub, bt, dur = banner
        a = 255
        if bt < 0.22:
            a = int(255 * max(0.0, bt / 0.22))
        elif bt > dur - 0.4:
            a = int(255 * max(0.0, (dur - bt) / 0.4))
        a = max(0, min(255, a))
        s = self.screen
        cx = PLAY_W // 2
        cy = 226
        f = self.font(46, True)
        img = f.render(title, True, (255, 232, 160))
        img.set_alpha(a)
        sh = f.render(title, True, INK)
        sh.set_alpha(int(a * 0.8))
        r = img.get_rect(center=(cx, cy))
        s.blit(sh, r.move(3, 4))
        s.blit(img, r)
        if sub:
            self._text(s, sub, 18, (215, 205, 245), (cx, cy + 38), "midtop", alpha=a, shadow=True)

    # ------------------------------------------------------------ HUD
    def _draw_skill_glyph(self, skill, cx, cy, bright):
        s = self.screen
        gcol = (255, 255, 255) if bright else (172, 166, 196)
        col = SPELLS[skill]["color"]
        if skill == "fireball":
            _poly(s, gcol, [(cx, cy - 11), (cx + 7, cy + 1), (cx + 4.5, cy + 8), (cx - 4.5, cy + 8), (cx - 7, cy + 1)])
            _poly(s, col if bright else (90, 76, 110),
                  [(cx, cy - 3), (cx + 3.6, cy + 3), (cx + 1.8, cy + 7), (cx - 1.8, cy + 7), (cx - 3.6, cy + 3)])
        elif skill == "lightning":
            pts = [(cx + 3, cy - 12), (cx - 6, cy + 1), (cx - 1, cy + 1), (cx - 4, cy + 11),
                   (cx + 6, cy - 3), (cx + 2, cy - 3), (cx + 6, cy - 12)]
            _poly(s, gcol, pts)
        elif skill == "missile":
            pts = [(cx, cy - 11), (cx + 3.2, cy - 3.2), (cx + 11, cy), (cx + 3.2, cy + 3.2),
                   (cx, cy + 11), (cx - 3.2, cy + 3.2), (cx - 11, cy), (cx - 3.2, cy - 3.2)]
            _poly(s, gcol, pts)
            _circ(s, col if bright else (90, 76, 110), cx, cy, 2.6)
        elif skill == "water_jet":
            for off in (-4, 3):
                pts = [(cx + off, cy - 10), (cx + off + 4.5, cy), (cx + off, cy + 10), (cx + off - 4.5, cy)]
                _poly(s, gcol if off == -4 else (190, 240, 255), pts)
        elif skill == "fire_rocket":
            _poly(s, gcol, [(cx + 3, cy - 11), (cx + 6, cy - 2), (cx, cy + 4), (cx - 6, cy - 2)])
            _circ(s, gcol, cx, cy - 2, 2.4)
            _poly(s, col if bright else (90, 76, 110), [(cx - 4, cy + 4), (cx + 4, cy + 4), (cx, cy + 12)])
        else:  # frost
            for ang in range(0, 180, 45):
                a = math.radians(ang)
                dx, dy = math.cos(a) * 10.0, math.sin(a) * 10.0
                _line(s, gcol, (cx - dx, cy - dy), (cx + dx, cy + dy), 3)
            _circ(s, col if bright else (90, 76, 110), cx, cy, 2.8)
            _circ(s, gcol, cx, cy, 1.2)

    def _draw_hud(self, game, t):
        s = self.screen
        W, H = self.W, self.H
        p = game.player

        # top-left: HP
        panel = pygame.Rect(18, 14, 296, 62)
        _rr(s, PANEL_BG, panel.x, panel.y, panel.w, panel.h, 14)
        _rr(s, PANEL_BORDER, panel.x, panel.y, panel.w, panel.h, 14, 2)
        self._text(s, "HP", 15, GOLD, (34, 22), "topleft", bold=True)
        ratio = max(0.0, min(1.0, p.hp / p.max_hp))
        bar = pygame.Rect(34, 46, 240, 16)
        _rr(s, (52, 38, 86), bar.x, bar.y, bar.w, bar.h, 8)
        if ratio > 0.0:
            col = (74, 222, 128) if ratio > 0.5 else ((250, 204, 21) if ratio > 0.25 else (248, 113, 113))
            w = max(8, int(bar.w * ratio))
            _rr(s, col, bar.x, bar.y, w, bar.h, 8)
            hl = tuple(min(255, c + 60) for c in col)
            if w > 14:
                _rr(s, hl, bar.x + 4, bar.y + 3, w - 8, 3, 2)
        self._text(s, f"{int(p.hp)} / {p.max_hp}", 15, (240, 236, 255), (bar.right - 2, 30), "midright", bold=True)
        self._text(s, "A/D ←→ Move  W/↑ Jump·Climb  S/↓ Crouch·Drop", 12, (178, 168, 212), (20, 84),
                   "topleft", shadow=True)

        # top-center: room name + boss bar
        cx = PLAY_W // 2
        self._text(s, game.room["name"], 22, (255, 236, 190), (cx, 18), "midtop", bold=True, shadow=True)
        boss = next((e for e in game.enemies if e.kind == "boss" and e.alive), None)
        if boss is None and game.result is None and game.combat_locked():
            self._text(s, "Doors sealed - defeat all enemies to leave", 12, (255, 170, 150), (cx, 47),
                       "midtop", bold=True, shadow=True)
        if boss is not None and game.result is None:
            bw = 420
            bx = cx - bw // 2
            by = 86
            name = "Slime King · Enraged" if boss.enraged else "Slime King"
            self._text(s, name, 16, (255, 170, 170) if boss.enraged else (255, 220, 190),
                       (cx, by - 4), "midbottom", bold=True, shadow=True)
            _rr(s, (40, 22, 52), bx - 3, by - 3, bw + 6, 20, 10)
            _rr(s, PANEL_BORDER, bx - 3, by - 3, bw + 6, 20, 10, 2)
            r2 = max(0.0, boss.hp / boss.max_hp)
            if r2 > 0.0:
                c1 = (248, 113, 113) if boss.enraged else (192, 132, 252)
                _rr(s, c1, bx, by, max(8, int(bw * r2)), 14, 7)

        # bottom-center: skill cards (6 slots)
        card_w, card_h, gap = 108, 70, 8
        total = card_w * len(SKILL_ORDER) + gap * (len(SKILL_ORDER) - 1)
        x0 = (PLAY_W - total) // 2
        y0 = H - 16 - card_h
        prep = game.armed_prep
        for i, skill in enumerate(SKILL_ORDER):
            spec = SPELLS[skill]
            col = spec["color"]
            cx0 = x0 + i * (card_w + gap)
            rect = pygame.Rect(cx0, y0, card_w, card_h)
            unlocked = skill in game.progress["spells"]
            cd = game.cooldowns[skill]
            ready = unlocked and cd <= 0.0
            flash = game.cast_flash[skill]
            armed_here = unlocked and prep == spec["combo"][0] and not game.rune_mode
            _rr(s, PANEL_BG, rect.x, rect.y, rect.w, rect.h, 13)
            if flash > 0.0:
                border, bw = col, 3
            elif armed_here:
                border, bw = col, 2
            elif unlocked:
                border, bw = (PANEL_BORDER if ready else (64, 50, 104)), 2
            else:
                border, bw = (48, 38, 82), 2
            _rr(s, border, rect.x, rect.y, rect.w, rect.h, 13, bw)

            icx, icy = cx0 + 22, y0 + card_h // 2
            _circ(s, (14, 10, 30), icx, icy, 17)
            if unlocked:
                ic_col = col if ready else tuple(int(c * 0.42) for c in col)
                _circ(s, ic_col, icx, icy, 15)
                self._draw_skill_glyph(skill, icx, icy, ready or armed_here)
                name_col = (255, 246, 230) if ready else (150, 142, 178)
                hint_col = (186, 176, 222) if ready else (118, 108, 148)
                if armed_here and prep is not None:
                    hint_col = (255, 232, 170)
                self._text(s, spec["name"], 12, name_col, (cx0 + 43, y0 + 12), "topleft", bold=True)
                self._text(s, spec["card_hint"], 10, hint_col, (cx0 + 43, y0 + 31), "topleft")
                if not ready:
                    ov = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
                    pygame.draw.rect(ov, (8, 5, 20, 108), ov.get_rect(), border_radius=13)
                    s.blit(ov, rect.topleft)
                    self._text(s, f"{cd:.1f}", 14, (245, 242, 255), (icx, icy), "center", bold=True, shadow=True)
                    prog = 1.0 - max(0.0, min(1.0, cd / spec["cd"]))
                    _rr(s, (40, 30, 70), cx0 + 8, y0 + card_h - 8, card_w - 16, 4, 2)
                    if prog > 0.0:
                        _rr(s, col, cx0 + 8, y0 + card_h - 8, max(2, int((card_w - 16) * prog)), 4, 2)
            else:
                _circ(s, (34, 26, 62), icx, icy, 15)
                self._text(s, "?", 15, (120, 110, 156), (icx, icy), "center", bold=True)
                self._text(s, "???", 12, (118, 110, 150), (cx0 + 43, y0 + 12), "topleft", bold=True)
                self._text(s, "Locked", 10, (100, 92, 132), (cx0 + 43, y0 + 31), "topleft")

    def _draw_hud_dock(self, game, t):
        s = self.screen
        # score / time between camera panel and minimap
        cx = HUD_X + HUD_W // 2
        self._text(s, f"Score {game.score}", 22, (255, 220, 130), (cx, 230), "midtop", bold=True, shadow=True)
        mm = int(game.elapsed) // 60
        ss = int(game.elapsed) % 60
        self._text(s, f"Time {mm:02d}:{ss:02d}", 15, (200, 190, 230), (cx, 262), "midtop", shadow=True)
        self._draw_minimap(game, t)
        self._draw_camera_panel(self._last_status or {}, self._last_frame)

    # ------------------------------------------------------------ minimap
    def _draw_minimap(self, game, t):
        s = self.screen
        px, py, pw, ph = HUD_X, 498, HUD_W, 206
        _rr(s, (20, 14, 40), px, py, pw, ph, 14)
        _rr(s, PANEL_BORDER, px, py, pw, ph, 14, 2)
        self._text(s, game.room["name"], 14, GOLD, (px + pw // 2, py + 9), "midtop", bold=True)

        cols, rows = ROOM_GRID_COLS, ROOM_GRID_ROWS
        cw, ch, gx, gy = 40, 28, 12, 12
        grid_w = cols * cw + (cols - 1) * gx
        x0 = px + (pw - grid_w) // 2
        y0 = py + 44

        def cell_rect(grid):
            c, r = grid
            return pygame.Rect(x0 + c * (cw + gx), y0 + r * (ch + gy), cw, ch)

        visited = game.progress["visited"]
        # connections (draw each pair once)
        drawn = set()
        for rid, room in ROOMS.items():
            for door in room["doors"]:
                tid = door["to"]
                if tid not in ROOMS:
                    continue
                pair = tuple(sorted((rid, tid)))
                if pair in drawn:
                    continue
                drawn.add(pair)
                r1, r2 = ROOMS[rid], ROOMS[tid]
                c1 = cell_rect(r1["grid"]).center
                c2 = cell_rect(r2["grid"]).center
                lit = rid in visited and tid in visited
                col = (150, 124, 224) if lit else (70, 56, 112)
                if r1["grid"][1] == r2["grid"][1]:
                    # horizontal: connect the facing edges
                    if r1["grid"][0] < r2["grid"][0]:
                        a = (cell_rect(r1["grid"]).right, c1[1]); b = (cell_rect(r2["grid"]).left, c2[1])
                    else:
                        a = (cell_rect(r1["grid"]).left, c1[1]); b = (cell_rect(r2["grid"]).right, c2[1])
                else:
                    if r1["grid"][1] < r2["grid"][1]:
                        a = (c1[0], cell_rect(r1["grid"]).bottom); b = (c2[0], cell_rect(r2["grid"]).top)
                    else:
                        a = (c1[0], cell_rect(r1["grid"]).top); b = (c2[0], cell_rect(r2["grid"]).bottom)
                _line(s, col, a, b, 3)

        # cells + markers
        for rid, room in ROOMS.items():
            rect = cell_rect(room["grid"])
            is_cur = rid == game.room_id
            is_vis = rid in visited
            if is_cur:
                _rr(s, (88, 68, 146), rect.x, rect.y, rect.w, rect.h, 6)
                _rr(s, GOLD, rect.x, rect.y, rect.w, rect.h, 6, 2)
            elif is_vis:
                _rr(s, (44, 34, 84), rect.x, rect.y, rect.w, rect.h, 6)
                _rr(s, (120, 96, 184), rect.x, rect.y, rect.w, rect.h, 6, 1)
            else:
                _rr(s, (24, 18, 46), rect.x, rect.y, rect.w, rect.h, 6)
                _rr(s, (56, 44, 96), rect.x, rect.y, rect.w, rect.h, 6, 1)
            # unopened chest marker
            if is_vis and any(cid not in game.progress["opened"] for c in room["chests"] for cid in [c["id"]]):
                mx, my = rect.right - 7, rect.top + 7
                _poly(s, GOLD, [(mx, my - 4), (mx + 4, my), (mx, my + 4), (mx - 4, my)])
            if room.get("boss"):
                _circ(s, (248, 113, 113), rect.right - 7, rect.top + 7, 3.5)
            if is_cur:
                p = game.player
                pxp = rect.x + 5 + (p.x / PLAY_W) * (rect.w - 10)
                _circ(s, (255, 250, 210), pxp, rect.y + rect.h - 8, 3.2)
                _circ(s, (40, 30, 60), pxp, rect.y + rect.h - 8, 3.2, 1)

        # legend
        ly = y0 + rows * ch + (rows - 1) * gy + 10
        lx = x0
        _poly(s, GOLD, [(lx + 4, ly), (lx + 8, ly + 4), (lx + 4, ly + 8), (lx, ly + 4)])
        self._text(s, "Chest", 11, (190, 182, 218), (lx + 13, ly + 4), "midleft")
        _circ(s, (248, 113, 113), lx + 62, ly + 4, 3.5)
        self._text(s, "Boss", 11, (190, 182, 218), (lx + 70, ly + 4), "midleft")
        _circ(s, (255, 250, 210), lx + 114, ly + 4, 3.4)
        self._text(s, "You", 11, (190, 182, 218), (lx + 122, ly + 4), "midleft")

        found = game.codex_found()
        self._text(s, f"Rooms {len(visited)}/{len(ROOMS)}   Codex {found}/{CODEX_TOTAL}", 11,
                   (176, 168, 208), (x0, ly + 18), "topleft")
        self._text(s, "F: Rune mode   C: Codex", 11, (150, 142, 190), (x0, ly + 36), "topleft")

    # ------------------------------------------------------------ camera picture-in-picture
    def _draw_camera_panel(self, status, cam_frame):
        s = self.screen
        pw, ph = HUD_W, 202
        x, y = HUD_X, 14
        _rr(s, (20, 14, 40), x, y, pw, ph, 14)
        _rr(s, PANEL_BORDER, x, y, pw, ph, 14, 2)
        self._text(s, "Gesture Cam", 14, GOLD, (x + 12, y + 8), "topleft", bold=True)

        hand = status.get("hand", False)
        armed = status.get("armed", False)
        err = status.get("error")
        if err:
            st_txt, st_col = "Unavailable", (248, 113, 113)
        elif armed:
            st_txt, st_col = "READY", GOLD
        elif hand:
            st_txt, st_col = "Tracking", (125, 211, 252)
        else:
            st_txt, st_col = "No hand", (150, 140, 180)
        sw = self.font(13, armed).size(st_txt)[0]
        _circ(s, st_col, x + pw - 12 - sw - 12, y + 16, 5)
        self._text(s, st_txt, 13, st_col, (x + pw - 12, y + 16), "midright", bold=armed)

        fx0, fy0, fw, fh = x + 12, y + 32, pw - 24, 160
        frame_rect = pygame.Rect(fx0, fy0, fw, fh)
        _rr(s, (10, 7, 22), fx0, fy0, fw, fh, 8)
        if cam_frame is not None:
            try:
                img = pygame.image.frombuffer(cam_frame.tobytes(), (cam_frame.shape[1], cam_frame.shape[0]), "RGB")
                img = pygame.transform.smoothscale(img, (fw, fh))
                s.blit(img, (fx0, fy0))
            except Exception:
                pass
        else:
            msg = err or "Starting camera..."
            self._text(s, msg, 13, (180, 170, 210), frame_rect.center, "center")

        raw = status.get("raw", "none")
        prep = status.get("prep")
        rune_mode = status.get("rune_mode", False)
        if err:
            line, col = "Use keys 1-6 / 7-9 fallback", (190, 180, 220)
        elif rune_mode:
            line, col = "RUNE MODE · Hold SPACE to draw", (120, 222, 255)
        elif not hand:
            line, col = "Show your hand in frame", (170, 160, 205)
        elif prep == "fist":
            line, col = "FIST READY · Scissors/Palm/Point", (255, 220, 130)
        elif prep == "scissors":
            line, col = "SCISSORS READY · open palm", (255, 220, 130)
        elif prep == "point":
            line, col = "POINT READY · scissors", (255, 220, 130)
        elif prep == "palm":
            line, col = "PALM READY · point", (255, 220, 130)
        elif raw in GESTURE_LABEL:
            line, col = f"Tracked: {GESTURE_LABEL[raw]}", (180, 170, 210)
        else:
            line, col = "...", (190, 180, 220)
        strip = pygame.Rect(fx0 + 4, fy0 + fh - 24, fw - 8, 20)
        ov = pygame.Surface((strip.w, strip.h), pygame.SRCALPHA)
        pygame.draw.rect(ov, (10, 7, 22, 180), ov.get_rect(), border_radius=8)
        s.blit(ov, strip.topleft)
        self._text(s, line, 12, col, strip.center, "center", bold=True)

    # ------------------------------------------------------------ codex overlay
    def _draw_codex(self, game, t):
        s = self.screen
        self.fx.fill((8, 5, 20, 190))
        s.blit(self.fx, (0, 0))
        panel = pygame.Rect(104, 48, 1072, 624)
        _rr(s, (21, 14, 42), panel.x, panel.y, panel.w, panel.h, 20)
        _rr(s, (98, 72, 156), panel.x, panel.y, panel.w, panel.h, 20, 2)
        found = game.codex_found()
        self._text(s, "CODEX", 28, GOLD, (640, panel.y + 10), "midtop", bold=True, shadow=True)
        self._text(s, f"Discoveries & counters  ·  {found} / {CODEX_TOTAL}", 14, (206, 196, 236),
                   (640, panel.y + 52), "midtop")
        self._text(s, "C / TAB / ESC to close", 13, (170, 162, 205), (panel.right - 20, panel.y + 16),
                   "topright")

        sections = [("spells", "SPELLS"), ("monsters", "MONSTERS"), ("obstacles", "OBSTACLES & LOCKS")]
        col_x = [panel.x + 24, panel.x + 366, panel.x + 698]
        col_w = [324, 314, 350]
        row_h = 70
        y_top = panel.y + 112
        for ci, (sec_key, title) in enumerate(sections):
            entries = CODEX[sec_key]
            got = game.progress["codex"][sec_key]
            x = col_x[ci]
            w = col_w[ci]
            self._text(s, f"{title}  {len(got)}/{len(entries)}", 17, GOLD, (x, y_top - 28), "topleft", bold=True)
            _line(s, (84, 62, 132), (x, y_top - 6), (x + w, y_top - 6), 2)
            yy = y_top + 2
            for key, entry in entries.items():
                known = key in got
                rect = pygame.Rect(x, yy, w, row_h - 8)
                _rr(s, (28, 20, 56) if known else (18, 14, 34), rect.x, rect.y, rect.w, rect.h, 10)
                _rr(s, (74, 56, 118) if known else (40, 32, 70), rect.x, rect.y, rect.w, rect.h, 10, 1)
                if known:
                    ecol = entry.get("color", GOLD)
                    _rr(s, ecol, rect.x + 8, rect.y + 10, 6, rect.h - 20, 3)
                    self._text(s, entry["name"], 15, (255, 246, 232), (rect.x + 22, rect.y + 7), "topleft", bold=True)
                    ly = rect.y + 30
                    for line in entry["lines"][:2]:
                        self._text(s, line, 12, (200, 192, 232), (rect.x + 22, ly), "topleft")
                        ly += 16
                else:
                    _rr(s, (52, 42, 86), rect.x + 8, rect.y + 10, 6, rect.h - 20, 3)
                    self._text(s, "???", 15, (130, 122, 165), (rect.x + 22, rect.y + 7), "topleft", bold=True)
                    self._text(s, "Not discovered yet", 12, (110, 102, 142), (rect.x + 22, rect.y + 30), "topleft")
                yy += row_h
        self._text(s, "Counters: Fire burns Thorn Vines  ·  Water Jet extinguishes Flame Wall  ·  "
                      "Fire Rocket breaks Cracked Wall  ·  Frost freezes Magma Pool",
                   12, (170, 162, 205), (640, panel.bottom - 22), "center")

    # ------------------------------------------------------------ menu / results
    def _draw_menu(self, t, status, cam_frame):
        s = self.screen
        W = self.W
        s.blit(self.bg, (0, 0))
        self._draw_fireflies(t)

        p = Player()
        p.x = 96.0
        p.y = GROUND_Y
        p.facing = 1
        self._blit_shadow(p.x, GROUND_Y + 2, 54, 13)
        self._draw_mage(p, t, 0.0, 0.0, True)

        self._text(s, "GESTURE MAGE", 60, (255, 224, 140), (W // 2, 30), "midtop", bold=True,
                   shadow=True, shadow_off=(4, 4))
        self._text(s, "Rune-drawing dungeon exploration demo", 19, (206, 190, 245), (W // 2, 108),
                   "midtop", shadow=True)

        card = pygame.Rect(150, 150, 760, 532)
        _rr(s, (21, 14, 42), card.x, card.y, card.w, card.h, 20)
        _rr(s, (98, 72, 156), card.x, card.y, card.w, card.h, 20, 2)
        x0 = card.x + 34
        y = card.y + 16
        self._text(s, "SPELLS  (Prep → Release · auto-targets nearest enemy)", 19, GOLD, (x0, y), "topleft", bold=True)
        y += 30
        for skill in SKILL_ORDER:
            spec = SPELLS[skill]
            col = spec["color"]
            _circ(s, col, x0 + 8, y + 9, 6)
            self._text(s, f"{GESTURE_LABEL[spec['combo'][0]]} → {GESTURE_LABEL[spec['combo'][1]]}", 16,
                       (240, 234, 255), (x0 + 24, y), "topleft")
            self._text(s, spec["name"], 16, col, (x0 + 250, y), "topleft", bold=True)
            tag = "" if skill in ("fireball", "lightning", "missile") else "chest spell"
            if tag:
                self._text(s, tag, 12, (160, 152, 196), (x0 + 372, y + 3), "topleft")
            y += 24
        self._text(s, "Return to a ready pose after each cast; holding a release pose for 0.6s readies it.", 13,
                   (176, 166, 210), (x0, y + 1), "topleft")
        y += 26
        self._text(s, "RUNES & EXPLORATION", 19, GOLD, (x0, y), "topleft", bold=True)
        y += 28
        self._text(s, "Near a rune seal press F, then hold SPACE and draw the rune with your index finger", 14,
                   (240, 234, 255), (x0, y), "topleft")
        y += 21
        self._text(s, "(release SPACE to submit). Or hold the left mouse button and draw on the pad.", 14,
                   (240, 234, 255), (x0, y), "topleft")
        y += 24
        for i, rname in enumerate(RUNES):
            gx = x0 + 14 + i * 186
            self._draw_rune_glyph(s, rname, gx, y + 10, 10, RUNE_COLOR[rname], 3)
            self._text(s, f"{RUNE_LABEL[rname]}  (fallback key {7 + i})", 14, (214, 206, 238), (gx + 20, y + 1), "topleft")
        y += 30
        self._text(s, "Ladders: W/↑ climb up, S/↓ on a ledge climbs down, Space hops off. S/↓ in air fast-falls.", 13,
                   (176, 166, 210), (x0, y), "topleft")
        y += 26
        self._text(s, "CONTROLS", 19, GOLD, (x0, y), "topleft", bold=True)
        y += 26
        self._text(s, "A/D or ←/→ Move   W/↑ Jump/Climb   S/↓ Crouch/Drop   Space Jump   F Rune   C Codex", 14,
                   (240, 234, 255), (x0, y), "topleft")
        y += 22
        self._text(s, "1-6 Fallback cast   ·   7/8/9 Fallback runes (Triangle / Circle / Zigzag)   ·   ESC Quit", 14,
                   (240, 234, 255), (x0, y), "topleft")
        y += 26
        self._text(s, "GOAL", 19, GOLD, (x0, y), "topleft", bold=True)
        y += 26
        self._text(s, "Explore 8 rooms, open 3 rune chests for new spells, freeze the magma and defeat the Slime King.", 14,
                   (240, 234, 255), (x0, y), "topleft")

        a = int(190 + 65 * math.sin(t * 4.0))
        self._text(s, "Press SPACE or ENTER to start", 24, (255, 232, 150), (W // 2, card.bottom - 34),
                   "center", bold=True, alpha=a, shadow=True)

        # camera panel top-right
        self._draw_camera_panel(status, cam_frame)

    def _draw_end(self, state, game, t):
        s = self.screen
        W = self.W
        self.fx.fill((6, 4, 16, 178))
        s.blit(self.fx, (0, 0))
        win = state == "win"
        card = pygame.Rect(W // 2 - 270, 158, 540, 364)
        _rr(s, (24, 16, 50), card.x, card.y, card.w, card.h, 20)
        accent = (255, 214, 120) if win else (248, 113, 113)
        _rr(s, accent, card.x, card.y, card.w, card.h, 20, 3)
        title = "VICTORY!" if win else "DEFEATED"
        self._text(s, title, 54, accent, (W // 2, card.y + 22), "midtop", bold=True,
                   shadow=True, shadow_off=(4, 4))
        sub = "The Slime King is defeated. The ruins are at peace." if win else "Overwhelmed by monsters."
        self._text(s, sub, 17, (210, 200, 240), (W // 2, card.y + 100), "midtop")
        mm = int(game.elapsed) // 60
        ss = int(game.elapsed) % 60
        visited = len(game.progress["visited"])
        rows = [("Score", f"{game.score}"), ("Kills", f"{game.kills}"), ("Time", f"{mm:02d}:{ss:02d}"),
                ("Codex", f"{game.codex_found()} / {CODEX_TOTAL}"), ("Rooms", f"{visited} / {len(ROOMS)}")]
        y = card.y + 142
        for k, v in rows:
            self._text(s, k, 18, (176, 166, 210), (W // 2 - 130, y), "midleft")
            self._text(s, v, 20, (255, 240, 200), (W // 2 - 30, y), "midleft", bold=True)
            y += 32
        a = int(190 + 65 * math.sin(t * 4.0))
        self._text(s, "Press R or ENTER to play again · ESC to quit", 19, (235, 228, 255),
                   (W // 2, card.bottom - 32), "center", bold=True, alpha=a)

    # ------------------------------------------------------------ top-level render
    def render(self, state, game, t, status, cam_frame, codex_open=False):
        self._last_status = status
        self._last_frame = cam_frame
        if state == "menu":
            self._draw_menu(t, status, cam_frame)
            return
        self._draw_world(game, t, state, codex_open)
        if state in ("win", "lose"):
            self._draw_end(state, game, t)
        if codex_open:
            self._draw_codex(game, t)
