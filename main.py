"""Gesture Mage - camera-gesture side-scrolling arena demo (entry point)."""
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

WINDOW_W, WINDOW_H = 1280, 720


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
                        help="disable camera gestures (use keys 1/2/3 to cast)")
    parser.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    parser.add_argument("--mute", action="store_true", help="mute audio")
    args = parser.parse_args()

    pygame.mixer.pre_init(44100, -16, 1, 512)
    pygame.init()
    pygame.display.set_caption("Gesture Mage · Camera Gesture Arena Demo")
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
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    k = ev.key
                    if k == pygame.K_ESCAPE:
                        running = False
                    elif prev_state == "menu":
                        if k in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                            start = True
                    elif prev_state == "playing":
                        if k in (pygame.K_w, pygame.K_SPACE, pygame.K_UP):
                            jump_queued = True
                        elif k == pygame.K_1:
                            game.try_cast("fireball")
                        elif k == pygame.K_2:
                            game.try_cast("lightning")
                        elif k == pygame.K_3:
                            game.try_cast("missile")
                    elif prev_state in ("win", "lose"):
                        if k in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE):
                            restart = True
            if not running:
                break
            if start or restart:
                game = Game(audio)
                state = "playing"

            cam_status, cam_frame = cam.snapshot()
            cam_events = cam.drain_events()
            if state == "playing":
                game.armed = bool(cam_status.get("armed"))
                for kind, val in cam_events:
                    if kind == "arm":
                        audio.play("arm", 0.5)
                    elif kind == "cast":
                        game.try_cast(val)
                keys = pygame.key.get_pressed()
                move = (1 if (keys[pygame.K_d] or keys[pygame.K_RIGHT]) else 0) - \
                       (1 if (keys[pygame.K_a] or keys[pygame.K_LEFT]) else 0)
                crouch = bool(keys[pygame.K_s] or keys[pygame.K_DOWN])
                game.update(dt, move, jump_queued, crouch)
                if game.result is not None and game.result_timer <= 0.0:
                    state = game.result

            renderer.render(state, game, t, cam_status, cam_frame)
            pygame.display.flip()
    finally:
        cam.stop()
        if cam.is_alive():
            cam.join(timeout=2.0)
        pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
