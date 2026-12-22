"""Core gameplay simulation for the dungeon exploration demo.

Rooms, doors, rune locks, chests, obstacles, enemies, player physics (one-way platforms and
ladders), six spells with elemental interactions, codex discovery and persistent run progress.
"""
import math
import random

import pygame

from rooms import (CHILL_TIME, CODEX, CODEX_TOTAL, ENEMY_DEFS, GOLEM_MULT, GOLEM_SOFT_TIME,
                   GROUND_Y, OBSTACLE_DEFS, PLAY_W, PLAYER_X_MAX, PLAYER_X_MIN, RESPAWN_ROOM,
                   ROOMS, RUNE_LABEL, SKILL_ORDER, SPELLS, STARTER_SPELLS, START_ROOM)

GRAVITY = 2000.0
PLAYER_SPEED = 305.0
PLAYER_JUMP = -745.0
CLIMB_UP = 205.0
CLIMB_DOWN = 225.0
DOOR_COOLDOWN = 0.55
RUNE_RANGE_X = 132.0
RUNE_RANGE_Y = 115.0
FROST_RANGE = 300.0
FROST_HALF_ANGLE = 0.92
MAGMA_DMG = 12
SPRING_RADIUS = 46.0
SPRING_CD = 12.0


def _clamp(v, a, b):
    return a if v < a else b if v > b else v


def _vary(col, k):
    return tuple(max(0, min(255, int(c * k))) for c in col)


def enemy_center(e):
    if e.kind == "slime":
        return e.x, e.y - 26.0
    if e.kind == "bat":
        return e.x, e.y
    if e.kind == "golem":
        return e.x, e.y - 40.0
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
                 "invuln", "cast_anim", "cast_skill", "kb", "dead", "hurt_flash", "land_t",
                 "climbing", "ladder", "up_prev")

    def __init__(self):
        self.max_hp = 100
        self.reset_at(120.0, GROUND_Y, 1)

    def reset_at(self, x, y, facing=1):
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.facing = facing
        self.on_ground = True
        self.crouch = False
        self.hp = float(self.max_hp)
        self.invuln = 0.0
        self.cast_anim = 0.0
        self.cast_skill = None
        self.kb = 0.0
        self.dead = False
        self.hurt_flash = 0.0
        self.land_t = 0.0
        self.climbing = False
        self.ladder = None
        self.up_prev = False


class Enemy:
    __slots__ = ("kind", "x", "y", "vx", "vy", "hp", "max_hp", "radius", "speed", "dmg", "score",
                 "alive", "hit_flash", "on_ground", "hop_t", "age", "phase", "kb", "spit_t",
                 "summon_t", "enraged", "land", "spit_anim", "entered", "softened", "chill", "immune_t")

    def __init__(self, kind, x, y):
        d = ENEMY_DEFS[kind]
        self.kind = kind
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.age = 0.0
        self.phase = random.uniform(0, math.tau)
        self.kb = 0.0
        self.hit_flash = 0.0
        self.alive = True
        self.land = 0.0
        self.spit_anim = 0.0
        self.entered = True
        self.max_hp = d["hp"]
        self.hp = float(d["hp"])
        self.speed = d["speed"]
        self.radius = d["radius"]
        self.dmg = d["dmg"]
        self.score = d["score"]
        self.softened = 0.0
        self.chill = 0.0
        self.immune_t = 0.0
        self.enraged = False
        self.spit_t = 0.0
        self.summon_t = 0.0
        self.on_ground = kind != "bat"
        if kind == "slime":
            self.hop_t = random.uniform(0.3, 0.9)
        elif kind == "bat":
            self.hop_t = 0.0
        elif kind == "golem":
            self.hop_t = 0.0
        else:  # boss: Slime King
            self.hop_t = 1.2
            self.spit_t = 3.0
            self.summon_t = 7.0


class Obstacle:
    __slots__ = ("id", "kind", "x", "y", "w", "h", "hp", "max_hp", "alive", "frozen",
                 "hit_flash", "immune_t")

    def __init__(self, data, frozen=False):
        self.id = data["id"]
        self.kind = data["kind"]
        self.x = float(data["x"])
        self.y = float(data["y"])
        self.w = float(data["w"])
        self.h = float(data["h"])
        self.max_hp = float(OBSTACLE_DEFS[self.kind]["hp"])
        self.hp = 0.0 if frozen else self.max_hp
        self.alive = True
        self.frozen = frozen
        self.hit_flash = 0.0
        self.immune_t = 0.0

    @property
    def cx(self):
        return self.x + self.w * 0.5

    @property
    def cy(self):
        return self.y + self.h * 0.5

    def solid(self):
        return self.alive and not self.frozen and OBSTACLE_DEFS[self.kind]["solid"]


class Chest:
    __slots__ = ("id", "x", "y", "rune", "spell", "opened")

    def __init__(self, data, opened=False):
        self.id = data["id"]
        self.x = float(data["x"])
        self.y = float(data["y"])
        self.rune = data["rune"]
        self.spell = data["spell"]
        self.opened = opened


class Spring:
    __slots__ = ("x", "cd")

    def __init__(self, x):
        self.x = float(x)
        self.cd = 0.0


class Projectile:
    __slots__ = ("kind", "x", "y", "vx", "vy", "age", "life", "target", "damage", "dead",
                 "radius", "hit_ids")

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
        self.radius = {"fireball": 11.0, "missile": 7.0, "glob": 9.0,
                       "water_jet": 22.0, "rocket": 10.0}.get(kind, 8.0)
        self.hit_ids = []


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


def _target_center(t):
    if isinstance(t, Obstacle):
        return t.cx, t.cy
    return enemy_center(t)


def _target_alive(t):
    if t is None:
        return False
    if isinstance(t, Obstacle):
        return t.alive and not t.frozen and t.hp > 0.0
    return t.alive


class Game:
    def __init__(self, audio=None):
        self.audio = audio
        self.player = Player()
        self.room_id = None
        self.room = None
        self.enemies = []
        self.obstacles = []
        self.chests = []
        self.springs = []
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
        self.banner = None            # [title, subtitle, elapsed, duration]
        self.result = None            # "win" once the Slime King is defeated
        self.result_timer = 0.0
        self.armed = False            # synced from the gesture FSM for visuals
        self.armed_prep = None
        self.nearest = None
        self.shake_t = 0.0
        self.shake_mag = 0.0
        self.shake_dur = 0.0
        self.flash_t = 0.0
        self.flash_dur = 1.0
        self.flash_color = (255, 255, 255)
        self.flash_alpha = 0
        self._deny_t = 0.0
        self.progress = {
            "unlocked": set(),
            "opened": set(),
            "destroyed": set(),
            "frozen": set(),
            "spells": set(STARTER_SPELLS),
            "visited": set(),
            "cleared": set(),
            "codex": {
                "spells": set(STARTER_SPELLS),
                "monsters": set(),
                "obstacles": set(),
            },
        }
        self.doors_cd = 0.0
        self.rune_target = None       # nearest rune-locked door/chest in reach
        self.rune_mode = False        # true while the drawing pad is open (toggled with F)
        self.mouse_stroke = None      # in-progress mouse stroke on the rune pad (list of 0..1 coords)
        self.rune_feedback = None     # [text, color, life]
        self.respawn_t = 0.0
        self.boss_t = 0.0
        self.boss_spawned = False
        self._enter_room(START_ROOM, 120.0, GROUND_Y, 1)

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

    def _set_result(self, result, delay):
        if self.result is None:
            self.result = result
            self.result_timer = delay

    def _discover(self, section, key):
        bucket = self.progress["codex"].get(section)
        if bucket is not None and key in CODEX[section]:
            bucket.add(key)

    def codex_found(self):
        return sum(len(v) for v in self.progress["codex"].values())

    def _nearest_enemy(self, px, py):
        best = None
        bd = 1e18
        for e in self.enemies:
            if not e.alive or not e.entered:
                continue
            c = enemy_center(e)
            d = (c[0] - px) ** 2 + (c[1] - py) ** 2
            if d < bd:
                bd = d
                best = e
        return best

    def _nearest_cast_target(self, skill):
        cands = [e for e in self.enemies if e.alive and e.entered]
        for ob in self.obstacles:
            if not ob.alive:
                continue
            if skill == "fireball" and ob.kind == "vines":
                cands.append(ob)
            elif skill == "water_jet" and ob.kind == "flame_wall":
                cands.append(ob)
            elif skill == "fire_rocket" and ob.kind in ("vines", "cracked_wall"):
                cands.append(ob)
            elif skill == "frost" and ob.kind == "magma_pool" and not ob.frozen:
                cands.append(ob)
        px, py = self.player.x, self.player.y - 40.0
        best = None
        bd = 1e18
        for t in cands:
            c = _target_center(t)
            d = (c[0] - px) ** 2 + (c[1] - py) ** 2
            if d < bd:
                bd = d
                best = t
        return best

    # ---------- rooms / doors ----------
    def _enter_room(self, room_id, spawn_x, spawn_y, facing=1, banner_sub=None):
        room = ROOMS[room_id]
        self.room_id = room_id
        self.room = room
        self.player.reset_at(spawn_x, spawn_y, facing)
        self.doors_cd = DOOR_COOLDOWN
        self.enemies = []
        self.projectiles = []
        self.bolts = []
        self.rune_mode = False
        self.rune_target = None
        self.mouse_stroke = None
        self.rune_feedback = None
        room_cleared = room_id in self.progress["cleared"]
        self.boss_spawned = False
        self.boss_t = 1.1 if (room.get("boss") and not room_cleared) else 0.0

        for kind, x, y in room["enemies"]:
            self._discover("monsters", kind)
            if room_cleared:
                continue  # defeated rooms stay cleared: no respawns
            e = Enemy(kind, x, y)
            e.entered = 6.0 <= e.x <= PLAY_W - 6.0
            self.enemies.append(e)

        self.obstacles = []
        for od in room["obstacles"]:
            if od["id"] in self.progress["destroyed"]:
                continue
            ob = Obstacle(od, frozen=(od["id"] in self.progress["frozen"]))
            self.obstacles.append(ob)
            self._discover("obstacles", ob.kind)

        self.chests = []
        for cd in room["chests"]:
            ch = Chest(cd, opened=(cd["id"] in self.progress["opened"]))
            self.chests.append(ch)
            if not ch.opened:
                self._discover("obstacles", "rune_seal")
        if any(d.get("rune") and d["key"] not in self.progress["unlocked"] for d in room["doors"]):
            self._discover("obstacles", "rune_seal")

        self.springs = [Spring(s["x"]) for s in room["springs"]]

        first_visit = room_id not in self.progress["visited"]
        self.progress["visited"].add(room_id)
        name = room["name"]
        if room.get("boss"):
            self.banner = ["Slime King", "Dodge the acid shots and enraged stomps!", 0.0, 2.4]
            self._sfx("boss_roar", 0.9)
            self.shake(6, 0.4)
        elif banner_sub is not None:
            self.banner = [name, banner_sub, 0.0, 2.4]
        elif first_visit and room.get("hint"):
            self.banner = [name, room["hint"], 0.0, 2.6]
        else:
            self.banner = [name, "", 0.0, 1.5]

    def _door_ready(self, door):
        return "key" not in door or door["key"] in self.progress["unlocked"]

    def combat_locked(self):
        """True while monsters (or a pending boss) are still alive: all exits stay sealed."""
        if self.result is not None:
            return False
        if any(e.alive for e in self.enemies):
            return True
        return bool(self.room.get("boss")) and not self.boss_spawned

    def _door_zone(self, door):
        side = door["side"]
        if side == "L":
            return pygame.Rect(0, 466, 26, 134)
        if side == "R":
            return pygame.Rect(int(PLAY_W) - 28, 466, 28, 134)
        if side == "U":
            u = self.room.get("upper")
            if u:
                return pygame.Rect(int(u["x"] - 32), int(u["y"] - 104), 64, 104)
        if side == "D":
            h = self.room.get("hatch")
            if h:
                return pygame.Rect(int(h["x"] - 32), 558, 64, 42)
        return pygame.Rect(0, 0, 0, 0)

    def _door_barrier(self, door):
        """Solid rect of a still-locked rune door, or None."""
        if not door.get("rune") or door["key"] in self.progress["unlocked"]:
            return None
        side = door["side"]
        if side == "L":
            return pygame.Rect(0, 420, 32, 180)
        if side == "R":
            return pygame.Rect(int(PLAY_W) - 32, 420, 32, 180)
        return None

    def _use_door(self, door):
        side = door["side"]
        target = ROOMS[door["to"]]
        if side == "L":
            spawn_x, spawn_y, facing = PLAYER_X_MAX - 64.0, GROUND_Y, -1
        elif side == "R":
            spawn_x, spawn_y, facing = PLAYER_X_MIN + 64.0, GROUND_Y, 1
        elif side == "U":
            hatch = target.get("hatch", {"x": PLAY_W * 0.5})
            spawn_x, spawn_y, facing = hatch["x"] + 84.0, GROUND_Y, 1
        else:  # D
            up = target.get("upper", {"x": PLAY_W * 0.5, "y": 400})
            spawn_x, spawn_y, facing = up["x"] - 84.0, float(up["y"]), 1
        self._sfx("door", 0.6)
        self._flash((190, 170, 255), 0.22, 45)
        self._enter_room(door["to"], spawn_x, spawn_y, facing)

    def _update_rune_target(self):
        p = self.player
        best = None
        bd = 1e18

        def consider(rune_name, x, y, kind, ref):
            nonlocal best, bd
            if abs(p.x - x) > RUNE_RANGE_X or abs(p.y - y) > RUNE_RANGE_Y:
                return
            d = (p.x - x) ** 2 + (p.y - y) ** 2
            if d < bd:
                bd = d
                best = {"kind": kind, "ref": ref, "rune": rune_name, "x": x, "y": y}

        for door in self.room["doors"]:
            if door.get("rune") and door["key"] not in self.progress["unlocked"]:
                side = door["side"]
                if side == "L":
                    consider(door["rune"], 24.0, 520.0, "door", door)
                elif side == "R":
                    consider(door["rune"], PLAY_W - 24.0, 520.0, "door", door)
        for ch in self.chests:
            if not ch.opened:
                consider(ch.rune, ch.x, ch.y - 10.0, "chest", ch)
        self.rune_target = best

    def _rune_feedback(self, text, color):
        self.rune_feedback = [text, color, 2.2]

    def try_rune(self, name):
        """Resolve a drawn (or keyboard-simulated) rune against the nearest rune target."""
        if self.player.dead or self.result is not None:
            return False
        target = self.rune_target
        if target is None:
            return False
        if name is None:
            self._rune_feedback("Not recognized - draw it again", (255, 180, 120))
            self.add_floater(self.player.x, self.player.y - 118, "Not recognized", (255, 180, 120), 16, life=0.9)
            self._sfx("rune_fail", 0.8)
            return False
        if name != target["rune"]:
            self._rune_feedback(f"Wrong rune - need {RUNE_LABEL[target['rune']]}", (255, 120, 120))
            self.add_floater(self.player.x, self.player.y - 118, "Wrong rune", (255, 130, 130), 16, life=0.9)
            self._sfx("rune_fail", 0.8)
            return False

        need = target["rune"]
        tx, ty = target["x"], target["y"]
        self._sfx("rune_ok")
        self._discover("obstacles", "rune_seal")
        self.ring(tx, ty, 10.0, 92.0, 0.45, (190, 170, 255), 5.0)
        self.burst(tx, ty, 18, (190, 170, 255), 240, 4.5, 0.55, 120)
        self._rune_feedback(f"{RUNE_LABEL[need]} rune matched!", (150, 240, 170))

        if target["kind"] == "door":
            door = target["ref"]
            self.progress["unlocked"].add(door["key"])
            fx = tx - 26.0 if door["side"] == "L" else tx + 12.0
            self.add_floater(fx, ty - 72.0, "Seal broken!", (190, 170, 255), 18, life=1.2)
            self.shake(3.0, 0.2)
        else:
            ch = target["ref"]
            ch.opened = True
            self.progress["opened"].add(ch.id)
            spell = ch.spell
            self.progress["spells"].add(spell)
            self._discover("spells", spell)
            spec = SPELLS[spell]
            self._sfx("chest_open", 0.9)
            self._sfx("spell_get", 0.9)
            self.banner = [f"Found: {spec['name']}!",
                           f"New combo: {spec['combo'][0].title()} → {spec['combo'][1].title()}",
                           0.0, 2.8]
            self.burst(ch.x, ch.y - 30.0, 24, spec["color"], 260, 5.0, 0.7, 160)
            self.ring(ch.x, ch.y - 14.0, 12.0, 96.0, 0.5, spec["color"], 5.0)
            self.score += 50
            self.add_floater(ch.x, ch.y - 84.0, spec["name"], spec["color"], 20, life=1.4)
        self.rune_mode = False
        self.rune_target = None
        self.mouse_stroke = None
        return True

    # ---------- main update ----------
    def update(self, dt, move=0, jump=False, up=False, down=False):
        if self.result is not None:
            self.result_timer -= dt
            self._update_effects(dt)
            return

        if self.player.dead:
            self.respawn_t -= dt
            self._update_effects(dt)
            if self.respawn_t <= 0.0:
                self._respawn()
            return

        self.elapsed += dt
        if self._deny_t > 0.0:
            self._deny_t = max(0.0, self._deny_t - dt)
        if self.doors_cd > 0.0:
            self.doors_cd = max(0.0, self.doors_cd - dt)
        if self.rune_feedback is not None:
            self.rune_feedback[2] -= dt
            if self.rune_feedback[2] <= 0.0:
                self.rune_feedback = None
        for k in SKILL_ORDER:
            if self.cooldowns[k] > 0.0:
                self.cooldowns[k] = max(0.0, self.cooldowns[k] - dt)
            if self.cast_flash[k] > 0.0:
                self.cast_flash[k] = max(0.0, self.cast_flash[k] - dt)

        self._update_player(dt, move, jump, up, down)

        # remember cleared rooms before any door transition, so leaving on the killing blow
        # still marks the room as cleared and its monsters never respawn
        if (self.room["enemies"] and not self.room.get("boss") and
                self.room_id not in self.progress["cleared"] and
                not any(e.alive for e in self.enemies)):
            self.progress["cleared"].add(self.room_id)
            self.add_floater(self.player.x, self.player.y - 112.0, "Room cleared!", (150, 240, 170), 18, life=1.2)
            self._sfx("wave", 0.5)

        # door transitions
        if self.doors_cd <= 0.0 and self.result is None:
            prect = player_rect(self.player)
            for door in self.room["doors"]:
                if not self._door_ready(door):
                    continue
                zone = self._door_zone(door)
                if not zone.colliderect(prect):
                    continue
                side = door["side"]
                if side == "U":
                    u = self.room.get("upper")
                    if u is None or not self.player.on_ground or abs(self.player.y - u["y"]) > 3.0:
                        continue
                elif side == "D":
                    # floor hatches only open when the player deliberately holds down
                    if not down or not self.player.on_ground or self.player.y < GROUND_Y - 1.0:
                        continue
                if self.combat_locked():
                    if self._deny_t <= 0.0:
                        self._deny_t = 0.5
                        fx = _clamp(self.player.x, 130.0, PLAY_W - 130.0)
                        self.add_floater(fx, self.player.y - 118.0, "Defeat all enemies first!",
                                         (255, 170, 140), 15, life=0.6)
                        self._sfx("deny", 0.5)
                    continue
                self._use_door(door)
                return

        self._update_room(dt)
        self._update_enemies(dt)
        self._update_projectiles(dt)
        self.enemies = [e for e in self.enemies if e.alive]
        self.projectiles = [pr for pr in self.projectiles if not pr.dead]

        self._magma_hazard()
        if not self.player.dead:
            prect = player_rect(self.player)
            for e in self.enemies:
                c = enemy_center(e)
                if _circle_rect(c[0], c[1], e.radius - 6.0, prect):
                    self._hurt_player(e.dmg, e.x)
                    break

        self._update_effects(dt)
        self._update_rune_target()
        if self.rune_mode and self.rune_target is None:
            self.rune_mode = False
        self.nearest = self._nearest_enemy(self.player.x, self.player.y - 40.0)

    def _update_room(self, dt):
        if (self.room.get("boss") and not self.boss_spawned and self.result is None and
                self.room_id not in self.progress["cleared"]):
            self.boss_t -= dt
            if self.boss_t <= 0.0:
                self.boss_spawned = True
                boss = Enemy("boss", 820.0, GROUND_Y)
                boss.entered = True
                self.enemies.append(boss)
                self._discover("monsters", "boss")
                self.add_floater(820.0, 360.0, "Slime King awakens!", (255, 170, 130), 20, life=1.6)
                self.shake(7.0, 0.4)

    # ---------- player ----------
    def _solids(self):
        rects = []
        for ob in self.obstacles:
            if ob.solid():
                rects.append(pygame.Rect(int(ob.x), int(ob.y), int(ob.w), int(ob.h)))
        for door in self.room["doors"]:
            b = self._door_barrier(door)
            if b is not None:
                rects.append(b)
        return rects

    @staticmethod
    def _overlaps_player(px, py, crouch, rect):
        h = 32 if crouch else 54
        return (px + 17.0 > rect.left and px - 17.0 < rect.right and
                py > rect.top and py - h < rect.bottom)

    def _update_player(self, dt, move, jump, up, down):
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

        prev_up = p.up_prev
        p.up_prev = bool(up)
        jump_edge = bool(jump) or (up and not prev_up)

        # find a ladder we are touching
        ladder = None
        for lx, ltop, lbot in self.room["ladders"]:
            if abs(p.x - lx) <= 28.0 and ltop - 2.0 <= p.y <= lbot + 2.0:
                ladder = (float(lx), float(ltop), float(lbot))
                break

        if p.climbing:
            lx, ltop, lbot = p.ladder
            p.crouch = False
            if move != 0:
                p.climbing = False
                p.vx = move * PLAYER_SPEED * 0.8
            else:
                p.vx = 0.0
                p.kb = 0.0
                p.x += (lx - p.x) * min(1.0, 12.0 * dt)
                if jump:  # Space hops off the ladder
                    p.climbing = False
                    p.vy = -520.0
                    p.on_ground = False
                    return
                p.vy = -CLIMB_UP if up else (CLIMB_DOWN if down else 0.0)
                ny = p.y + p.vy * dt
                if ny <= ltop:
                    p.y = ltop
                    p.vy = 0.0
                    p.climbing = False
                    p.on_ground = True
                    p.land_t = 0.08
                elif ny >= lbot:
                    p.y = lbot
                    p.vy = 0.0
                    p.climbing = False
                    p.on_ground = True
                    p.land_t = 0.08
                else:
                    p.y = ny
                    p.on_ground = False
                return

        if ladder is not None:
            lx, ltop, lbot = ladder
            at_top = p.on_ground and abs(p.y - ltop) < 3.0
            at_bottom = p.on_ground and abs(p.y - lbot) < 3.0
            grabbing = False
            if up and not at_top:
                grabbing = True           # from the ground, mid-air, or below a platform
            elif down and at_top:
                grabbing = True           # step down from the platform onto the ladder
            elif up and at_bottom:
                grabbing = True
            if grabbing:
                p.climbing = True
                p.ladder = ladder
                p.vx = 0.0
                p.vy = 0.0
                p.kb = 0.0
                p.crouch = False
                p.on_ground = False
                return

        p.crouch = bool(down and p.on_ground)
        if p.crouch:
            move = 0
        p.vx = move * PLAYER_SPEED
        if move != 0:
            p.facing = 1 if move > 0 else -1

        if jump_edge and p.on_ground and not p.crouch:
            p.vy = PLAYER_JUMP
            p.on_ground = False
            self._sfx("jump", 0.55)
            self.burst(p.x, p.y - 2, 5, (180, 170, 220), 90, 3.0, 0.25, 220)
        if down and not p.on_ground:
            p.vy += 3000.0 * dt  # fast fall (also drops through one-way platforms)

        p.vy = min(p.vy + GRAVITY * dt, 1700.0)

        new_x = _clamp(p.x + (p.vx + p.kb) * dt, PLAYER_X_MIN, PLAYER_X_MAX)
        for rect in self._solids():
            if self._overlaps_player(new_x, p.y, p.crouch, rect):
                if p.x <= rect.left:
                    new_x = rect.left - 17.0
                elif p.x >= rect.right:
                    new_x = rect.right + 17.0
                else:
                    mid = (rect.left + rect.right) * 0.5
                    new_x = (rect.left - 17.0) if new_x < mid else (rect.right + 17.0)
        p.x = _clamp(new_x, PLAYER_X_MIN, PLAYER_X_MAX)

        prev_y = p.y
        p.y += p.vy * dt
        landed = False
        if p.y >= GROUND_Y:
            if not p.on_ground and p.vy > 520.0:
                p.land_t = 0.12
                self.burst(p.x, GROUND_Y - 2, 6, (170, 160, 210), 110, 3.0, 0.25, 220)
            p.y = float(GROUND_Y)
            p.vy = 0.0
            p.on_ground = True
            landed = True
        elif p.vy >= 0.0 and not down:
            for x1, x2, top in self.room["platforms"]:
                if prev_y <= top + 0.6 and p.y >= top and (x1 - 14.0) <= p.x <= (x2 + 14.0):
                    if not p.on_ground and p.vy > 380.0:
                        p.land_t = 0.08
                        self.burst(p.x, top - 2, 4, (170, 160, 210), 80, 3.0, 0.2, 200)
                    p.y = float(top)
                    p.vy = 0.0
                    p.on_ground = True
                    landed = True
                    break
        if not landed:
            p.on_ground = False
        p.kb *= max(0.0, 1.0 - 8.0 * dt)

    # ---------- casting ----------
    def try_cast(self, skill):
        if self.result is not None or skill not in SPELLS:
            return False
        p = self.player
        if p.dead:
            return False
        if skill not in self.progress["spells"]:
            if self._deny_t <= 0.0:
                self._deny_t = 0.45
                self.add_floater(p.x, p.y - 120, "Spell not found yet", (205, 200, 225), 15, life=0.5)
                self._sfx("deny", 0.5)
            return False
        if self.cooldowns.get(skill, 0.0) > 0.0:
            if self._deny_t <= 0.0:
                self._deny_t = 0.45
                self.add_floater(p.x, p.y - 120, "Cooldown", (205, 200, 225), 16, life=0.45)
                self._sfx("deny", 0.5)
            return False
        target = self._nearest_cast_target(skill)
        if target is None:
            if self._deny_t <= 0.0:
                self._deny_t = 0.45
                self.add_floater(p.x, p.y - 120, "No target", (205, 200, 225), 16, life=0.45)
                self._sfx("deny", 0.4)
            return False

        spec = SPELLS[skill]
        color = spec["color"]
        self._deny_t = 0.0
        self.cooldowns[skill] = spec["cd"]
        self.cast_flash[skill] = 0.4
        p.cast_anim = 0.32
        p.cast_skill = skill
        tc = _target_center(target)
        p.facing = 1 if tc[0] >= p.x else -1
        ox, oy = self._orb_pos()

        if skill == "fireball":
            ang = math.atan2(tc[1] - oy, tc[0] - ox)
            self.projectiles.append(Projectile("fireball", ox, oy, math.cos(ang) * 860.0, math.sin(ang) * 860.0,
                                               spec["dmg"], target=target, life=4.0))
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
                    if not o.alive or not o.entered or id(o) in hit:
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
                self.damage_enemy(best, spec["dmg"], {"lightning"}, prev[0], prev[1],
                                  knock=110.0, color=color, sound=False)
                hit.add(id(best))
                prev = c
            self._flash((255, 240, 170), 0.2, 62)
            self.shake(6, 0.25)
            self._sfx("lightning", 0.95)
        elif skill == "missile":
            for i in range(3):
                ang = -math.pi / 2.0 + (i - 1) * 0.55 + random.uniform(-0.08, 0.08)
                self.projectiles.append(Projectile("missile", ox, oy - 4.0,
                                                   math.cos(ang) * 260.0, math.sin(ang) * 260.0,
                                                   spec["dmg"], target=target, delay=i * 0.11, life=4.2))
            self._sfx("missile", 0.9)
        elif skill == "water_jet":
            ang = math.atan2(tc[1] - oy, tc[0] - ox)
            self.projectiles.append(Projectile("water_jet", ox, oy, math.cos(ang) * 920.0, math.sin(ang) * 920.0,
                                               spec["dmg"], target=target, life=1.15))
            self.burst(ox, oy, 10, (140, 210, 250), 170, 4.0, 0.3, 60)
            self._sfx("water_jet", 0.9)
        elif skill == "fire_rocket":
            ang = math.atan2(tc[1] - oy, tc[0] - ox)
            self.projectiles.append(Projectile("rocket", ox, oy - 2.0, math.cos(ang) * 540.0, math.sin(ang) * 540.0,
                                               spec["dmg"], target=target, life=3.5))
            self.burst(ox, oy, 8, (255, 130, 90), 150, 4.0, 0.3, 0)
            self._sfx("fire_rocket", 0.9)
        elif skill == "frost":
            self._cast_frost(tc, spec)
        return True

    def _cast_frost(self, tc, spec):
        p = self.player
        color = spec["color"]
        ox, oy = self._orb_pos()
        py = p.y - 40.0
        aim = math.atan2(tc[1] - py, tc[0] - p.x)
        for o in list(self.enemies):
            if not o.alive or not o.entered:
                continue
            c = enemy_center(o)
            d = math.hypot(c[0] - p.x, c[1] - py)
            a = math.atan2(c[1] - py, c[0] - p.x)
            if d <= FROST_RANGE + o.radius * 0.5 and abs(_ang_diff(aim, a)) <= FROST_HALF_ANGLE:
                self.damage_enemy(o, spec["dmg"], {"ice"}, p.x, py, knock=60.0, color=color, sound=False)
        for ob in list(self.obstacles):
            if not ob.alive or ob.frozen:
                continue
            d = math.hypot(ob.cx - p.x, ob.cy - py)
            a = math.atan2(ob.cy - py, ob.cx - p.x)
            if d <= FROST_RANGE and abs(_ang_diff(aim, a)) <= FROST_HALF_ANGLE + 0.28:
                self.damage_obstacle(ob, spec["dmg"], {"ice"}, p.x, py)
        for _ in range(22):
            a = aim + random.uniform(-FROST_HALF_ANGLE, FROST_HALF_ANGLE)
            dist = random.uniform(36.0, FROST_RANGE)
            px = p.x + math.cos(a) * dist
            pyy = py + math.sin(a) * dist
            self._particle(px, pyy, math.cos(a) * 130.0, math.sin(a) * 130.0,
                           random.uniform(0.28, 0.55),
                           random.choice([(173, 232, 255), (224, 247, 255), (103, 232, 249)]),
                           random.uniform(3.0, 6.0), 40.0)
        self.ring(p.x, py, 18.0, FROST_RANGE * 0.55, 0.3, color, 4.0)
        self._flash((180, 235, 255), 0.16, 35)
        self._sfx("frost", 0.9)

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
            e.immune_t = max(0.0, e.immune_t - dt)
            if e.softened > 0.0:
                e.softened = max(0.0, e.softened - dt)
            if e.chill > 0.0:
                e.chill = max(0.0, e.chill - dt)

            factor = 1.0
            if e.chill > 0.0:
                factor *= 0.8 if e.kind == "boss" else 0.55
            if e.kind == "golem" and e.softened > 0.0:
                factor *= 0.55

            if e.kind == "bat":
                spd = e.speed * factor
                tx = pcx + math.sin(e.age * 1.4 + e.phase) * 130.0
                ty = _clamp(p.y - 180.0 + math.sin(e.age * 2.2 + e.phase) * 46.0, 150.0, 540.0)
                dx, dy = tx - e.x, ty - e.y
                d = math.hypot(dx, dy) or 1.0
                k = min(1.0, 2.8 * dt)
                e.vx += (dx / d * spd - e.vx) * k
                e.vy += (dy / d * spd - e.vy) * k
                e.x += (e.vx + e.kb) * dt
                e.y += e.vy * dt
                e.y = _clamp(e.y, 90.0, 552.0)
            elif e.kind == "golem":
                dirx = 1 if pcx >= e.x else -1
                e.vx = dirx * e.speed * factor
                e.vy += 1500.0 * dt
                e.x += (e.vx + e.kb) * dt
                e.y += e.vy * dt
                if e.y >= GROUND_Y:
                    if not e.on_ground:
                        e.land = 0.16
                        self.burst(e.x, GROUND_Y - 4, 6, (150, 120, 90), 140, 4.0, 0.35, 300)
                    e.y = float(GROUND_Y)
                    e.vy = 0.0
                    e.on_ground = True
            else:
                dirx = 1 if pcx >= e.x else -1
                if e.on_ground:
                    e.vx = dirx * e.speed * factor
                    if e.kind == "boss" and e.enraged:
                        e.vx = dirx * (e.speed + 18.0) * factor
                    e.hop_t -= dt
                    if e.hop_t <= 0.0:
                        e.on_ground = False
                        if e.kind == "boss":
                            e.vy = -430.0 - random.uniform(0.0, 40.0)
                            e.vx = dirx * (150.0 if e.enraged else 110.0) * factor
                            e.hop_t = random.uniform(0.85, 1.1) if e.enraged else random.uniform(1.3, 1.7)
                        else:
                            e.vy = -300.0 - random.uniform(0.0, 70.0)
                            e.vx = dirx * (e.speed * factor + 55.0)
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
                    e.y = float(GROUND_Y)
                    e.vy = 0.0
                    e.on_ground = True
                if e.kind == "boss" and e.alive:
                    self._update_boss(dt, e)

            lim = 95.0 if e.kind == "boss" else 30.0
            if not e.entered and lim <= e.x <= PLAY_W - lim:
                e.entered = True
            if e.entered:
                e.x = _clamp(e.x, lim, PLAY_W - lim)
            else:
                e.x = _clamp(e.x, -90.0, PLAY_W + 90.0)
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
                    for sx in (90.0, PLAY_W - 90.0):
                        s = Enemy("slime", sx, GROUND_Y)
                        s.entered = True
                        self.enemies.append(s)
                    self.add_floater(e.x, enemy_center(e)[1] - 86, "Summoning minions!", (255, 160, 120), 18, life=1.2)

    # ---------- projectiles ----------
    def _update_projectiles(self, dt):
        for pr in self.projectiles:
            pr.age += dt
            if pr.age < 0.0:
                continue
            if pr.kind == "glob":
                pr.x += pr.vx * dt
                pr.y += pr.vy * dt
                if pr.y >= GROUND_Y - 6.0 or pr.x < -40.0 or pr.x > PLAY_W + 40.0:
                    pr.dead = True
                    self.burst(pr.x, min(pr.y, GROUND_Y - 6.0), 8, (163, 230, 53), 150, 4.0, 0.35, 400)
                    continue
                if not self.player.dead and _circle_rect(pr.x, pr.y, 8.0, player_rect(self.player)):
                    pr.dead = True
                    self._hurt_player(pr.damage, pr.x)
                    self.burst(pr.x, pr.y, 10, (163, 230, 53), 180, 4.0, 0.35, 400)
                continue

            if pr.kind == "water_jet":
                pr.x += pr.vx * dt
                pr.y += pr.vy * dt
                self._particle(pr.x + random.uniform(-8, 8), pr.y + random.uniform(-14, 14),
                               random.uniform(-30, 30), random.uniform(-40, 10),
                               random.uniform(0.2, 0.38),
                               random.choice([(56, 189, 248), (125, 211, 252), (224, 242, 254)]),
                               random.uniform(2.5, 5.0), 60.0)
                sx, sy = pr.x - pr.vx * 0.03, pr.y - pr.vy * 0.03
                for o in self.enemies:
                    if not o.alive or not o.entered or id(o) in pr.hit_ids:
                        continue
                    c = enemy_center(o)
                    if (pr.x - c[0]) ** 2 + (pr.y - c[1]) ** 2 <= (o.radius + pr.radius) ** 2:
                        pr.hit_ids.append(id(o))
                        self.damage_enemy(o, pr.damage, {"water"}, sx, sy, knock=200.0,
                                          color=SPELLS["water_jet"]["color"], sound=False)
                for ob in self.obstacles:
                    if not ob.alive or id(ob) in pr.hit_ids:
                        continue
                    rect = pygame.Rect(int(ob.x), int(ob.y), int(ob.w), int(ob.h))
                    if _circle_rect(pr.x, pr.y, pr.radius, rect):
                        pr.hit_ids.append(id(ob))
                        self.damage_obstacle(ob, pr.damage, {"water"}, sx, sy)
                if (pr.age > pr.life or pr.x < -60.0 or pr.x > PLAY_W + 60.0 or
                        pr.y < 60.0 or pr.y > GROUND_Y + 20.0):
                    pr.dead = True
                continue

            # homing projectiles: fireball / missile / rocket
            skill_key = "fire_rocket" if pr.kind == "rocket" else pr.kind
            tgt = pr.target
            if tgt is not None and not _target_alive(tgt):
                tgt = None
                pr.target = None
            if tgt is None:
                tgt = self._nearest_cast_target(skill_key)
                pr.target = tgt
            if pr.kind == "fireball":
                speed, turn = 860.0, 2.2
            elif pr.kind == "missile":
                speed, turn = 470.0, 5.2
            else:
                speed, turn = 620.0, 3.2
            if tgt is not None:
                c = _target_center(tgt)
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
            elif pr.kind == "missile":
                self._particle(pr.x, pr.y, random.uniform(-20, 20), random.uniform(-20, 20),
                               random.uniform(0.15, 0.28),
                               random.choice([(244, 114, 182), (251, 207, 232), (216, 100, 200)]),
                               random.uniform(2.0, 3.6))
            else:  # rocket flame + smoke trail
                self._particle(pr.x - pr.vx * 0.03, pr.y - pr.vy * 0.03,
                               random.uniform(-30, 30), random.uniform(-30, 30),
                               random.uniform(0.16, 0.3),
                               random.choice([(255, 110, 60), (255, 180, 80), (255, 230, 160)]),
                               random.uniform(3.0, 5.5), -40.0)
                if random.random() < 0.6:
                    self._particle(pr.x - pr.vx * 0.05, pr.y - pr.vy * 0.05,
                                   random.uniform(-15, 15), random.uniform(-30, -5),
                                   random.uniform(0.3, 0.5), (90, 80, 95), random.uniform(3.0, 5.0), -60.0)

            hit_enemy = None
            hit_ob = None
            for o in self.enemies:
                if not o.alive or not o.entered:
                    continue
                c = enemy_center(o)
                if (pr.x - c[0]) ** 2 + (pr.y - c[1]) ** 2 <= (o.radius + pr.radius) ** 2:
                    hit_enemy = o
                    break
            if hit_enemy is None and pr.kind in ("fireball", "rocket"):
                for ob in self.obstacles:
                    if not ob.alive:
                        continue
                    rect = pygame.Rect(int(ob.x), int(ob.y), int(ob.w), int(ob.h))
                    if _circle_rect(pr.x, pr.y, pr.radius, rect):
                        hit_ob = ob
                        break
            if hit_enemy is not None or hit_ob is not None:
                pr.dead = True
                if pr.kind == "fireball":
                    self._explode_fireball(pr, hit_enemy, hit_ob, (pr.x, pr.y))
                elif pr.kind == "rocket":
                    self._explode_rocket(pr, hit_enemy, hit_ob, (pr.x, pr.y))
                else:
                    self._pop_missile(pr, hit_enemy)
                continue
            if pr.kind == "fireball" and pr.y >= GROUND_Y - 4.0:
                pr.dead = True
                self._explode_fireball(pr, None, None, (pr.x, GROUND_Y - 12.0))
                continue
            if pr.kind == "rocket" and (pr.y >= GROUND_Y - 4.0 or pr.x <= 8.0 or pr.x >= PLAY_W - 8.0):
                pr.dead = True
                self._explode_rocket(pr, None, None, (_clamp(pr.x, 20.0, PLAY_W - 20.0), GROUND_Y - 14.0))
                continue
            if (pr.age > pr.life or pr.x < -80.0 or pr.x > PLAY_W + 80.0 or pr.y < -140.0 or
                    pr.y > GROUND_Y + 30.0):
                pr.dead = True

    def _explode_fireball(self, pr, direct_enemy, direct_ob, impact):
        ix, iy = impact
        self.ring(ix, iy, 12.0, 88.0, 0.32, (255, 170, 80), 5.0)
        self.burst(ix, iy, 16, (255, 150, 60), 300, 5.0, 0.45, 260)
        self.burst(ix, iy, 8, (255, 230, 150), 190, 3.5, 0.35, 200)
        self.shake(4.5, 0.18)
        self._sfx("explode", 0.85)
        tags = {"fire"}
        hit = set()
        sx, sy = pr.x - pr.vx * 0.05, pr.y - pr.vy * 0.05
        if direct_enemy is not None and direct_enemy.alive:
            hit.add(id(direct_enemy))
            self.damage_enemy(direct_enemy, pr.damage, tags, sx, sy, knock=220.0, color=(255, 190, 90), sound=False)
        if direct_ob is not None and _target_alive(direct_ob):
            hit.add(id(direct_ob))
            self.damage_obstacle(direct_ob, pr.damage, tags, sx, sy)
        splash = int(pr.damage * 0.55)
        for o in list(self.enemies):
            if not o.alive or id(o) in hit:
                continue
            c = enemy_center(o)
            if (c[0] - ix) ** 2 + (c[1] - iy) ** 2 <= (74.0 + o.radius) ** 2:
                hit.add(id(o))
                self.damage_enemy(o, splash, tags, ix, iy, knock=160.0, color=(255, 190, 90), sound=False)
        for ob in list(self.obstacles):
            if not ob.alive or ob.frozen or id(ob) in hit:
                continue
            if (ob.cx - ix) ** 2 + (ob.cy - iy) ** 2 <= (74.0 + max(ob.w, ob.h) * 0.5) ** 2:
                hit.add(id(ob))
                self.damage_obstacle(ob, splash, tags, ix, iy)

    def _explode_rocket(self, pr, direct_enemy, direct_ob, impact):
        ix, iy = impact
        self.ring(ix, iy, 16.0, 150.0, 0.42, (255, 130, 70), 7.0)
        self.ring(ix, iy, 8.0, 90.0, 0.28, (255, 230, 180), 4.0)
        self.burst(ix, iy, 26, (255, 120, 50), 430, 6.0, 0.55, 300)
        self.burst(ix, iy, 12, (255, 230, 160), 260, 4.0, 0.4, 220)
        self.burst(ix, iy, 10, (70, 60, 80), 200, 6.0, 0.7, 120)
        self.shake(9.0, 0.3)
        self._flash((255, 170, 90), 0.2, 45)
        self._sfx("big_explode", 0.95)
        tags = {"fire", "explosive"}
        hit = set()
        sx, sy = pr.x - pr.vx * 0.05, pr.y - pr.vy * 0.05
        if direct_enemy is not None and direct_enemy.alive:
            hit.add(id(direct_enemy))
            self.damage_enemy(direct_enemy, pr.damage, tags, sx, sy, knock=260.0, color=(255, 170, 100), sound=False)
        if direct_ob is not None and _target_alive(direct_ob):
            hit.add(id(direct_ob))
            self.damage_obstacle(direct_ob, pr.damage, tags, sx, sy)
        splash = int(pr.damage * 0.55)
        for o in list(self.enemies):
            if not o.alive or id(o) in hit:
                continue
            c = enemy_center(o)
            if (c[0] - ix) ** 2 + (c[1] - iy) ** 2 <= (130.0 + o.radius) ** 2:
                hit.add(id(o))
                self.damage_enemy(o, splash, tags, ix, iy, knock=220.0, color=(255, 170, 100), sound=False)
        for ob in list(self.obstacles):
            if not ob.alive or ob.frozen or id(ob) in hit:
                continue
            if (ob.cx - ix) ** 2 + (ob.cy - iy) ** 2 <= (130.0 + max(ob.w, ob.h) * 0.5) ** 2:
                hit.add(id(ob))
                self.damage_obstacle(ob, splash, tags, ix, iy)

    def _pop_missile(self, pr, o):
        c = enemy_center(o)
        self.damage_enemy(o, pr.damage, {"arcane"}, pr.x - pr.vx * 0.05, pr.y,
                          knock=90.0, color=(255, 170, 220), sound=False)
        self.burst(c[0], c[1], 7, (255, 170, 220), 170, 3.5, 0.3, 100)
        self._sfx("missile_hit", 0.55)

    # ---------- damage / interactions ----------
    def damage_enemy(self, e, dmg, tags, src_x, src_y, knock=140.0, color=(255, 255, 255), sound=True):
        if not e.alive or self.result is not None:
            return False
        mult = 1.0
        if e.kind == "golem" and e.softened <= 0.0:
            mult = max((GOLEM_MULT.get(t, 0.0) for t in tags), default=0.0)
        c = enemy_center(e)
        if mult <= 0.0:
            if e.immune_t <= 0.0:
                e.immune_t = 0.6
                self.add_floater(c[0], c[1] - e.radius - 6.0, "Immune", (196, 192, 214), 16, life=0.6)
                self._sfx("deny", 0.45)
            self.burst(c[0], c[1], 4, (200, 200, 220), 90, 3.0, 0.25, 0)
            return False

        eff = int(round(dmg * mult))
        e.hp -= eff
        e.hit_flash = 0.09
        dirx = 1 if c[0] >= src_x else -1
        if e.kind != "boss":
            e.kb += dirx * knock
        self.add_floater(c[0] + random.uniform(-8, 8), c[1] - e.radius - 6.0, str(eff), color, 18, life=0.55)
        self.burst(c[0], c[1], 6, color, 170, 4.0, 0.3, 0)

        if "water" in tags and e.kind == "golem" and e.hp > 0.0 and e.softened <= 0.0:
            e.softened = GOLEM_SOFT_TIME
            self.add_floater(c[0], c[1] - e.radius - 26.0, "Softened!", (120, 220, 255), 17, life=1.0)
            self._sfx("golem_soften", 0.8)
            self.burst(c[0], c[1], 10, (90, 180, 240), 160, 4.0, 0.4, 200)
        if "ice" in tags and e.hp > 0.0:
            e.chill = max(e.chill, 1.6 if e.kind == "boss" else CHILL_TIME)
        if sound:
            self._sfx("hit", 0.7)
        if e.hp <= 0.0:
            self._kill_enemy(e, tags)
        return True

    def damage_obstacle(self, ob, dmg, tags, sx, sy):
        if not ob.alive or ob.frozen or ob.hp <= 0.0:
            return False
        weak = OBSTACLE_DEFS[ob.kind]["weak"]
        mult = max((weak.get(t, 0.0) for t in tags), default=0.0)
        cx, cy = ob.cx, ob.cy
        if mult <= 0.0:
            if ob.immune_t <= 0.0:
                ob.immune_t = 0.6
                self.add_floater(cx, min(cy, ob.y + 40.0), "Immune", (200, 200, 220), 16, life=0.6)
                self._sfx("deny", 0.45)
            self.burst(cx, ob.y + 20.0, 4, (200, 200, 220), 90, 3.0, 0.25, 0)
            return False

        eff = int(round(dmg * mult))
        ob.hp -= eff
        ob.hit_flash = 0.09
        fx_x = cx + random.uniform(-max(6.0, ob.w * 0.28), max(6.0, ob.w * 0.28))
        fx_y = ob.y + 8.0 if ob.kind == "magma_pool" else min(cy, GROUND_Y - 12.0)
        self.add_floater(cx + random.uniform(-10, 10), fx_y - 22.0, str(eff), (255, 240, 200), 18, life=0.6)
        self.burst(fx_x, fx_y, 8, (255, 220, 160), 180, 4.0, 0.35, 200)

        if ob.hp <= 0.0:
            if ob.kind == "magma_pool":
                ob.frozen = True
                ob.hp = 0.0
                self.progress["frozen"].add(ob.id)
                self._sfx("freeze_pool", 0.95)
                self.add_floater(ob.cx, ob.y - 26.0, "Frozen!", (150, 230, 255), 20, life=1.2)
                self.ring(ob.cx, ob.y - 4.0, 20.0, 170.0, 0.45, (150, 230, 255), 5.0)
                self.burst(ob.cx, ob.y - 4.0, 22, (150, 230, 255), 240, 5.0, 0.55, 120)
                self.shake(4.0, 0.2)
            else:
                ob.alive = False
                self.progress["destroyed"].add(ob.id)
                self.score += 15
                if ob.kind == "vines":
                    self._sfx("burn", 0.85)
                    self.burst(cx, cy, 20, (120, 200, 90), 220, 5.0, 0.5, 300)
                    self.burst(cx, cy, 14, (255, 150, 50), 240, 5.0, 0.5, 200)
                    self.ring(cx, cy, 14.0, 90.0, 0.3, (255, 160, 70), 4.0)
                    self._flash((255, 170, 90), 0.2, 35)
                elif ob.kind == "flame_wall":
                    self._sfx("extinguish", 0.9)
                    self.burst(cx, cy, 26, (220, 235, 245), 260, 6.0, 0.6, 120)
                    self.burst(cx, cy, 10, (90, 170, 240), 200, 5.0, 0.5, 160)
                    self.ring(cx, GROUND_Y - 70.0, 14.0, 130.0, 0.35, (200, 235, 255), 5.0)
                    self._flash((210, 235, 255), 0.2, 40)
                else:  # cracked wall
                    self._sfx("rubble_break", 0.95)
                    self.burst(cx, cy, 26, (150, 140, 160), 300, 6.0, 0.55, 500)
                    self.burst(cx, cy, 10, (90, 80, 100), 220, 7.0, 0.65, 500)
                    self.ring(cx, cy, 12.0, 110.0, 0.3, (200, 190, 210), 4.0)
                    self.shake(5.0, 0.22)
        return True

    def _kill_enemy(self, e, tags):
        e.alive = False
        c = enemy_center(e)
        self.kills += 1
        self.score += e.score
        self.add_floater(c[0], c[1] - e.radius - 16.0, f"+{e.score}", (255, 220, 120), 20, life=0.85)
        if e.kind == "golem":
            self._sfx("golem_shatter", 0.85)
            if "lightning" in tags:
                self.burst(c[0], c[1], 18, (255, 220, 100), 300, 5.5, 0.5, 500)
                self.burst(c[0], c[1], 16, (176, 120, 76), 260, 6.0, 0.6, 500)
            else:
                self.burst(c[0], c[1], 22, (176, 120, 76), 260, 6.0, 0.6, 500)
                self.burst(c[0], c[1], 12, (110, 180, 240), 200, 4.5, 0.5, 300)
            self.ring(c[0], c[1], 16.0, 96.0, 0.3, (220, 190, 150), 4.0)
        elif e.kind == "boss":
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
            self.score += 200
            self._set_result("win", 1.5)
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
        if not p.crouch and p.on_ground and not p.climbing:
            p.vy = -230.0
            p.on_ground = False
        self.shake(9, 0.3)
        self._flash((255, 70, 70), 0.25, 80)
        self._sfx("hurt")
        self.add_floater(p.x, p.y - 104.0, f"-{int(dmg)}", (255, 110, 110), 20, life=0.65)
        if p.hp <= 0.0:
            p.hp = 0.0
            p.dead = True
            p.climbing = False
            self.rune_mode = False
            self.respawn_t = 1.5
            self.burst(p.x, p.y - 40.0, 30, (255, 200, 120), 320, 6.0, 0.8, 500)
            self.shake(12, 0.5)
            self._sfx("defeat")
            self.banner = ["You fell...", "Returning to the entrance. Your progress is kept.", 0.0, 1.7]

    def _respawn(self):
        self.projectiles = []
        self.bolts = []
        self._enter_room(RESPAWN_ROOM, 140.0, GROUND_Y, 1,
                         banner_sub="Back at the entrance. Your progress is kept.")
        self.player.invuln = 1.2
        self._sfx("respawn", 0.7)

    def _magma_hazard(self):
        p = self.player
        if p.dead or self.result is not None or p.y < GROUND_Y - 26.0:
            return
        for ob in self.obstacles:
            if ob.alive and ob.kind == "magma_pool" and not ob.frozen:
                if (ob.x - 12.0) <= p.x <= (ob.x + ob.w + 8.0) and p.invuln <= 0.0:
                    self._hurt_player(MAGMA_DMG, p.x + 24.0)
                    self.burst(p.x, GROUND_Y - 10.0, 8, (255, 140, 50), 180, 4.0, 0.4, 200)
                    break

    # ---------- effects ----------
    def _update_effects(self, dt):
        for sp in self.springs:
            if sp.cd > 0.0:
                sp.cd = max(0.0, sp.cd - dt)
            else:
                p = self.player
                if not p.dead and abs(p.x - sp.x) <= SPRING_RADIUS and p.y >= GROUND_Y - 4.0:
                    if p.hp < p.max_hp:
                        healed = int(p.max_hp - p.hp)
                        p.hp = float(p.max_hp)
                        sp.cd = SPRING_CD
                        self.add_floater(p.x, p.y - 110.0, f"+{healed} HP", (110, 240, 150), 20, life=1.2)
                        self._sfx("heal", 0.9)
                        self.ring(sp.x, GROUND_Y - 30.0, 16.0, 90.0, 0.5, (110, 240, 150), 4.0)
                        self.burst(sp.x, GROUND_Y - 22.0, 16, (140, 245, 170), 160, 4.0, 0.6, 120)
                    else:
                        sp.cd = 1.0
        for ob in self.obstacles:
            if ob.hit_flash > 0.0:
                ob.hit_flash = max(0.0, ob.hit_flash - dt)
            if ob.immune_t > 0.0:
                ob.immune_t = max(0.0, ob.immune_t - dt)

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
