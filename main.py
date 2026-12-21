"""Gesture Mage - rune-drawing dungeon exploration demo (entry point)."""
import argparse
import os
import sys
import tempfile

os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "magic_hand_mpl"))

import pygame

from audio import Audio
from game import Game
from gesture import GestureCamera
from render import Renderer
from rooms import SKILL_ORDER

WINDOW_W, WINDOW_H = 1280, 720
RUNE_KEYS = {"triangle": pygame.K_7, "circle": pygame.K_8, "zigzag": pygame.K_9}


def _disable_ime():
    """Disable text input and detach the IME from the game window.

    SDL2 enables text input by default on Windows, which lets Chinese IMEs
    (e.g. Sogou) attach to the window and swallow WASD / ESC / Enter keys.
    """
    try:
        pygame.key.stop_text_input()
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes
            hwnd = pygame.display.get_wm_info().get("window")
            if hwnd:
                imm32 = ctypes.windll.imm32
                imm32.ImmAssociateContext.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                imm32.ImmAssociateContext.restype = ctypes.c_void_p
                imm32.ImmAssociateContext(ctypes.c_void_p(hwnd), None)
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="Gesture Mage Demo")
    parser.add_argument("--no-camera", action="store_true",
                        help="disable camera gestures (use keys 1-6 to cast, 7/8/9 for runes)")
    parser.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    parser.add_argument("--mute", action="store_true", help="mute audio")
    args = parser.parse_args()

    pygame.mixer.pre_init(44100, -16, 1, 512)
    pygame.init()
    pygame.display.set_caption("Gesture Mage · Rune Dungeon Demo")
    screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
    _disable_ime()
    clock = pygame.time.Clock()

    audio = Audio()
    if args.mute:
        audio.enabled = False
    renderer = Renderer(screen)

    cam = GestureCamera(camera_index=args.camera, enabled=not args.no_camera)
    if cam.enabled:
        cam.start()

    state = "menu"
    codex_open = False
    game = Game(audio)
    t = 0.0
    running = True
    try:
        while running:
            dt = min(clock.tick(60) / 1000.0, 0.05)
            t += dt
            prev_state = state
            start = False
            restart = False
            jump_queued = False
            toggle_codex = False
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    k = ev.key
                    if prev_state == "menu":
                        if k == pygame.K_ESCAPE:
                            running = False
                        elif k in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                            start = True
                    elif prev_state == "playing":
                        if k == pygame.K_ESCAPE:
                            if codex_open:
                                toggle_codex = True
                            elif game.rune_mode:
                                game.rune_mode = False
                                audio.play("deny", 0.5)
                            else:
                                running = False
                        elif k in (pygame.K_c, pygame.K_TAB):
                            toggle_codex = True
                        elif k == pygame.K_f:
                            if not codex_open:
                                if game.rune_mode:
                                    game.rune_mode = False
                                    audio.play("deny", 0.5)
                                elif game.rune_target is not None:
                                    game.rune_mode = True
                                    game.rune_feedback = None
                                    audio.play("arm", 0.6)
                        elif not codex_open:
                            if k == pygame.K_SPACE:
                                jump_queued = True
                            elif pygame.K_1 <= k <= pygame.K_6:
                                skill = SKILL_ORDER[k - pygame.K_1]
                                game.try_cast(skill)
                            else:
                                for rune_name, key in RUNE_KEYS.items():
                                    if k == key:
                                        game.try_rune(rune_name)
                                        break
                    elif prev_state == "win":
                        if k == pygame.K_ESCAPE:
                            running = False
                        elif k in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE):
                            restart = True
            if not running:
                break
            if start or restart:
                game = Game(audio)
                state = "playing"
                codex_open = False
                t = 0.0
            if toggle_codex and state == "playing":
                codex_open = not codex_open
                if codex_open:
                    game.rune_mode = False

            cam_status, cam_frame = cam.snapshot()
            cam_events = cam.drain_events()
            if state == "playing":
                if codex_open:
                    game.rune_mode = False
                active = not codex_open
                cam.set_rune_mode(active and game.rune_mode)
                game.armed = bool(cam_status.get("armed")) and active and not game.rune_mode
                game.armed_prep = cam_status.get("prep") if game.armed else None
                for kind, val in cam_events:
                    if kind == "arm":
                        if active and not game.rune_mode:
                            audio.play("arm", 0.5)
                    elif kind == "cast":
                        if active and not game.rune_mode:
                            game.try_cast(val)
                    elif kind == "rune":
                        if active and game.rune_mode:
                            game.try_rune(val)
                if active:
                    keys = pygame.key.get_pressed()
                    move = (1 if (keys[pygame.K_d] or keys[pygame.K_RIGHT]) else 0) - \
                           (1 if (keys[pygame.K_a] or keys[pygame.K_LEFT]) else 0)
                    up = bool(keys[pygame.K_w] or keys[pygame.K_UP])
                    down = bool(keys[pygame.K_s] or keys[pygame.K_DOWN])
                    game.update(dt, move, jump_queued, up, down)
                if game.result is not None and game.result_timer <= 0.0:
                    state = game.result
                    codex_open = False
            else:
                cam.set_rune_mode(False)

            renderer.render(state, game, t, cam_status, cam_frame, codex_open)
            pygame.display.flip()
    finally:
        cam.stop()
        if cam.is_alive():
            cam.join(timeout=2.0)
        pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
