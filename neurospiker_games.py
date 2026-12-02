#!/usr/bin/env python3
"""NeuroSpiker Games — Aplicación completa (Setup Cyberpunk + Hub Carrusel + Calibración + 3 Minijuegos)."""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pygame
import pygame.gfxdraw

from neurospiker.emg import (
    HumanSpikerBoxStream,
    PortInfo,
    detectar_spikerbox,
    listar_puertos_serial,
)
from neurospiker.games import run_car_game, run_dino_game, run_flappy_game
from neurospiker.ui import load_fonts as load_game_fonts

WIN_W, WIN_H = 1280, 740
FOOTER_Y = WIN_H - 46


# =====================================================================
# 1. PALETA DUAL-THEME CYBERPUNK TELEMETRY (CONMUTABLE CON TECLA T)
# =====================================================================

CYBER_THEME: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "dark": {
        "bg": (9, 10, 18),                  # #090A12 Vacío cyber profundo
        "grid_dots": (30, 36, 56),          # Puntos 24px sutiles
        "horizon_grid": (24, 40, 62),       # Rejilla perspectiva sutil
        "fg_primary": (232, 240, 252),      # Blanco frío HUD
        "fg_muted": (110, 126, 156),        # Acero técnico
        "neon_cyan": (0, 240, 255),         # #00F0FF Cian neón principal
        "neon_magenta": (255, 42, 133),     # #FF2A85 Magenta cyber / threshold
        "neon_green": (57, 255, 136),       # #39FF88 Verde neural activo
        "neon_amber": (255, 188, 36),       # #FFBC24 Ámbar táctico
        "hairline": (38, 52, 76),           # Divisores finos 1px
    },
    "light": {
        "bg": (242, 240, 234),              # #F2F0EA Papel táctico laboratorio
        "grid_dots": (208, 204, 194),       # Puntos papel milimétrico
        "horizon_grid": (214, 210, 198),    # Perspectiva sutil clara
        "fg_primary": (16, 18, 26),         # Tinta carbón profunda
        "fg_muted": (92, 96, 108),          # Gris técnico
        "neon_cyan": (0, 118, 196),         # Cobalto eléctrico alto contraste
        "neon_magenta": (220, 18, 86),      # Carmesí cyber
        "neon_green": (16, 138, 72),        # Esmeralda bio-señal
        "neon_amber": (194, 110, 0),        # Ámbar técnico
        "hairline": (196, 192, 182),        # Divisores finos 1px
    },
}


def load_cyber_fonts() -> Dict[str, pygame.font.Font]:
    mono = "jetbrainsmono,firacode,dejavusansmono,liberationmono,consolas,monospace"
    return {
        "score": pygame.font.SysFont(mono, 48, bold=True),
        "hero": pygame.font.SysFont(mono, 32, bold=True),
        "index": pygame.font.SysFont(mono, 34, bold=True),
        "title": pygame.font.SysFont(mono, 23, bold=True),
        "h2": pygame.font.SysFont(mono, 19, bold=True),
        "mono_b": pygame.font.SysFont(mono, 15, bold=True),
        "mono": pygame.font.SysFont(mono, 14),
        "micro": pygame.font.SysFont(mono, 12),
    }


def build_cyber_backdrop(theme_name: str) -> pygame.Surface:
    """Pre-renderiza dot-grid 24px + horizonte perspectiva sutil + scanlines tenues."""
    pal = CYBER_THEME[theme_name]
    surf = pygame.Surface((WIN_W, WIN_H))
    surf.fill(pal["bg"])

    hor_y = 485
    vp_x = int(WIN_W * 0.68)
    grid_col = pal["horizon_grid"]
    for i in range(1, 9):
        frac = (i / 8.0) ** 1.85
        yy = int(hor_y + frac * (FOOTER_Y - hor_y))
        pygame.draw.line(surf, grid_col, (0, yy), (WIN_W, yy), 1)
    for k in range(-9, 10):
        bx = vp_x + k * 155
        pygame.draw.aaline(surf, grid_col, (vp_x, hor_y), (bx, FOOTER_Y))

    dot_col = pal["grid_dots"]
    for y in range(12, WIN_H, 24):
        for x in range(12, WIN_W, 24):
            surf.set_at((x, y), dot_col)
            surf.set_at((x + 1, y), dot_col)

    if theme_name == "dark":
        scan = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        for y in range(0, WIN_H, 4):
            pygame.draw.line(scan, (0, 0, 0, 24), (0, y), (WIN_W, y), 1)
        surf.blit(scan, (0, 0))

    return surf


def build_feathered_circle_mask(size: int = 310, inner_r: float = 96.0, outer_r: float = 152.0) -> np.ndarray:
    """Máscara alfa radial suave (smoothstep) para bordes circulares difuminados."""
    yy, xx = np.ogrid[:size, :size]
    c = (size - 1) / 2.0
    dist = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    t = np.clip((dist - inner_r) / max(1.0, outer_r - inner_r), 0.0, 1.0)
    alpha = 1.0 - (t * t * (3.0 - 2.0 * t))
    return (alpha * 255.0).astype(np.uint8)


# =====================================================================
# 2. PRIMITIVAS CYBER-TELEMETRY (SIN CAJAS)
# =====================================================================

def draw_glow_polyline(
    surface: pygame.Surface,
    pts: List[Tuple[float, float]],
    color: Tuple[int, int, int],
    is_dark: bool,
    closed: bool = False,
    thickness: int = 2,
):
    if len(pts) < 2:
        return
    if is_dark:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        pad = 10
        x0, y0 = int(min(xs)) - pad, int(min(ys)) - pad
        w = max(4, int(max(xs) - min(xs)) + pad * 2)
        h = max(4, int(max(ys) - min(ys)) + pad * 2)
        glow = pygame.Surface((w, h), pygame.SRCALPHA)
        loc = [(p[0] - x0, p[1] - y0) for p in pts]
        pygame.draw.lines(glow, (*color, 36), closed, loc, thickness + 6)
        pygame.draw.lines(glow, (*color, 70), closed, loc, thickness + 2)
        surface.blit(glow, (x0, y0))

    pygame.draw.aalines(surface, color, closed, pts)
    if thickness >= 2:
        shifted = [(p[0], p[1] + 1.0) for p in pts]
        pygame.draw.aalines(surface, color, closed, shifted)


def draw_cyber_reticle(surface: pygame.Surface, cx: int, cy: int, radius: int, color: Tuple[int, int, int], t: float):
    pygame.gfxdraw.aacircle(surface, cx, cy, radius, color)
    r_out = radius + 5
    for k in range(4):
        ang = t * 1.4 + k * (math.pi / 2)
        x1 = cx + math.cos(ang) * (radius + 2)
        y1 = cy + math.sin(ang) * (radius + 2)
        x2 = cx + math.cos(ang) * (r_out + 4)
        y2 = cy + math.sin(ang) * (r_out + 4)
        pygame.draw.aaline(surface, color, (x1, y1), (x2, y2))
    pygame.gfxdraw.filled_circle(surface, cx, cy, 2, color)


def draw_dashed_hline(surface, x0: int, x1: int, y: int, color, dash: int = 8, gap: int = 6):
    x = x0
    while x < x1:
        pygame.draw.line(surface, color, (x, y), (min(x + dash, x1), y), 1)
        x += dash + gap


def draw_tick_ruler(surface, x0: int, x1: int, y: int, color, step: int = 24, major_every: int = 5):
    pygame.draw.line(surface, color, (x0, y), (x1, y), 1)
    idx = 0
    for x in range(x0, x1 + 1, step):
        h = 7 if (idx % major_every == 0) else 3
        pygame.draw.line(surface, color, (x, y), (x, y + h), 1)
        idx += 1


def draw_corner_brackets(surface, rect: pygame.Rect, color, length: int = 12):
    x0, y0, x1, y1 = rect.left, rect.top, rect.right, rect.bottom
    pygame.draw.line(surface, color, (x0, y0), (x0 + length, y0), 2)
    pygame.draw.line(surface, color, (x0, y0), (x0, y0 + length), 2)
    pygame.draw.line(surface, color, (x1 - length, y1), (x1, y1), 2)
    pygame.draw.line(surface, color, (x1, y1 - length), (x1, y1), 2)


# =====================================================================
# 3. PORTADAS ANIMADAS FIELES A CADA MINIJUEGO (CÍRCULO DIFUMINADO)
# =====================================================================

def _scene_flappy(surf: pygame.Surface, t: float, level_01: float):
    w, h = surf.get_size()
    ground_y = h - 68

    surf.fill((118, 198, 232))
    scroll = (t * 28.0) % (w + 120)
    for bx, cy, cw in ((60, 64, 62), (200, 48, 50), (310, 86, 56)):
        cx = int((bx - scroll) % (w + 120)) - 60
        pygame.draw.rect(surf, (242, 248, 255), (cx, cy, cw, 16), border_radius=8)
        pygame.draw.rect(surf, (242, 248, 255), (cx + 10, cy - 8, cw // 2, 12), border_radius=6)

    for hx in (-20, 100, 220):
        pygame.draw.ellipse(surf, (104, 178, 134), (hx, ground_y - 38, 150, 80))

    pipe_x = int(w - ((t * 62.0) % (w + 80)))
    for px, gap_y in ((pipe_x, 134), ((pipe_x + 180) % (w + 80) - 40, 164)):
        pw, gap_h = 42, 86
        top_h = max(0, gap_y - gap_h // 2)
        bot_y = gap_y + gap_h // 2
        bot_h = max(0, ground_y - bot_y)
        pygame.draw.rect(surf, (74, 186, 68), (px, 0, pw, top_h))
        pygame.draw.rect(surf, (128, 224, 106), (px + 5, 0, 6, top_h))
        pygame.draw.rect(surf, (30, 54, 28), (px, 0, pw, top_h), 2)
        pygame.draw.rect(surf, (74, 186, 68), (px - 4, top_h - 16, pw + 8, 16))
        pygame.draw.rect(surf, (30, 54, 28), (px - 4, top_h - 16, pw + 8, 16), 2)
        pygame.draw.rect(surf, (74, 186, 68), (px, bot_y, pw, bot_h))
        pygame.draw.rect(surf, (128, 224, 106), (px + 5, bot_y, 6, bot_h))
        pygame.draw.rect(surf, (30, 54, 28), (px, bot_y, pw, bot_h), 2)
        pygame.draw.rect(surf, (74, 186, 68), (px - 4, bot_y, pw + 8, 16))
        pygame.draw.rect(surf, (30, 54, 28), (px - 4, bot_y, pw + 8, 16), 2)

    pygame.draw.rect(surf, (218, 206, 148), (0, ground_y, w, h - ground_y))
    pygame.draw.rect(surf, (112, 194, 72), (0, ground_y, w, 10))
    pygame.draw.line(surf, (52, 92, 42), (0, ground_y), (w, ground_y), 2)
    g_sc = (t * 62.0) % 26
    for gx in range(-26, w + 26, 26):
        x = int(gx - g_sc)
        pygame.draw.polygon(surf, (86, 164, 58), [(x, ground_y + 2), (x + 11, ground_y + 2), (x + 5, ground_y + 10), (x - 6, ground_y + 10)])

    bx = w // 2 - 20
    by = int(146 + math.sin(t * 4.5) * 12 - level_01 * 36)
    pygame.draw.ellipse(surf, (44, 34, 24), (bx - 18, by - 14, 34, 28))
    pygame.draw.ellipse(surf, (248, 200, 56), (bx - 16, by - 12, 30, 24))
    pygame.draw.ellipse(surf, (255, 238, 168), (bx - 10, by - 1, 18, 10))
    pygame.draw.polygon(surf, (44, 34, 24), [(bx + 10, by - 4), (bx + 26, by + 2), (bx + 10, by + 8)])
    pygame.draw.polygon(surf, (242, 100, 48), [(bx + 11, by - 2), (bx + 22, by + 2), (bx + 11, by + 6)])
    pygame.draw.circle(surf, (44, 34, 24), (bx + 6, by - 5), 5)
    pygame.draw.circle(surf, (255, 255, 255), (bx + 6, by - 5), 3)
    pygame.draw.circle(surf, (44, 34, 24), (bx + 7, by - 5), 2)
    wy = by - 2 + int(math.sin(t * 11.0) * 4)
    pygame.draw.ellipse(surf, (44, 34, 24), (bx - 12, wy, 16, 10))
    pygame.draw.ellipse(surf, (255, 250, 224), (bx - 10, wy + 2, 12, 6))


def _scene_dino(surf: pygame.Surface, t: float, level_01: float):
    w, h = surf.get_size()
    ground_y = h - 86

    surf.fill((244, 246, 250))
    fg = (62, 66, 74)
    bg = (244, 246, 250)

    c_sc = (t * 24.0) % (w + 100)
    for bx, cy in ((80, 78), (220, 62)):
        cx = int((bx - c_sc) % (w + 100)) - 50
        pygame.draw.rect(surf, (214, 220, 228), (cx, cy, 50, 12), border_radius=6)
        pygame.draw.rect(surf, (214, 220, 228), (cx + 12, cy - 7, 24, 10), border_radius=5)

    pygame.draw.line(surf, fg, (0, ground_y), (w, ground_y), 2)
    g_sc = (t * 124.0) % 38
    for gx in range(-38, w + 38, 38):
        px = int(gx - g_sc)
        pygame.draw.line(surf, fg, (px, ground_y + 9), (px + 10, ground_y + 9), 2)
        pygame.draw.line(surf, fg, (px + 20, ground_y + 16), (px + 25, ground_y + 16), 2)

    cx = int(w - ((t * 124.0) % (w + 70)))
    pygame.draw.rect(surf, fg, (cx, ground_y - 44, 9, 44))
    pygame.draw.rect(surf, fg, (cx - 7, ground_y - 30, 5, 14))
    pygame.draw.rect(surf, fg, (cx - 7, ground_y - 18, 9, 4))
    pygame.draw.rect(surf, fg, (cx + 11, ground_y - 34, 5, 14))
    pygame.draw.rect(surf, fg, (cx + 7, ground_y - 22, 9, 4))

    jump = int(max(0.0, math.sin(t * 2.8)) * 40 + level_01 * 50)
    dx, dy = 96, ground_y - 46 - jump
    pygame.draw.rect(surf, fg, (dx + 8, dy + 16, 22, 20))
    pygame.draw.rect(surf, fg, (dx + 4, dy + 20, 8, 12))
    pygame.draw.rect(surf, fg, (dx, dy + 18, 6, 8))
    pygame.draw.rect(surf, fg, (dx - 4, dy + 14, 5, 6))
    pygame.draw.rect(surf, fg, (dx + 18, dy, 22, 16))
    pygame.draw.rect(surf, fg, (dx + 24, dy + 13, 12, 4))
    pygame.draw.rect(surf, fg, (dx + 28, dy + 22, 7, 4))
    pygame.draw.rect(surf, fg, (dx + 33, dy + 24, 3, 4))
    pygame.draw.rect(surf, bg, (dx + 24, dy + 4, 4, 4))
    if int(t * 12) % 2 == 0:
        pygame.draw.rect(surf, fg, (dx + 11, dy + 36, 5, 10))
        pygame.draw.rect(surf, fg, (dx + 21, dy + 36, 5, 6))
    else:
        pygame.draw.rect(surf, fg, (dx + 11, dy + 36, 5, 6))
        pygame.draw.rect(surf, fg, (dx + 21, dy + 36, 5, 10))


def _scene_car(surf: pygame.Surface, t: float, level_01: float):
    w, h = surf.get_size()
    road_top, road_bot = 70, h - 70
    road_h = road_bot - road_top

    surf.fill((60, 140, 68))
    pygame.draw.rect(surf, (226, 230, 236), (0, road_top - 7, w, 7))
    pygame.draw.rect(surf, (226, 230, 236), (0, road_bot, w, 7))
    sc = (t * 135.0) % 52
    for bx in range(-52, w + 52, 52):
        px = int(bx - sc)
        pygame.draw.rect(surf, (214, 58, 58), (px, road_top - 7, 26, 7))
        pygame.draw.rect(surf, (214, 58, 58), (px, road_bot, 26, 7))

    pygame.draw.rect(surf, (52, 58, 68), (0, road_top, w, road_h))
    for frac in (1 / 3, 2 / 3):
        ly = int(road_top + road_h * frac)
        for bx in range(-52, w + 52, 52):
            px = int(bx - sc)
            pygame.draw.rect(surf, (230, 206, 92), (px, ly - 2, 26, 4), border_radius=2)

    obj_sc = (t * 135.0) % (w + 130)
    for k in range(3):
        mx = int((w + 30 + k * 32 - obj_sc) % (w + 130)) - 35
        my = int(road_top + 38 + math.sin(k * 0.9) * 14)
        pygame.draw.circle(surf, (184, 134, 11), (mx, my), 9)
        pygame.draw.circle(surf, (255, 214, 58), (mx, my), 7)
    cone_x = int((w + 145 - obj_sc) % (w + 130)) - 35
    cone_y = road_bot - 32
    pygame.draw.rect(surf, (235, 108, 36), (cone_x - 10, cone_y - 10, 20, 20), border_radius=4)
    pygame.draw.circle(surf, (245, 245, 245), (cone_x, cone_y), 4)

    car = pygame.Surface((58, 32), pygame.SRCALPHA)
    for wx, wy in ((9, 1), (37, 1), (9, 25), (37, 25)):
        pygame.draw.rect(car, (26, 28, 32), (wx, wy, 11, 6), border_radius=2)
    pygame.draw.rect(car, (220, 48, 56), (4, 4, 48, 24), border_radius=7)
    pygame.draw.rect(car, (245, 247, 250), (8, 14, 40, 4))
    pygame.draw.polygon(car, (132, 206, 245), [(30, 7), (40, 9), (40, 23), (30, 25)])
    pygame.draw.rect(car, (255, 244, 164), (49, 7, 4, 5), border_radius=2)
    pygame.draw.rect(car, (255, 244, 164), (49, 20, 4, 5), border_radius=2)

    off_y = (level_01 - 0.45) * 98 + math.sin(t * 2.2) * 14
    cy = max(road_top + 24, min(road_bot - 24, h // 2 + off_y))
    angle = max(-22.0, min(22.0, -(level_01 - 0.45) * 28.0))
    rot = pygame.transform.rotate(car, angle)
    surf.blit(rot, rot.get_rect(center=(112, int(cy))).topleft)


GAME_CATALOG = [
    {
        "idx": "01",
        "id": "flappy",
        "code": "FLAPPY BIRD",
        "sub": "PULSOS RÁPIDOS  //  ENV 50MS  //  SALTITOS",
        "cal_short": "4S REPOSO + 5S PULSOS CORTOS",
        "cal_phase2_title": "FASE 2 // PULSOS RÁPIDOS",
        "cal_phase2_hint": "Haz 3 o 4 pulsos musculares cortos y rápidos (como aleteos).",
        "env_ms": 50.0,
        "sim_mode": "burst",
        "scene": _scene_flappy,
        "runner": run_flappy_game,
    },
    {
        "idx": "02",
        "id": "dino",
        "code": "DINO RUNNER",
        "sub": "UMBRAL + HISTÉRESIS  //  ENV 60MS  //  SALTO FIRME",
        "cal_short": "4S REPOSO + 5S CONTRACCIONES FIRMES",
        "cal_phase2_title": "FASE 2 // CONTRACCIONES FIRMES",
        "cal_phase2_hint": "Haz 2 o 3 contracciones firmes y breves (como para saltar).",
        "env_ms": 60.0,
        "sim_mode": "burst",
        "scene": _scene_dino,
        "runner": run_dino_game,
    },
    {
        "idx": "03",
        "id": "car",
        "code": "CAR STEERING",
        "sub": "CONTROL CONTINUO  //  ENV 120MS  //  REPOSO ↑ FUERZA ↓",
        "cal_short": "4S REPOSO + 5S FUERZA SOSTENIDA",
        "cal_phase2_title": "FASE 2 // FUERZA SOSTENIDA",
        "cal_phase2_hint": "Sostén una contracción firme y cómoda (~70%) durante 3–4 segundos.",
        "env_ms": 120.0,
        "sim_mode": "continuous",
        "scene": _scene_car,
        "runner": run_car_game,
    },
]


# =====================================================================
# 4. APLICACIÓN PRINCIPAL NEUROSPIKER GAMES
# =====================================================================

class NeuroSpikerApp:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        pygame.display.set_caption("NeuroSpiker Games")
        self.clock = pygame.time.Clock()
        self.fonts = load_cyber_fonts()
        self.game_fonts = load_game_fonts()

        self.theme_name = "dark"
        self.backdrops = {
            "dark": build_cyber_backdrop("dark"),
            "light": build_cyber_backdrop("light"),
        }

        self.preview_size = 310
        self.preview_surf = pygame.Surface((self.preview_size, self.preview_size), pygame.SRCALPHA)
        self.feather_mask = build_feathered_circle_mask(self.preview_size, inner_r=96.0, outer_r=152.0)

        # Configuración global compartida con los 3 juegos reales
        self.cfg: Dict[str, Any] = {
            "port": None,
            "baudrate": 230400,
            "sample_rate": 5000,
            "num_channels": 1,
            "channel_index": 0,
            "resolution_bits": 14,
            "notch_freq": 60.0,
            "simulate": False,
            "record_csv": True,
        }

        self.calibrations: Dict[str, Dict[str, Any]] = {
            "flappy": {"threshold": 95.0, "release_ratio": 0.55, "calibrated": False},
            "dino": {"threshold": 95.0, "release_ratio": 0.55, "calibrated": False},
            "car": {"rest_level": 35.0, "max_force": 180.0, "mode": "DIRECCION", "calibrated": False},
        }
        self.high_scores: Dict[str, int] = {"flappy": 0, "dino": 0, "car": 0}
        self.last_summary: Optional[Dict[str, Any]] = None

        self.ports: List[PortInfo] = []
        self.selected_port_idx = -1
        self.setup_status = ""
        self.setup_status_col_key = "neon_cyan"

        self.selected_idx = 0
        self.carousel_pos = 0.0
        self.t = 0.0
        self.threshold_preview = 95.0
        self.mvc_ref = 190.0

        self._scan_ports()

    def _scan_ports(self):
        self.ports = listar_puertos_serial()
        auto = detectar_spikerbox()
        self.selected_port_idx = -1
        if self.cfg["port"]:
            for i, p in enumerate(self.ports):
                if p.device == self.cfg["port"]:
                    self.selected_port_idx = i
                    break
        if self.selected_port_idx == -1 and auto:
            for i, p in enumerate(self.ports):
                if p.device == auto:
                    self.selected_port_idx = i
                    self.cfg["port"] = p.device
                    break
        if self.selected_port_idx == -1 and self.ports:
            self.selected_port_idx = 0
            self.cfg["port"] = self.ports[0].device

        if any(p.is_backyard_brains for p in self.ports):
            self.cfg["simulate"] = False
            self.setup_status = f"SPIKERBOX DETECTADO AUTOMÁTICAMENTE EN {self.cfg['port']}"
            self.setup_status_col_key = "neon_green"
        elif self.ports:
            self.setup_status = f"{len(self.ports)} PUERTO(S) ENCONTRADO(S) // ELIGE UNO O ACTIVA SIMULADOR"
            self.setup_status_col_key = "neon_amber"
        else:
            self.cfg["simulate"] = True
            self.setup_status = "NO SE DETECTÓ SPIKERBOX USB // MODO SIMULADOR LISTO"
            self.setup_status_col_key = "neon_amber"

    def _create_stream(self, env_ms: float = 65.0, sim_mode: str = "burst") -> HumanSpikerBoxStream:
        return HumanSpikerBoxStream(
            port=self.cfg["port"],
            baudrate=self.cfg["baudrate"],
            sample_rate=self.cfg["sample_rate"],
            num_channels=self.cfg["num_channels"],
            channel_index=self.cfg["channel_index"],
            resolution_bits=self.cfg["resolution_bits"],
            simulate=self.cfg["simulate"],
            sim_mode=sim_mode,
            notch_freq=self.cfg["notch_freq"],
            env_window_ms=env_ms,
        )

    def _render_header(self, pal, is_dark, mouse_pos, sub: str, aux_txt: str, aux_col, r_theme, r_hdr_aux):
        glitch = 2 if (int(self.t * 3.0) % 19 == 0) else 0
        if is_dark:
            self.screen.blit(self.fonts["hero"].render("NEUROSPIKER", True, pal["neon_magenta"]), (42 - glitch, 16))
            self.screen.blit(self.fonts["hero"].render("NEUROSPIKER", True, pal["neon_cyan"]), (44 + glitch, 16))
        self.screen.blit(self.fonts["hero"].render("NEUROSPIKER", True, pal["fg_primary"]), (43, 16))
        self.screen.blit(self.fonts["micro"].render(sub, True, pal["neon_cyan"]), (276, 29))

        thm_txt = f"[T] TEMA: {self.theme_name.upper()}"
        self.screen.blit(self.fonts["micro"].render(aux_txt, True, aux_col), (r_hdr_aux.x, 26))
        self.screen.blit(
            self.fonts["micro"].render(thm_txt, True, pal["neon_cyan"] if r_theme.collidepoint(mouse_pos) else pal["fg_primary"]),
            (r_theme.x, 26),
        )
        draw_tick_ruler(self.screen, 40, WIN_W - 40, 62, pal["hairline"], step=32, major_every=4)

    def _render_footer(self, pal, left_txt: str, left_col, right_hint: str):
        pygame.draw.line(self.screen, pal["hairline"], (40, FOOTER_Y), (WIN_W - 40, FOOTER_Y), 1)
        self.screen.blit(self.fonts["micro"].render(left_txt[:96], True, left_col), (40, FOOTER_Y + 14))
        rh = self.fonts["micro"].render(right_hint, True, pal["fg_muted"])
        self.screen.blit(rh, (WIN_W - 40 - rh.get_width(), FOOTER_Y + 14))

    # -----------------------------------------------------------------
    # PANTALLA 00: CONFIGURACIÓN DEL SPIKERBOX Y REGISTRO EMG EN VIVO
    # -----------------------------------------------------------------
    def setup_screen(self) -> str:
        stream: Optional[HumanSpikerBoxStream] = None

        def stop_test():
            nonlocal stream
            if stream is not None:
                stream.stop()
                stream = None

        def start_test():
            nonlocal stream
            stop_test()
            try:
                stream = self._create_stream(env_ms=65.0, sim_mode="burst")
                if self.cfg["simulate"]:
                    stream.set_sim_auto_bursts(True)
                stream.start()
                self.setup_status = (
                    "SIMULADOR ACTIVO // PULSA [ESPACIO] PARA INYECTAR PULSO"
                    if self.cfg["simulate"]
                    else f"CONEXIÓN USB ACTIVA // ESCUCHANDO EN {self.cfg['port']}"
                )
                self.setup_status_col_key = "neon_green"
            except Exception as e:
                stream = None
                self.setup_status = f"ERROR DE CONEXIÓN // {str(e)[:66]}"
                self.setup_status_col_key = "neon_magenta"

        r_theme = pygame.Rect(WIN_W - 210, 18, 174, 28)
        r_hdr_aux = pygame.Rect(WIN_W - 436, 18, 212, 28)
        r_sim_toggle = pygame.Rect(48, 146, 514, 40)
        r_rescan = pygame.Rect(388, 204, 174, 26)
        r_notch = pygame.Rect(48, 434, 248, 36)
        r_bits = pygame.Rect(314, 434, 248, 36)
        r_csv = pygame.Rect(48, 484, 248, 36)
        r_test_btn = pygame.Rect(48, 554, 248, 44)
        r_enter_hub = pygame.Rect(314, 554, 248, 44)

        try:
            while True:
                dt = min(self.clock.tick(60) / 1000.0, 0.05)
                self.t += dt
                pal = CYBER_THEME[self.theme_name]
                is_dark = self.theme_name == "dark"
                mouse_pos = pygame.mouse.get_pos()

                stream_on = stream is not None and stream.is_running
                env_now = stream.current_envelope if stream_on and stream else 0.0
                fs_eff = stream.get_effective_fs() if stream_on and stream else 0.0
                mvc_pct = min(100.0, (env_now / max(self.mvc_ref, 30.0)) * 100.0)

                visible_ports = self.ports[:5]
                port_rects = [pygame.Rect(68, 240 + i * 34, 494, 28) for i in range(len(visible_ports))]

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        return "quit"
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_ESCAPE:
                            return "quit"
                        elif event.key == pygame.K_t:
                            self.theme_name = "light" if self.theme_name == "dark" else "dark"
                        elif event.key == pygame.K_m:
                            stop_test()
                            self.cfg["simulate"] = not self.cfg["simulate"]
                        elif event.key == pygame.K_r:
                            stop_test()
                            self._scan_ports()
                        elif event.key == pygame.K_p:
                            stop_test() if stream_on else start_test()
                        elif event.key == pygame.K_SPACE and stream_on and self.cfg["simulate"] and stream:
                            stream.inject_simulated_burst(0.24)
                        elif event.key == pygame.K_RETURN:
                            if self.cfg["simulate"] or self.cfg["port"]:
                                stop_test()
                                return "hub"
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if r_theme.collidepoint(event.pos):
                            self.theme_name = "light" if self.theme_name == "dark" else "dark"
                        elif r_hdr_aux.collidepoint(event.pos) or r_sim_toggle.collidepoint(event.pos):
                            stop_test()
                            self.cfg["simulate"] = not self.cfg["simulate"]
                            self.setup_status = (
                                "MODO SIMULADOR ACTIVO // NO SE REQUIERE USB"
                                if self.cfg["simulate"]
                                else f"MODO USB ACTIVO // PUERTO: {self.cfg['port'] or 'NINGUNO'}"
                            )
                            self.setup_status_col_key = "neon_amber" if self.cfg["simulate"] else "neon_cyan"
                        elif r_rescan.collidepoint(event.pos):
                            stop_test()
                            self._scan_ports()
                        elif r_notch.collidepoint(event.pos):
                            self.cfg["notch_freq"] = 50.0 if self.cfg["notch_freq"] == 60.0 else 60.0
                            if stream_on:
                                start_test()
                        elif r_bits.collidepoint(event.pos):
                            self.cfg["resolution_bits"] = 10 if self.cfg["resolution_bits"] == 14 else 14
                            if stream_on:
                                start_test()
                        elif r_csv.collidepoint(event.pos):
                            self.cfg["record_csv"] = not self.cfg["record_csv"]
                        elif r_test_btn.collidepoint(event.pos):
                            if stream_on:
                                stop_test()
                                self.setup_status = "PRUEBA DE SEÑAL DETENIDA"
                                self.setup_status_col_key = "fg_muted"
                            else:
                                start_test()
                        elif r_enter_hub.collidepoint(event.pos):
                            if self.cfg["simulate"] or self.cfg["port"]:
                                stop_test()
                                return "hub"
                            self.setup_status = "SELECCIONA UN PUERTO O ACTIVA EL MODO SIMULADOR"
                            self.setup_status_col_key = "neon_magenta"
                        elif not self.cfg["simulate"]:
                            for i, pr in enumerate(port_rects):
                                if pr.collidepoint(event.pos):
                                    self.selected_port_idx = i
                                    self.cfg["port"] = visible_ports[i].device
                                    stop_test()
                                    self.setup_status = f"PUERTO SELECCIONADO // {self.cfg['port']}"
                                    self.setup_status_col_key = "neon_cyan"

                # Render Setup
                self.screen.blit(self.backdrops[self.theme_name], (0, 0))
                aux_txt = f"[M] MODO: {'SIMULADOR' if self.cfg['simulate'] else 'USB REAL'}"
                aux_col = pal["neon_amber"] if self.cfg["simulate"] else pal["neon_green"]
                self._render_header(pal, is_dark, mouse_pos, "// 00 CONFIGURACIÓN SPIKERBOX", aux_txt, aux_col, r_theme, r_hdr_aux)

                self.screen.blit(self.fonts["title"].render("00 // CONEXIÓN DEL SPIKERBOX", True, pal["fg_primary"]), (48, 92))

                sim_hov = r_sim_toggle.collidepoint(mouse_pos)
                if sim_hov:
                    draw_cyber_reticle(self.screen, r_sim_toggle.x + 10, r_sim_toggle.centery, 6, pal["neon_cyan"], self.t)
                self.screen.blit(self.fonts["mono_b"].render("01", True, pal["neon_cyan"]), (r_sim_toggle.x + 26, r_sim_toggle.y + 10))
                self.screen.blit(self.fonts["mono"].render("FUENTE EMG", True, pal["fg_primary"]), (r_sim_toggle.x + 62, r_sim_toggle.y + 11))
                src_val = "SIMULADOR (SIN HARDWARE)" if self.cfg["simulate"] else "HUMAN SPIKERBOX (USB)"
                self.screen.blit(self.fonts["mono_b"].render(src_val, True, aux_col), (r_sim_toggle.x + 206, r_sim_toggle.y + 10))
                pygame.draw.line(self.screen, pal["neon_cyan"] if sim_hov else pal["hairline"], (r_sim_toggle.x + 26, r_sim_toggle.bottom), (r_sim_toggle.right, r_sim_toggle.bottom), 1)

                self.screen.blit(self.fonts["mono_b"].render("02", True, pal["neon_cyan"]), (74, 208))
                self.screen.blit(self.fonts["mono"].render("PUERTOS SERIALES", True, pal["fg_primary"]), (110, 209))
                res_col = pal["neon_cyan"] if r_rescan.collidepoint(mouse_pos) else pal["fg_muted"]
                self.screen.blit(self.fonts["micro"].render("↻ AUTODETECTAR [R]", True, res_col), (r_rescan.x + 14, r_rescan.y + 5))

                if self.cfg["simulate"]:
                    self.screen.blit(self.fonts["mono"].render("// SIMULADOR ACTIVO — SIN PUERTO USB", True, pal["neon_amber"]), (78, 266))
                    self.screen.blit(self.fonts["micro"].render("HAZ CLIC EN '01 FUENTE EMG' CUANDO CONECTES TU SPIKERBOX", True, pal["fg_muted"]), (78, 294))
                elif not visible_ports:
                    self.screen.blit(self.fonts["mono"].render("// NO SE DETECTARON PUERTOS SERIALES", True, pal["neon_magenta"]), (78, 266))
                    self.screen.blit(self.fonts["micro"].render("CONECTA EL SPIKERBOX, CIERRA SPIKE RECORDER Y PULSA [R]", True, pal["fg_muted"]), (78, 294))
                else:
                    for i, (p, pr) in enumerate(zip(visible_ports, port_rects)):
                        is_sel = i == self.selected_port_idx
                        hov = pr.collidepoint(mouse_pos)
                        mark = "▸ " if is_sel else "  "
                        col = pal["neon_green"] if p.is_backyard_brains else (pal["neon_cyan"] if (is_sel or hov) else pal["fg_muted"])
                        self.screen.blit(self.fonts["micro"].render(f"{mark}{p.label[:56]}", True, col), (pr.x, pr.y + 6))
                        if is_sel:
                            pygame.draw.line(self.screen, col, (pr.x, pr.bottom - 2), (pr.right, pr.bottom - 2), 1)

                for rect, idx_s, key_s, val_s, vcol in (
                    (r_notch, "03", "NOTCH", f"{int(self.cfg['notch_freq'])} HZ", pal["fg_primary"]),
                    (r_bits, "04", "ADC", f"{self.cfg['resolution_bits']}-BIT", pal["fg_primary"]),
                    (r_csv, "05", "LOG CSV", "ACTIVO" if self.cfg["record_csv"] else "OFF", pal["neon_green"] if self.cfg["record_csv"] else pal["fg_muted"]),
                ):
                    hov = rect.collidepoint(mouse_pos)
                    self.screen.blit(self.fonts["mono_b"].render(idx_s, True, pal["neon_cyan"] if hov else pal["fg_muted"]), (rect.x + 8, rect.y + 9))
                    self.screen.blit(self.fonts["micro"].render(key_s, True, pal["fg_muted"]), (rect.x + 42, rect.y + 11))
                    self.screen.blit(self.fonts["mono_b"].render(val_s, True, vcol), (rect.x + 126, rect.y + 9))
                    pygame.draw.line(self.screen, pal["neon_cyan"] if hov else pal["hairline"], (rect.x + 8, rect.bottom), (rect.right, rect.bottom), 1)

                t_hov = r_test_btn.collidepoint(mouse_pos)
                e_hov = r_enter_hub.collidepoint(mouse_pos)
                t_col = pal["neon_magenta"] if stream_on else (pal["neon_cyan"] if t_hov else pal["fg_primary"])
                draw_corner_brackets(self.screen, r_test_btn, t_col, length=10)
                self.screen.blit(
                    self.fonts["mono_b"].render("■ [P] DETENER PRUEBA" if stream_on else "▶ [P] PROBAR SEÑAL", True, t_col),
                    (r_test_btn.x + 22, r_test_btn.y + 13),
                )
                e_col = pal["neon_green"] if e_hov else pal["neon_cyan"]
                draw_corner_brackets(self.screen, r_enter_hub, e_col, length=10)
                self.screen.blit(self.fonts["mono_b"].render("◢ [ENTER] ENTRAR AL HUB →", True, e_col), (r_enter_hub.x + 12, r_enter_hub.y + 13))

                pygame.draw.line(self.screen, pal["hairline"], (600, 90), (600, FOOTER_Y - 22), 1)
                for ty in range(114, FOOTER_Y - 24, 52):
                    pygame.draw.line(self.screen, pal["neon_cyan"], (597, ty), (603, ty), 1)

                # Columna derecha: Registro EMG en vivo (doble traza)
                rx0, rx1 = 636, WIN_W - 44
                rw = rx1 - rx0
                self.screen.blit(self.fonts["micro"].render("REGISTRO EMG EN VIVO // CH01 (VENTANA 2.5S)", True, pal["neon_cyan"]), (rx0, 96))

                t1_top, t1_bot = 132, 312
                t1_mid = (t1_top + t1_bot) // 2
                t1_half = (t1_bot - t1_top) // 2 - 8
                self.screen.blit(self.fonts["micro"].render("EMG FILTRADA [20-450HZ]", True, pal["fg_muted"]), (rx0, t1_top - 4))
                draw_dashed_hline(self.screen, rx0, rx1, t1_mid, pal["hairline"], dash=6, gap=6)
                draw_tick_ruler(self.screen, rx0, rx1, t1_bot, pal["hairline"], step=32, major_every=4)

                t2_top, t2_bot = 350, 526
                t2_h = t2_bot - t2_top - 12
                self.screen.blit(self.fonts["micro"].render("ENVOLVENTE RMS + THRESHOLD", True, pal["fg_muted"]), (rx0, t2_top - 4))
                draw_tick_ruler(self.screen, rx0, rx1, t2_bot, pal["hairline"], step=32, major_every=4)

                if stream_on and stream is not None:
                    _, filt_w, env_w = stream.get_windows(2.5)
                    if filt_w.size > 4:
                        n_pts = 340
                        idx = np.linspace(0, filt_w.size - 1, n_pts).astype(int)
                        yf, ye = filt_w[idx], env_w[idx]
                        xs = np.linspace(rx0, rx1, n_pts)

                        f_peak = max(float(np.max(np.abs(yf))) * 1.15, 80.0)
                        ys_f = t1_mid - np.clip(yf / f_peak, -1.0, 1.0) * t1_half
                        draw_glow_polyline(self.screen, [(float(x), float(y)) for x, y in zip(xs, ys_f)], pal["neon_cyan"], is_dark, thickness=1)

                        e_max = max(self.threshold_preview * 2.1, float(np.max(ye)) * 1.18, 40.0)
                        thr_y = max(t2_top + 14, min(t2_bot - 4, t2_bot - int(min(self.threshold_preview / e_max, 1.0) * t2_h)))
                        draw_dashed_hline(self.screen, rx0, rx1, thr_y, pal["neon_magenta"], dash=8, gap=6)
                        ttag = self.fonts["micro"].render(f"THR {self.threshold_preview:04.0f}", True, pal["neon_magenta"])
                        self.screen.blit(ttag, (rx1 - ttag.get_width(), thr_y - 14))

                        ys_e = t2_bot - np.clip(ye / e_max, 0.0, 1.0) * t2_h
                        seg_pts: List[Tuple[float, float]] = [(float(xs[0]), float(ys_e[0]))]
                        seg_act = bool(ye[0] >= self.threshold_preview)
                        for i in range(1, n_pts):
                            pt = (float(xs[i]), float(ys_e[i]))
                            cur_act = bool(ye[i] >= self.threshold_preview)
                            if cur_act == seg_act:
                                seg_pts.append(pt)
                            else:
                                seg_pts.append(pt)
                                draw_glow_polyline(self.screen, seg_pts, pal["neon_green"] if seg_act else pal["neon_cyan"], is_dark, thickness=2)
                                seg_pts = [pt]
                                seg_act = cur_act
                        draw_glow_polyline(self.screen, seg_pts, pal["neon_green"] if seg_act else pal["neon_cyan"], is_dark, thickness=2)
                else:
                    pygame.draw.line(self.screen, pal["hairline"], (rx0, t1_mid), (rx1, t1_mid), 1)
                    pygame.draw.line(self.screen, pal["hairline"], (rx0, t2_bot - 2), (rx1, t2_bot - 2), 1)
                    off_s = self.fonts["mono"].render("// SIN SEÑAL — PULSA [P] PARA PROBAR EL REGISTRO", True, pal["fg_muted"])
                    self.screen.blit(off_s, (rx0 + rw // 2 - off_s.get_width() // 2, 324))

                metrics = [
                    ("RMS ACTUAL", f"{env_now:05.1f}", pal["neon_green"] if (stream_on and env_now >= self.threshold_preview) else pal["neon_cyan"]),
                    ("FS EFECTIVA", f"{fs_eff:06.1f} HZ", pal["neon_green"] if fs_eff > 100 else pal["fg_muted"]),
                    ("MUESTRAS", f"{(stream.total_samples if stream_on and stream else 0):07d}", pal["fg_primary"]),
                    ("MVC EST.", f"{int(mvc_pct):03d} %", pal["neon_amber"] if stream_on else pal["fg_muted"]),
                ]
                col_w = rw // 4
                for idx, (mk, mv, mc) in enumerate(metrics):
                    mx = rx0 + idx * col_w
                    self.screen.blit(self.fonts["micro"].render(mk, True, pal["fg_muted"]), (mx, 560))
                    self.screen.blit(self.fonts["h2"].render(mv, True, mc), (mx, 582))
                    pygame.draw.line(self.screen, pal["hairline"], (mx, 610), (mx + col_w - 18, 610), 1)

                if self.cfg["simulate"] and stream_on:
                    sp = self.fonts["micro"].render("MODO SIMULADOR // PULSA [ESPACIO] PARA INYECTAR PULSO EMG", True, pal["neon_amber"])
                    self.screen.blit(sp, (rx0 + rw // 2 - sp.get_width() // 2, 636))

                self._render_footer(pal, self.setup_status, pal[self.setup_status_col_key], "[T] TEMA  ·  [ESC] SALIR")
                pygame.display.flip()
        finally:
            stop_test()

    # -----------------------------------------------------------------
    # PANTALLA 01: HUB CARRUSEL CON PORTADAS CIRCULARES DIFUMINADAS
    # -----------------------------------------------------------------
    def hub_screen(self) -> Tuple[str, Optional[str]]:
        r_theme = pygame.Rect(WIN_W - 210, 18, 174, 28)
        r_hdr_aux = pygame.Rect(WIN_W - 436, 18, 212, 28)
        r_prev = pygame.Rect(48, 274, 54, 72)
        r_next = pygame.Rect(WIN_W - 102, 274, 54, 72)
        r_cal = pygame.Rect(WIN_W // 2 - 246, 594, 232, 44)
        r_launch = pygame.Rect(WIN_W // 2 + 14, 594, 232, 44)

        while True:
            dt = min(self.clock.tick(60) / 1000.0, 0.05)
            self.t += dt
            pal = CYBER_THEME[self.theme_name]
            is_dark = self.theme_name == "dark"
            mouse_pos = pygame.mouse.get_pos()

            diff = ((self.selected_idx - self.carousel_pos + 1.5) % 3.0) - 1.5
            self.carousel_pos = (self.carousel_pos + diff * (1.0 - math.exp(-dt * 11.0))) % 3.0

            carousel_slots = []
            for i in range(3):
                rel = ((i - self.carousel_pos + 1.5) % 3.0) - 1.5
                sc = 1.0 - 0.36 * min(abs(rel), 1.0)
                cx_i = int(WIN_W // 2 + rel * 375)
                cy_i = int(276 + abs(rel) * 32)
                rad_i = int((self.preview_size * sc) * 0.46)
                carousel_slots.append((i, rel, sc, cx_i, cy_i, rad_i))

            sel = GAME_CATALOG[self.selected_idx]

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return ("quit", None)
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        return ("quit", None)
                    elif event.key == pygame.K_t:
                        self.theme_name = "light" if self.theme_name == "dark" else "dark"
                    elif event.key == pygame.K_h:
                        return ("setup", None)
                    elif event.key in (pygame.K_LEFT, pygame.K_UP):
                        self.selected_idx = (self.selected_idx - 1) % 3
                    elif event.key in (pygame.K_RIGHT, pygame.K_DOWN):
                        self.selected_idx = (self.selected_idx + 1) % 3
                    elif event.key == pygame.K_c:
                        return ("calibrate", sel["id"])
                    elif event.key == pygame.K_RETURN:
                        return ("play", sel["id"])
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if r_theme.collidepoint(event.pos):
                        self.theme_name = "light" if self.theme_name == "dark" else "dark"
                    elif r_hdr_aux.collidepoint(event.pos):
                        return ("setup", None)
                    elif r_prev.collidepoint(event.pos):
                        self.selected_idx = (self.selected_idx - 1) % 3
                    elif r_next.collidepoint(event.pos):
                        self.selected_idx = (self.selected_idx + 1) % 3
                    elif r_cal.collidepoint(event.pos):
                        return ("calibrate", sel["id"])
                    elif r_launch.collidepoint(event.pos):
                        return ("play", sel["id"])
                    else:
                        for i, _, _, cx_i, cy_i, rad_i in carousel_slots:
                            if math.hypot(event.pos[0] - cx_i, event.pos[1] - cy_i) <= rad_i:
                                self.selected_idx = i
                                break

            # Render Hub Carrusel
            self.screen.blit(self.backdrops[self.theme_name], (0, 0))
            aux_col = pal["neon_cyan"] if r_hdr_aux.collidepoint(mouse_pos) else pal["fg_muted"]
            self._render_header(pal, is_dark, mouse_pos, "// 01 HUB DE JUEGOS", "[H] CONFIG HARDWARE", aux_col, r_theme, r_hdr_aux)

            top_lbl = self.fonts["micro"].render("SELECCIONA UN JUEGO  //  USA ← / → O HAZ CLIC EN LOS PORTALES", True, pal["fg_muted"])
            self.screen.blit(top_lbl, (WIN_W // 2 - top_lbl.get_width() // 2, 82))

            ordered = sorted(carousel_slots, key=lambda item: -abs(item[1]))
            demo_wave = 0.5 + 0.45 * math.sin(self.t * 1.9)

            for i, rel, sc, cx, cy, _ in ordered:
                m = GAME_CATALOG[i]
                is_center = abs(rel) < 0.25

                self.preview_surf.fill((0, 0, 0, 255))
                m["scene"](self.preview_surf, self.t + i * 0.6, demo_wave if is_center else 0.0)
                alpha_arr = pygame.surfarray.pixels_alpha(self.preview_surf)
                alpha_scale = 1.0 - 0.42 * min(abs(rel), 1.0)
                if alpha_scale >= 0.99:
                    alpha_arr[:] = self.feather_mask
                else:
                    alpha_arr[:] = (self.feather_mask.astype(np.float32) * alpha_scale).astype(np.uint8)
                del alpha_arr

                target_sz = max(64, int(self.preview_size * sc))
                draw_surf = (
                    pygame.transform.smoothscale(self.preview_surf, (target_sz, target_sz))
                    if target_sz != self.preview_size
                    else self.preview_surf
                )

                outer_r = target_sz // 2 + (10 if is_center else 4)
                if is_center:
                    pygame.gfxdraw.aacircle(self.screen, cx, cy, outer_r, pal["hairline"])
                    for k in range(3):
                        a0 = self.t * 0.65 + k * (math.tau / 3)
                        arc_r = outer_r + 8
                        pygame.draw.arc(
                            self.screen,
                            pal["neon_cyan"] if k != 2 else pal["neon_magenta"],
                            (cx - arc_r, cy - arc_r, arc_r * 2, arc_r * 2),
                            a0,
                            a0 + 0.55,
                            2,
                        )
                else:
                    hov = math.hypot(mouse_pos[0] - cx, mouse_pos[1] - cy) <= outer_r
                    pygame.gfxdraw.aacircle(self.screen, cx, cy, outer_r, pal["neon_cyan"] if hov else pal["grid_dots"])

                self.screen.blit(draw_surf, (cx - target_sz // 2, cy - target_sz // 2))
                if not is_center:
                    side_lbl = self.fonts["mono_b"].render(f"{m['idx']} {m['code']}", True, pal["fg_muted"])
                    self.screen.blit(side_lbl, (cx - side_lbl.get_width() // 2, cy + target_sz // 2 + 16))

            for rect, is_left in ((r_prev, True), (r_next, False)):
                hov = rect.collidepoint(mouse_pos)
                col = pal["neon_cyan"] if hov else pal["fg_muted"]
                mx, my = rect.centerx, rect.centery
                dx = 10 if is_left else -10
                draw_glow_polyline(self.screen, [(mx + dx, my - 20), (mx - dx, my), (mx + dx, my + 20)], col, is_dark, thickness=2)

            # Información del juego seleccionado
            gid = sel["id"]
            cal = self.calibrations[gid]
            hi = self.high_scores[gid]
            t_surf = self.fonts["index"].render(f"{sel['idx']} // {sel['code']}", True, pal["fg_primary"])
            self.screen.blit(t_surf, (WIN_W // 2 - t_surf.get_width() // 2, 470))

            lw = max(280, t_surf.get_width() + 40)
            lx0, lx1, ly = WIN_W // 2 - lw // 2, WIN_W // 2 + lw // 2, 514
            draw_glow_polyline(self.screen, [(lx0, ly), (lx1 - 12, ly), (lx1, ly - 8)], pal["neon_cyan"], is_dark, thickness=2)

            if cal.get("calibrated"):
                cal_tag = (
                    f"CALIBRADO ({cal['rest_level']:.0f}..{cal['max_force']:.0f})"
                    if gid == "car"
                    else f"CALIBRADO (THR {cal['threshold']:.1f})"
                )
                cal_col = pal["neon_green"]
            else:
                cal_tag = f"SIN CALIBRAR · {sel['cal_short']}"
                cal_col = pal["neon_amber"]

            sub_s = self.fonts["micro"].render(f"{sel['sub']}   ·   RÉCORD HI {hi:04d}", True, pal["neon_cyan"])
            cal_s = self.fonts["micro"].render(cal_tag, True, cal_col)
            self.screen.blit(sub_s, (WIN_W // 2 - sub_s.get_width() // 2, 526))
            self.screen.blit(cal_s, (WIN_W // 2 - cal_s.get_width() // 2, 548))

            for i in range(3):
                px = WIN_W // 2 + (i - 1) * 24
                py = 574
                if i == self.selected_idx:
                    pygame.draw.line(self.screen, pal["neon_cyan"], (px - 7, py), (px + 7, py), 3)
                else:
                    pygame.gfxdraw.filled_circle(self.screen, px, py, 2, pal["fg_muted"])

            cal_hov = r_cal.collidepoint(mouse_pos)
            lch_hov = r_launch.collidepoint(mouse_pos)
            draw_corner_brackets(self.screen, r_cal, pal["neon_cyan"] if cal_hov else pal["hairline"], length=10)
            draw_corner_brackets(self.screen, r_launch, pal["neon_green"] if lch_hov else pal["neon_cyan"], length=10)
            self.screen.blit(self.fonts["mono_b"].render("◢ [C] CALIBRAR", True, pal["neon_cyan"] if cal_hov else pal["fg_primary"]), (r_cal.x + 28, r_cal.y + 13))
            self.screen.blit(self.fonts["mono_b"].render("◢ [ENTER] JUGAR →", True, pal["neon_green"] if lch_hov else pal["neon_cyan"]), (r_launch.x + 24, r_launch.y + 13))

            # Pie de página con resumen de última partida o estado actual
            if self.last_summary:
                csv_str = f"  ·  CSV: {self.last_summary['csv_path'].name}" if self.last_summary.get("csv_path") else ""
                foot_txt = f"ÚLTIMA PARTIDA // {self.last_summary['title']} · HI {self.last_summary['high_score']} · {self.last_summary['extra_label']}{csv_str}"
                foot_col = pal["neon_green"]
            else:
                src_s = "SIMULADOR" if self.cfg["simulate"] else f"USB {self.cfg['port']}"
                csv_s = "CSV ON" if self.cfg["record_csv"] else "CSV OFF"
                foot_txt = f"ENLACE ACTIVO // {src_s} · {int(self.cfg['notch_freq'])}HZ · {csv_s} — RECOMENDADO CALIBRAR ANTES DE JUGAR"
                foot_col = pal["fg_muted"]

            self._render_footer(pal, foot_txt, foot_col, "[←/→] CARRUSEL  ·  [T] TEMA  ·  [H] HARDWARE")
            pygame.display.flip()

    # -----------------------------------------------------------------
    # PANTALLA 02: CALIBRACIÓN ESPECÍFICA POR JUEGO (ESTILO CYBERPUNK)
    # -----------------------------------------------------------------
    def calibration_screen(self, game_meta: Dict[str, Any]) -> str:
        gid = game_meta["id"]
        cal_store = self.calibrations[gid]
        rest_dur, act_dur = 4.0, 5.0
        total_dur = rest_dur + act_dur

        state = "ready"  # ready, running, done, error
        error_text = ""
        stream: Optional[HumanSpikerBoxStream] = None
        t_start = 0.0
        sim_burst_idx = 0
        sim_burst_marks = [0.8, 2.3, 3.8] if gid == "dino" else [0.7, 1.8, 3.0, 4.1]

        trace_vals = np.zeros(340, dtype=np.float32)
        result_lines: List[str] = []
        result_hlines: List[Tuple[float, str, bool, str]] = []  # (val, color_key, dashed, tag)

        r_theme = pygame.Rect(WIN_W - 210, 18, 174, 28)
        r_hdr_aux = pygame.Rect(WIN_W - 436, 18, 212, 28)
        r_back = pygame.Rect(56, 616, 200, 44)
        r_start = pygame.Rect(WIN_W - 336, 616, 280, 44)
        r_recal = pygame.Rect(WIN_W - 556, 616, 200, 44)
        r_play = pygame.Rect(WIN_W - 336, 616, 280, 44)

        def stop_stream():
            nonlocal stream
            if stream is not None:
                stream.stop()
                stream = None

        def begin_cal():
            nonlocal state, stream, t_start, sim_burst_idx, trace_vals, error_text, result_hlines
            stop_stream()
            trace_vals = np.zeros(340, dtype=np.float32)
            result_hlines = []
            sim_burst_idx = 0
            try:
                stream = self._create_stream(env_ms=game_meta["env_ms"], sim_mode=game_meta["sim_mode"])
                if self.cfg["simulate"]:
                    stream.set_sim_auto_bursts(False)
                    stream.set_sim_auto_wave(False)
                    stream.set_sim_force_level(0.0)
                stream.start()
                t_start = time.perf_counter()
                state = "running"
            except Exception as e:
                stream = None
                error_text = str(e)
                state = "error"

        def finalize_cal():
            nonlocal state, result_lines, result_hlines, error_text, trace_vals
            if stream is None:
                return
            _, _, env_all = stream.get_windows(total_dur)
            _, _, env_active = stream.get_windows(act_dur)
            n_rest = max(1, len(env_all) - len(env_active))
            env_rest = env_all[:n_rest]
            stop_stream()

            if env_rest.size < 20 or env_active.size < 20:
                error_text = "No se recibieron suficientes muestras EMG. Revisa la conexión o el Modo Simulador."
                state = "error"
                return

            idx = np.linspace(0, len(env_all) - 1, 340).astype(int)
            trace_vals = env_all[idx]
            rest_mean = float(np.mean(env_rest))
            rest_std = float(np.std(env_rest))

            if gid in ("dino", "flappy"):
                peak_98 = float(np.percentile(env_active, 98.5))
                k_std = 4.5 if gid == "dino" else 4.2
                k_frac = 0.35 if gid == "dino" else 0.32
                thr = max(rest_mean + k_std * rest_std, rest_mean + k_frac * (peak_98 - rest_mean))
                if peak_98 <= rest_mean + 2.0 * rest_std:
                    thr = rest_mean + max(30.0, 5.0 * rest_std)
                rel = rest_mean + 0.55 * (thr - rest_mean)
                cal_store["threshold"] = thr
                cal_store["release_ratio"] = max(0.35, min(0.75, rel / max(thr, 1.0)))
                cal_store["calibrated"] = True
                result_lines = [
                    f"REPOSO PROMEDIO: {rest_mean:.1f} (± {rest_std:.1f})   //   PICO CONTRACCIÓN: {peak_98:.1f}",
                    f"THRESHOLD DISPARO: {thr:.1f} (MAGENTA)   //   REARME HISTÉRESIS: {rel:.1f} (VERDE)",
                ]
                result_hlines = [(thr, "neon_magenta", False, f"THR {thr:.0f}"), (rel, "neon_green", True, f"REL {rel:.0f}")]
            else:
                active_90 = float(np.percentile(env_active, 90.0))
                r_lvl = rest_mean + 1.5 * rest_std
                m_lvl = max(active_90, r_lvl + max(40.0, 6.0 * rest_std))
                if active_90 <= rest_mean + 3.0 * rest_std:
                    m_lvl = r_lvl + 120.0
                mid_lvl = 0.5 * (r_lvl + m_lvl)
                cal_store["rest_level"] = r_lvl
                cal_store["max_force"] = m_lvl
                cal_store["calibrated"] = True
                result_lines = [
                    f"REPOSO ↑: {r_lvl:.1f} (VERDE)   //   MEDIA →: {mid_lvl:.1f} (ÁMBAR)   //   FUERZA ↓: {m_lvl:.1f} (MAGENTA)",
                    "EN EL JUEGO: FLECHAS ↑/↓ AJUSTAN SENSIBILIDAD Y TECLA [M] ALTERNA DIRECCIÓN / POSICIÓN.",
                ]
                result_hlines = [
                    (r_lvl, "neon_green", False, f"UP {r_lvl:.0f}"),
                    (mid_lvl, "neon_amber", True, f"MID {mid_lvl:.0f}"),
                    (m_lvl, "neon_magenta", False, f"DN {m_lvl:.0f}"),
                ]
            state = "done"

        try:
            while True:
                dt = min(self.clock.tick(60) / 1000.0, 0.05)
                self.t += dt
                pal = CYBER_THEME[self.theme_name]
                is_dark = self.theme_name == "dark"
                mouse_pos = pygame.mouse.get_pos()

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        return "quit"
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_t:
                            self.theme_name = "light" if self.theme_name == "dark" else "dark"
                        elif event.key == pygame.K_ESCAPE:
                            return "hub"
                        elif event.key == pygame.K_RETURN:
                            if state in ("ready", "error"):
                                begin_cal()
                            elif state == "done":
                                return "play"
                        elif event.key == pygame.K_r and state == "done":
                            begin_cal()
                        elif event.key == pygame.K_SPACE and state == "running" and self.cfg["simulate"] and stream:
                            if game_meta["sim_mode"] == "burst":
                                stream.inject_simulated_burst(0.24)
                            else:
                                stream.set_sim_force_level(0.85)
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if r_theme.collidepoint(event.pos):
                            self.theme_name = "light" if self.theme_name == "dark" else "dark"
                        elif r_hdr_aux.collidepoint(event.pos) or r_back.collidepoint(event.pos):
                            return "hub"
                        elif state in ("ready", "error") and r_start.collidepoint(event.pos):
                            begin_cal()
                        elif state == "done" and r_recal.collidepoint(event.pos):
                            begin_cal()
                        elif state == "done" and r_play.collidepoint(event.pos):
                            return "play"

                elapsed = 0.0
                if state == "running" and stream is not None:
                    elapsed = time.perf_counter() - t_start
                    trace_vals = np.roll(trace_vals, -1)
                    trace_vals[-1] = stream.current_envelope

                    if self.cfg["simulate"]:
                        if elapsed >= rest_dur:
                            dt_act = elapsed - rest_dur
                            if game_meta["sim_mode"] == "burst":
                                if sim_burst_idx < len(sim_burst_marks) and dt_act >= sim_burst_marks[sim_burst_idx]:
                                    stream.inject_simulated_burst(0.24 if gid == "dino" else 0.18)
                                    sim_burst_idx += 1
                            else:
                                stream.set_sim_force_level(0.85 if 0.5 <= dt_act <= 4.2 else 0.0)
                        else:
                            stream.set_sim_force_level(0.0)

                    if elapsed >= total_dur:
                        finalize_cal()

                # Render Calibración Cyberpunk
                self.screen.blit(self.backdrops[self.theme_name], (0, 0))
                aux_col = pal["neon_cyan"] if r_hdr_aux.collidepoint(mouse_pos) else pal["fg_muted"]
                self._render_header(
                    pal, is_dark, mouse_pos,
                    f"// 02 CALIBRACIÓN · {game_meta['code']}",
                    "[ESC] VOLVER AL HUB",
                    aux_col, r_theme, r_hdr_aux,
                )

                tx0, tx1 = 56, WIN_W - 56
                self.screen.blit(self.fonts["title"].render(f"CALIBRACIÓN // {game_meta['idx']} {game_meta['code']}", True, pal["fg_primary"]), (tx0, 88))
                self.screen.blit(self.fonts["micro"].render(f"PROTOCOLO: {game_meta['cal_short']}  //  ENV {int(game_meta['env_ms'])}MS", True, pal["neon_cyan"]), (tx0, 122))

                # Línea de tiempo graduada 0s .. 9s
                ty = 178
                pygame.draw.line(self.screen, pal["hairline"], (tx0, ty), (tx1, ty), 1)
                for sec in range(10):
                    sx = tx0 + int((sec / 9.0) * (tx1 - tx0))
                    is_split = sec == 4
                    pygame.draw.line(self.screen, pal["neon_amber"] if is_split else pal["fg_muted"], (sx, ty - 8), (sx, ty + 8), 2 if is_split else 1)
                    self.screen.blit(self.fonts["micro"].render(f"{sec:02d}S", True, pal["fg_muted"]), (sx - 10, ty + 14))

                if state == "ready":
                    steps = [
                        ("01 // FASE REPOSO (4.0S)", "Mantén el brazo completamente relajado para medir tu ruido basal."),
                        (f"02 // {game_meta['cal_phase2_title']} (5.0S)", game_meta["cal_phase2_hint"]),
                        ("03 // RESULTADO", "El sistema calculará tus umbrales óptimos automáticamente."),
                    ]
                    for idx, (sh, sb) in enumerate(steps):
                        sy = 248 + idx * 96
                        self.screen.blit(self.fonts["h2"].render(sh, True, pal["neon_cyan"]), (tx0, sy))
                        self.screen.blit(self.fonts["mono"].render(sb, True, pal["fg_primary"]), (tx0, sy + 30))
                        pygame.draw.line(self.screen, pal["hairline"], (tx0, sy + 64), (tx1, sy + 64), 1)
                    if self.cfg["simulate"]:
                        self.screen.blit(
                            self.fonts["micro"].render("MODO SIMULADOR ACTIVO // LA CALIBRACIÓN GENERARÁ ACTIVIDAD SINTÉTICA AUTOMÁTICAMENTE", True, pal["neon_amber"]),
                            (tx0, 550),
                        )
                elif state == "error":
                    self.screen.blit(self.fonts["h2"].render("ERROR AL INICIAR CALIBRACIÓN", True, pal["neon_magenta"]), (tx0, 270))
                    self.screen.blit(self.fonts["mono"].render(error_text[:100], True, pal["fg_primary"]), (tx0, 312))
                elif state == "running":
                    in_rest = elapsed < rest_dur
                    px = tx0 + int(min(elapsed / total_dur, 1.0) * (tx1 - tx0))
                    col = pal["neon_cyan"] if in_rest else pal["neon_green"]
                    pygame.draw.line(self.screen, col, (tx0, ty), (px, ty), 3)
                    draw_cyber_reticle(self.screen, px, ty, 8, col, self.t)

                    rem = (rest_dur - elapsed) if in_rest else max(0.0, total_dur - elapsed)
                    p_title = "FASE 1 // REPOSO TOTAL" if in_rest else game_meta["cal_phase2_title"]
                    p_hint = "Mantén el músculo completamente relajado..." if in_rest else game_meta["cal_phase2_hint"]
                    self.screen.blit(self.fonts["score"].render(f"{rem:04.1f}S", True, col), (tx0, 224))
                    self.screen.blit(self.fonts["title"].render(p_title, True, col), (272, 230))
                    self.screen.blit(self.fonts["mono"].render(p_hint, True, pal["fg_primary"]), (272, 264))

                    # Traza en vivo de envolvente RMS
                    g_top, g_bot = 324, 578
                    g_h = g_bot - g_top - 10
                    draw_tick_ruler(self.screen, tx0, tx1, g_bot, pal["hairline"], step=32, major_every=4)
                    y_max = max(float(np.max(trace_vals)) * 1.25, 110.0)
                    xs = np.linspace(tx0, tx1, len(trace_vals))
                    ys = g_bot - np.clip(trace_vals / y_max, 0.0, 1.0) * g_h
                    draw_glow_polyline(self.screen, [(float(x), float(y)) for x, y in zip(xs, ys)], col, is_dark, thickness=2)
                    cur_rms = stream.current_envelope if stream else 0.0
                    self.screen.blit(self.fonts["micro"].render(f"RMS EN VIVO: {cur_rms:05.1f}", True, pal["fg_muted"]), (tx0, g_top))
                elif state == "done":
                    pygame.draw.line(self.screen, pal["neon_green"], (tx0, ty), (tx1, ty), 3)
                    self.screen.blit(self.fonts["title"].render("¡CALIBRACIÓN COMPLETADA!", True, pal["neon_green"]), (tx0, 224))
                    for i, line in enumerate(result_lines):
                        self.screen.blit(self.fonts["mono"].render(line, True, pal["fg_primary"] if i == 0 else pal["fg_muted"]), (tx0, 260 + i * 24))

                    g_top, g_bot = 326, 578
                    g_h = g_bot - g_top - 10
                    draw_tick_ruler(self.screen, tx0, tx1, g_bot, pal["hairline"], step=32, major_every=4)
                    max_ref = max([v for v, _, _, _ in result_hlines], default=100.0)
                    y_max = max(float(np.max(trace_vals)) * 1.2, max_ref * 1.3, 80.0)

                    sep_x = tx0 + int((rest_dur / total_dur) * (tx1 - tx0))
                    pygame.draw.line(self.screen, pal["hairline"], (sep_x, g_top), (sep_x, g_bot), 1)
                    self.screen.blit(self.fonts["micro"].render("REPOSO", True, pal["fg_muted"]), (tx0 + 8, g_top))
                    self.screen.blit(self.fonts["micro"].render("FASE ACTIVA", True, pal["fg_muted"]), (sep_x + 10, g_top))

                    for val, ckey, dashed, tag in result_hlines:
                        yy = max(g_top + 14, min(g_bot - 4, g_bot - int(min(val / y_max, 1.0) * g_h)))
                        if dashed:
                            draw_dashed_hline(self.screen, tx0, tx1, yy, pal[ckey], dash=8, gap=6)
                        else:
                            pygame.draw.line(self.screen, pal[ckey], (tx0, yy), (tx1, yy), 2)
                        ts = self.fonts["micro"].render(tag, True, pal[ckey])
                        self.screen.blit(ts, (tx1 - ts.get_width(), yy - 14))

                    xs = np.linspace(tx0, tx1, len(trace_vals))
                    ys = g_bot - np.clip(trace_vals / y_max, 0.0, 1.0) * g_h
                    draw_glow_polyline(self.screen, [(float(x), float(y)) for x, y in zip(xs, ys)], pal["neon_cyan"], is_dark, thickness=2)

                # Botones de acción abiertos
                b_hov = r_back.collidepoint(mouse_pos)
                draw_corner_brackets(self.screen, r_back, pal["neon_cyan"] if b_hov else pal["hairline"], length=10)
                self.screen.blit(self.fonts["mono_b"].render("← [ESC] HUB", True, pal["neon_cyan"] if b_hov else pal["fg_muted"]), (r_back.x + 38, r_back.y + 13))

                if state in ("ready", "error"):
                    s_hov = r_start.collidepoint(mouse_pos)
                    s_col = pal["neon_green"] if s_hov else pal["neon_cyan"]
                    draw_corner_brackets(self.screen, r_start, s_col, length=10)
                    self.screen.blit(self.fonts["mono_b"].render("▶ [ENTER] INICIAR (9S)", True, s_col), (r_start.x + 30, r_start.y + 13))
                elif state == "done":
                    rc_hov = r_recal.collidepoint(mouse_pos)
                    pl_hov = r_play.collidepoint(mouse_pos)
                    draw_corner_brackets(self.screen, r_recal, pal["neon_amber"] if rc_hov else pal["hairline"], length=10)
                    self.screen.blit(self.fonts["mono_b"].render("↻ [R] RECALIBRAR", True, pal["neon_amber"] if rc_hov else pal["fg_primary"]), (r_recal.x + 22, r_recal.y + 13))
                    p_col = pal["neon_green"] if pl_hov else pal["neon_cyan"]
                    draw_corner_brackets(self.screen, r_play, p_col, length=10)
                    self.screen.blit(self.fonts["mono_b"].render("◢ [ENTER] ¡JUGAR AHORA! →", True, p_col), (r_play.x + 20, r_play.y + 13))

                self._render_footer(pal, f"CALIBRACIÓN ACTIVA // {game_meta['code']}", pal["fg_muted"], "[T] TEMA  ·  [ESC] VOLVER AL HUB")
                pygame.display.flip()
        finally:
            stop_stream()

    # -----------------------------------------------------------------
    # BUCLE PRINCIPAL DE LA SUITE
    # -----------------------------------------------------------------
    def run(self):
        game_by_id = {g["id"]: g for g in GAME_CATALOG}
        try:
            next_screen = self.setup_screen()
            while next_screen != "quit":
                if next_screen == "setup":
                    next_screen = self.setup_screen()
                elif next_screen == "hub":
                    action, gid = self.hub_screen()
                    if action == "quit":
                        break
                    elif action == "setup":
                        next_screen = "setup"
                    elif action == "calibrate" and gid:
                        res = self.calibration_screen(game_by_id[gid])
                        if res == "quit":
                            break
                        elif res == "play":
                            summary = game_by_id[gid]["runner"](
                                self.screen, self.clock, self.game_fonts, self.cfg, self.calibrations[gid]
                            )
                            self.high_scores[gid] = max(self.high_scores[gid], summary["high_score"])
                            self.last_summary = summary
                            next_screen = "quit" if summary["quit_app"] else "hub"
                        else:
                            next_screen = "hub"
                    elif action == "play" and gid:
                        summary = game_by_id[gid]["runner"](
                            self.screen, self.clock, self.game_fonts, self.cfg, self.calibrations[gid]
                        )
                        self.high_scores[gid] = max(self.high_scores[gid], summary["high_score"])
                        self.last_summary = summary
                        next_screen = "quit" if summary["quit_app"] else "hub"
        finally:
            pygame.quit()


if __name__ == "__main__":
    NeuroSpikerApp().run()
