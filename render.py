"""All rendering: scene, characters, enemies, effects, HUD, camera PiP, menu and results."""
import math
import random

import pygame

from game import (GROUND_Y, SKILL_CD, SKILL_COLOR, SKILL_NAME, SKILL_ORDER, WAVE_COUNT,
                  Player, enemy_center)
from gesture import GESTURE_LABEL, SKILL_BY_GESTURE

SKILL_HINT = {"fireball": "Fist → Scissors", "lightning": "Fist → Palm", "missile": "Fist → Point"}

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


def _tower(surf, x, base_y, w, h, color):
    pygame.draw.rect(surf, color, pygame.Rect(int(x - w / 2), int(base_y - h), int(w), int(h)))
    _poly(surf, color, [(x - w / 2 - 3, base_y - h), (x + w / 2 + 3, base_y - h), (x, base_y - h - w * 1.25)])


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
        mx, my = 1020, 118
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

        # magic circle on the ground
        mc = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, cy = W // 2, 652
        for rx, ry, a in ((330, 74, 70), (250, 56, 90), (160, 36, 120)):
            pygame.draw.ellipse(mc, (168, 140, 255, a), pygame.Rect(cx - rx, cy - ry, rx * 2, ry * 2), 3)
        for i in range(12):
            ang = i / 12.0 * math.tau
            px = cx + math.cos(ang) * 290
            py = cy + math.sin(ang) * 65
            pygame.draw.circle(mc, (190, 170, 255, 110), (int(px), int(py)), 4)
        for i in range(6):
            a1 = i / 6.0 * math.tau
            a2 = a1 + math.pi * 2.0 / 3.0
            p1 = (cx + math.cos(a1) * 250, cy + math.sin(a1) * 56)
            p2 = (cx + math.cos(a2) * 250, cy + math.sin(a2) * 56)
            pygame.draw.line(mc, (168, 140, 255, 46), p1, p2, 2)
        bg.blit(mc, (0, 0))
        return bg

    # ------------------------------------------------------------ ambient
    def _draw_fireflies(self, t):
        s = self.screen
        for i, (a, b, c, d) in enumerate(self._fireflies):
            x = (a * self.W + math.sin(t * 0.35 + b * 6.28) * 70.0) % self.W
            y = 180.0 + b * 330.0 + math.sin(t * 0.6 + c * 6.28) * 40.0
            k = 0.5 + 0.5 * math.sin(t * 1.7 + i * 1.3)
            r = int(7 + 5 * k)
            col = (190, 255, 170) if i % 3 else (255, 240, 170)
            self._blit_glow(s, x, y, r, col, 80)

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
        if not p.on_ground:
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
        if moving:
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

        # staff orb: READY = pulsing gold, casting = skill color
        orb_col = (110, 231, 255)
        glow_col = (110, 231, 255)
        glow_a = 110
        orb_r = 7.0
        if casting:
            glow_col = SKILL_COLOR.get(p.cast_skill, GOLD)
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

    # ------------------------------------------------------------ world
    def _draw_world(self, game, t, state):
        s = self.screen
        W, H = self.W, self.H
        s.blit(self.bg, (0, 0))
        self._draw_fireflies(t)

        ox = oy = 0.0
        if game.shake_t > 0.0:
            mag = game.shake_mag * (game.shake_t / max(game.shake_dur, 1e-6))
            ox = random.uniform(-mag, mag)
            oy = random.uniform(-mag, mag) * 0.7

        p = game.player
        # shadows
        if not p.dead:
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
                w = (e.radius * 2.3 if e.kind == "slime" else e.radius * 2.2) * k
                self._blit_shadow(e.x + ox, GROUND_Y + oy + 2.0, w, w * 0.24)

        # enemies
        for e in game.enemies:
            if not e.alive:
                continue
            look = 1 if p.x >= e.x else -1
            if e.kind == "bat":
                self._draw_bat(e, t, ox, oy, look)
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
            else:
                self._blit_glow(s, x, y, 20, (163, 230, 53), 130)
                _circ(s, (101, 163, 13), x, y, 9)
                _circ(s, (163, 230, 53), x, y, 7)
                _circ(s, (230, 252, 180), x - 2, y - 2, 2.6)

        # target reticle
        e = game.nearest
        if state == "playing" and game.armed and e is not None and e.alive:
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

        # effect layer (particles / lightning / shock rings)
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
                pygame.draw.lines(fx, (170, 225, 255, int(a * 0.55)), False, pts, max(2, int(10 * u)))
                pygame.draw.lines(fx, (232, 248, 255, a), False, pts, max(1, int(4 * u)))
        s.blit(fx, (0, 0))

        # full-screen flash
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

        # banner
        if game.banner is not None:
            self._draw_banner(game.banner)

        # HUD
        self._draw_hud(game, t)

    def _draw_banner(self, banner):
        title, sub, bt, dur = banner
        a = 255
        if bt < 0.22:
            a = int(255 * max(0.0, bt / 0.22))
        elif bt > dur - 0.4:
            a = int(255 * max(0.0, (dur - bt) / 0.4))
        a = max(0, min(255, a))
        s = self.screen
        cy = 232
        f = self.font(52, True)
        img = f.render(title, True, (255, 232, 160))
        img.set_alpha(a)
        sh = f.render(title, True, INK)
        sh.set_alpha(int(a * 0.8))
        r = img.get_rect(center=(self.W // 2, cy))
        s.blit(sh, r.move(3, 4))
        s.blit(img, r)
        self._text(s, sub, 20, (215, 205, 245), (self.W // 2, cy + 44), "midtop", alpha=a, shadow=True)

    # ------------------------------------------------------------ HUD
    def _draw_skill_glyph(self, skill, cx, cy, bright):
        s = self.screen
        gcol = (255, 255, 255) if bright else (172, 166, 196)
        if skill == "fireball":
            _poly(s, gcol, [(cx, cy - 12), (cx + 8, cy + 1), (cx + 5, cy + 9), (cx - 5, cy + 9), (cx - 8, cy + 1)])
            inner = SKILL_COLOR["fireball"] if bright else (90, 76, 110)
            _poly(s, inner, [(cx, cy - 3), (cx + 4, cy + 3), (cx + 2, cy + 8), (cx - 2, cy + 8), (cx - 4, cy + 3)])
        elif skill == "lightning":
            pts = [(cx + 3, cy - 13), (cx - 6, cy + 1), (cx - 1, cy + 1), (cx - 4, cy + 12),
                   (cx + 7, cy - 3), (cx + 2, cy - 3), (cx + 6, cy - 13)]
            _poly(s, gcol, pts)
        else:
            pts = [(cx, cy - 12), (cx + 3.5, cy - 3.5), (cx + 12, cy), (cx + 3.5, cy + 3.5),
                   (cx, cy + 12), (cx - 3.5, cy + 3.5), (cx - 12, cy), (cx - 3.5, cy - 3.5)]
            _poly(s, gcol, pts)
            inner = SKILL_COLOR["missile"] if bright else (90, 76, 110)
            _circ(s, inner, cx, cy, 3)

    def _draw_hud(self, game, t):
        s = self.screen
        W, H = self.W, self.H
        p = game.player

        # top-left: HP
        panel = pygame.Rect(18, 14, 296, 62)
        pygame.draw.rect(s, PANEL_BG, panel, border_radius=14)
        pygame.draw.rect(s, PANEL_BORDER, panel, 2, border_radius=14)
        self._text(s, "HP", 15, GOLD, (34, 22), "topleft", bold=True)
        ratio = max(0.0, min(1.0, p.hp / p.max_hp))
        bar = pygame.Rect(34, 46, 240, 16)
        pygame.draw.rect(s, (52, 38, 86), bar, border_radius=8)
        if ratio > 0.0:
            col = (74, 222, 128) if ratio > 0.5 else ((250, 204, 21) if ratio > 0.25 else (248, 113, 113))
            w = max(8, int(bar.w * ratio))
            pygame.draw.rect(s, col, pygame.Rect(bar.x, bar.y, w, bar.h), border_radius=8)
            hl = tuple(min(255, c + 60) for c in col)
            if w > 14:
                pygame.draw.rect(s, hl, pygame.Rect(bar.x + 4, bar.y + 3, w - 8, 3), border_radius=2)
        self._text(s, f"{int(p.hp)} / {p.max_hp}", 15, (240, 236, 255), (bar.right - 2, 30), "midright", bold=True)

        # top-center: wave info / boss health bar
        boss = next((e for e in game.enemies if e.kind == "boss" and e.alive), None)
        if game.result is None:
            if game.wave_index < 0 or game.wave_state == "intro":
                self._text(s, "Get ready...", 22, (255, 236, 190), (W // 2, 26), "midtop", bold=True, shadow=True)
            else:
                wave_no = min(game.wave_index + 1, WAVE_COUNT)
                self._text(s, f"Wave {wave_no} / {WAVE_COUNT}", 24, (255, 236, 190), (W // 2, 22),
                           "midtop", bold=True, shadow=True)
                if boss is None:
                    alive = sum(1 for e in game.enemies if e.alive)
                    remain = alive + len(game.pending)
                    self._text(s, f"Enemies left: {remain}", 15, (190, 180, 220), (W // 2, 56), "midtop", shadow=True)

        if boss is not None and game.result is None:
            bw = 460
            bx = W // 2 - bw // 2
            by = 96
            name = "Slime King · Enraged" if boss.enraged else "Slime King"
            self._text(s, name, 17, (255, 170, 170) if boss.enraged else (255, 220, 190),
                       (W // 2, by - 4), "midbottom", bold=True, shadow=True)
            pygame.draw.rect(s, (40, 22, 52), pygame.Rect(bx - 3, by - 3, bw + 6, 20), border_radius=10)
            pygame.draw.rect(s, PANEL_BORDER, pygame.Rect(bx - 3, by - 3, bw + 6, 20), 2, border_radius=10)
            r2 = max(0.0, boss.hp / boss.max_hp)
            if r2 > 0.0:
                c1 = (248, 113, 113) if boss.enraged else (192, 132, 252)
                pygame.draw.rect(s, c1, pygame.Rect(bx, by, max(8, int(bw * r2)), 14), border_radius=7)

        # top-right (left of the camera panel): score / time
        rx = W - 16 - 264 - 18
        self._text(s, f"Score {game.score}", 24, (255, 220, 130), (rx, 14), "topright", bold=True, shadow=True)
        mm = int(game.elapsed) // 60
        ss = int(game.elapsed) % 60
        self._text(s, f"Time {mm:02d}:{ss:02d}", 16, (200, 190, 230), (rx - 2, 48), "topright", shadow=True)

        # bottom-center: skill cards
        card_w, card_h, gap = 170, 70, 10
        total = card_w * 3 + gap * 2
        x0 = (W - total) // 2
        y0 = H - 16 - card_h
        for i, skill in enumerate(SKILL_ORDER):
            cx0 = x0 + i * (card_w + gap)
            rect = pygame.Rect(cx0, y0, card_w, card_h)
            col = SKILL_COLOR[skill]
            cd = game.cooldowns[skill]
            ready = cd <= 0.0
            flash = game.cast_flash[skill]
            pygame.draw.rect(s, PANEL_BG, rect, border_radius=14)
            border = col if flash > 0.0 else (PANEL_BORDER if ready else (64, 50, 104))
            pygame.draw.rect(s, border, rect, 3 if flash > 0.0 else 2, border_radius=14)

            icx, icy = cx0 + 32, y0 + card_h // 2
            _circ(s, (14, 10, 30), icx, icy, 21)
            ic_col = col if ready else tuple(int(c * 0.42) for c in col)
            _circ(s, ic_col, icx, icy, 18)
            self._draw_skill_glyph(skill, icx, icy, ready and flash > 0.0)

            self._text(s, SKILL_NAME[skill], 18, (255, 246, 230) if ready else (158, 150, 186),
                       (cx0 + 59, y0 + 11), "topleft", bold=True)
            self._text(s, SKILL_HINT[skill], 12, (176, 166, 210) if ready else (124, 114, 154),
                       (cx0 + 59, y0 + 42), "topleft")
            self._text(s, str(i + 1), 14, (150, 140, 190), (cx0 + card_w - 10, y0 + 9), "topright", bold=True)

            if not ready:
                ov = pygame.Surface((card_w, card_h), pygame.SRCALPHA)
                pygame.draw.rect(ov, (8, 5, 20, 112), ov.get_rect(), border_radius=14)
                s.blit(ov, rect.topleft)
                # show the remaining cooldown right on the icon circle so it never collides with the name
                self._text(s, f"{cd:.1f}s", 17, (245, 242, 255), (icx, icy), "center", bold=True, shadow=True)
                prog = 1.0 - max(0.0, min(1.0, cd / SKILL_CD[skill]))
                pygame.draw.rect(s, (40, 30, 70), pygame.Rect(cx0 + 10, y0 + card_h - 9, card_w - 20, 4), border_radius=2)
                if prog > 0.0:
                    pygame.draw.rect(s, col, pygame.Rect(cx0 + 10, y0 + card_h - 9,
                                                         max(2, int((card_w - 20) * prog)), 4), border_radius=2)

        # bottom-left key hint
        self._text(s, "A/D/←→ Move  W/↑ Jump  S/↓ Crouch  1/2/3 Cast", 13, (176, 166, 208),
                   (20, H - 12), "bottomleft", shadow=True)

    # ------------------------------------------------------------ camera picture-in-picture
    def _draw_camera_panel(self, status, cam_frame):
        s = self.screen
        W, H = self.W, self.H
        pw, ph = 264, 226
        x = W - 16 - pw
        y = 14  # top-right corner, so the panel never covers the player or boss on the ground
        panel = pygame.Rect(x, y, pw, ph)
        pygame.draw.rect(s, (20, 14, 40), panel, border_radius=14)
        pygame.draw.rect(s, PANEL_BORDER, panel, 2, border_radius=14)
        self._text(s, "Gesture Cam", 15, GOLD, (x + 14, y + 9), "topleft", bold=True)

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
        sw = self.font(14, armed).size(st_txt)[0]
        _circ(s, st_col, x + pw - 14 - sw - 13, y + 18, 5)
        self._text(s, st_txt, 14, st_col, (x + pw - 14, y + 18), "midright", bold=armed)

        fx0, fy0, fw, fh = x + 8, y + 32, pw - 16, 178
        frame_rect = pygame.Rect(fx0, fy0, fw, fh)
        pygame.draw.rect(s, (10, 7, 22), frame_rect, border_radius=8)
        if cam_frame is not None:
            try:
                img = pygame.image.frombuffer(cam_frame.tobytes(), (cam_frame.shape[1], cam_frame.shape[0]), "RGB")
                img = pygame.transform.smoothscale(img, (fw, fh))
                s.blit(img, (fx0, fy0))
            except Exception:
                pass
        else:
            msg = err or "Starting camera..."
            self._text(s, msg, 14, (180, 170, 210), frame_rect.center, "center")

        raw = status.get("raw", "none")
        if err:
            line, col = "Use keys 1/2/3 as fallback", (190, 180, 220)
        elif not hand:
            line, col = "Show your hand in frame", (170, 160, 205)
        elif armed:
            line, col = "READY · Scissors / Palm / Point", (255, 220, 130)
        elif raw == "fist":
            line, col = "Hold fist...", (255, 220, 130)
        elif raw in SKILL_BY_GESTURE:
            sk = SKILL_BY_GESTURE[raw]
            line, col = f"{GESTURE_LABEL[raw]} → {SKILL_NAME[sk]}!", SKILL_COLOR[sk]
        elif raw == "other":
            line, col = "Unrecognized gesture", (190, 180, 220)
        else:
            line, col = "…", (190, 180, 220)
        strip = pygame.Rect(fx0 + 4, fy0 + fh - 26, fw - 8, 22)
        ov = pygame.Surface((strip.w, strip.h), pygame.SRCALPHA)
        pygame.draw.rect(ov, (10, 7, 22, 175), ov.get_rect(), border_radius=8)
        s.blit(ov, strip.topleft)
        self._text(s, line, 13, col, strip.center, "center", bold=True)

    # ------------------------------------------------------------ menu / results
    def _draw_menu(self, t, status, cam_frame):
        s = self.screen
        W = self.W
        s.blit(self.bg, (0, 0))
        self._draw_fireflies(t)

        p = Player()
        p.x = 108.0
        p.y = GROUND_Y
        p.facing = 1
        self._blit_shadow(p.x, GROUND_Y + 2, 54, 13)
        self._draw_mage(p, t, 0.0, 0.0, True)

        self._text(s, "GESTURE MAGE", 66, (255, 224, 140), (W // 2, 38), "midtop", bold=True,
                   shadow=True, shadow_off=(4, 4))
        self._text(s, "Camera-gesture × side-scrolling arena demo", 20, (206, 190, 245), (W // 2, 128),
                   "midtop", shadow=True)

        card = pygame.Rect(150, 176, 760, 482)
        pygame.draw.rect(s, (21, 14, 42), card, border_radius=20)
        pygame.draw.rect(s, (98, 72, 156), card, 2, border_radius=20)
        x0 = card.x + 36
        y = card.y + 20
        self._text(s, "CASTING GESTURES (auto-targets nearest enemy)", 22, GOLD, (x0, y), "topleft", bold=True)
        y += 40
        rows = [
            ("fireball", "Fist → Scissors", "Fireball"),
            ("lightning", "Fist → Open palm", "Lightning"),
            ("missile", "Fist → Index finger", "Missile"),
        ]
        for skill, how, what in rows:
            col = SKILL_COLOR[skill]
            _circ(s, col, x0 + 12, y + 13, 9)
            self._text(s, how, 19, (240, 234, 255), (x0 + 34, y), "topleft")
            self._text(s, what, 19, col, (x0 + 280, y), "topleft", bold=True)
            y += 33
        self._text(s, "· Fist = READY (staff glows gold); keep the fist, then switch to a gesture to cast.",
                   15, (176, 166, 210), (x0, y + 3), "topleft")
        y += 27
        self._text(s, "· Return to a fist after each cast; losing the hand cancels READY.", 15, (176, 166, 210),
                   (x0, y + 3), "topleft")
        y += 38
        self._text(s, "Controls", 22, GOLD, (x0, y), "topleft", bold=True)
        y += 36
        self._text(s, "A/D or ←/→ Move    W/↑/Space Jump    S/↓ Crouch (fast-fall in air)", 17, (240, 234, 255),
                   (x0, y), "topleft")
        y += 29
        self._text(s, "1 / 2 / 3 Keyboard fallback cast    ESC Quit", 17, (240, 234, 255),
                   (x0, y), "topleft")
        y += 38
        self._text(s, "Goal", 22, GOLD, (x0, y), "topleft", bold=True)
        y += 34
        self._text(s, "Survive 3 waves of monsters and defeat the final boss, the Slime King.", 17, (240, 234, 255),
                   (x0, y), "topleft")

        a = int(190 + 65 * math.sin(t * 4.0))
        self._text(s, "Press SPACE or ENTER to start", 26, (255, 232, 150), (W // 2, card.bottom - 40),
                   "center", bold=True, alpha=a, shadow=True)
        self._draw_camera_panel(status, cam_frame)

    def _draw_end(self, state, game, t):
        s = self.screen
        W = self.W
        self.fx.fill((6, 4, 16, 168))
        s.blit(self.fx, (0, 0))
        win = state == "win"
        card = pygame.Rect(W // 2 - 260, 170, 520, 330)
        pygame.draw.rect(s, (24, 16, 50), card, border_radius=20)
        accent = (255, 214, 120) if win else (248, 113, 113)
        pygame.draw.rect(s, accent, card, 3, border_radius=20)
        title = "VICTORY!" if win else "DEFEATED"
        self._text(s, title, 56, accent, (W // 2, card.y + 26), "midtop", bold=True,
                   shadow=True, shadow_off=(4, 4))
        sub = "The Slime King is defeated. Peace returns to the night." if win \
            else "Overwhelmed by monsters. Try again!"
        self._text(s, sub, 18, (210, 200, 240), (W // 2, card.y + 108), "midtop")
        mm = int(game.elapsed) // 60
        ss = int(game.elapsed) % 60
        rows = [("Score", f"{game.score}"), ("Kills", f"{game.kills}"), ("Time", f"{mm:02d}:{ss:02d}")]
        y = card.y + 158
        for k, v in rows:
            self._text(s, k, 20, (176, 166, 210), (W // 2 - 120, y), "midleft")
            self._text(s, v, 22, (255, 240, 200), (W // 2 - 10, y), "midleft", bold=True)
            y += 38
        a = int(190 + 65 * math.sin(t * 4.0))
        self._text(s, "Press R or ENTER to play again · ESC to quit", 20, (235, 228, 255), (W // 2, card.bottom - 34),
                   "center", bold=True, alpha=a)

    # ------------------------------------------------------------ top-level render
    def render(self, state, game, t, status, cam_frame):
        if state == "menu":
            self._draw_menu(t, status, cam_frame)
            return
        self._draw_world(game, t, state)
        if state in ("win", "lose"):
            self._draw_end(state, game, t)
        self._draw_camera_panel(status, cam_frame)
