"""Static game data: spells, runes, codex entries and the 8-room dungeon layout (2 x 4 grid)."""
from rune import RUNE_LABEL, RUNES  # noqa: F401  (re-exported for convenience)

SCREEN_W, SCREEN_H = 1280, 720
PLAY_W = 1000            # width of the playable room area; the right column is reserved for HUD panels
GROUND_Y = 600
PLAYER_X_MIN, PLAYER_X_MAX = 36.0, 964.0

GESTURE_LABEL = {"fist": "Fist", "scissors": "Scissors", "palm": "Palm", "point": "Point", "other": "Other"}

# ---------------------------------------------------------------- spells
SKILL_ORDER = ("fireball", "lightning", "missile", "water_jet", "fire_rocket", "frost")
STARTER_SPELLS = ("fireball", "lightning", "missile")

SPELLS = {
    "fireball": {
        "name": "Fireball", "card_hint": "Fist→Sciss", "combo": ("fist", "scissors"),
        "tags": ("fire",), "cd": 1.0, "dmg": 34, "color": (255, 140, 48),
    },
    "lightning": {
        "name": "Lightning", "card_hint": "Fist→Palm", "combo": ("fist", "palm"),
        "tags": ("lightning",), "cd": 2.8, "dmg": 26, "color": (250, 204, 21),
    },
    "missile": {
        "name": "Missile", "card_hint": "Fist→Point", "combo": ("fist", "point"),
        "tags": ("arcane",), "cd": 1.6, "dmg": 16, "color": (244, 114, 182),
    },
    "water_jet": {
        "name": "Water Jet", "card_hint": "Sciss→Palm", "combo": ("scissors", "palm"),
        "tags": ("water",), "cd": 1.6, "dmg": 40, "color": (56, 189, 248),
    },
    "fire_rocket": {
        "name": "Fire Rocket", "card_hint": "Point→Sciss", "combo": ("point", "scissors"),
        "tags": ("fire", "explosive"), "cd": 2.2, "dmg": 70, "color": (255, 86, 76),
    },
    "frost": {
        "name": "Frost", "card_hint": "Palm→Point", "combo": ("palm", "point"),
        "tags": ("ice",), "cd": 1.8, "dmg": 20, "color": (103, 232, 249),
    },
}

COMBO_BY_SPELL = {sid: spec["combo"] for sid, spec in SPELLS.items()}
SPELL_BY_COMBO = {spec["combo"]: sid for sid, spec in SPELLS.items()}
PREP_GESTURES = frozenset(combo[0] for combo in SPELL_BY_COMBO)


def combo_text(skill_id):
    prep, rel = SPELLS[skill_id]["combo"]
    return f"{GESTURE_LABEL[prep]} → {GESTURE_LABEL[rel]}"


# ---------------------------------------------------------------- enemies / obstacles
ENEMY_DEFS = {
    "slime": {"name": "Slime", "hp": 42, "speed": 64.0, "radius": 26.0, "dmg": 10, "score": 10},
    "bat": {"name": "Bat", "hp": 28, "speed": 128.0, "radius": 20.0, "dmg": 8, "score": 15},
    "golem": {"name": "Clay Golem", "hp": 60, "speed": 36.0, "radius": 34.0, "dmg": 12, "score": 25},
    "boss": {"name": "Slime King", "hp": 900, "speed": 40.0, "radius": 62.0, "dmg": 16, "score": 300},
}

OBSTACLE_DEFS = {
    "vines": {"name": "Thorn Vines", "hp": 30, "weak": {"fire": 3.0}, "solid": True},
    "flame_wall": {"name": "Flame Wall", "hp": 70, "weak": {"water": 3.0}, "solid": True},
    "cracked_wall": {"name": "Cracked Wall", "hp": 100, "weak": {"explosive": 3.0}, "solid": True},
    "magma_pool": {"name": "Magma Pool", "hp": 60, "weak": {"ice": 3.0}, "solid": False},
}

# Clay Golem damage multipliers while hardened (softened -> everything x1.0)
GOLEM_MULT = {"lightning": 2.5, "water": 1.2}
GOLEM_SOFT_TIME = 5.0
CHILL_TIME = 2.6

# ---------------------------------------------------------------- codex
CODEX = {
    "spells": {
        "fireball": {"name": "Fireball", "color": (255, 140, 48),
                     "lines": ["Combo: Fist → Scissors", "Burns: Thorn Vines", "Splash damage, auto-targets"]},
        "lightning": {"name": "Lightning", "color": (250, 204, 21),
                      "lines": ["Combo: Fist → Palm", "Shatters: Clay Golem", "Chains to up to 4 enemies"]},
        "missile": {"name": "Missile", "color": (244, 114, 182),
                    "lines": ["Combo: Fist → Point", "Finishes: softened Clay Golem", "3 homing missiles"]},
        "water_jet": {"name": "Water Jet", "color": (56, 189, 248),
                      "lines": ["Combo: Scissors → Palm", "Counters: Flame Wall", "Softens: Clay Golem"]},
        "fire_rocket": {"name": "Fire Rocket", "color": (255, 86, 76),
                        "lines": ["Combo: Point → Scissors", "Breaks: Cracked Wall, Thorn Vines", "Big splash explosion"]},
        "frost": {"name": "Frost", "color": (103, 232, 249),
                  "lines": ["Combo: Palm → Point", "Freezes: Magma Pool into a bridge", "Chills enemies: slows them"]},
    },
    "monsters": {
        "slime": {"name": "Slime", "color": (74, 222, 128),
                  "lines": ["Weak to: any spell", "Hops toward you"]},
        "bat": {"name": "Bat", "color": (192, 132, 252),
                "lines": ["Weak to: any spell", "Fast flyer, low health"]},
        "golem": {"name": "Clay Golem", "color": (196, 132, 84),
                  "lines": ["Weak to: Lightning (shatters)", "Water Jet softens it", "Immune to Fire / Arcane while hardened"]},
        "boss": {"name": "Slime King", "color": (52, 211, 153),
                 "lines": ["Weak to: sustained damage", "Enrages at 50% HP", "Acid shots, stomps, minions"]},
    },
    "obstacles": {
        "vines": {"name": "Thorn Vines", "color": (96, 170, 80),
                  "lines": ["Countered by: Fireball, Fire Rocket", "Blocks the path"]},
        "flame_wall": {"name": "Flame Wall", "color": (255, 140, 48),
                       "lines": ["Countered by: Water Jet", "Blocks the path"]},
        "cracked_wall": {"name": "Cracked Wall", "color": (160, 150, 170),
                         "lines": ["Countered by: Fire Rocket", "Only explosions break it"]},
        "magma_pool": {"name": "Magma Pool", "color": (255, 100, 40),
                       "lines": ["Countered by: Frost", "Freezes into a walkable bridge"]},
        "rune_seal": {"name": "Rune Seal", "color": (186, 156, 255),
                      "lines": ["Draw the matching rune (F mode)", "Shapes: Triangle, Circle, Zigzag"]},
    },
}
CODEX_TOTAL = sum(len(sec) for sec in CODEX.values())

# ---------------------------------------------------------------- dungeon rooms
# Door keys: side (L/R/U/D), to (room id), optional rune + key (rune-locked door).
# Enemy entries: (kind, x, y); slimes and golems stand on the ground.
ROOMS = {
    "entrance": {
        "name": "Entrance Hall", "grid": (0, 1),
        "hint": "Go east. Burn vines with Fireball; press F at rune locks.",
        "platforms": [], "ladders": [],
        "doors": [{"side": "R", "to": "overgrown"}],
        "obstacles": [], "chests": [], "springs": [],
        "enemies": [("slime", 820, GROUND_Y)],
    },
    "overgrown": {
        "name": "Overgrown Hall", "grid": (1, 1),
        "hint": "Vines block the east door. A ladder leads to the upper room.",
        "platforms": [(160, 480, 400)], "ladders": [(240, 400, 600)],
        "upper": {"x": 400, "y": 400},
        "doors": [{"side": "L", "to": "entrance"}, {"side": "U", "to": "vault"}, {"side": "R", "to": "furnace"}],
        "obstacles": [{"id": "vines_overgrown", "kind": "vines", "x": 900, "y": 320, "w": 40, "h": 280}],
        "chests": [], "springs": [],
        "enemies": [("slime", 560, GROUND_Y), ("slime", 740, GROUND_Y), ("bat", 660, 300)],
    },
    "vault": {
        "name": "Rune Vault", "grid": (1, 0),
        "hint": "A chest rests on the high ledge. Rune locks open in F mode.",
        "platforms": [(700, 940, 400)], "ladders": [(770, 400, 600)],
        "hatch": {"x": 300},
        "doors": [{"side": "L", "to": "study", "rune": "triangle", "key": "study_door"},
                  {"side": "R", "to": "gallery"}, {"side": "D", "to": "overgrown"}],
        "obstacles": [],
        "chests": [{"id": "chest_water", "x": 860, "y": 400, "rune": "circle", "spell": "water_jet"}],
        "springs": [],
        "enemies": [("bat", 620, 300), ("slime", 500, GROUND_Y)],
    },
    "gallery": {
        "name": "Broken Gallery", "grid": (2, 0),
        "hint": "Water beats fire, rockets break cracked walls, frost freezes magma.",
        "platforms": [(512, 640, 440)], "ladders": [(548, 440, 600)],
        "hatch": {"x": 300},
        "doors": [{"side": "L", "to": "vault"}, {"side": "D", "to": "furnace"},
                  {"side": "R", "to": "boss", "rune": "triangle", "key": "boss_door"}],
        "obstacles": [
            {"id": "flame_gallery", "kind": "flame_wall", "x": 470, "y": 130, "w": 36, "h": 470},
            {"id": "magma_gallery", "kind": "magma_pool", "x": 690, "y": 576, "w": 310, "h": 24},
        ],
        "chests": [{"id": "chest_rocket", "x": 585, "y": 440, "rune": "zigzag", "spell": "fire_rocket"}],
        "springs": [],
        "enemies": [("golem", 300, GROUND_Y), ("bat", 380, 270)],
    },
    "furnace": {
        "name": "Furnace Room", "grid": (2, 1),
        "hint": "A cracked wall blocks the east door. Only an explosion breaks it.",
        "platforms": [(660, 940, 400)], "ladders": [(720, 400, 600)],
        "upper": {"x": 840, "y": 400},
        "doors": [{"side": "L", "to": "overgrown"}, {"side": "U", "to": "gallery"}, {"side": "R", "to": "cellar"}],
        "obstacles": [{"id": "rubble_furnace", "kind": "cracked_wall", "x": 888, "y": 400, "w": 44, "h": 200}],
        "chests": [], "springs": [],
        "enemies": [("slime", 420, GROUND_Y), ("slime", 620, GROUND_Y), ("bat", 520, 300)],
    },
    "cellar": {
        "name": "Sunken Cellar", "grid": (3, 1),
        "hint": "A frosty relic rests on the ledge.",
        "platforms": [(700, 940, 400)], "ladders": [(760, 400, 600)],
        "doors": [{"side": "L", "to": "furnace"}],
        "obstacles": [],
        "chests": [{"id": "chest_frost", "x": 860, "y": 400, "rune": "triangle", "spell": "frost"}],
        "springs": [],
        "enemies": [("slime", 380, GROUND_Y), ("bat", 500, 300), ("bat", 640, 260)],
    },
    "study": {
        "name": "Sealed Study", "grid": (0, 0),
        "hint": "A healing spring glows here.",
        "platforms": [], "ladders": [],
        "doors": [{"side": "R", "to": "vault"}],
        "obstacles": [], "chests": [],
        "springs": [{"x": 320}],
        "enemies": [("bat", 520, 300), ("slime", 720, GROUND_Y)],
    },
    "boss": {
        "name": "Slime King's Lair", "grid": (3, 0),
        "hint": "Defeat the Slime King!",
        "platforms": [], "ladders": [],
        "doors": [{"side": "L", "to": "gallery"}],
        "obstacles": [], "chests": [], "springs": [],
        "enemies": [], "boss": True,
    },
}

START_ROOM = "entrance"
RESPAWN_ROOM = "entrance"
ROOM_GRID_COLS = 4
ROOM_GRID_ROWS = 2
