"""Los 3 minijuegos mioeléctricos de NeuroSpiker Games: Dino, Flappy Bird y Car Steering."""

from __future__ import annotations

import math
import random
import time
from datetime import datetime
from typing import Any, Dict

import numpy as np
import pygame

from .emg import OUTPUT_DIR, HumanSpikerBoxStream
from .ui import THEME, Button, draw_emg_scope


def _build_stream(cfg: Dict[str, Any], env_window_ms: float, sim_mode: str = "burst") -> HumanSpikerBoxStream:
    return HumanSpikerBoxStream(
        port=cfg["port"],
        baudrate=cfg.get("baudrate", 230400),
        sample_rate=cfg.get("sample_rate", 5000),
        num_channels=cfg.get("num_channels", 1),
        channel_index=cfg.get("channel_index", 0),
        resolution_bits=cfg.get("resolution_bits", 14),
        simulate=cfg["simulate"],
        sim_mode=sim_mode,
        notch_freq=cfg.get("notch_freq", 60.0),
        env_window_ms=env_window_ms,
    )


# =====================================================================
# 1. EMG DINO RUNNER
# =====================================================================

def _dibujar_dino(surface, x, y, leg_phase, dead, color, bg_color):
    pygame.draw.rect(surface, color, (x + 8, y + 16, 22, 20))
    pygame.draw.rect(surface, color, (x + 4, y + 20, 8, 12))
    pygame.draw.rect(surface, color, (x, y + 18, 6, 8))
    pygame.draw.rect(surface, color, (x - 4, y + 14, 5, 6))
    pygame.draw.rect(surface, color, (x + 18, y, 22, 16))
    pygame.draw.rect(surface, color, (x + 24, y + 13, 12, 4))
    pygame.draw.rect(surface, color, (x + 28, y + 22, 7, 4))
    pygame.draw.rect(surface, color, (x + 33, y + 24, 3, 4))
    if dead:
        pygame.draw.rect(surface, bg_color, (x + 23, y + 3, 6, 6))
        pygame.draw.line(surface, color, (x + 23, y + 3), (x + 28, y + 8), 2)
        pygame.draw.line(surface, color, (x + 28, y + 3), (x + 23, y + 8), 2)
    else:
        pygame.draw.rect(surface, bg_color, (x + 24, y + 4, 4, 4))
    if leg_phase == 0:
        pygame.draw.rect(surface, color, (x + 11, y + 36, 5, 10))
        pygame.draw.rect(surface, color, (x + 11, y + 43, 8, 3))
        pygame.draw.rect(surface, color, (x + 21, y + 36, 5, 6))
    else:
        pygame.draw.rect(surface, color, (x + 11, y + 36, 5, 6))
        pygame.draw.rect(surface, color, (x + 21, y + 36, 5, 10))
        pygame.draw.rect(surface, color, (x + 21, y + 43, 8, 3))


def _dibujar_cactus(surface, rect, kind, color):
    x, y, w, h = rect
    if kind == "cluster":
        pygame.draw.rect(surface, color, (x + 4, y + 6, 10, h - 6))
        pygame.draw.rect(surface, color, (x, y + 14, 5, 10))
        pygame.draw.rect(surface, color, (x + 22, y, 11, h))
        pygame.draw.rect(surface, color, (x + 31, y + 10, 6, 12))
        pygame.draw.rect(surface, color, (x + 16, y + 18, 6, 8))
    else:
        cx = x + w // 2 - 5
        pygame.draw.rect(surface, color, (cx, y, 10, h))
        pygame.draw.rect(surface, color, (x, y + int(h * 0.30), 6, int(h * 0.32)))
        pygame.draw.rect(surface, color, (x, y + int(h * 0.55), cx - x + 2, 5))
        pygame.draw.rect(surface, color, (x + w - 6, y + int(h * 0.22), 6, int(h * 0.32)))
        pygame.draw.rect(surface, color, (cx + 8, y + int(h * 0.47), (x + w) - (cx + 8), 5))


def _dibujar_ptero(surface, rect, wing_up, color):
    x, y, w, h = rect
    pygame.draw.rect(surface, color, (x + 10, y + 10, 20, 8))
    pygame.draw.polygon(surface, color, [(x, y + 13), (x + 12, y + 8), (x + 12, y + 16)])
    pygame.draw.rect(surface, color, (x + 28, y + 12, 8, 4))
    if wing_up:
        pygame.draw.polygon(surface, color, [(x + 14, y + 10), (x + 24, y - 4), (x + 28, y + 10)])
    else:
        pygame.draw.polygon(surface, color, [(x + 14, y + 18), (x + 22, y + 30), (x + 28, y + 18)])


def run_dino_game(screen, clock, fonts, cfg: Dict[str, Any], cal: Dict[str, float]) -> Dict[str, Any]:
    WIDTH, HEIGHT = screen.get_size()
    WORLD_H = HEIGHT - 160
    GROUND_Y = WORLD_H - 58

    threshold = float(cal.get("threshold", 95.0))
    release_ratio = float(cal.get("release_ratio", 0.55))
    stream = _build_stream(cfg, env_window_ms=60.0, sim_mode="burst")
    if cfg["simulate"]:
        stream.set_sim_auto_bursts(False)

    btn_back = Button(pygame.Rect(16, 12, 118, 32), "← Hub (ESC)", variant="ghost")
    csv_path = None
    high_score = 0
    total_emg_jumps = 0
    quit_app = False

    try:
        stream.start()
        if cfg.get("record_csv", True):
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            csv_path = stream.start_recording(OUTPUT_DIR / f"partida_dino_{ts}.csv", downsample=5)

        DINO_X = 110
        DINO_W, DINO_H = 40, 46
        GRAVITY = 2300.0
        JUMP_VEL = -760.0

        def reset_game():
            return {
                "dino_y": float(GROUND_Y - DINO_H),
                "dino_vy": 0.0,
                "on_ground": True,
                "obstacles": [],
                "spawn_timer": 1.1,
                "speed": 370.0,
                "score": 0.0,
                "game_over": False,
                "game_over_time": 0.0,
                "ground_scroll": 0.0,
                "clouds": [[random.randint(120, WIDTH), random.randint(55, 165)] for _ in range(5)],
                "anim_t": 0.0,
                "jump_flash": 0.0,
            }

        st = reset_game()
        emg_armed = True
        emg_cooldown = 0.0
        env_history = np.zeros(260, dtype=np.float32)
        running = True

        while running:
            dt = min(clock.tick(60) / 1000.0, 0.05)
            mouse_pos = pygame.mouse.get_pos()
            emg_cooldown = max(0.0, emg_cooldown - dt)
            st["jump_flash"] = max(0.0, st["jump_flash"] - dt)

            env_val = stream.current_envelope
            env_history = np.roll(env_history, -1)
            env_history[-1] = env_val
            release_thr = threshold * release_ratio

            manual_jump = False
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    quit_app = True
                    running = False
                elif btn_back.is_clicked(event):
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_UP:
                        threshold = max(5.0, threshold * 1.05)
                    elif event.key == pygame.K_DOWN:
                        threshold = max(5.0, threshold * 0.95)
                    elif event.key == pygame.K_r:
                        st = reset_game()
                        stream.mark_event("RESTART")
                    elif event.key == pygame.K_SPACE:
                        if cfg["simulate"]:
                            stream.inject_simulated_burst(0.24)
                        manual_jump = True

            emg_triggered = False
            if not emg_armed and env_val < release_thr:
                emg_armed = True
            elif emg_armed and env_val >= threshold and emg_cooldown <= 0.0:
                emg_triggered = True
                emg_armed = False
                emg_cooldown = 0.22

            if st["game_over"]:
                if manual_jump or (emg_triggered and (time.perf_counter() - st["game_over_time"]) > 1.0):
                    st = reset_game()
                    stream.mark_event("RESTART_EMG" if emg_triggered else "RESTART_KEY")
            else:
                if (emg_triggered or manual_jump) and st["on_ground"]:
                    st["dino_vy"] = JUMP_VEL
                    st["on_ground"] = False
                    st["jump_flash"] = 0.25
                    if emg_triggered:
                        total_emg_jumps += 1
                        stream.mark_event("JUMP_EMG")
                    else:
                        stream.mark_event("JUMP_KEY")

                st["dino_vy"] += GRAVITY * dt
                st["dino_y"] += st["dino_vy"] * dt
                if st["dino_y"] >= GROUND_Y - DINO_H:
                    st["dino_y"] = float(GROUND_Y - DINO_H)
                    st["dino_vy"] = 0.0
                    st["on_ground"] = True

                st["score"] += dt * 12.0
                score_int = int(st["score"])
                high_score = max(high_score, score_int)
                st["speed"] = min(760.0, 370.0 + score_int * 0.42)
                st["ground_scroll"] = (st["ground_scroll"] + st["speed"] * dt) % 40
                st["anim_t"] += dt

                for c in st["clouds"]:
                    c[0] -= st["speed"] * 0.18 * dt
                    if c[0] < -60:
                        c[0] = WIDTH + random.randint(20, 140)
                        c[1] = random.randint(55, 165)

                st["spawn_timer"] -= dt
                if st["spawn_timer"] <= 0.0:
                    if score_int > 250 and random.random() < 0.25:
                        ptero_y = random.choice([GROUND_Y - 40, GROUND_Y - 68])
                        st["obstacles"].append({"type": "ptero", "rect": pygame.Rect(WIDTH + 20, ptero_y, 38, 26)})
                    else:
                        choice = random.choice(["small", "tall", "cluster"])
                        w, h = (24, 38) if choice == "small" else ((26, 52) if choice == "tall" else (38, 44))
                        st["obstacles"].append({"type": choice, "rect": pygame.Rect(WIDTH + 20, GROUND_Y - h, w, h)})
                    min_gap = max(0.75, 1.35 - score_int * 0.0005)
                    st["spawn_timer"] = random.uniform(min_gap, min_gap + 0.85)

                dino_hitbox = pygame.Rect(DINO_X + 8, int(st["dino_y"]) + 6, DINO_W - 14, DINO_H - 10)
                alive_obs = []
                for obs in st["obstacles"]:
                    obs["rect"].x -= int(st["speed"] * dt)
                    if obs["rect"].right > -20:
                        alive_obs.append(obs)
                        if dino_hitbox.colliderect(obs["rect"].inflate(-6, -6)):
                            st["game_over"] = True
                            st["game_over_time"] = time.perf_counter()
                            stream.mark_event("GAME_OVER")
                st["obstacles"] = alive_obs

            # Render mundo
            night = (int(st["score"]) // 500) % 2 == 1
            bg_col = (28, 32, 40) if night else (244, 246, 250)
            fg_col = (226, 232, 240) if night else (62, 66, 74)
            accent_col = (72, 199, 142) if st["jump_flash"] > 0 else (230, 57, 70)

            pygame.draw.rect(screen, bg_col, (0, 0, WIDTH, WORLD_H))
            cloud_col = (55, 62, 76) if night else (214, 220, 228)
            for cx, cy in st["clouds"]:
                pygame.draw.rect(screen, cloud_col, (int(cx), int(cy), 52, 14), border_radius=7)
                pygame.draw.rect(screen, cloud_col, (int(cx) + 12, int(cy) - 8, 28, 12), border_radius=6)

            pygame.draw.line(screen, fg_col, (0, GROUND_Y), (WIDTH, GROUND_Y), 2)
            for gx in range(-40, WIDTH + 40, 40):
                px = int(gx - st["ground_scroll"])
                pygame.draw.line(screen, fg_col, (px, GROUND_Y + 9), (px + 10, GROUND_Y + 9), 1)
                pygame.draw.line(screen, fg_col, (px + 22, GROUND_Y + 16), (px + 26, GROUND_Y + 16), 1)

            wing_up = int(st["anim_t"] * 7) % 2 == 0
            for obs in st["obstacles"]:
                if obs["type"] == "ptero":
                    _dibujar_ptero(screen, obs["rect"], wing_up, fg_col)
                else:
                    _dibujar_cactus(screen, obs["rect"], obs["type"], fg_col)

            leg_phase = 0 if not st["on_ground"] else (int(st["anim_t"] * 12) % 2)
            _dibujar_dino(screen, DINO_X, int(st["dino_y"]), leg_phase, st["game_over"], fg_col, bg_col)

            btn_back.draw(screen, fonts["small_b"], mouse_pos)
            score_txt = fonts["mono_b"].render(
                f"HI {high_score:05d}   {int(st['score']):05d}   |   SALTOS EMG: {total_emg_jumps}", True, fg_col
            )
            screen.blit(score_txt, (WIDTH - score_txt.get_width() - 20, 16))

            if st["game_over"]:
                over1 = fonts["mono_lg"].render("GAME OVER", True, (230, 57, 70))
                over2 = fonts["body"].render("Flexiona el músculo o presiona ESPACIO / R para reiniciar", True, fg_col)
                screen.blit(over1, (WIDTH // 2 - over1.get_width() // 2, WORLD_H // 2 - 42))
                screen.blit(over2, (WIDTH // 2 - over2.get_width() // 2, WORLD_H // 2 + 2))

            # Panel EMG inferior
            pygame.draw.rect(screen, THEME["surface"], (0, WORLD_H, WIDTH, HEIGHT - WORLD_H))
            pygame.draw.line(screen, THEME["border"], (0, WORLD_H), (WIDTH, WORLD_H), 2)

            scope_w = int(WIDTH * 0.62)
            right_x = 24 + scope_w + 26
            scope_rect = pygame.Rect(24, WORLD_H + 36, scope_w, 108)
            y_max = max(threshold * 2.2, float(np.max(env_history)) * 1.15, 25.0)
            draw_emg_scope(
                screen,
                scope_rect,
                env_history,
                y_max,
                hlines=[(threshold, THEME["danger"], False), (release_thr, THEME["success"], True)],
            )
            lbl_scope = fonts["mono"].render(
                f"Envolvente EMG: {env_val:6.1f}  |  Umbral salto (↑/↓): {threshold:6.1f}  |  Rearme: {release_thr:5.1f}",
                True,
                THEME["text"],
            )
            screen.blit(lbl_scope, (26, WORLD_H + 10))

            bar_rect = pygame.Rect(right_x, WORLD_H + 52, WIDTH - right_x - 24, 26)
            pygame.draw.rect(screen, (36, 43, 56), bar_rect, border_radius=6)
            fill_w = int(min(env_val / y_max, 1.0) * bar_rect.width)
            bar_col = THEME["success"] if env_val >= threshold else THEME["primary"]
            if fill_w > 0:
                pygame.draw.rect(screen, bar_col, (bar_rect.x, bar_rect.y, fill_w, bar_rect.height), border_radius=6)
            thr_x = bar_rect.x + int(min(threshold / y_max, 1.0) * bar_rect.width)
            pygame.draw.line(screen, THEME["danger"], (thr_x, bar_rect.y - 4), (thr_x, bar_rect.bottom + 4), 3)

            estado = "¡SALTO EMG!" if st["jump_flash"] > 0 else ("LISTO" if emg_armed else "RELAJA PARA REARMAR")
            lbl_bar = fonts["mono_b"].render(f"Estado: {estado}", True, accent_col if st["jump_flash"] > 0 else THEME["text"])
            screen.blit(lbl_bar, (right_x, WORLD_H + 16))
            screen.blit(fonts["small"].render("↑/↓: Umbral  |  ESPACIO: Salto", True, THEME["muted"]), (right_x, WORLD_H + 94))
            screen.blit(fonts["small"].render("R: Reiniciar |  ESC: Volver al Hub", True, THEME["muted"]), (right_x, WORLD_H + 116))

            pygame.display.flip()
    finally:
        stream.stop()

    cal["threshold"] = threshold
    return {
        "game_id": "dino",
        "title": "EMG Dino Runner",
        "high_score": high_score,
        "extra_label": f"Saltos por EMG: {total_emg_jumps}  |  Umbral final: {threshold:.1f}",
        "csv_path": csv_path,
        "quit_app": quit_app,
    }


# =====================================================================
# 2. EMG FLAPPY BIRD
# =====================================================================

def _dibujar_pajaro(surface, cx, cy, vy, wing_phase, dead):
    bird_surf = pygame.Surface((46, 36), pygame.SRCALPHA)
    body_col = (248, 200, 56) if not dead else (210, 140, 110)
    belly_col = (255, 238, 168)
    wing_col = (255, 250, 224)
    outline_col = (44, 34, 24)
    beak_col = (242, 100, 48)

    pygame.draw.ellipse(bird_surf, outline_col, (6, 4, 30, 26))
    pygame.draw.ellipse(bird_surf, body_col, (8, 6, 26, 22))
    pygame.draw.ellipse(bird_surf, belly_col, (12, 16, 18, 10))
    pygame.draw.polygon(bird_surf, outline_col, [(32, 13), (45, 18), (32, 24)])
    pygame.draw.polygon(bird_surf, beak_col, [(33, 15), (42, 18), (33, 22)])
    pygame.draw.circle(bird_surf, outline_col, (28, 12), 6)
    pygame.draw.circle(bird_surf, (255, 255, 255), (28, 12), 4)
    if dead:
        pygame.draw.line(bird_surf, outline_col, (25, 9), (31, 15), 2)
        pygame.draw.line(bird_surf, outline_col, (31, 9), (25, 15), 2)
    else:
        pygame.draw.circle(bird_surf, outline_col, (30, 12), 2)

    wing_y = 14 if wing_phase == 0 else (18 if wing_phase == 1 else 10)
    pygame.draw.ellipse(bird_surf, outline_col, (10, wing_y, 16, 10))
    pygame.draw.ellipse(bird_surf, wing_col, (12, wing_y + 2, 12, 6))

    angle = max(-32.0, min(28.0, -vy * 0.085))
    rotated = pygame.transform.rotate(bird_surf, angle)
    rect = rotated.get_rect(center=(int(cx), int(cy)))
    surface.blit(rotated, rect.topleft)


def _dibujar_tuberia(surface, x, gap_y, gap_h, pipe_w, ground_y):
    pipe_col = (74, 186, 68)
    pipe_hi = (128, 224, 106)
    pipe_sh = (46, 134, 48)
    outline = (30, 54, 28)
    cap_h = 24
    cap_extra = 5

    top_h = max(0, int(gap_y - gap_h / 2))
    bot_y = int(gap_y + gap_h / 2)
    bot_h = max(0, ground_y - bot_y)

    if top_h > 0:
        body = pygame.Rect(int(x), 0, pipe_w, top_h)
        pygame.draw.rect(surface, pipe_col, body)
        pygame.draw.rect(surface, pipe_hi, (body.x + 6, 0, 8, top_h))
        pygame.draw.rect(surface, pipe_sh, (body.right - 10, 0, 8, top_h))
        pygame.draw.rect(surface, outline, body, 2)
        cap = pygame.Rect(int(x) - cap_extra, max(0, top_h - cap_h), pipe_w + 2 * cap_extra, cap_h)
        pygame.draw.rect(surface, pipe_col, cap)
        pygame.draw.rect(surface, pipe_hi, (cap.x + 6, cap.y + 2, 8, cap.height - 4))
        pygame.draw.rect(surface, pipe_sh, (cap.right - 10, cap.y + 2, 8, cap.height - 4))
        pygame.draw.rect(surface, outline, cap, 2)

    if bot_h > 0:
        body = pygame.Rect(int(x), bot_y, pipe_w, bot_h)
        pygame.draw.rect(surface, pipe_col, body)
        pygame.draw.rect(surface, pipe_hi, (body.x + 6, bot_y, 8, bot_h))
        pygame.draw.rect(surface, pipe_sh, (body.right - 10, bot_y, 8, bot_h))
        pygame.draw.rect(surface, outline, body, 2)
        cap = pygame.Rect(int(x) - cap_extra, bot_y, pipe_w + 2 * cap_extra, min(cap_h, bot_h))
        pygame.draw.rect(surface, pipe_col, cap)
        pygame.draw.rect(surface, pipe_hi, (cap.x + 6, cap.y + 2, 8, max(0, cap.height - 4)))
        pygame.draw.rect(surface, pipe_sh, (cap.right - 10, cap.y + 2, 8, max(0, cap.height - 4)))
        pygame.draw.rect(surface, outline, cap, 2)


def run_flappy_game(screen, clock, fonts, cfg: Dict[str, Any], cal: Dict[str, float]) -> Dict[str, Any]:
    WIDTH, HEIGHT = screen.get_size()
    WORLD_H = HEIGHT - 160
    GROUND_Y = WORLD_H - 36

    threshold = float(cal.get("threshold", 95.0))
    release_ratio = float(cal.get("release_ratio", 0.55))
    stream = _build_stream(cfg, env_window_ms=50.0, sim_mode="burst")
    if cfg["simulate"]:
        stream.set_sim_auto_bursts(False)

    btn_back = Button(pygame.Rect(16, 12, 118, 32), "← Hub (ESC)", variant="ghost")
    csv_path = None
    high_score = 0
    total_emg_flaps = 0
    quit_app = False

    try:
        stream.start()
        if cfg.get("record_csv", True):
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            csv_path = stream.start_recording(OUTPUT_DIR / f"partida_flappy_{ts}.csv", downsample=5)

        BIRD_X = 230
        BIRD_RADIUS = 12
        GRAVITY = 920.0
        FLAP_VEL = -315.0
        MAX_FALL_SPEED = 420.0
        PIPE_W = 64

        def crear_tuberia(x_pos, score_actual):
            gap_h = max(112, 146 - score_actual * 1.2)
            margin_top = 56 + gap_h / 2
            margin_bot = GROUND_Y - 52 - gap_h / 2
            gap_y = random.uniform(margin_top, margin_bot)
            return {"x": float(x_pos), "gap_y": float(gap_y), "gap_h": float(gap_h), "passed": False}

        def reset_game():
            return {
                "bird_y": float(GROUND_Y * 0.48),
                "bird_vy": 0.0,
                "pipes": [],
                "speed": 190.0,
                "score": 0,
                "started": False,
                "game_over": False,
                "game_over_time": 0.0,
                "ground_scroll": 0.0,
                "clouds": [[random.randint(60, WIDTH), random.randint(36, 140), random.randint(44, 72)] for _ in range(5)],
                "anim_t": 0.0,
                "flap_flash": 0.0,
            }

        st = reset_game()
        emg_armed = True
        emg_cooldown = 0.0
        env_history = np.zeros(260, dtype=np.float32)
        running = True

        while running:
            dt = min(clock.tick(60) / 1000.0, 0.05)
            mouse_pos = pygame.mouse.get_pos()
            emg_cooldown = max(0.0, emg_cooldown - dt)
            st["flap_flash"] = max(0.0, st["flap_flash"] - dt)
            st["anim_t"] += dt

            env_val = stream.current_envelope
            env_history = np.roll(env_history, -1)
            env_history[-1] = env_val
            release_thr = threshold * release_ratio

            manual_flap = False
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    quit_app = True
                    running = False
                elif btn_back.is_clicked(event):
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_UP:
                        threshold = max(5.0, threshold * 1.05)
                    elif event.key == pygame.K_DOWN:
                        threshold = max(5.0, threshold * 0.95)
                    elif event.key == pygame.K_r:
                        st = reset_game()
                        stream.mark_event("RESTART")
                    elif event.key == pygame.K_SPACE:
                        if cfg["simulate"]:
                            stream.inject_simulated_burst(0.18)
                        manual_flap = True

            emg_triggered = False
            if not emg_armed and env_val < release_thr:
                emg_armed = True
            elif emg_armed and env_val >= threshold and emg_cooldown <= 0.0:
                emg_triggered = True
                emg_armed = False
                emg_cooldown = 0.14

            flap_now = emg_triggered or manual_flap

            if st["game_over"]:
                if manual_flap or (emg_triggered and (time.perf_counter() - st["game_over_time"]) > 1.0):
                    st = reset_game()
                    stream.mark_event("RESTART_EMG" if emg_triggered else "RESTART_KEY")
            elif not st["started"]:
                st["bird_y"] = GROUND_Y * 0.48 + math.sin(st["anim_t"] * 4.5) * 9.0
                st["ground_scroll"] = (st["ground_scroll"] + st["speed"] * 0.6 * dt) % 36
                if flap_now:
                    st["started"] = True
                    st["bird_vy"] = FLAP_VEL
                    st["flap_flash"] = 0.22
                    st["pipes"] = [crear_tuberia(WIDTH + 100, 0)]
                    if emg_triggered:
                        total_emg_flaps += 1
                        stream.mark_event("FLAP_EMG")
                    else:
                        stream.mark_event("FLAP_KEY")
            else:
                if flap_now:
                    st["bird_vy"] = FLAP_VEL
                    st["flap_flash"] = 0.22
                    if emg_triggered:
                        total_emg_flaps += 1
                        stream.mark_event("FLAP_EMG")
                    else:
                        stream.mark_event("FLAP_KEY")

                st["bird_vy"] = min(MAX_FALL_SPEED, st["bird_vy"] + GRAVITY * dt)
                st["bird_y"] += st["bird_vy"] * dt
                if st["bird_y"] < BIRD_RADIUS + 2:
                    st["bird_y"] = float(BIRD_RADIUS + 2)
                    st["bird_vy"] = max(0.0, st["bird_vy"])

                st["speed"] = min(280.0, 190.0 + st["score"] * 2.5)
                st["ground_scroll"] = (st["ground_scroll"] + st["speed"] * dt) % 36

                for c in st["clouds"]:
                    c[0] -= st["speed"] * 0.22 * dt
                    if c[0] < -90:
                        c[0] = WIDTH + random.randint(20, 140)
                        c[1] = random.randint(36, 140)

                pipe_spacing = max(260.0, 315.0 - st["score"] * 1.2)
                if not st["pipes"] or (WIDTH - st["pipes"][-1]["x"]) >= pipe_spacing:
                    st["pipes"].append(crear_tuberia(WIDTH + 40, st["score"]))

                bird_hit = pygame.Rect(
                    int(BIRD_X - BIRD_RADIUS + 2),
                    int(st["bird_y"] - BIRD_RADIUS + 2),
                    (BIRD_RADIUS - 2) * 2,
                    (BIRD_RADIUS - 2) * 2,
                )
                alive_pipes = []
                for p in st["pipes"]:
                    p["x"] -= st["speed"] * dt
                    if not p["passed"] and (p["x"] + PIPE_W) < BIRD_X:
                        p["passed"] = True
                        st["score"] += 1
                        high_score = max(high_score, st["score"])
                        stream.mark_event("SCORE")
                    if p["x"] + PIPE_W > -30:
                        alive_pipes.append(p)
                        top_rect = pygame.Rect(int(p["x"]), 0, PIPE_W, int(p["gap_y"] - p["gap_h"] / 2))
                        bot_y = int(p["gap_y"] + p["gap_h"] / 2)
                        bot_rect = pygame.Rect(int(p["x"]), bot_y, PIPE_W, GROUND_Y - bot_y)
                        if bird_hit.colliderect(top_rect) or bird_hit.colliderect(bot_rect):
                            st["game_over"] = True
                            st["game_over_time"] = time.perf_counter()
                            stream.mark_event("GAME_OVER")
                st["pipes"] = alive_pipes

                if st["bird_y"] + BIRD_RADIUS >= GROUND_Y:
                    st["bird_y"] = float(GROUND_Y - BIRD_RADIUS)
                    st["game_over"] = True
                    st["game_over_time"] = time.perf_counter()
                    stream.mark_event("GAME_OVER")

            # Render mundo (transición gradual y continua: Día -> Atardecer -> Noche -> Día)
            SKY_KEYFRAMES = (
                ((118, 198, 232), (242, 248, 255), (104, 178, 134), (24, 36, 48)),   # Día
                ((232, 148, 102), (252, 212, 178), (138, 104, 96), (44, 28, 26)),    # Atardecer
                ((26, 36, 58), (58, 72, 98), (38, 56, 74), (228, 236, 246)),         # Noche
            )
            target_cycle = st["score"] / 10.0
            st["sky_cycle"] = st.get("sky_cycle", 0.0)
            st["sky_cycle"] += (target_cycle - st["sky_cycle"]) * (1.0 - math.exp(-dt * 1.6))

            c_mod = st["sky_cycle"] % 3.0
            i0 = int(c_mod) % 3
            i1 = (i0 + 1) % 3
            frac = c_mod - int(c_mod)
            # Curva smoothstep para suavizar la entrada y salida de cada fase
            blend = frac * frac * (3.0 - 2.0 * frac)

            def _lerp_rgb(a, b, f):
                return (
                    int(round(a[0] + (b[0] - a[0]) * f)),
                    int(round(a[1] + (b[1] - a[1]) * f)),
                    int(round(a[2] + (b[2] - a[2]) * f)),
                )

            p0, p1 = SKY_KEYFRAMES[i0], SKY_KEYFRAMES[i1]
            sky_col = _lerp_rgb(p0[0], p1[0], blend)
            cloud_col = _lerp_rgb(p0[1], p1[1], blend)
            hill_col = _lerp_rgb(p0[2], p1[2], blend)
            hud_col = _lerp_rgb(p0[3], p1[3], blend)
            accent_col = (72, 199, 142) if st["flap_flash"] > 0 else (230, 57, 70)

            pygame.draw.rect(screen, sky_col, (0, 0, WIDTH, WORLD_H))
            for cx, cy, cw in st["clouds"]:
                pygame.draw.rect(screen, cloud_col, (int(cx), int(cy), cw, 16), border_radius=8)
                pygame.draw.rect(screen, cloud_col, (int(cx) + cw // 5, int(cy) - 8, cw // 2, 12), border_radius=6)
            for hx in range(-40, WIDTH + 120, 150):
                pygame.draw.ellipse(screen, hill_col, (hx, GROUND_Y - 52, 180, 100))
            for p in st["pipes"]:
                _dibujar_tuberia(screen, p["x"], p["gap_y"], p["gap_h"], PIPE_W, GROUND_Y)

            pygame.draw.rect(screen, (218, 206, 148), (0, GROUND_Y, WIDTH, WORLD_H - GROUND_Y))
            pygame.draw.rect(screen, (112, 194, 72), (0, GROUND_Y, WIDTH, 11))
            pygame.draw.line(screen, (52, 92, 42), (0, GROUND_Y), (WIDTH, GROUND_Y), 2)
            for gx in range(-36, WIDTH + 36, 36):
                px = int(gx - st["ground_scroll"])
                pygame.draw.polygon(
                    screen, (86, 164, 58),
                    [(px, GROUND_Y + 2), (px + 14, GROUND_Y + 2), (px + 6, GROUND_Y + 11), (px - 8, GROUND_Y + 11)],
                )

            wing_phase = 2 if st["flap_flash"] > 0.08 else (int(st["anim_t"] * 9) % 2)
            _dibujar_pajaro(screen, BIRD_X, st["bird_y"], st["bird_vy"], wing_phase, st["game_over"])

            btn_back.draw(screen, fonts["small_b"], mouse_pos)
            score_shadow = fonts["mono_xl"].render(str(st["score"]), True, (20, 24, 30))
            score_main = fonts["mono_xl"].render(str(st["score"]), True, (255, 255, 255))
            screen.blit(score_shadow, (WIDTH // 2 - score_main.get_width() // 2 + 2, 16))
            screen.blit(score_main, (WIDTH // 2 - score_main.get_width() // 2, 14))
            hi_txt = fonts["mono_b"].render(f"HI {high_score:03d}  |  PULSOS EMG: {total_emg_flaps}", True, hud_col)
            screen.blit(hi_txt, (WIDTH - hi_txt.get_width() - 20, 16))

            if not st["started"] and not st["game_over"]:
                msg1 = fonts["h1"].render("¡LISTO PARA VOLAR!", True, hud_col)
                msg2 = fonts["body"].render("Haz un pulso muscular (o presiona ESPACIO) para dar el primer saltito", True, hud_col)
                screen.blit(msg1, (WIDTH // 2 - msg1.get_width() // 2, 120))
                screen.blit(msg2, (WIDTH // 2 - msg2.get_width() // 2, 158))

            if st["game_over"]:
                over1 = fonts["mono_lg"].render("GAME OVER", True, (230, 57, 70))
                over2 = fonts["body"].render("Haz un pulso muscular o presiona ESPACIO / R para reiniciar", True, hud_col)
                screen.blit(over1, (WIDTH // 2 - over1.get_width() // 2, WORLD_H // 2 - 42))
                screen.blit(over2, (WIDTH // 2 - over2.get_width() // 2, WORLD_H // 2 + 2))

            # Panel EMG inferior
            pygame.draw.rect(screen, THEME["surface"], (0, WORLD_H, WIDTH, HEIGHT - WORLD_H))
            pygame.draw.line(screen, THEME["border"], (0, WORLD_H), (WIDTH, WORLD_H), 2)

            scope_w = int(WIDTH * 0.62)
            right_x = 24 + scope_w + 26
            scope_rect = pygame.Rect(24, WORLD_H + 36, scope_w, 108)
            y_max = max(threshold * 2.2, float(np.max(env_history)) * 1.15, 25.0)
            draw_emg_scope(
                screen,
                scope_rect,
                env_history,
                y_max,
                hlines=[(threshold, THEME["danger"], False), (release_thr, THEME["success"], True)],
            )
            lbl_scope = fonts["mono"].render(
                f"Envolvente EMG: {env_val:6.1f}  |  Umbral saltito (↑/↓): {threshold:6.1f}  |  Rearme: {release_thr:5.1f}",
                True,
                THEME["text"],
            )
            screen.blit(lbl_scope, (26, WORLD_H + 10))

            bar_rect = pygame.Rect(right_x, WORLD_H + 52, WIDTH - right_x - 24, 26)
            pygame.draw.rect(screen, (36, 43, 56), bar_rect, border_radius=6)
            fill_w = int(min(env_val / y_max, 1.0) * bar_rect.width)
            bar_col = THEME["success"] if env_val >= threshold else THEME["primary"]
            if fill_w > 0:
                pygame.draw.rect(screen, bar_col, (bar_rect.x, bar_rect.y, fill_w, bar_rect.height), border_radius=6)
            thr_x = bar_rect.x + int(min(threshold / y_max, 1.0) * bar_rect.width)
            pygame.draw.line(screen, THEME["danger"], (thr_x, bar_rect.y - 4), (thr_x, bar_rect.bottom + 4), 3)

            estado = "¡SALTITO EMG!" if st["flap_flash"] > 0 else ("LISTO" if emg_armed else "RELAJA PARA REARMAR")
            lbl_bar = fonts["mono_b"].render(f"Estado: {estado}", True, accent_col if st["flap_flash"] > 0 else THEME["text"])
            screen.blit(lbl_bar, (right_x, WORLD_H + 16))
            screen.blit(fonts["small"].render("↑/↓: Umbral  |  ESPACIO: Saltito", True, THEME["muted"]), (right_x, WORLD_H + 94))
            screen.blit(fonts["small"].render("R: Reiniciar |  ESC: Volver al Hub", True, THEME["muted"]), (right_x, WORLD_H + 116))

            pygame.display.flip()
    finally:
        stream.stop()

    cal["threshold"] = threshold
    return {
        "game_id": "flappy",
        "title": "EMG Flappy Bird",
        "high_score": high_score,
        "extra_label": f"Saltitos por EMG: {total_emg_flaps}  |  Umbral final: {threshold:.1f}",
        "csv_path": csv_path,
        "quit_app": quit_app,
    }


# =====================================================================
# 3. EMG CAR STEERING (CONTROL CONTINUO)
# =====================================================================

def _dibujar_carro_jugador(surface, cx, cy, angle_deg, invuln_blink):
    if invuln_blink:
        return
    car = pygame.Surface((62, 34), pygame.SRCALPHA)
    pygame.draw.rect(car, (15, 18, 22, 90), (4, 5, 54, 26), border_radius=8)
    for wx, wy in ((10, 1), (40, 1), (10, 27), (40, 27)):
        pygame.draw.rect(car, (26, 28, 32), (wx, wy, 12, 6), border_radius=2)
    pygame.draw.rect(car, (220, 48, 56), (4, 4, 52, 26), border_radius=8)
    pygame.draw.rect(car, (165, 28, 38), (4, 4, 52, 26), 2, border_radius=8)
    pygame.draw.rect(car, (245, 247, 250), (8, 15, 44, 4))
    pygame.draw.polygon(car, (132, 206, 245), [(32, 7), (43, 9), (43, 25), (32, 27)])
    pygame.draw.polygon(car, (94, 152, 194), [(14, 9), (21, 8), (21, 26), (14, 25)])
    pygame.draw.rect(car, (238, 72, 78), (21, 9, 12, 16), border_radius=3)
    pygame.draw.rect(car, (255, 244, 164), (53, 7, 4, 6), border_radius=2)
    pygame.draw.rect(car, (255, 244, 164), (53, 21, 4, 6), border_radius=2)
    pygame.draw.rect(car, (255, 100, 80), (4, 7, 3, 6), border_radius=1)
    pygame.draw.rect(car, (255, 100, 80), (4, 21, 3, 6), border_radius=1)
    rotated = pygame.transform.rotate(car, angle_deg)
    rect = rotated.get_rect(center=(int(cx), int(cy)))
    surface.blit(rotated, rect.topleft)


def _dibujar_obstaculo_carro(surface, obs):
    r = obs["rect"]
    if obs["kind"] == "cone":
        cx, cy = r.centerx, r.centery
        pygame.draw.rect(surface, (235, 108, 36), (cx - 12, cy - 12, 24, 24), border_radius=4)
        pygame.draw.circle(surface, (255, 136, 48), (cx, cy), 10)
        pygame.draw.circle(surface, (245, 245, 245), (cx, cy), 6)
        pygame.draw.circle(surface, (235, 108, 36), (cx, cy), 3)
    else:
        col = obs["color"]
        for wx, wy in ((r.x + 8, r.y - 2), (r.right - 20, r.y - 2), (r.x + 8, r.bottom - 4), (r.right - 20, r.bottom - 4)):
            pygame.draw.rect(surface, (24, 26, 30), (wx, wy, 12, 6), border_radius=2)
        pygame.draw.rect(surface, col, r, border_radius=7)
        pygame.draw.rect(surface, (30, 34, 42), r, 2, border_radius=7)
        pygame.draw.rect(surface, (150, 200, 230), (r.right - 20, r.y + 4, 10, r.height - 8), border_radius=2)
        pygame.draw.rect(surface, (255, 80, 70), (r.x + 2, r.y + 4, 3, 6))
        pygame.draw.rect(surface, (255, 80, 70), (r.x + 2, r.bottom - 10, 3, 6))


def _dibujar_moneda(surface, cx, cy, anim_t):
    rad = int(10 * (1.0 + 0.12 * math.sin(anim_t * 6.0)))
    pygame.draw.circle(surface, (184, 134, 11), (int(cx), int(cy)), rad + 2)
    pygame.draw.circle(surface, (255, 214, 58), (int(cx), int(cy)), rad)
    pygame.draw.circle(surface, (255, 242, 166), (int(cx) - 2, int(cy) - 2), max(2, rad // 3))


def run_car_game(screen, clock, fonts, cfg: Dict[str, Any], cal: Dict[str, float]) -> Dict[str, Any]:
    WIDTH, HEIGHT = screen.get_size()
    WORLD_H = HEIGHT - 160
    ROAD_TOP = 72
    ROAD_BOTTOM = WORLD_H - 54
    ROAD_H = ROAD_BOTTOM - ROAD_TOP
    LANE_CENTERS = [ROAD_TOP + ROAD_H * f for f in (1 / 6, 3 / 6, 5 / 6)]

    rest_lvl = float(cal.get("rest_level", 35.0))
    max_lvl = max(float(cal.get("max_force", 180.0)), rest_lvl + 20.0)
    control_mode = str(cal.get("mode", "DIRECCION"))

    stream = _build_stream(cfg, env_window_ms=120.0, sim_mode="continuous")
    if cfg["simulate"]:
        stream.set_sim_auto_wave(False)
        stream.set_sim_force_level(0.0)

    btn_back = Button(pygame.Rect(16, 12, 118, 32), "← Hub (ESC)", variant="ghost")
    btn_mode = Button(pygame.Rect(146, 12, 178, 32), f"Modo: {control_mode} (M)", variant="secondary")

    csv_path = None
    high_score = 0
    total_coins = 0
    total_hits = 0
    quit_app = False

    try:
        stream.start()
        if cfg.get("record_csv", True):
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            csv_path = stream.start_recording(OUTPUT_DIR / f"partida_carro_{ts}.csv", downsample=5)

        CAR_X = 180
        CAR_HALF_H = 15
        MAX_STEER_VY = 240.0
        DEADZONE_HALF = 0.08

        def reset_game():
            return {
                "car_y": float(ROAD_TOP + ROAD_H * 0.5),
                "car_vy": 0.0,
                "car_angle": 0.0,
                "u_smooth": 0.5,
                "speed": 240.0,
                "distance_score": 0.0,
                "bonus_score": 0,
                "lives": 3,
                "invuln": 0.0,
                "obstacles": [],
                "coins": [],
                "obs_timer": 1.4,
                "coin_timer": 0.9,
                "road_scroll": 0.0,
                "anim_t": 0.0,
                "game_over": False,
                "sim_hold": 0.0,
            }

        st = reset_game()
        env_history = np.zeros(260, dtype=np.float32)
        running = True

        while running:
            dt = min(clock.tick(60) / 1000.0, 0.05)
            mouse_pos = pygame.mouse.get_pos()
            st["anim_t"] += dt
            st["invuln"] = max(0.0, st["invuln"] - dt)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    quit_app = True
                    running = False
                elif btn_back.is_clicked(event):
                    running = False
                elif btn_mode.is_clicked(event):
                    control_mode = "POSICION" if control_mode == "DIRECCION" else "DIRECCION"
                    btn_mode.label = f"Modo: {control_mode} (M)"
                    stream.mark_event(f"MODE_{control_mode}")
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_UP:
                        max_lvl = max(rest_lvl + 20.0, max_lvl * 1.05)
                    elif event.key == pygame.K_DOWN:
                        max_lvl = max(rest_lvl + 20.0, max_lvl * 0.95)
                    elif event.key == pygame.K_m:
                        control_mode = "POSICION" if control_mode == "DIRECCION" else "DIRECCION"
                        btn_mode.label = f"Modo: {control_mode} (M)"
                        stream.mark_event(f"MODE_{control_mode}")
                    elif event.key == pygame.K_r:
                        st = reset_game()
                        stream.mark_event("RESTART")
                    elif event.key == pygame.K_SPACE and st["game_over"]:
                        st = reset_game()
                        stream.mark_event("RESTART")

            if cfg["simulate"]:
                keys = pygame.key.get_pressed()
                if keys[pygame.K_SPACE]:
                    st["sim_hold"] = min(1.0, st["sim_hold"] + 1.8 * dt)
                else:
                    st["sim_hold"] = max(0.0, st["sim_hold"] - 1.8 * dt)
                stream.set_sim_force_level(st["sim_hold"])

            env_val = stream.current_envelope
            env_history = np.roll(env_history, -1)
            env_history[-1] = env_val

            span = max(10.0, max_lvl - rest_lvl)
            u_raw = max(0.0, min(1.0, (env_val - rest_lvl) / span))
            alpha_ctrl = 1.0 - math.exp(-dt / 0.08)
            st["u_smooth"] += alpha_ctrl * (u_raw - st["u_smooth"])
            u = st["u_smooth"]

            if not st["game_over"]:
                if control_mode == "DIRECCION":
                    centered = (u - 0.5) * 2.0
                    if abs(centered) < DEADZONE_HALF * 2.0:
                        steer_cmd = 0.0
                    else:
                        sign = 1.0 if centered > 0 else -1.0
                        mag = (abs(centered) - DEADZONE_HALF * 2.0) / (1.0 - DEADZONE_HALF * 2.0)
                        steer_cmd = sign * (mag ** 1.15)
                    target_vy = steer_cmd * MAX_STEER_VY
                    st["car_vy"] += (target_vy - st["car_vy"]) * min(1.0, dt * 10.0)
                    st["car_y"] += st["car_vy"] * dt
                else:
                    target_y = (ROAD_TOP + CAR_HALF_H + 6) + u * (ROAD_H - 2 * (CAR_HALF_H + 6))
                    prev_y = st["car_y"]
                    st["car_y"] += (target_y - st["car_y"]) * min(1.0, dt * 7.5)
                    st["car_vy"] = (st["car_y"] - prev_y) / max(dt, 1e-4)

                min_y = ROAD_TOP + CAR_HALF_H + 4
                max_y = ROAD_BOTTOM - CAR_HALF_H - 4
                if st["car_y"] < min_y:
                    st["car_y"] = float(min_y)
                    st["car_vy"] = max(0.0, st["car_vy"])
                elif st["car_y"] > max_y:
                    st["car_y"] = float(max_y)
                    st["car_vy"] = min(0.0, st["car_vy"])

                target_angle = max(-24.0, min(24.0, -st["car_vy"] * 0.11))
                st["car_angle"] += (target_angle - st["car_angle"]) * min(1.0, dt * 12.0)

                st["distance_score"] += dt * 6.0
                score_int = int(st["distance_score"]) + st["bonus_score"]
                high_score = max(high_score, score_int)
                st["speed"] = min(390.0, 240.0 + score_int * 0.18)
                st["road_scroll"] = (st["road_scroll"] + st["speed"] * dt) % 64

                st["obs_timer"] -= dt
                if st["obs_timer"] <= 0.0:
                    lane_y = random.choice(LANE_CENTERS)
                    if random.random() < 0.45:
                        rect = pygame.Rect(WIDTH + 30, int(lane_y - 12), 24, 24)
                        st["obstacles"].append({"kind": "cone", "rect": rect, "rel_speed": 1.0})
                    else:
                        car_col = random.choice([(66, 135, 245), (80, 185, 110), (236, 180, 52), (168, 102, 214)])
                        rect = pygame.Rect(WIDTH + 40, int(lane_y - 15), 54, 30)
                        st["obstacles"].append({"kind": "car", "rect": rect, "rel_speed": 0.78, "color": car_col})
                    min_gap = max(0.95, 1.75 - score_int * 0.0012)
                    st["obs_timer"] = random.uniform(min_gap, min_gap + 0.8)

                st["coin_timer"] -= dt
                if st["coin_timer"] <= 0.0:
                    base_y = random.uniform(ROAD_TOP + 36, ROAD_BOTTOM - 36)
                    for k in range(3):
                        cy = max(ROAD_TOP + 26, min(ROAD_BOTTOM - 26, base_y + math.sin(k * 0.9) * 26))
                        st["coins"].append({"x": float(WIDTH + 40 + k * 48), "y": float(cy)})
                    st["coin_timer"] = random.uniform(1.8, 2.8)

                car_hit = pygame.Rect(CAR_X - 22, int(st["car_y"]) - 12, 44, 24)
                alive_coins = []
                for c in st["coins"]:
                    c["x"] -= st["speed"] * dt
                    if car_hit.colliderect(pygame.Rect(int(c["x"]) - 10, int(c["y"]) - 10, 20, 20)):
                        st["bonus_score"] += 10
                        total_coins += 1
                        stream.mark_event("COIN")
                    elif c["x"] > -20:
                        alive_coins.append(c)
                st["coins"] = alive_coins

                alive_obs = []
                for obs in st["obstacles"]:
                    obs["rect"].x -= int(st["speed"] * obs["rel_speed"] * dt)
                    if obs["rect"].right > -40:
                        alive_obs.append(obs)
                        if st["invuln"] <= 0.0 and car_hit.colliderect(obs["rect"].inflate(-4, -4)):
                            st["lives"] -= 1
                            total_hits += 1
                            st["invuln"] = 1.6
                            if st["lives"] <= 0:
                                st["game_over"] = True
                                stream.mark_event("GAME_OVER")
                            else:
                                stream.mark_event("HIT")
                st["obstacles"] = alive_obs

            # Render autopista
            pygame.draw.rect(screen, (60, 140, 68), (0, 0, WIDTH, WORLD_H))
            pygame.draw.rect(screen, (226, 230, 236), (0, ROAD_TOP - 8, WIDTH, 8))
            pygame.draw.rect(screen, (226, 230, 236), (0, ROAD_BOTTOM, WIDTH, 8))
            for bx in range(-64, WIDTH + 64, 64):
                px = int(bx - st["road_scroll"])
                pygame.draw.rect(screen, (214, 58, 58), (px, ROAD_TOP - 8, 32, 8))
                pygame.draw.rect(screen, (214, 58, 58), (px, ROAD_BOTTOM, 32, 8))
            pygame.draw.rect(screen, (52, 58, 68), (0, ROAD_TOP, WIDTH, ROAD_H))
            for lane_i in (1, 2):
                ly = int(ROAD_TOP + ROAD_H * (lane_i / 3.0))
                for dx in range(-64, WIDTH + 64, 64):
                    px = int(dx - st["road_scroll"])
                    pygame.draw.rect(screen, (230, 206, 92), (px, ly - 2, 34, 4), border_radius=2)

            screen.blit(fonts["small_b"].render("↑ REPOSO", True, (186, 240, 210)), (16, ROAD_TOP + 10))
            screen.blit(fonts["small_b"].render("↓ FUERZA", True, (255, 194, 194)), (16, ROAD_BOTTOM - 26))

            for c in st["coins"]:
                _dibujar_moneda(screen, c["x"], c["y"], st["anim_t"])
            for obs in st["obstacles"]:
                _dibujar_obstaculo_carro(screen, obs)

            blink = st["invuln"] > 0.0 and (int(st["anim_t"] * 12) % 2 == 0)
            _dibujar_carro_jugador(screen, CAR_X, st["car_y"], st["car_angle"], blink)

            btn_back.draw(screen, fonts["small_b"], mouse_pos)
            btn_mode.draw(screen, fonts["small_b"], mouse_pos)
            score_now = int(st["distance_score"]) + st["bonus_score"]
            vidas_str = "♥ " * st["lives"] + "♡ " * (3 - st["lives"])
            hud_right = fonts["mono_b"].render(
                f"VIDAS: {vidas_str} | SCORE {score_now:04d} (HI {high_score:04d})", True, (255, 255, 255)
            )
            screen.blit(hud_right, (WIDTH - hud_right.get_width() - 20, 16))

            if st["game_over"]:
                overlay = pygame.Surface((WIDTH, WORLD_H), pygame.SRCALPHA)
                overlay.fill((12, 16, 22, 150))
                screen.blit(overlay, (0, 0))
                over1 = fonts["mono_lg"].render("GAME OVER", True, (242, 78, 88))
                over2 = fonts["h2"].render(f"Puntuación: {score_now}  |  Monedas: {total_coins}", True, (240, 244, 248))
                over3 = fonts["body"].render("Presiona ESPACIO o R para reiniciar  |  ESC para volver al Hub", True, (210, 220, 232))
                screen.blit(over1, (WIDTH // 2 - over1.get_width() // 2, WORLD_H // 2 - 56))
                screen.blit(over2, (WIDTH // 2 - over2.get_width() // 2, WORLD_H // 2 - 12))
                screen.blit(over3, (WIDTH // 2 - over3.get_width() // 2, WORLD_H // 2 + 24))

            # Panel EMG inferior
            pygame.draw.rect(screen, THEME["surface"], (0, WORLD_H, WIDTH, HEIGHT - WORLD_H))
            pygame.draw.line(screen, THEME["border"], (0, WORLD_H), (WIDTH, WORLD_H), 2)

            scope_w = int(WIDTH * 0.62)
            right_x = 24 + scope_w + 26
            scope_rect = pygame.Rect(24, WORLD_H + 36, scope_w, 108)
            y_max = max(max_lvl * 1.35, float(np.max(env_history)) * 1.15, 40.0)
            mid_lvl = 0.5 * (rest_lvl + max_lvl)
            draw_emg_scope(
                screen,
                scope_rect,
                env_history,
                y_max,
                hlines=[
                    (rest_lvl, THEME["success"], False),
                    (mid_lvl, THEME["warning"], True),
                    (max_lvl, THEME["danger"], False),
                ],
            )
            lbl_scope = fonts["mono"].render(
                f"Envolvente: {env_val:6.1f} | Reposo(↑): {rest_lvl:.0f} | Media(→): {mid_lvl:.0f} | Máx(↓): {max_lvl:.0f}",
                True,
                THEME["text"],
            )
            screen.blit(lbl_scope, (26, WORLD_H + 10))

            bar_rect = pygame.Rect(right_x, WORLD_H + 52, WIDTH - right_x - 24, 26)
            pygame.draw.rect(screen, (36, 43, 56), bar_rect, border_radius=6)
            mid_x0 = bar_rect.x + int((0.5 - DEADZONE_HALF) * bar_rect.width)
            mid_w = int((2 * DEADZONE_HALF) * bar_rect.width)
            pygame.draw.rect(screen, (58, 66, 78), (mid_x0, bar_rect.y, mid_w, bar_rect.height))

            fill_w = int(u * bar_rect.width)
            if u < 0.5 - DEADZONE_HALF:
                dir_txt, bar_col = "↑ SUBIENDO (Reposo)", THEME["success"]
            elif u > 0.5 + DEADZONE_HALF:
                dir_txt, bar_col = "↓ BAJANDO (Fuerza)", THEME["danger"]
            else:
                dir_txt, bar_col = "→ RECTO (Media)", THEME["warning"]

            if fill_w > 0:
                pygame.draw.rect(screen, bar_col, (bar_rect.x, bar_rect.y, fill_w, bar_rect.height), border_radius=6)
            pygame.draw.line(screen, (255, 255, 255), (bar_rect.centerx, bar_rect.y - 3), (bar_rect.centerx, bar_rect.bottom + 3), 2)

            lbl_dir = fonts["mono_b"].render(f"{dir_txt} {int(u * 100):3d}%", True, bar_col)
            screen.blit(lbl_dir, (right_x, WORLD_H + 16))
            screen.blit(fonts["small"].render("M: Cambiar modo | ↑/↓: Sensibilidad", True, THEME["muted"]), (right_x, WORLD_H + 94))
            sim_hint = " | ESPACIO: Fuerza" if cfg["simulate"] else ""
            screen.blit(fonts["small"].render(f"R: Reiniciar | ESC: Hub{sim_hint}", True, THEME["muted"]), (right_x, WORLD_H + 116))

            pygame.display.flip()
    finally:
        stream.stop()

    cal["max_force"] = max_lvl
    cal["mode"] = control_mode
    return {
        "game_id": "car",
        "title": "EMG Car Steering",
        "high_score": high_score,
        "extra_label": f"Monedas: {total_coins}  |  Choques: {total_hits}  |  Modo: {control_mode}",
        "csv_path": csv_path,
        "quit_app": quit_app,
    }
