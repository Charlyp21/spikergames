#!/usr/bin/env python3
"""NeuroSpiker Games — Prototipo UI 'Bio-Signal Lab & Retro-Futuristic Telemetry' (skill: emg-telemetry-lab).

Características:
- Estilo Teenage Engineering / osciloscopio moderno: cero cajas rellenas, cero bordes cerrados.
- Retícula de puntos sutil (dot-grid cada 24px), divisores finos de 1px y marcas de graduación (ticks).
- Dual-Theme instantáneo (dark / light) con la tecla T (o clic en el indicador superior).
- Menú tipográfico alineado a la izquierda (01, 02, 03) con mira técnica y vista previa vectorial sin marco.
- Franja inferior (15%) con trazo EMG continuo suavizado (aalines 2px) y picos activos en accent_active.
"""

from __future__ import annotations

import math
import time
from typing import Dict, List, Optional, Tuple

import numpy as np
import pygame
import pygame.gfxdraw

from neurospiker.emg import HumanSpikerBoxStream, PortInfo, detectar_spikerbox, listar_puertos_serial

WIN_W, WIN_H = 1240, 740
STRIP_H = int(WIN_H * 0.15)  # 15% inferior de la pantalla (~111 px)
STRIP_Y = WIN_H - STRIP_H


# =====================================================================
# 1. SISTEMA DUAL-THEME INSTANTÁNEO (TECLA T)
# =====================================================================

THEME: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "dark": {
        "bg": (0x16, 0x16, 0x1D),             # #16161D Obsidiana profundo
        "grid_dots": (0x2A, 0x2A, 0x37),      # #2A2A37 Puntos sutiles cada 24px
        "fg_primary": (0xE4, 0xE4, 0xEB),     # #E4E4EB Texto e indicadores principales
        "fg_muted": (0x7E, 0x7E, 0x94),       # #7E7E94 Etiquetas secundarias y escalas
        "emg_signal": (0x38, 0xBD, 0xF8),     # #38BDF8 Cian eléctrico envolvente RMS
        "emg_threshold": (0xFB, 0x71, 0x85),  # #FB7185 Coral/rojo umbral discontinuo
        "accent_active": (0x4A, 0xDE, 0x80),  # #4ADE80 Verde señal sobre umbral
    },
    "light": {
        "bg": (0xF4, 0xF3, 0xEE),             # #F4F3EE Papel técnico cálido
        "grid_dots": (0xD5, 0xD3, 0xC8),      # #D5D3C8 Puntos papel milimétrico
        "fg_primary": (0x12, 0x12, 0x16),     # #121216 Tinta negra profunda
        "fg_muted": (0x5C, 0x5C, 0x66),       # #5C5C66 Gris técnico
        "emg_signal": (0x02, 0x84, 0xC7),     # #0284C7 Azul cobalto saturado
        "emg_threshold": (0xE1, 0x1D, 0x48),  # #E11D48 Carmesí alto contraste
        "accent_active": (0x15, 0x80, 0x3D),  # #15803D Verde bosque nítido
    },
}


def load_lab_fonts() -> Dict[str, pygame.font.Font]:
    """Fuentes monoespaciadas técnicas para evitar saltos de ancho en números."""
    mono = "jetbrainsmono,firacode,dejavusansmono,liberationmono,consolas,monospace"
    sans = "dejavusans,liberationsans,arial"
    return {
        "score": pygame.font.SysFont(mono, 54, bold=True),
        "index": pygame.font.SysFont(mono, 36, bold=True),
        "title": pygame.font.SysFont(mono, 28, bold=True),
        "h2": pygame.font.SysFont(mono, 20, bold=True),
        "mono_b": pygame.font.SysFont(mono, 15, bold=True),
        "mono": pygame.font.SysFont(mono, 14),
        "micro": pygame.font.SysFont(mono, 12),
        "sans": pygame.font.SysFont(sans, 15),
    }


def build_dot_grid_surface(theme_name: str) -> pygame.Surface:
    """Pre-renderiza la retícula de puntos cada 24px para máximo rendimiento."""
    pal = THEME[theme_name]
    surf = pygame.Surface((WIN_W, WIN_H))
    surf.fill(pal["bg"])
    dot_col = pal["grid_dots"]
    for y in range(12, WIN_H, 24):
        for x in range(12, WIN_W, 24):
            surf.set_at((x, y), dot_col)
            surf.set_at((x + 1, y), dot_col)
    return surf


# =====================================================================
# 2. PRIMITIVAS TÉCNICAS (SIN CAJAS, CON GFXDRAW / AALINES)
# =====================================================================

def draw_crosshair(surface: pygame.Surface, cx: int, cy: int, radius: int, color: Tuple[int, int, int]):
    """Mira técnica anti-aliased para el elemento activo."""
    pygame.gfxdraw.aacircle(surface, cx, cy, radius, color)
    gap = max(3, radius // 2)
    ext = radius + 6
    pygame.draw.line(surface, color, (cx - ext, cy), (cx - gap, cy), 1)
    pygame.draw.line(surface, color, (cx + gap, cy), (cx + ext, cy), 1)
    pygame.draw.line(surface, color, (cx, cy - ext), (cx, cy - gap), 1)
    pygame.draw.line(surface, color, (cx, cy + gap), (cx, cy + ext), 1)
    pygame.gfxdraw.filled_circle(surface, cx, cy, 2, color)


def draw_dashed_hline(surface: pygame.Surface, x0: int, x1: int, y: int, color: Tuple[int, int, int], dash: int = 8, gap: int = 6):
    x = x0
    while x < x1:
        pygame.draw.line(surface, color, (x, y), (min(x + dash, x1), y), 1)
        x += dash + gap


def draw_tick_ruler(surface: pygame.Surface, x0: int, x1: int, y: int, color: Tuple[int, int, int], step: int = 24, major_every: int = 5):
    """Línea divisora de 1px con marcas de graduación (ticks)."""
    pygame.draw.line(surface, color, (x0, y), (x1, y), 1)
    idx = 0
    for x in range(x0, x1 + 1, step):
        h = 7 if (idx % major_every == 0) else 3
        pygame.draw.line(surface, color, (x, y), (x, y + h), 1)
        idx += 1


def draw_emg_telemetry_strip(
    surface: pygame.Surface,
    env_history: np.ndarray,
    threshold: float,
    pal: Dict[str, Tuple[int, int, int]],
    fonts: Dict[str, pygame.font.Font],
    fs_eff: float,
    env_now: float,
    mvc_pct: float,
):
    """Franja inferior (15%) de telemetría EMG directa sobre el fondo (sin caja)."""
    margin_x = 36
    x0, x1 = margin_x, WIN_W - margin_x
    draw_tick_ruler(surface, x0, x1, STRIP_Y, pal["grid_dots"], step=24, major_every=5)

    # Etiquetas de telemetría flotantes sobre la línea divisora
    above = env_now >= threshold
    state_str = "ACTIVE" if above else "IDLE"
    state_col = pal["accent_active"] if above else pal["fg_muted"]
    left_lbl = f"CH1 EMG_RMS {env_now:05.1f}   MVC {int(mvc_pct):03d}%   THR {threshold:05.1f}   [{state_str}]"
    right_lbl = f"FS {fs_eff:06.1f} HZ   BAND 20-450HZ   NOTCH"
    surface.blit(fonts["micro"].render(left_lbl, True, state_col if above else pal["fg_primary"]), (x0, STRIP_Y + 9))
    r_surf = fonts["micro"].render(right_lbl, True, pal["fg_muted"])
    surface.blit(r_surf, (x1 - r_surf.get_width(), STRIP_Y + 9))

    # Área del trazo (sin contorno, directamente sobre el dot-grid)
    top_y = STRIP_Y + 28
    bot_y = WIN_H - 14
    plot_h = max(20, bot_y - top_y)
    y_max = max(threshold * 2.1, float(np.max(env_history)) * 1.18, 40.0)

    # Línea de umbral discontinua
    thr_y = bot_y - int(min(threshold / y_max, 1.0) * plot_h)
    thr_y = max(top_y, min(bot_y, thr_y))
    draw_dashed_hline(surface, x0, x1, thr_y, pal["emg_threshold"], dash=7, gap=6)
    thr_tag = fonts["micro"].render(f"THR {threshold:04.0f}", True, pal["emg_threshold"])
    surface.blit(thr_tag, (x1 - thr_tag.get_width(), thr_y - 14))

    # Trazo continuo suavizado (2px vía doble aaline), cambiando picos sobre umbral a accent_active
    n = len(env_history)
    if n < 2:
        return
    xs = np.linspace(x0, x1, n)
    ys = bot_y - np.clip(env_history / y_max, 0.0, 1.0) * plot_h

    # Agrupar segmentos contiguos por color (normal vs sobre umbral) para usar pygame.draw.aalines
    sig_col = pal["emg_signal"]
    act_col = pal["accent_active"]

    seg_pts: List[Tuple[float, float]] = [(float(xs[0]), float(ys[0]))]
    seg_active = bool(env_history[0] >= threshold)

    def flush_segment(pts: List[Tuple[float, float]], is_act: bool):
        if len(pts) < 2:
            return
        col = act_col if is_act else sig_col
        pygame.draw.aalines(surface, col, False, pts)
        # Grosor 2px nítido desplazado 1px en Y
        pts_shift = [(px, py + 1.0) for px, py in pts]
        pygame.draw.aalines(surface, col, False, pts_shift)

    for i in range(1, n):
        pt = (float(xs[i]), float(ys[i]))
        cur_act = bool(env_history[i] >= threshold)
        if cur_act == seg_active:
            seg_pts.append(pt)
        else:
            seg_pts.append(pt)
            flush_segment(seg_pts, seg_active)
            seg_pts = [pt]
            seg_active = cur_act
    flush_segment(seg_pts, seg_active)


# =====================================================================
# 3. VISTAS PREVIAS VECTORIALES MINIMALISTAS (SIN MARCO, ANTI-ALIASED)
# =====================================================================

def draw_vector_flappy(surface, cx: int, cy: int, pal, t: float, level_01: float):
    fg = pal["fg_primary"]
    muted = pal["fg_muted"]
    sig = pal["emg_signal"]
    act = pal["accent_active"]

    # Tuberías esquemáticas (solo líneas finas de 1px + ticks)
    for px, gap_y in ((cx - 110, cy - 18), (cx + 105, cy + 16)):
        pygame.draw.line(surface, muted, (px - 22, cy - 120), (px - 22, gap_y - 44), 1)
        pygame.draw.line(surface, muted, (px + 22, cy - 120), (px + 22, gap_y - 44), 1)
        pygame.draw.line(surface, fg, (px - 28, gap_y - 44), (px + 28, gap_y - 44), 2)
        pygame.draw.line(surface, muted, (px - 22, gap_y + 44), (px - 22, cy + 120), 1)
        pygame.draw.line(surface, muted, (px + 22, gap_y + 44), (px + 22, cy + 120), 1)
        pygame.draw.line(surface, fg, (px - 28, gap_y + 44), (px + 28, gap_y + 44), 2)

    # Trayectoria sinusoidal punteada
    pts = [(cx - 150 + i * 6, cy + math.sin(i * 0.25 - t * 3.0) * 26) for i in range(50)]
    pygame.draw.aalines(surface, pal["grid_dots"], False, pts)

    # Pájaro vectorial geométrico
    by = int(cy + math.sin(t * 4.5) * 14 - level_01 * 28)
    col = act if level_01 > 0.55 else sig
    pygame.gfxdraw.aacircle(surface, cx, by, 20, fg)
    pygame.gfxdraw.aacircle(surface, cx, by, 19, fg)
    pygame.gfxdraw.aacircle(surface, cx, by, 28 + int(level_01 * 14), col)
    # Pico y ala vectoriales
    pygame.draw.aalines(surface, fg, False, [(cx + 18, by - 5), (cx + 34, by), (cx + 18, by + 6)])
    wing_y = by + int(math.sin(t * 10.0) * 6)
    pygame.draw.aalines(surface, col, False, [(cx - 14, by), (cx - 2, wing_y - 10), (cx + 6, by + 2)])
    pygame.gfxdraw.filled_circle(surface, cx + 8, by - 5, 2, fg)


def draw_vector_dino(surface, cx: int, cy: int, pal, t: float, level_01: float):
    fg = pal["fg_primary"]
    muted = pal["fg_muted"]
    sig = pal["emg_signal"]
    act = pal["accent_active"]

    gy = cy + 72
    draw_tick_ruler(surface, cx - 180, cx + 180, gy, muted, step=20, major_every=4)

    # Silueta vectorial geométrica del Dino (wireframe limpio)
    jump_h = int(max(0.0, math.sin(t * 2.6)) * 34 + level_01 * 48)
    dx, dy = cx - 64, gy - 58 - jump_h
    col = act if level_01 > 0.55 else sig
    outline = [
        (dx, dy + 24), (dx + 14, dy + 24), (dx + 22, dy + 6), (dx + 46, dy + 6),
        (dx + 46, dy + 22), (dx + 34, dy + 22), (dx + 34, dy + 42), (dx + 28, dy + 56),
        (dx + 18, dy + 56), (dx + 16, dy + 44), (dx + 8, dy + 56), (dx + 2, dy + 56),
        (dx + 6, dy + 36), (dx - 10, dy + 28), (dx, dy + 24),
    ]
    pygame.draw.aalines(surface, fg, False, outline)
    pygame.gfxdraw.filled_circle(surface, dx + 34, dy + 12, 2, col)

    # Obstáculo cactus minimalista
    ox = cx + 88
    pygame.draw.line(surface, pal["emg_threshold"], (ox, gy), (ox, gy - 46), 2)
    pygame.draw.aalines(surface, pal["emg_threshold"], False, [(ox - 12, gy - 32), (ox - 12, gy - 20), (ox, gy - 20)])
    pygame.draw.aalines(surface, pal["emg_threshold"], False, [(ox + 12, gy - 36), (ox + 12, gy - 24), (ox, gy - 24)])


def draw_vector_car(surface, cx: int, cy: int, pal, t: float, level_01: float):
    fg = pal["fg_primary"]
    muted = pal["fg_muted"]
    sig = pal["emg_signal"]
    act = pal["accent_active"]

    # Carriles técnicos (líneas finas discontinuas)
    for dy in (-68, 0, 68):
        draw_dashed_hline(surface, cx - 180, cx + 180, cy + dy, pal["grid_dots"], dash=14, gap=12)
    pygame.draw.line(surface, muted, (cx - 180, cy - 102), (cx + 180, cy - 102), 1)
    pygame.draw.line(surface, muted, (cx - 180, cy + 102), (cx + 180, cy + 102), 1)

    # Vector del carro desplazándose según fuerza (reposo=arriba, fuerza=abajo)
    offset_y = int((level_01 - 0.5) * 120 + math.sin(t * 2.0) * 16)
    car_y = max(cy - 80, min(cy + 80, cy + offset_y))
    angle = (level_01 - 0.5) * 0.35
    col = act if abs(level_01 - 0.5) > 0.25 else sig

    # Chasis wireframe rotado
    pts_local = [(-32, -14), (24, -14), (36, -6), (36, 6), (24, 14), (-32, 14), (-32, -14)]
    ca, sa = math.cos(angle), math.sin(angle)
    pts_rot = [(cx - 30 + x * ca - y * sa, car_y + x * sa + y * ca) for x, y in pts_local]
    pygame.draw.aalines(surface, fg, False, pts_rot)
    # Vector de dirección delante del carro
    vx = cx - 30 + 64 * ca
    vy = car_y + 64 * sa
    pygame.draw.aaline(surface, col, (cx - 30 + 36 * ca, car_y + 36 * sa), (vx, vy))
    pygame.gfxdraw.aacircle(surface, int(vx), int(vy), 4, col)


GAMES_SPEC = [
    {
        "idx": "01",
        "id": "flappy",
        "name": "FLAPPY",
        "ctrl": "PULSE_TRIGGER  //  ENV 50MS  //  COOLDOWN 140MS",
        "cal_cmd": "3-4 SHORT PULSES",
        "draw_vec": draw_vector_flappy,
    },
    {
        "idx": "02",
        "id": "dino",
        "name": "DINO",
        "ctrl": "SCHMITT_HYST   //  ENV 60MS  //  COOLDOWN 220MS",
        "cal_cmd": "2-3 FIRM CONTRACTIONS",
        "draw_vec": draw_vector_dino,
    },
    {
        "idx": "03",
        "id": "car",
        "name": "CARROS",
        "ctrl": "PROP_STEERING  //  ENV 120MS //  REST ↑  FORCE ↓",
        "cal_cmd": "SUSTAINED 70% EFFORT",
        "draw_vec": draw_vector_car,
    },
]


# =====================================================================
# 4. APLICACIÓN PROTOTIPO TELEMETRY LAB
# =====================================================================

class TelemetryLabProto:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        pygame.display.set_caption("NeuroSpiker Games // Bio-Signal Telemetry Lab")
        self.clock = pygame.time.Clock()
        self.fonts = load_lab_fonts()

        self.theme_name = "dark"
        self.grid_cache = {
            "dark": build_dot_grid_surface("dark"),
            "light": build_dot_grid_surface("light"),
        }

        # Estado de hardware / simulación
        self.ports: List[PortInfo] = listar_puertos_serial()
        self.port: Optional[str] = detectar_spikerbox() or (self.ports[0].device if self.ports else None)
        self.simulate = not any(p.is_backyard_brains for p in self.ports)
        self.notch_freq = 60.0
        self.res_bits = 14

        self.stream: Optional[HumanSpikerBoxStream] = None
        self.env_history = np.zeros(300, dtype=np.float32)
        self.threshold = 95.0
        self.mvc_ref = 190.0
        self.sim_hold = 0.0

        # Vistas: "setup", "hub", "calibrate", "hud_demo"
        self.view = "setup"
        self.selected_idx = 0
        self.t = 0.0

        # Calibración
        self.cal_running = False
        self.cal_done = False
        self.cal_t0 = 0.0

        # Demo HUD
        self.demo_score = 0
        self.demo_armed = True

        self._restart_stream()

    def _stop_stream(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream = None

    def _restart_stream(self):
        self._stop_stream()
        sim_mode = "continuous" if (self.view == "hud_demo" and GAMES_SPEC[self.selected_idx]["id"] == "car") else "burst"
        try:
            self.stream = HumanSpikerBoxStream(
                port=self.port,
                resolution_bits=self.res_bits,
                simulate=self.simulate,
                sim_mode=sim_mode,
                notch_freq=self.notch_freq,
                env_window_ms=65.0,
            )
            if self.simulate:
                self.stream.set_sim_auto_bursts(False)
                self.stream.set_sim_auto_wave(False)
            self.stream.start()
        except Exception:
            self.simulate = True
            self.stream = HumanSpikerBoxStream(simulate=True, sim_mode=sim_mode, notch_freq=self.notch_freq, env_window_ms=65.0)
            self.stream.start()

    def _draw_top_bar(self, pal, mouse_pos):
        """Encabezado minimalista sin caja, separado por línea fina de 1px."""
        title = self.fonts["mono_b"].render("NEUROSPIKER // BIO-SIGNAL TELEMETRY LAB", True, pal["fg_primary"])
        self.screen.blit(title, (36, 22))

        mode_str = "SRC: SIMULATOR" if self.simulate else f"SRC: {self.port or 'NONE'}"
        theme_str = f"[T] THEME: {self.theme_name.upper()}"
        nav_str = "[ESC] SETUP" if self.view == "hub" else ("[ESC] HUB" if self.view in ("calibrate", "hud_demo") else "[ESC] EXIT")

        r_theme = pygame.Rect(WIN_W - 210, 16, 174, 28)
        r_nav = pygame.Rect(WIN_W - 350, 16, 126, 28)

        t_col = pal["emg_signal"] if r_theme.collidepoint(mouse_pos) else pal["fg_primary"]
        n_col = pal["emg_signal"] if r_nav.collidepoint(mouse_pos) else pal["fg_muted"]

        self.screen.blit(self.fonts["micro"].render(mode_str, True, pal["accent_active"] if not self.simulate else pal["emg_signal"]), (440, 24))
        self.screen.blit(self.fonts["micro"].render(nav_str, True, n_col), (r_nav.x, 24))
        self.screen.blit(self.fonts["micro"].render(theme_str, True, t_col), (r_theme.x, 24))

        pygame.draw.line(self.screen, pal["grid_dots"], (36, 54), (WIN_W - 36, 54), 1)
        return r_theme, r_nav

    def run(self):
        try:
            running = True
            while running:
                dt = min(self.clock.tick(60) / 1000.0, 0.05)
                self.t += dt
                pal = THEME[self.theme_name]
                mouse_pos = pygame.mouse.get_pos()

                # Actualizar señal EMG
                env_now = self.stream.current_envelope if self.stream else 0.0
                self.env_history = np.roll(self.env_history, -1)
                self.env_history[-1] = env_now
                fs_eff = self.stream.get_effective_fs() if self.stream else 0.0
                mvc_pct = min(100.0, (env_now / max(self.mvc_ref, 30.0)) * 100.0)
                level_01 = min(1.0, env_now / max(self.mvc_ref, 30.0))

                if self.simulate and self.stream and self.view == "hud_demo" and GAMES_SPEC[self.selected_idx]["id"] == "car":
                    keys = pygame.key.get_pressed()
                    self.sim_hold = min(1.0, self.sim_hold + 1.8 * dt) if keys[pygame.K_SPACE] else max(0.0, self.sim_hold - 1.8 * dt)
                    self.stream.set_sim_force_level(self.sim_hold)

                # Zonas clicables (sin cajas, solo hitboxes tipográficas)
                r_theme = pygame.Rect(WIN_W - 210, 16, 174, 28)
                r_nav = pygame.Rect(WIN_W - 350, 16, 126, 28)

                setup_rows = [
                    pygame.Rect(48, 150 + i * 54, 520, 40) for i in range(6)
                ]
                hub_rows = [
                    pygame.Rect(56, 156 + i * 110, 440, 86) for i in range(3)
                ]
                r_hub_cal = pygame.Rect(56, 514, 210, 34)
                r_hub_hud = pygame.Rect(286, 514, 220, 34)
                r_cal_go = pygame.Rect(56, 486, 300, 38)

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_t:
                            self.theme_name = "light" if self.theme_name == "dark" else "dark"
                        elif event.key == pygame.K_ESCAPE:
                            if self.view in ("calibrate", "hud_demo"):
                                self.view = "hub"
                                self._restart_stream()
                            elif self.view == "hub":
                                self.view = "setup"
                            else:
                                running = False
                        elif event.key == pygame.K_SPACE:
                            if self.simulate and self.stream and self.stream.sim_mode == "burst":
                                self.stream.inject_simulated_burst(0.24)
                            if self.view == "hud_demo" and GAMES_SPEC[self.selected_idx]["id"] != "car":
                                self.demo_score += 1
                        elif event.key == pygame.K_UP:
                            if self.view == "hub":
                                self.selected_idx = (self.selected_idx - 1) % 3
                            else:
                                self.threshold = max(10.0, self.threshold * 1.05)
                        elif event.key == pygame.K_DOWN:
                            if self.view == "hub":
                                self.selected_idx = (self.selected_idx + 1) % 3
                            else:
                                self.threshold = max(10.0, self.threshold * 0.95)
                        elif event.key == pygame.K_RETURN:
                            if self.view == "setup":
                                self.view = "hub"
                            elif self.view == "hub":
                                self.view = "hud_demo"
                                self.demo_score = 0
                                self._restart_stream()
                            elif self.view == "calibrate":
                                if not self.cal_running and not self.cal_done:
                                    self.cal_running = True
                                    self.cal_t0 = time.perf_counter()
                                elif self.cal_done:
                                    self.view = "hud_demo"
                                    self.demo_score = 0
                                    self._restart_stream()
                        elif event.key == pygame.K_c and self.view == "hub":
                            self.view = "calibrate"
                            self.cal_running = False
                            self.cal_done = False
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if r_theme.collidepoint(event.pos):
                            self.theme_name = "light" if self.theme_name == "dark" else "dark"
                        elif r_nav.collidepoint(event.pos):
                            if self.view in ("calibrate", "hud_demo"):
                                self.view = "hub"
                                self._restart_stream()
                            elif self.view == "hub":
                                self.view = "setup"
                            else:
                                running = False
                        elif self.view == "setup":
                            if setup_rows[0].collidepoint(event.pos):
                                self.simulate = not self.simulate
                                self._restart_stream()
                            elif setup_rows[1].collidepoint(event.pos) and not self.simulate:
                                self.ports = listar_puertos_serial()
                                if self.ports:
                                    devs = [p.device for p in self.ports]
                                    cur = devs.index(self.port) if self.port in devs else -1
                                    self.port = devs[(cur + 1) % len(devs)]
                                    self._restart_stream()
                            elif setup_rows[2].collidepoint(event.pos):
                                self.notch_freq = 50.0 if self.notch_freq == 60.0 else 60.0
                                self._restart_stream()
                            elif setup_rows[3].collidepoint(event.pos):
                                self.res_bits = 10 if self.res_bits == 14 else 14
                                self._restart_stream()
                            elif setup_rows[4].collidepoint(event.pos) and self.simulate and self.stream:
                                self.stream.inject_simulated_burst(0.24)
                            elif setup_rows[5].collidepoint(event.pos):
                                self.view = "hub"
                        elif self.view == "hub":
                            for i, rr in enumerate(hub_rows):
                                if rr.collidepoint(event.pos):
                                    self.selected_idx = i
                            if r_hub_cal.collidepoint(event.pos):
                                self.view = "calibrate"
                                self.cal_running = False
                                self.cal_done = False
                            elif r_hub_hud.collidepoint(event.pos):
                                self.view = "hud_demo"
                                self.demo_score = 0
                                self._restart_stream()
                        elif self.view == "calibrate" and r_cal_go.collidepoint(event.pos):
                            if not self.cal_running and not self.cal_done:
                                self.cal_running = True
                                self.cal_t0 = time.perf_counter()
                            elif self.cal_done:
                                self.view = "hud_demo"
                                self.demo_score = 0
                                self._restart_stream()

                # Lógica de calibración
                if self.view == "calibrate" and self.cal_running:
                    el = time.perf_counter() - self.cal_t0
                    if self.simulate and self.stream and el >= 4.0:
                        if int((el - 4.0) * 10) in (8, 22, 36):
                            self.stream.inject_simulated_burst(0.22)
                    if el >= 9.0:
                        self.cal_running = False
                        self.cal_done = True

                # Lógica demo HUD
                if self.view == "hud_demo" and GAMES_SPEC[self.selected_idx]["id"] != "car":
                    if not self.demo_armed and env_now < self.threshold * 0.55:
                        self.demo_armed = True
                    elif self.demo_armed and env_now >= self.threshold:
                        self.demo_armed = False
                        self.demo_score += 1

                # =========================================================
                # RENDERIZADO RETRO-FUTURISTA (DOT-GRID + 1PX HAIRLINES)
                # =========================================================
                self.screen.blit(self.grid_cache[self.theme_name], (0, 0))
                self._draw_top_bar(pal, mouse_pos)

                if self.view == "setup":
                    self._render_setup(pal, mouse_pos, setup_rows, fs_eff, env_now, mvc_pct)
                elif self.view == "hub":
                    self._render_hub(pal, mouse_pos, hub_rows, r_hub_cal, r_hub_hud, level_01)
                elif self.view == "calibrate":
                    self._render_calibration(pal, mouse_pos, r_cal_go, env_now, mvc_pct)
                elif self.view == "hud_demo":
                    self._render_hud_demo(pal, env_now, mvc_pct, level_01)

                # Franja inferior (15%) de telemetría EMG siempre visible
                draw_emg_telemetry_strip(
                    self.screen, self.env_history, self.threshold, pal, self.fonts, fs_eff, env_now, mvc_pct
                )

                pygame.display.flip()
        finally:
            self._stop_stream()
            pygame.quit()

    def _render_setup(self, pal, mouse_pos, rows, fs_eff, env_now, mvc_pct):
        self.screen.blit(self.fonts["title"].render("00 // SIGNAL_ACQUISITION_SETUP", True, pal["fg_primary"]), (48, 86))
        self.screen.blit(
            self.fonts["micro"].render("CLICK ANY PARAMETER ROW TO TOGGLE  ·  SPACE: SIM PULSE  ·  ENTER: HUB", True, pal["fg_muted"]),
            (48, 122),
        )

        items = [
            ("01", "INPUT_SOURCE", "SIMULATOR (SYNTHETIC)" if self.simulate else "HUMAN SPIKERBOX USB", pal["emg_signal"]),
            ("02", "SERIAL_PORT", "DISABLED" if self.simulate else (self.port or "AUTO_SCAN"), pal["fg_primary"] if not self.simulate else pal["fg_muted"]),
            ("03", "NOTCH_FILTER", f"{self.notch_freq:.1f} HZ + 2ND HARMONIC", pal["fg_primary"]),
            ("04", "ADC_RESOLUTION", f"{self.res_bits}-BIT SIGNED", pal["fg_primary"]),
            ("05", "SIGNAL_TEST", "INJECT TEST BURST [SPACE]" if self.simulate else "LIVE STREAM ACTIVE", pal["emg_threshold"] if self.simulate else pal["accent_active"]),
            (">>", "PROCEED", "ENTER GAME HUB [ENTER]", pal["accent_active"]),
        ]

        for (idx_s, key_s, val_s, val_col), rect in zip(items, rows):
            hov = rect.collidepoint(mouse_pos)
            if hov:
                draw_crosshair(self.screen, rect.x + 12, rect.centery, 6, pal["emg_signal"])
            self.screen.blit(self.fonts["mono_b"].render(idx_s, True, pal["emg_signal"] if hov else pal["fg_muted"]), (rect.x + 28, rect.y + 10))
            self.screen.blit(self.fonts["mono"].render(key_s, True, pal["fg_primary"]), (rect.x + 74, rect.y + 11))
            self.screen.blit(self.fonts["mono_b"].render(val_s, True, val_col), (rect.x + 250, rect.y + 10))
            pygame.draw.line(self.screen, pal["emg_signal"] if hov else pal["grid_dots"], (rect.x + 28, rect.bottom - 2), (rect.right, rect.bottom - 2), 1)

        # Divisor vertical 1px hacia columna de telemetría
        pygame.draw.line(self.screen, pal["grid_dots"], (620, 86), (620, STRIP_Y - 26), 1)

        # Telemetría numérica pura a la derecha (sin cajas)
        rx = 668
        self.screen.blit(self.fonts["micro"].render("LIVE_DIAGNOSTICS // CH01", True, pal["fg_muted"]), (rx, 92))
        big_rms = self.fonts["score"].render(f"{env_now:06.1f}", True, pal["accent_active"] if env_now >= self.threshold else pal["fg_primary"])
        self.screen.blit(big_rms, (rx, 128))
        self.screen.blit(self.fonts["micro"].render("RMS ENVELOPE (ADC UNITS)", True, pal["fg_muted"]), (rx, 194))

        stats = [
            ("EFFECTIVE_FS", f"{fs_eff:06.1f} HZ"),
            ("SAMPLES_RX", f"{(self.stream.total_samples if self.stream else 0):08d}"),
            ("MVC_ESTIMATE", f"{int(mvc_pct):03d} %"),
            ("THRESHOLD", f"{self.threshold:05.1f}  (↑/↓)"),
        ]
        for i, (sk, sv) in enumerate(stats):
            sy = 248 + i * 52
            self.screen.blit(self.fonts["micro"].render(sk, True, pal["fg_muted"]), (rx, sy))
            self.screen.blit(self.fonts["h2"].render(sv, True, pal["fg_primary"]), (rx + 180, sy - 4))
            pygame.draw.line(self.screen, pal["grid_dots"], (rx, sy + 28), (WIN_W - 56, sy + 28), 1)

    def _render_hub(self, pal, mouse_pos, rows, r_cal, r_hud, level_01):
        self.screen.blit(self.fonts["micro"].render("SELECT_MODULE // ↑↓ OR CLICK", True, pal["fg_muted"]), (56, 88))

        # Lista tipográfica alineada a la izquierda (01, 02, 03) con mira técnica
        for i, (g, rect) in enumerate(zip(GAMES_SPEC, rows)):
            is_sel = i == self.selected_idx
            hov = rect.collidepoint(mouse_pos)
            if is_sel:
                draw_crosshair(self.screen, rect.x + 14, rect.y + 30, 8, pal["accent_active"])
            idx_col = pal["accent_active"] if is_sel else (pal["emg_signal"] if hov else pal["fg_muted"])
            name_col = pal["fg_primary"] if (is_sel or hov) else pal["fg_muted"]

            self.screen.blit(self.fonts["index"].render(g["idx"], True, idx_col), (rect.x + 38, rect.y + 8))
            self.screen.blit(self.fonts["index"].render(g["name"], True, name_col), (rect.x + 114, rect.y + 8))
            self.screen.blit(self.fonts["micro"].render(g["ctrl"], True, pal["fg_muted"]), (rect.x + 114, rect.y + 54))
            pygame.draw.line(
                self.screen,
                pal["accent_active"] if is_sel else pal["grid_dots"],
                (rect.x + 38, rect.bottom - 4),
                (rect.right, rect.bottom - 4),
                2 if is_sel else 1,
            )

        # Acciones tipográficas (sin cajas)
        cal_col = pal["emg_signal"] if r_cal.collidepoint(mouse_pos) else pal["fg_primary"]
        hud_col = pal["accent_active"] if r_hud.collidepoint(mouse_pos) else pal["fg_primary"]
        self.screen.blit(self.fonts["mono_b"].render("[C] CALIBRATE_MODULE", True, cal_col), (r_cal.x, r_cal.y + 6))
        self.screen.blit(self.fonts["mono_b"].render("[ENTER] LIVE_HUD_PREVIEW →", True, hud_col), (r_hud.x, r_hud.y + 6))

        # Divisor vertical 1px
        pygame.draw.line(self.screen, pal["grid_dots"], (548, 86), (548, STRIP_Y - 26), 1)

        # Vista previa vectorial minimalista a la derecha SIN MARCO
        sel = GAMES_SPEC[self.selected_idx]
        self.screen.blit(self.fonts["micro"].render(f"VECTOR_SCHEMATIC // MODULE_{sel['idx']}_{sel['name']}", True, pal["fg_muted"]), (590, 88))
        sel["draw_vec"](self.screen, 890, 326, pal, self.t, level_01)

        # Escala y leyenda técnica debajo del esquema
        spec_line = f"CAL_PROTOCOL: 4.0S REST + 5.0S {sel['cal_cmd']}"
        self.screen.blit(self.fonts["micro"].render(spec_line, True, pal["fg_muted"]), (590, STRIP_Y - 46))

    def _render_calibration(self, pal, mouse_pos, r_go, env_now, mvc_pct):
        sel = GAMES_SPEC[self.selected_idx]
        self.screen.blit(self.fonts["title"].render(f"CALIBRATION // {sel['idx']} {sel['name']}", True, pal["fg_primary"]), (56, 92))
        self.screen.blit(self.fonts["micro"].render(f"PROTOCOL: 4.0S BASELINE REST + 5.0S {sel['cal_cmd']}", True, pal["fg_muted"]), (56, 132))

        # Línea de tiempo técnica con ticks cada segundo (0s .. 9s)
        tx0, tx1, ty = 56, WIN_W - 56, 260
        pygame.draw.line(self.screen, pal["grid_dots"], (tx0, ty), (tx1, ty), 1)
        for sec in range(10):
            sx = tx0 + int((sec / 9.0) * (tx1 - tx0))
            pygame.draw.line(self.screen, pal["fg_muted"], (sx, ty - 8), (sx, ty + 8), 1)
            self.screen.blit(self.fonts["micro"].render(f"{sec:02d}S", True, pal["fg_muted"]), (sx - 10, ty + 14))

        if self.cal_running:
            el = min(9.0, time.perf_counter() - self.cal_t0)
            in_rest = el < 4.0
            px = tx0 + int((el / 9.0) * (tx1 - tx0))
            col = pal["emg_signal"] if in_rest else pal["accent_active"]
            pygame.draw.line(self.screen, col, (tx0, ty), (px, ty), 3)
            draw_crosshair(self.screen, px, ty, 8, col)

            phase = "PHASE_01 // RELAX MUSCLE COMPLETELY" if in_rest else f"PHASE_02 // {sel['cal_cmd']}"
            rem = (4.0 - el) if in_rest else max(0.0, 9.0 - el)
            self.screen.blit(self.fonts["score"].render(f"{rem:04.1f}S", True, col), (56, 330))
            self.screen.blit(self.fonts["h2"].render(phase, True, pal["fg_primary"]), (280, 352))
        elif self.cal_done:
            pygame.draw.line(self.screen, pal["accent_active"], (tx0, ty), (tx1, ty), 3)
            self.screen.blit(self.fonts["h2"].render("STATUS: CALIBRATION_LOCKED", True, pal["accent_active"]), (56, 340))
            self.screen.blit(
                self.fonts["mono"].render(f"THR_SET = {self.threshold:05.1f}   |   RMS_NOW = {env_now:05.1f}   |   MVC = {int(mvc_pct):03d}%", True, pal["fg_primary"]),
                (56, 382),
            )
            col = pal["accent_active"] if r_go.collidepoint(mouse_pos) else pal["fg_primary"]
            self.screen.blit(self.fonts["mono_b"].render(">> LAUNCH LIVE_HUD_PREVIEW [ENTER]", True, col), (r_go.x, r_go.y + 8))
        else:
            self.screen.blit(self.fonts["mono"].render("READY TO RECORD 9.0S CALIBRATION SWEEP.", True, pal["fg_primary"]), (56, 340))
            col = pal["emg_signal"] if r_go.collidepoint(mouse_pos) else pal["fg_primary"]
            self.screen.blit(self.fonts["mono_b"].render(">> START CALIBRATION [ENTER]", True, col), (r_go.x, r_go.y + 8))

    def _render_hud_demo(self, pal, env_now, mvc_pct, level_01):
        sel = GAMES_SPEC[self.selected_idx]

        # Puntuación monoespaciada fija (0042) flotando en esquina superior izquierda sin contenedor
        self.screen.blit(self.fonts["micro"].render(f"SCORE // {sel['name']}", True, pal["fg_muted"]), (56, 78))
        self.screen.blit(self.fonts["score"].render(f"{self.demo_score:04d}", True, pal["fg_primary"]), (56, 98))

        # MVC y Umbral flotando a la derecha
        mvc_lbl = self.fonts["h2"].render(f"MVC {int(mvc_pct):03d}%", True, pal["accent_active"] if env_now >= self.threshold else pal["emg_signal"])
        self.screen.blit(mvc_lbl, (WIN_W - 56 - mvc_lbl.get_width(), 92))
        thr_lbl = self.fonts["micro"].render(f"THR {self.threshold:05.1f}  (↑/↓)", True, pal["emg_threshold"])
        self.screen.blit(thr_lbl, (WIN_W - 56 - thr_lbl.get_width(), 124))

        # Esquema vectorial vivo en el centro reaccionando a la señal EMG
        sel["draw_vec"](self.screen, WIN_W // 2, 340, pal, self.t, level_01)

        hint = (
            "HOLD [SPACE] OR CONTRACT TO STEER DOWN  ·  RELEASE TO STEER UP  ·  [T] THEME  ·  [ESC] HUB"
            if sel["id"] == "car"
            else "PRESS [SPACE] OR CONTRACT MUSCLE TO TRIGGER  ·  [↑/↓] THR  ·  [T] THEME  ·  [ESC] HUB"
        )
        h_surf = self.fonts["micro"].render(hint, True, pal["fg_muted"])
        self.screen.blit(h_surf, (WIN_W // 2 - h_surf.get_width() // 2, STRIP_Y - 34))


if __name__ == "__main__":
    TelemetryLabProto().run()
