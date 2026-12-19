"""Core gameplay simulation: player, skills, minion waves, boss, projectiles and effect state."""
import math
import random

import pygame

SCREEN_W, SCREEN_H = 1280, 720
GROUND_Y = 600
GRAVITY = 2000.0
PLAYER_SPEED = 305.0
PLAYER_JUMP = -745.0
PLAYER_X_MIN, PLAYER_X_MAX = 40.0, 1240.0

SKILL_ORDER = ("fireball", "lightning", "missile")
SKILL_CD = {"fireball": 1.0, "lightning": 2.8, "missile": 1.6}
SKILL_DMG = {"fireball": 34, "lightning": 26, "missile": 16}
SKILL_COLOR = {"fireball": (255, 140, 48), "lightning": (125, 211, 252), "missile": (244, 114, 182)}
SKILL_NAME = {"fireball": "Fireball", "lightning": "Lightning", "missile": "Missile"}

# Per wave: (delay in seconds from wave start, enemy kind, spawn side)
WAVES = [
    [(0.4, "slime", "L"), (0.9, "slime", "R"), (1.5, "slime", "L"), (2.1, "slime", "R")],
    [(0.2, "bat", "L"), (0.5, "slime", "R"), (0.9, "slime", "L"), (1.3, "bat", "R"),
     (1.8, "slime", "R"), (2.4, "bat", "L")],
    [(0.2, "slime", "L"), (0.4, "slime", "R"), (0.8, "bat", "R"), (1.1, "bat", "L"),
     (1.5, "slime", "L"), (1.9, "bat", "R"), (2.3, "slime", "R"), (2.8, "bat", "L")],
    [(0.7, "boss", "R")],
]
WAVE_COUNT = len(WAVES)


def _clamp(v, a, b):
    return a if v < a else b if v > b else v


def _vary(col, k):
    return tuple(max(0, min(255, int(c * k))) for c in col)


def enemy_center(e):
    if e.kind == "slime":
        return e.x, e.y - 26.0
    if e.kind == "bat":
        return e.x, e.y
    return e.x, e.y - 55.0


def player_rect(p):
    h = 32 if p.crouch else 54
    return pygame.Rect(int(p.x - 17), int(p.y - h), 34, h)


def _circle_rect(cx, cy, r, rect):
    nx = _clamp(cx, rect.left, rect.right)
    ny = _clamp(cy, rect.top, rect.bottom)
    return (cx - nx) ** 2 + (cy - ny) ** 2 <= r * r


def _jagged(a, b, amp=14.0):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy) or 1.0
    n = max(3, int(d / 30))
    nx, ny = -dy / d, dx / d
    pts = [a]
    for i in range(1, n):
        u = i / n
        off = random.uniform(-amp, amp) * (0.35 + 0.65 * math.sin(math.pi * u))
        pts.append((ax + dx * u + nx * off, ay + dy * u + ny * off))
    pts.append(b)
    return pts


def _ang_diff(a, b):
    return (b - a + math.pi) % (2 * math.pi) - math.pi


class Player:
    __slots__ = ("x", "y", "vx", "vy", "facing", "on_ground", "crouch", "hp", "max_hp",
                 "invuln", "cast_anim", "cast_skill", "kb", "dead", "hurt_flash", "land_t")

    def __init__(self):
        self.x = SCREEN_W * 0.5
        self.y = GROUND_Y
        self.vx = 0.0
        self.vy = 0.0
        self.facing = 1
        self.on_ground = True
        self.crouch = False
        self.max_hp = 100
        self.hp = 100
        self.invuln = 0.0
        self.cast_anim = 0.0
        self.cast_skill = None
        self.kb = 0.0
        self.dead = False
        self.hurt_flash = 0.0
        self.land_t = 0.0


class Enemy:
    __slots__ = ("kind", "x", "y", "vx", "vy", "hp", "max_hp", "radius", "speed", "dmg", "score",
                 "alive", "hit_flash", "on_ground", "hop_t", "age", "phase", "kb", "spit_t",
                 "summon_t", "enraged", "land", "spit_anim", "entered")

    def __init__(self, kind, x, y):
        self.kind = kind
        self.x = x
        self.y = y
        self.vx = 0.0
        self.vy = 0.0
        self.age = 0.0
        self.phase = random.uniform(0, math.tau)
        self.kb = 0.0
        self.hit_flash = 0.0
        self.alive = True
        self.land = 0.0
        self.spit_anim = 0.0
        self.entered = False
        self.spit_t = 0.0
        self.summon_t = 0.0
        self.enraged = False
        if kind == "slime":
            self.max_hp = 42
            self.hp = 42
            self.speed = 64.0
            self.radius = 26.0
            self.dmg = 10
            self.score = 10
            self.on_ground = True
            self.hop_t = random.uniform(0.3, 0.9)
        elif kind == "bat":
            self.max_hp = 28
            self.hp = 28
            self.speed = 128.0
            self.radius = 20.0
            self.dmg = 8
            self.score = 15
            self.on_ground = False
            self.hop_t = 0.0
        else:  # boss: Slime King
            self.max_hp = 420
            self.hp = 420
            self.speed = 40.0
            self.radius = 62.0
            self.dmg = 16
            self.score = 300
            self.on_ground = True
            self.hop_t = 1.2
            self.spit_t = 3.0
            self.summon_t = 7.0


class Projectile:
    __slots__ = ("kind", "x", "y", "vx", "vy", "age", "life", "target", "damage", "dead", "radius")

    def __init__(self, kind, x, y, vx, vy, damage, target=None, delay=0.0, life=4.0):
        self.kind = kind
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.age = -delay
        self.life = life
        self.target = target
        self.damage = damage
        self.dead = False
        self.radius = {"fireball": 11.0, "missile": 7.0, "glob": 9.0}.get(kind, 8.0)


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "color", "size", "gravity", "drag")

    def __init__(self, x, y, vx, vy, life, max_life, color, size, gravity=0.0, drag=0.0):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.life = life
        self.max_life = max_life
        self.color = color
        self.size = size
        self.gravity = gravity
        self.drag = drag


class Ring:
    __slots__ = ("x", "y", "r", "r0", "r1", "life", "max_life", "color", "width")

    def __init__(self, x, y, r0, r1, life, color, width=4.0):
        self.x = x
        self.y = y
        self.r0 = float(r0)
        self.r1 = float(r1)
        self.r = float(r0)
        self.life = life
        self.max_life = life
        self.color = color
        self.width = width


class Floater:
    __slots__ = ("x", "y", "vy", "text", "color", "life", "max_life", "size")

    def __init__(self, x, y, vy, text, color, life, max_life, size):
        self.x = x
        self.y = y
        self.vy = vy
        self.text = text
        self.color = color
        self.life = life
        self.max_life = max_life
        self.size = size


class Bolt:
    __slots__ = ("points", "life", "max_life")

    def __init__(self, points, life):
        self.points = points
        self.life = life
        self.max_life = life


class Game:
    def __init__(self, audio=None):
        self.audio = audio
        self.player = Player()
        self.enemies = []
        self.projectiles = []
        self.particles = []
        self.rings = []
        self.floaters = []
        self.bolts = []
        self.cooldowns = {k: 0.0 for k in SKILL_ORDER}
        self.cast_flash = {k: 0.0 for k in SKILL_ORDER}
        self.score = 0
        self.kills = 0
        self.elapsed = 0.0
        self.wave_index = -1
        self.wave_state = "intro"   # intro / spawning / gap / done
        self.wave_clock = 0.0
        self.wave_timer = 1.3
        self.pending = []
        self.banner = None          # [title, subtitle, elapsed, duration]
        self.result = None          # "win" / "lose"
        self.result_timer = 0.0
        self.armed = False
        self.nearest = None
        self.shake_t = 0.0
        self.shake_mag = 0.0
        self.shake_dur = 0.0
        self.flash_t = 0.0
        self.flash_dur = 1.0
        self.flash_color = (255, 255, 255)
        self.flash_alpha = 0
        self._deny_t = 0.0

    # ---------- helpers ----------
    def _sfx(self, name, vol=1.0):
        if self.audio is not None:
            self.audio.play(name, vol)

    def _particle(self, x, y, vx, vy, life, color, size, gravity=0.0, drag=0.0):
        self.particles.append(Particle(x, y, vx, vy, life, life, color, size, gravity, drag))

    def burst(self, x, y, n, color, speed=200.0, size=4.0, life=0.4, gravity=0.0):
        for _ in range(n):
            ang = random.uniform(0, math.tau)
            sp = speed * random.uniform(0.25, 1.0)
            vx = math.cos(ang) * sp
            vy = math.sin(ang) * sp - (speed * 0.25 if gravity else 0.0)
            col = (255, 255, 255) if random.random() < 0.1 else _vary(color, random.uniform(0.72, 1.22))
            self._particle(x, y, vx, vy, life * random.uniform(0.6, 1.0), col,
                           size * random.uniform(0.6, 1.1), gravity, drag=1.2)

    def ring(self, x, y, r0, r1, life, color, width=4.0):
        self.rings.append(Ring(x, y, r0, r1, life, color, width))

    def add_floater(self, x, y, text, color=(255, 255, 255), size=18, life=0.7, vy=-46.0):
        self.floaters.append(Floater(x, y, vy, text, color, life, life, size))

    def shake(self, mag, dur):
        if self.shake_t <= 0.0 or mag >= self.shake_mag * (self.shake_t / max(self.shake_dur, 1e-6)):
            self.shake_mag = float(mag)
            self.shake_t = float(dur)
            self.shake_dur = float(dur)

    def _flash(self, color, dur=0.2, alpha=70):
        self.flash_color = color
        self.flash_t = dur
        self.flash_dur = dur
        self.flash_alpha = alpha

    def _orb_pos(self):
        p = self.player
        return p.x + p.facing * 34.0, p.y - (58.0 if p.crouch else 92.0)

    def _nearest_enemy(self, px, py, exclude=None):
        best = None
        bd = 1e18
        for e in self.enemies:
            if not e.alive or not e.entered or e is exclude:
                continue
            c = enemy_center(e)
            d = (c[0] - px) ** 2 + (c[1] - py) ** 2
            if d < bd:
                bd = d
                best = e
        return best

    def _set_result(self, result, delay):
        if self.result is None:
            self.result = result
            self.result_timer = delay

    # ---------- main update ----------
    def update(self, dt, move=0, jump=False, crouch=False):
        if self.result is not None:
            self.result_timer -= dt
            if not self.player.dead:
                self._update_player(dt, 0, False, False)
            self._update_effects(dt)
            return

        self.elapsed += dt
        if self._deny_t > 0.0:
            self._deny_t = max(0.0, self._deny_t - dt)
        for k in SKILL_ORDER:
            if self.cooldowns[k] > 0.0:
                self.cooldowns[k] = max(0.0, self.cooldowns[k] - dt)
            if self.cast_flash[k] > 0.0:
                self.cast_flash[k] = max(0.0, self.cast_flash[k] - dt)

        self._update_player(dt, move, jump, crouch)
        self._update_waves(dt)
        self._update_enemies(dt)
        self._update_projectiles(dt)

        self.enemies = [e for e in self.enemies if e.alive]
        self.projectiles = [pr for pr in self.projectiles if not pr.dead]

        if not self.player.dead:
            prect = player_rect(self.player)
            for e in self.enemies:
                c = enemy_center(e)
                if _circle_rect(c[0], c[1], e.radius - 6.0, prect):
                    self._hurt_player(e.dmg, e.x)
                    break

        self._update_effects(dt)
        self.nearest = self._nearest_enemy(self.player.x, self.player.y - 40.0)

    def _update_player(self, dt, move, jump, crouch):
        p = self.player
        if p.dead:
            return
        p.invuln = max(0.0, p.invuln - dt)
        p.hurt_flash = max(0.0, p.hurt_flash - dt)
        p.land_t = max(0.0, p.land_t - dt)
        if p.cast_anim > 0.0:
            p.cast_anim = max(0.0, p.cast_anim - dt)
            if p.cast_anim == 0.0:
                p.cast_skill = None

        p.crouch = bool(crouch and p.on_ground)
        if p.crouch:
            move = 0
        p.vx = move * PLAYER_SPEED
        if move != 0:
            p.facing = 1 if move > 0 else -1

        if jump and p.on_ground and not p.crouch:
            p.vy = PLAYER_JUMP
            p.on_ground = False
            self._sfx("jump", 0.55)
            self.burst(p.x, p.y - 2, 5, (180, 170, 220), 90, 3.0, 0.25, 220)
        if crouch and not p.on_ground:
            p.vy += 3000.0 * dt  # holding S in mid-air: fast fall

        p.vy = min(p.vy + GRAVITY * dt, 1700.0)
        p.x = _clamp(p.x + (p.vx + p.kb) * dt, PLAYER_X_MIN, PLAYER_X_MAX)
        p.y += p.vy * dt
        if p.y >= GROUND_Y:
            if not p.on_ground and p.vy > 500.0:
                p.land_t = 0.12
                self.burst(p.x, GROUND_Y - 2, 6, (170, 160, 210), 110, 3.0, 0.25, 220)
            p.y = GROUND_Y
            p.vy = 0.0
            p.on_ground = True
        else:
            p.on_ground = False
        p.kb *= max(0.0, 1.0 - 8.0 * dt)

    # ---------- waves ----------
    def _update_waves(self, dt):
        if self.wave_state == "intro":
            self.wave_timer -= dt
            if self.wave_timer <= 0.0:
                self._start_wave(0)
        elif self.wave_state == "spawning":
            self.wave_clock += dt
            while self.pending and self.pending[0][0] <= self.wave_clock:
                _, kind, side = self.pending.pop(0)
                self._spawn_enemy(kind, side)
            if not self.pending and not any(e.alive for e in self.enemies):
                self._wave_cleared()
        elif self.wave_state == "gap":
            self.wave_timer -= dt
            if self.wave_timer <= 0.0:
                self._start_wave(self.wave_index + 1)

    def _start_wave(self, i):
        self.wave_index = i
        self.wave_state = "spawning"
        self.wave_clock = 0.0
        self.pending = [(d, k, s) for d, k, s in WAVES[i]]
        if i == WAVE_COUNT - 1:
            self.banner = ["Final Wave · Slime King", "Dodge the acid shots and enraged stomps!", 0.0, 2.4]
            self._sfx("boss_roar", 0.9)
            self.shake(6, 0.4)
        else:
            self.banner = [f"Wave {i + 1}", "Enemies incoming!", 0.0, 1.8]
            self._sfx("wave")

    def _spawn_enemy(self, kind, side):
        if kind == "boss":
            e = Enemy("boss", SCREEN_W + 30.0, GROUND_Y)
        else:
            x = -50.0 if side == "L" else SCREEN_W + 50.0
            if kind == "bat":
                e = Enemy("bat", x, random.uniform(300.0, 420.0))
            else:
                e = Enemy("slime", x, GROUND_Y)
                e.speed += 6.0 * max(0, self.wave_index)
        self.enemies.append(e)
        return e

    def _wave_cleared(self):
        if self.wave_index >= WAVE_COUNT - 1:
            self.wave_state = "done"
            self.score += 200
            self.add_floater(self.player.x, self.player.y - 124, "Clear bonus +200", (255, 225, 140), 20, life=1.8)
            self._sfx("victory")
            cols = [(255, 220, 120), (125, 211, 252), (244, 114, 182), (74, 222, 128)]
            for _ in range(46):
                self.burst(random.uniform(180, 1100), random.uniform(140, 480), 2,
                           random.choice(cols), 260, 5.0, 1.1, 240)
            self._set_result("win", 1.3)
            return
        p = self.player
        if not p.dead:
            if p.hp < p.max_hp:
                healed = min(15, p.max_hp - p.hp)
                p.hp += healed
                self.add_floater(p.x, p.y - 104, f"+{healed} HP", (110, 240, 150), 19, life=1.3)
                self._sfx("heal", 0.8)
            self.score += 50
            self.add_floater(p.x, p.y - 134, "+50", (255, 220, 120), 18, life=1.1)
        self.wave_state = "gap"
        self.wave_timer = 2.0
        self.banner = ["Wave cleared!", f"HP restored · Get ready for Wave {self.wave_index + 2}", 0.0, 1.9]
        self._sfx("wave", 0.75)

    # ---------- enemies ----------
    def _update_enemies(self, dt):
        p = self.player
        pcx = p.x
        for e in list(self.enemies):
            if not e.alive:
                continue
            e.age += dt
            e.hit_flash = max(0.0, e.hit_flash - dt)
            e.land = max(0.0, e.land - dt)
            e.spit_anim = max(0.0, e.spit_anim - dt)

            if e.kind == "bat":
                tx = pcx + math.sin(e.age * 1.4 + e.phase) * 130.0
                ty = _clamp(p.y - 180.0 + math.sin(e.age * 2.2 + e.phase) * 46.0, 150.0, 540.0)
                dx, dy = tx - e.x, ty - e.y
                d = math.hypot(dx, dy) or 1.0
                k = min(1.0, 2.8 * dt)
                e.vx += (dx / d * e.speed - e.vx) * k
                e.vy += (dy / d * e.speed - e.vy) * k
                e.x += (e.vx + e.kb) * dt
                e.y += e.vy * dt
                e.y = _clamp(e.y, 90.0, 552.0)
            else:
                dirx = 1 if pcx >= e.x else -1
                if e.on_ground:
                    e.vx = dirx * e.speed
                    if e.kind == "boss" and e.enraged:
                        e.vx = dirx * (e.speed + 18.0)
                    e.hop_t -= dt
                    if e.hop_t <= 0.0:
                        e.on_ground = False
                        if e.kind == "boss":
                            e.vy = -430.0 - random.uniform(0.0, 40.0)
                            e.vx = dirx * (150.0 if e.enraged else 110.0)
                            e.hop_t = random.uniform(0.85, 1.1) if e.enraged else random.uniform(1.3, 1.7)
                        else:
                            e.vy = -300.0 - random.uniform(0.0, 70.0)
                            e.vx = dirx * (e.speed + 55.0)
                            e.hop_t = random.uniform(0.95, 1.5)
                else:
                    e.vy += 1500.0 * dt
                e.x += (e.vx + e.kb) * dt
                e.y += e.vy * dt
                if e.y >= GROUND_Y:
                    if not e.on_ground:
                        e.land = 0.16
                        if e.kind == "boss":
                            self.shake(5, 0.22)
                            self.burst(e.x, GROUND_Y - 4, 12, (150, 120, 100), 190, 5.0, 0.4, 300)
                            self._sfx("thud", 0.65)
                    e.y = GROUND_Y
                    e.vy = 0.0
                    e.on_ground = True
                if e.kind == "boss" and e.alive:
                    self._update_boss(dt, e)

            lim = 95.0 if e.kind == "boss" else 30.0
            if not e.entered and lim <= e.x <= SCREEN_W - lim:
                e.entered = True
            if e.entered:
                e.x = _clamp(e.x, lim, SCREEN_W - lim)
            else:
                e.x = _clamp(e.x, -90.0, SCREEN_W + 90.0)
            e.kb *= max(0.0, 1.0 - 9.0 * dt)

    def _update_boss(self, dt, e):
        p = self.player
        if not e.enraged and e.hp <= e.max_hp * 0.5:
            e.enraged = True
            self.banner = ["Slime King is enraged!", "Faster hops · More acid shots · Summons minions", 0.0, 2.0]
            self._sfx("boss_roar")
            self.shake(8, 0.4)
            cx, cy = enemy_center(e)
            self.ring(cx, cy, 30, 220, 0.5, (255, 120, 120), 5.0)
            self.burst(cx, cy, 24, (255, 130, 120), 320, 6.0, 0.6, 300)

        e.spit_t -= dt
        if e.spit_t <= 0.0 and e.on_ground:
            e.spit_t = 3.0 if e.enraged else 4.4
            e.spit_anim = 0.45
            cx, cy = enemy_center(e)
            base = math.atan2((p.y - 30.0) - cy, p.x - cx)
            n = 5 if e.enraged else 3
            for i in range(n):
                a = base + (i - (n - 1) / 2.0) * 0.22
                self.projectiles.append(Projectile("glob", cx + math.cos(a) * 36.0, cy + math.sin(a) * 36.0,
                                                   math.cos(a) * 300.0, math.sin(a) * 300.0, 10, life=6.0))
            self._sfx("spit", 0.9)

        if e.enraged:
            e.summon_t -= dt
            if e.summon_t <= 0.0:
                e.summon_t = 7.5
                slimes = sum(1 for o in self.enemies if o.alive and o.kind == "slime")
                if slimes < 4:
                    self._spawn_enemy("slime", "L")
                    self._spawn_enemy("slime", "R")
                    self.add_floater(e.x, enemy_center(e)[1] - 86, "Summoning minions!", (255, 160, 120), 18, life=1.2)

    # ---------- casting ----------
    def try_cast(self, skill):
        if self.result is not None or skill not in SKILL_CD:
            return False
        p = self.player
        if p.dead:
            return False
        if self.cooldowns.get(skill, 0.0) > 0.0:
            if self._deny_t <= 0.0:
                self._deny_t = 0.45
                self.add_floater(p.x, p.y - 120, "Cooldown", (205, 200, 225), 16, life=0.45)
                self._sfx("deny", 0.5)
            return False
        target = self._nearest_enemy(p.x, p.y - 40.0)
        if target is None:
            if self._deny_t <= 0.0:
                self._deny_t = 0.45
                self.add_floater(p.x, p.y - 120, "No target", (205, 200, 225), 16, life=0.45)
                self._sfx("deny", 0.4)
            return False

        self._deny_t = 0.0
        self.cooldowns[skill] = SKILL_CD[skill]
        self.cast_flash[skill] = 0.4
        p.cast_anim = 0.32
        p.cast_skill = skill
        p.facing = 1 if enemy_center(target)[0] >= p.x else -1
        ox, oy = self._orb_pos()

        if skill == "fireball":
            c = enemy_center(target)
            ang = math.atan2(c[1] - oy, c[0] - ox)
            self.projectiles.append(Projectile("fireball", ox, oy, math.cos(ang) * 860.0, math.sin(ang) * 860.0,
                                               SKILL_DMG["fireball"], target=target, life=4.0))
            self.burst(ox, oy, 8, (255, 170, 80), 150, 4.0, 0.3, 0)
            self._sfx("fireball", 0.9)
        elif skill == "lightning":
            prev = (ox, oy)
            hit = set()
            for i in range(4):
                best = None
                bd = 1e18
                limit = 1e18 if i == 0 else 360.0
                for o in self.enemies:
                    if not o.alive or id(o) in hit:
                        continue
                    c = enemy_center(o)
                    d = math.hypot(c[0] - prev[0], c[1] - prev[1])
                    if d < bd and d <= limit:
                        bd = d
                        best = o
                if best is None:
                    break
                c = enemy_center(best)
                self.bolts.append(Bolt(_jagged(prev, c, 13.0), 0.32))
                self.damage_enemy(best, SKILL_DMG["lightning"], prev[0], prev[1],
                                  knock=110.0, color=SKILL_COLOR["lightning"], sound=False)
                hit.add(id(best))
                prev = c
            self._flash((170, 220, 255), 0.22, 70)
            self.shake(6, 0.25)
            self._sfx("lightning", 0.95)
        elif skill == "missile":
            for i in range(3):
                ang = -math.pi / 2.0 + (i - 1) * 0.55 + random.uniform(-0.08, 0.08)
                self.projectiles.append(Projectile("missile", ox, oy - 4.0,
                                                   math.cos(ang) * 260.0, math.sin(ang) * 260.0,
                                                   SKILL_DMG["missile"], target=target, delay=i * 0.11, life=4.2))
            self._sfx("missile", 0.9)
        return True

    # ---------- projectiles ----------
    def _update_projectiles(self, dt):
        for pr in self.projectiles:
            pr.age += dt
            if pr.age < 0.0:
                continue
            if pr.kind == "glob":
                pr.x += pr.vx * dt
                pr.y += pr.vy * dt
                if pr.y >= GROUND_Y - 6.0 or pr.x < -40.0 or pr.x > SCREEN_W + 40.0:
                    pr.dead = True
                    self.burst(pr.x, min(pr.y, GROUND_Y - 6.0), 8, (163, 230, 53), 150, 4.0, 0.35, 400)
                    continue
                if not self.player.dead and _circle_rect(pr.x, pr.y, 8.0, player_rect(self.player)):
                    pr.dead = True
                    self._hurt_player(pr.damage, pr.x)
                    self.burst(pr.x, pr.y, 10, (163, 230, 53), 180, 4.0, 0.35, 400)
                continue

            # fireball / missile: auto-target homing
            tgt = pr.target
            if tgt is not None and not tgt.alive:
                tgt = None
                pr.target = None
            if tgt is None:
                tgt = self._nearest_enemy(pr.x, pr.y)
                pr.target = tgt
            speed = 860.0 if pr.kind == "fireball" else 470.0
            turn = 2.2 if pr.kind == "fireball" else 5.2
            if tgt is not None:
                c = enemy_center(tgt)
                cur = math.atan2(pr.vy, pr.vx)
                des = math.atan2(c[1] - pr.y, c[0] - pr.x)
                max_turn = turn * dt
                cur += _clamp(_ang_diff(cur, des), -max_turn, max_turn)
                pr.vx = math.cos(cur) * speed
                pr.vy = math.sin(cur) * speed
            pr.x += pr.vx * dt
            pr.y += pr.vy * dt

            if pr.kind == "fireball":
                if random.random() < 0.8:
                    self._particle(pr.x - pr.vx * 0.02, pr.y - pr.vy * 0.02,
                                   random.uniform(-25, 25), random.uniform(-25, 25),
                                   random.uniform(0.18, 0.32),
                                   random.choice([(255, 150, 50), (255, 105, 30), (255, 200, 90)]),
                                   random.uniform(3.0, 5.5))
            else:
                self._particle(pr.x, pr.y, random.uniform(-20, 20), random.uniform(-20, 20),
                               random.uniform(0.15, 0.28),
                               random.choice([(244, 114, 182), (251, 207, 232), (216, 100, 200)]),
                               random.uniform(2.0, 3.6))

            for o in self.enemies:
                if not o.alive:
                    continue
                c = enemy_center(o)
                if (pr.x - c[0]) ** 2 + (pr.y - c[1]) ** 2 <= (o.radius + pr.radius) ** 2:
                    pr.dead = True
                    if pr.kind == "fireball":
                        self._explode_fireball(pr, o, c)
                    else:
                        self._pop_missile(pr, o, c)
                    break
            if pr.dead:
                continue
            if pr.y >= GROUND_Y - 4.0 and pr.kind == "fireball":
                pr.dead = True
                self._explode_fireball(pr, None, (pr.x, GROUND_Y - 12.0))
                continue
            if pr.age > pr.life or pr.x < -70.0 or pr.x > SCREEN_W + 70.0 or pr.y < -120.0:
                pr.dead = True

    def _explode_fireball(self, pr, direct, impact):
        ix, iy = impact
        self.ring(ix, iy, 12.0, 88.0, 0.32, (255, 170, 80), 5.0)
        self.burst(ix, iy, 16, (255, 150, 60), 300, 5.0, 0.45, 260)
        self.burst(ix, iy, 8, (255, 230, 150), 190, 3.5, 0.35, 200)
        self.shake(4.5, 0.18)
        self._sfx("explode", 0.85)
        hit = set()
        sx = pr.x - pr.vx * 0.05
        sy = pr.y - pr.vy * 0.05
        if direct is not None and direct.alive:
            hit.add(id(direct))
            self.damage_enemy(direct, SKILL_DMG["fireball"], sx, sy, knock=220.0,
                              color=(255, 190, 90), sound=False)
        splash = int(SKILL_DMG["fireball"] * 0.55)
        for o in list(self.enemies):
            if not o.alive or id(o) in hit:
                continue
            c = enemy_center(o)
            if (c[0] - ix) ** 2 + (c[1] - iy) ** 2 <= (74.0 + o.radius) ** 2:
                hit.add(id(o))
                self.damage_enemy(o, splash, ix, iy, knock=160.0, color=(255, 190, 90), sound=False)

    def _pop_missile(self, pr, o, c):
        self.damage_enemy(o, SKILL_DMG["missile"], pr.x - pr.vx * 0.05, pr.y,
                          knock=90.0, color=(255, 170, 220), sound=False)
        self.burst(c[0], c[1], 7, (255, 170, 220), 170, 3.5, 0.3, 100)
        self._sfx("missile_hit", 0.55)

    # ---------- damage ----------
    def damage_enemy(self, e, dmg, src_x, src_y, knock=140.0, color=(255, 255, 255), sound=True):
        if not e.alive or self.result is not None:
            return
        e.hp -= dmg
        e.hit_flash = 0.09
        c = enemy_center(e)
        dirx = 1 if c[0] >= src_x else -1
        if e.kind != "boss":
            e.kb += dirx * knock
        self.add_floater(c[0] + random.uniform(-8, 8), c[1] - e.radius - 6.0, str(int(dmg)),
                         color, 18, life=0.55)
        self.burst(c[0], c[1], 6, color, 170, 4.0, 0.3, 0)
        if sound:
            self._sfx("hit", 0.7)
        if e.hp <= 0.0:
            self._kill_enemy(e)

    def _kill_enemy(self, e):
        e.alive = False
        c = enemy_center(e)
        self.kills += 1
        self.score += e.score
        self.add_floater(c[0], c[1] - e.radius - 16.0, f"+{e.score}", (255, 220, 120), 20, life=0.85)
        if e.kind == "boss":
            self._sfx("boss_die")
            self.shake(14, 0.6)
            self._flash((255, 240, 200), 0.3, 90)
            self.burst(c[0], c[1], 46, (74, 222, 128), 440, 7.0, 0.9, 620)
            self.burst(c[0], c[1], 18, (255, 255, 255), 300, 4.5, 0.6, 300)
            self.ring(c[0], c[1], 30.0, 300.0, 0.6, (180, 255, 220), 6.0)
            for o in list(self.enemies):
                if o.alive and o is not e:
                    o.alive = False
                    oc = enemy_center(o)
                    self.burst(oc[0], oc[1], 12, (74, 222, 128), 260, 5.0, 0.5, 500)
            self.projectiles = [pr for pr in self.projectiles if pr.kind != "glob"]
        else:
            self._sfx("enemy_die", 0.7)
            col = (74, 222, 128) if e.kind == "slime" else (192, 132, 252)
            self.burst(c[0], c[1], 14, col, 240, 5.0, 0.45, 500)
            self.ring(c[0], c[1], 8.0, e.radius * 2.0, 0.25, col, 3.0)

    def _hurt_player(self, dmg, src_x):
        p = self.player
        if p.invuln > 0.0 or p.dead or self.result is not None:
            return
        p.hp -= dmg
        p.invuln = 0.95
        p.hurt_flash = 0.3
        dirx = 1 if p.x >= src_x else -1
        p.kb = dirx * 360.0
        if not p.crouch and p.on_ground:
            p.vy = -230.0
            p.on_ground = False
        self.shake(9, 0.3)
        self._flash((255, 70, 70), 0.25, 80)
        self._sfx("hurt")
        self.add_floater(p.x, p.y - 104.0, f"-{int(dmg)}", (255, 110, 110), 20, life=0.65)
        if p.hp <= 0.0:
            p.hp = 0.0
            p.dead = True
            self.burst(p.x, p.y - 40.0, 30, (255, 200, 120), 320, 6.0, 0.8, 500)
            self.shake(12, 0.5)
            self._sfx("defeat")
            self._set_result("lose", 1.2)

    # ---------- effects ----------
    def _update_effects(self, dt):
        for pt in self.particles:
            pt.life -= dt
            pt.x += pt.vx * dt
            pt.y += pt.vy * dt
            pt.vy += pt.gravity * dt
            if pt.drag:
                k = max(0.0, 1.0 - pt.drag * dt)
                pt.vx *= k
                pt.vy *= k
        self.particles = [pt for pt in self.particles if pt.life > 0.0]

        for rg in self.rings:
            rg.life -= dt
            u = 1.0 - max(0.0, rg.life) / rg.max_life
            rg.r = rg.r0 + (rg.r1 - rg.r0) * (1.0 - (1.0 - u) ** 2)
        self.rings = [rg for rg in self.rings if rg.life > 0.0]

        for fl in self.floaters:
            fl.life -= dt
            fl.y += fl.vy * dt
            fl.vy *= max(0.0, 1.0 - 1.6 * dt)
        self.floaters = [fl for fl in self.floaters if fl.life > 0.0]

        for b in self.bolts:
            b.life -= dt
        self.bolts = [b for b in self.bolts if b.life > 0.0]

        if self.flash_t > 0.0:
            self.flash_t = max(0.0, self.flash_t - dt)
        if self.shake_t > 0.0:
            self.shake_t = max(0.0, self.shake_t - dt)
        if self.banner is not None:
            self.banner[2] += dt
            if self.banner[2] >= self.banner[3]:
                self.banner = None
