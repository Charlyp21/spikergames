#!/usr/bin/env python3
"""NeuroSpiker Games — Prototipo Cyberpunk + Telemetry Lab (Setup + Hub).

- Estética Cyberpunk + Telemetry Lab sin cajas genéricas ni barra inferior saturada.
- Español natural (estilo México, conservando términos técnicos/gaming comunes).
- Pantalla 00: Autodetección y configuración del Human SpikerBox + Registro EMG en vivo (doble traza).
- Pantalla 01: Hub con los 3 minijuegos y portadas fieles al estilo visual real de cada juego
  dentro de un círculo animado con bordes difuminados (vignette suave).
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import numpy as np
import pygame
import pygame.gfxdraw

from neurospiker.emg import HumanSpikerBoxStream, PortInfo, detectar_spikerbox, listar_puertos_serial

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


def build_feathered_circle_mask(size: int = 360, inner_r: float = 112.0, outer_r: float = 176.0) -> np.ndarray:
    """Máscara alfa radial suave (smoothstep) para bordes circulares difuminados."""
    yy, xx = np.ogrid[:size, :size]
    c = (size - 1) / 2.0
    dist = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    t = np.clip((dist - inner_r) / max(1.0, outer_r - inner_r), 0.0, 1.0)
    # Curva smoothstep invertida: 255 dentro de inner_r, 0 fuera de outer_r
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
    ground_y = h - 76

    # Cielo día estilo Flappy Bird original
    surf.fill((118, 198, 232))
    # Nubes deslizándose
    scroll = (t * 28.0) % (w + 120)
    for bx, cy, cw in ((60, 74, 68), (220, 56, 54), (350, 96, 62)):
        cx = int((bx - scroll) % (w + 120)) - 60
        pygame.draw.rect(surf, (242, 248, 255), (cx, cy, cw, 18), border_radius=9)
        pygame.draw.rect(surf, (242, 248, 255), (cx + 12, cy - 9, cw // 2, 14), border_radius=7)

    # Colinas verdes suaves al fondo
    for hx in (-20, 120, 260):
        pygame.draw.ellipse(surf, (104, 178, 134), (hx, ground_y - 44, 170, 90))

    # Tuberías clásicas verdes
    pipe_x = int(w - ((t * 65.0) % (w + 90)))
    for px, gap_y in ((pipe_x, 152), ((pipe_x + 210) % (w + 90) - 45, 188)):
        pw, gap_h = 48, 96
        top_h = max(0, gap_y - gap_h // 2)
        bot_y = gap_y + gap_h // 2
        bot_h = max(0, ground_y - bot_y)
        # Superior
        pygame.draw.rect(surf, (74, 186, 68), (px, 0, pw, top_h))
        pygame.draw.rect(surf, (128, 224, 106), (px + 5, 0, 7, top_h))
        pygame.draw.rect(surf, (30, 54, 28), (px, 0, pw, top_h), 2)
        pygame.draw.rect(surf, (74, 186, 68), (px - 4, top_h - 18, pw + 8, 18))
        pygame.draw.rect(surf, (30, 54, 28), (px - 4, top_h - 18, pw + 8, 18), 2)
        # Inferior
        pygame.draw.rect(surf, (74, 186, 68), (px, bot_y, pw, bot_h))
        pygame.draw.rect(surf, (128, 224, 106), (px + 5, bot_y, 7, bot_h))
        pygame.draw.rect(surf, (30, 54, 28), (px, bot_y, pw, bot_h), 2)
        pygame.draw.rect(surf, (74, 186, 68), (px - 4, bot_y, pw + 8, 18))
        pygame.draw.rect(surf, (30, 54, 28), (px - 4, bot_y, pw + 8, 18), 2)

    # Suelo con pasto animado
    pygame.draw.rect(surf, (218, 206, 148), (0, ground_y, w, h - ground_y))
    pygame.draw.rect(surf, (112, 194, 72), (0, ground_y, w, 12))
    pygame.draw.line(surf, (52, 92, 42), (0, ground_y), (w, ground_y), 2)
    g_sc = (t * 65.0) % 28
    for gx in range(-28, w + 28, 28):
        x = int(gx - g_sc)
        pygame.draw.polygon(surf, (86, 164, 58), [(x, ground_y + 2), (x + 12, ground_y + 2), (x + 5, ground_y + 12), (x - 7, ground_y + 12)])

    # Pájaro amarillo clásico reaccionando a EMG
    bx = w // 2 - 24
    by = int(166 + math.sin(t * 4.5) * 14 - level_01 * 42)
    pygame.draw.ellipse(surf, (44, 34, 24), (bx - 20, by - 16, 38, 32))
    pygame.draw.ellipse(surf, (248, 200, 56), (bx - 18, by - 14, 34, 28))
    pygame.draw.ellipse(surf, (255, 238, 168), (bx - 12, by - 2, 22, 12))
    pygame.draw.polygon(surf, (44, 34, 24), [(bx + 12, by - 4), (bx + 29, by + 2), (bx + 12, by + 9)])
    pygame.draw.polygon(surf, (242, 100, 48), [(bx + 13, by - 2), (bx + 25, by + 2), (bx + 13, by + 7)])
    pygame.draw.circle(surf, (44, 34, 24), (bx + 7, by - 6), 6)
    pygame.draw.circle(surf, (255, 255, 255), (bx + 7, by - 6), 4)
    pygame.draw.circle(surf, (44, 34, 24), (bx + 9, by - 6), 2)
    wy = by - 2 + int(math.sin(t * 11.0) * 5)
    pygame.draw.ellipse(surf, (44, 34, 24), (bx - 14, wy, 18, 12))
    pygame.draw.ellipse(surf, (255, 250, 224), (bx - 12, wy + 2, 14, 8))


def _scene_dino(surf: pygame.Surface, t: float, level_01: float):
    w, h = surf.get_size()
    ground_y = h - 102

    # Estilo clásico limpio del Dino Runner
    surf.fill((244, 246, 250))
    fg = (62, 66, 74)
    bg = (244, 246, 250)

    # Nubes grises minimalistas
    c_sc = (t * 24.0) % (w + 100)
    for bx, cy in ((90, 92), (260, 74)):
        cx = int((bx - c_sc) % (w + 100)) - 50
        pygame.draw.rect(surf, (214, 220, 228), (cx, cy, 56, 14), border_radius=7)
        pygame.draw.rect(surf, (214, 220, 228), (cx + 14, cy - 8, 28, 12), border_radius=6)

    # Suelo con piedritas desplazándose
    pygame.draw.line(surf, fg, (0, ground_y), (w, ground_y), 2)
    g_sc = (t * 130.0) % 40
    for gx in range(-40, w + 40, 40):
        px = int(gx - g_sc)
        pygame.draw.line(surf, fg, (px, ground_y + 10), (px + 10, ground_y + 10), 2)
        pygame.draw.line(surf, fg, (px + 22, ground_y + 18), (px + 27, ground_y + 18), 2)

    # Cactus acercándose
    cx = int(w - ((t * 130.0) % (w + 80)))
    pygame.draw.rect(surf, fg, (cx, ground_y - 48, 10, 48))
    pygame.draw.rect(surf, fg, (cx - 8, ground_y - 34, 6, 16))
    pygame.draw.rect(surf, fg, (cx - 8, ground_y - 20, 10, 5))
    pygame.draw.rect(surf, fg, (cx + 12, ground_y - 38, 6, 16))
    pygame.draw.rect(surf, fg, (cx + 8, ground_y - 24, 10, 5))

    # T-Rex pixel-art original saltando
    jump = int(max(0.0, math.sin(t * 2.8)) * 44 + level_01 * 56)
    dx, dy = 112, ground_y - 46 - jump
    pygame.draw.rect(surf, fg, (dx + 8, dy + 16, 22, 20))
    pygame.draw.rect(surf, fg, (dx + 4, dy + 20, 8, 12))
    pygame.draw.rect(surf, fg, (dx, dy + 18, 6, 8))
    pygame.draw.rect(surf, fg, (dx - 4, dy + 14, 5, 6))
    pygame.draw.rect(surf, fg, (dx + 18, dy, 22, 16))
    pygame.draw.rect(surf, fg, (dx + 24, dy + 13, 12, 4))
    pygame.draw.rect(surf, fg, (dx + 28, dy + 22, 7, 4))
    pygame.draw.rect(surf, fg, (dx + 33, dy + 24, 3, 4))
    pygame.draw.rect(surf, bg, (dx + 24, dy + 4, 4, 4))
    leg = int(t * 12) % 2
    if leg == 0:
        pygame.draw.rect(surf, fg, (dx + 11, dy + 36, 5, 10))
        pygame.draw.rect(surf, fg, (dx + 21, dy + 36, 5, 6))
    else:
        pygame.draw.rect(surf, fg, (dx + 11, dy + 36, 5, 6))
        pygame.draw.rect(surf, fg, (dx + 21, dy + 36, 5, 10))


def _scene_car(surf: pygame.Surface, t: float, level_01: float):
    w, h = surf.get_size()
    road_top, road_bot = 82, h - 82
    road_h = road_bot - road_top

    # Pasto verde + acotamientos rojo/blanco + asfalto gris (estilo real del minijuego)
    surf.fill((60, 140, 68))
    pygame.draw.rect(surf, (226, 230, 236), (0, road_top - 8, w, 8))
    pygame.draw.rect(surf, (226, 230, 236), (0, road_bot, w, 8))
    sc = (t * 140.0) % 56
    for bx in range(-56, w + 56, 56):
        px = int(bx - sc)
        pygame.draw.rect(surf, (214, 58, 58), (px, road_top - 8, 28, 8))
        pygame.draw.rect(surf, (214, 58, 58), (px, road_bot, 28, 8))

    pygame.draw.rect(surf, (52, 58, 68), (0, road_top, w, road_h))
    for frac in (1 / 3, 2 / 3):
        ly = int(road_top + road_h * frac)
        for bx in range(-56, w + 56, 56):
            px = int(bx - sc)
            pygame.draw.rect(surf, (230, 206, 92), (px, ly - 2, 30, 4), border_radius=2)

    # Monedas doradas y cono naranja desplazándose
    obj_sc = (t * 140.0) % (w + 140)
    for k in range(3):
        mx = int((w + 40 + k * 34 - obj_sc) % (w + 140)) - 40
        my = int(road_top + 42 + math.sin(k * 0.9) * 16)
        pygame.draw.circle(surf, (184, 134, 11), (mx, my), 10)
        pygame.draw.circle(surf, (255, 214, 58), (mx, my), 8)
    cone_x = int((w + 160 - obj_sc) % (w + 140)) - 40
    cone_y = road_bot - 36
    pygame.draw.rect(surf, (235, 108, 36), (cone_x - 11, cone_y - 11, 22, 22), border_radius=4)
    pygame.draw.circle(surf, (245, 245, 245), (cone_x, cone_y), 5)

    # Carro rojo deportivo inclinado según fuerza EMG (reposo ↑ / fuerza ↓)
    car = pygame.Surface((62, 34), pygame.SRCALPHA)
    for wx, wy in ((10, 1), (40, 1), (10, 27), (40, 27)):
        pygame.draw.rect(car, (26, 28, 32), (wx, wy, 12, 6), border_radius=2)
    pygame.draw.rect(car, (220, 48, 56), (4, 4, 52, 26), border_radius=8)
    pygame.draw.rect(car, (245, 247, 250), (8, 15, 44, 4))
    pygame.draw.polygon(car, (132, 206, 245), [(32, 7), (43, 9), (43, 25), (32, 27)])
    pygame.draw.rect(car, (255, 244, 164), (53, 7, 4, 6), border_radius=2)
    pygame.draw.rect(car, (255, 244, 164), (53, 21, 4, 6), border_radius=2)

    off_y = (level_01 - 0.45) * 115 + math.sin(t * 2.2) * 16
    cy = max(road_top + 28, min(road_bot - 28, h // 2 + off_y))
    angle = max(-22.0, min(22.0, -(level_01 - 0.45) * 28.0))
    rot = pygame.transform.rotate(car, angle)
    surf.blit(rot, rot.get_rect(center=(132, int(cy))).topleft)


HUB_MODULES = [
    {
        "idx": "01",
        "code": "FLAPPY BIRD",
        "sub": "PULSOS RÁPIDOS  //  ENV 50MS  //  SALTITOS",
        "cal": "4S REPOSO + 5S PULSOS CORTOS",
        "hi": "0024",
        "scene": _scene_flappy,
    },
    {
        "idx": "02",
        "code": "DINO RUNNER",
        "sub": "UMBRAL + HISTÉRESIS  //  ENV 60MS  //  SALTO FIRME",
        "cal": "4S REPOSO + 5S CONTRACCIONES FIRMES",
        "hi": "0480",
        "scene": _scene_dino,
    },
    {
        "idx": "03",
        "code": "CAR STEERING",
        "sub": "CONTROL CONTINUO  //  ENV 120MS  //  REPOSO ↑ FUERZA ↓",
        "cal": "4S REPOSO + 5S FUERZA SOSTENIDA",
        "hi": "0310",
        "scene": _scene_car,
    },
]


# =====================================================================
# 4. PROTOTIPO CYBERPUNK (SETUP + HUB LIMPIO)
# =====================================================================

class CyberpunkHubProto:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        pygame.display.set_caption("NeuroSpiker Games // Prototipo Cyberpunk")
        self.clock = pygame.time.Clock()
        self.fonts = load_cyber_fonts()

        self.theme_name = "dark"
        self.backdrops = {
            "dark": build_cyber_backdrop("dark"),
            "light": build_cyber_backdrop("light"),
        }

        # Buffer reutilizable + máscara circular difuminada para portadas de juegos
        self.preview_size = 310
        self.preview_surf = pygame.Surface((self.preview_size, self.preview_size), pygame.SRCALPHA)
        self.feather_mask = build_feathered_circle_mask(self.preview_size, inner_r=96.0, outer_r=152.0)

        # Estado de hardware / detección
        self.ports: List[PortInfo] = []
        self.port: Optional[str] = None
        self.selected_port_idx = -1
        self.simulate = False
        self.notch_freq = 60.0
        self.res_bits = 14
        self.record_csv = True
        self.setup_status = ""
        self.setup_status_col_key = "neon_cyan"

        self.stream: Optional[HumanSpikerBoxStream] = None
        self.threshold = 95.0
        self.mvc_ref = 190.0

        self.view = "setup"
        self.selected_idx = 0
        self.carousel_pos = 0.0  # Posición continua para animación suave del carrusel
        self.t = 0.0
        self.sim_hold = 0.0
        self.hub_banner = "LISTO // USA ←/→ O CLIC EN LOS CÍRCULOS PARA ELEGIR TU JUEGO"

        self._scan_ports()

    def _scan_ports(self):
        self.ports = listar_puertos_serial()
        auto = detectar_spikerbox()
        self.selected_port_idx = -1
        if auto:
            for i, p in enumerate(self.ports):
                if p.device == auto:
                    self.selected_port_idx = i
                    self.port = p.device
                    break
        if self.selected_port_idx == -1 and self.ports:
            self.selected_port_idx = 0
            self.port = self.ports[0].device

        if any(p.is_backyard_brains for p in self.ports):
            self.simulate = False
            self.setup_status = f"SPIKERBOX DETECTADO AUTOMÁTICAMENTE EN {self.port}"
            self.setup_status_col_key = "neon_green"
        elif self.ports:
            self.setup_status = f"{len(self.ports)} PUERTO(S) ENCONTRADO(S) // ELIGE UNO O ACTIVA SIMULADOR"
            self.setup_status_col_key = "neon_amber"
        else:
            self.simulate = True
            self.setup_status = "NO SE DETECTÓ SPIKERBOX USB // MODO SIMULADOR LISTO"
            self.setup_status_col_key = "neon_amber"

    def _stop_stream(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream = None

    def _start_stream(self):
        self._stop_stream()
        sim_mode = "continuous" if (self.view == "hub" and self.selected_idx == 2) else "burst"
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
                self.stream.set_sim_auto_bursts(self.view == "setup")
                self.stream.set_sim_auto_wave(False)
            self.stream.start()
            self.setup_status = (
                "SIMULADOR ACTIVO // PULSA [ESPACIO] PARA INYECTAR PULSO"
                if self.simulate
                else f"CONEXIÓN USB ACTIVA // ESCUCHANDO EN {self.port}"
            )
            self.setup_status_col_key = "neon_green"
        except Exception as e:
            self.stream = None
            self.setup_status = f"ERROR DE CONEXIÓN // {str(e)[:66]}"
            self.setup_status_col_key = "neon_magenta"

    def _enter_hub(self):
        if not self.simulate and not self.port:
            self.setup_status = "SELECCIONA UN PUERTO O ACTIVA EL MODO SIMULADOR PRIMERO"
            self.setup_status_col_key = "neon_magenta"
            return
        self.view = "hub"
        self._start_stream()

    def run(self):
        try:
            running = True
            while running:
                dt = min(self.clock.tick(60) / 1000.0, 0.05)
                self.t += dt
                pal = CYBER_THEME[self.theme_name]
                is_dark = self.theme_name == "dark"
                mouse_pos = pygame.mouse.get_pos()

                stream_on = self.stream is not None and self.stream.is_running
                if stream_on and self.simulate and self.view == "hub" and self.selected_idx == 2:
                    keys = pygame.key.get_pressed()
                    self.sim_hold = min(1.0, self.sim_hold + 1.8 * dt) if keys[pygame.K_SPACE] else max(0.0, self.sim_hold - 1.8 * dt)
                    self.stream.set_sim_force_level(self.sim_hold)

                env_now = self.stream.current_envelope if stream_on and self.stream else 0.0
                fs_eff = self.stream.get_effective_fs() if stream_on and self.stream else 0.0
                mvc_pct = min(100.0, (env_now / max(self.mvc_ref, 30.0)) * 100.0)
                level_01 = min(1.0, env_now / max(self.mvc_ref, 30.0))

                # Zonas clicables del Header
                r_theme = pygame.Rect(WIN_W - 210, 18, 174, 28)
                r_hdr_aux = pygame.Rect(WIN_W - 436, 18, 212, 28)

                # Zonas clicables de SETUP
                r_sim_toggle = pygame.Rect(48, 146, 514, 40)
                r_rescan = pygame.Rect(388, 204, 174, 26)
                visible_ports = self.ports[:5]
                port_rects = [pygame.Rect(68, 240 + i * 34, 494, 28) for i in range(len(visible_ports))]
                r_notch = pygame.Rect(48, 434, 248, 36)
                r_bits = pygame.Rect(314, 434, 248, 36)
                r_csv = pygame.Rect(48, 484, 248, 36)
                r_test_btn = pygame.Rect(48, 554, 248, 44)
                r_enter_hub = pygame.Rect(314, 554, 248, 44)

                # Zonas clicables de HUB (carrusel horizontal)
                r_prev_arrow = pygame.Rect(48, 286, 54, 72)
                r_next_arrow = pygame.Rect(WIN_W - 102, 286, 54, 72)
                r_cal = pygame.Rect(WIN_W // 2 - 246, 594, 232, 44)
                r_launch = pygame.Rect(WIN_W // 2 + 14, 594, 232, 44)

                # Posiciones actuales de los 3 círculos del carrusel para detección de clic
                carousel_slots = []
                for i in range(3):
                    rel = ((i - self.carousel_pos + 1.5) % 3.0) - 1.5
                    sc = 1.0 - 0.36 * min(abs(rel), 1.0)
                    cx_i = int(WIN_W // 2 + rel * 375)
                    cy_i = int(276 + abs(rel) * 32)
                    rad_i = int((self.preview_size * sc) * 0.46)
                    carousel_slots.append((i, rel, sc, cx_i, cy_i, rad_i))

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_t:
                            self.theme_name = "light" if self.theme_name == "dark" else "dark"
                        elif event.key == pygame.K_ESCAPE:
                            if self.view == "hub":
                                self._stop_stream()
                                self.view = "setup"
                            else:
                                running = False
                        elif self.view == "setup":
                            if event.key == pygame.K_m:
                                self._stop_stream()
                                self.simulate = not self.simulate
                            elif event.key == pygame.K_r:
                                self._stop_stream()
                                self._scan_ports()
                            elif event.key == pygame.K_p:
                                if stream_on:
                                    self._stop_stream()
                                else:
                                    self._start_stream()
                            elif event.key == pygame.K_SPACE and stream_on and self.simulate and self.stream:
                                self.stream.inject_simulated_burst(0.24)
                            elif event.key == pygame.K_RETURN:
                                self._enter_hub()
                        elif self.view == "hub":
                            if event.key in (pygame.K_LEFT, pygame.K_UP):
                                self.selected_idx = (self.selected_idx - 1) % 3
                                self._start_stream()
                            elif event.key in (pygame.K_RIGHT, pygame.K_DOWN):
                                self.selected_idx = (self.selected_idx + 1) % 3
                                self._start_stream()
                            elif event.key == pygame.K_h:
                                self._stop_stream()
                                self.view = "setup"
                            elif event.key == pygame.K_SPACE and stream_on and self.simulate and self.stream and self.selected_idx != 2:
                                self.stream.inject_simulated_burst(0.24)
                            elif event.key == pygame.K_c:
                                self.hub_banner = f"CALIBRACIÓN SELECCIONADA // {HUB_MODULES[self.selected_idx]['code']} (PROTOTIPO)"
                            elif event.key == pygame.K_RETURN:
                                self.hub_banner = f"INICIANDO // {HUB_MODULES[self.selected_idx]['code']} (PROTOTIPO)"
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if r_theme.collidepoint(event.pos):
                            self.theme_name = "light" if self.theme_name == "dark" else "dark"
                        elif r_hdr_aux.collidepoint(event.pos):
                            if self.view == "hub":
                                self._stop_stream()
                                self.view = "setup"
                            else:
                                self._stop_stream()
                                self.simulate = not self.simulate
                        elif self.view == "setup":
                            if r_sim_toggle.collidepoint(event.pos):
                                self._stop_stream()
                                self.simulate = not self.simulate
                                self.setup_status = (
                                    "MODO SIMULADOR ACTIVO // NO SE REQUIERE USB"
                                    if self.simulate
                                    else f"MODO USB ACTIVO // PUERTO: {self.port or 'NINGUNO'}"
                                )
                                self.setup_status_col_key = "neon_amber" if self.simulate else "neon_cyan"
                            elif r_rescan.collidepoint(event.pos):
                                self._stop_stream()
                                self._scan_ports()
                            elif r_notch.collidepoint(event.pos):
                                self.notch_freq = 50.0 if self.notch_freq == 60.0 else 60.0
                                if stream_on:
                                    self._start_stream()
                            elif r_bits.collidepoint(event.pos):
                                self.res_bits = 10 if self.res_bits == 14 else 14
                                if stream_on:
                                    self._start_stream()
                            elif r_csv.collidepoint(event.pos):
                                self.record_csv = not self.record_csv
                            elif r_test_btn.collidepoint(event.pos):
                                if stream_on:
                                    self._stop_stream()
                                    self.setup_status = "PRUEBA DE SEÑAL DETENIDA"
                                    self.setup_status_col_key = "fg_muted"
                                else:
                                    self._start_stream()
                            elif r_enter_hub.collidepoint(event.pos):
                                self._enter_hub()
                            elif not self.simulate:
                                for i, pr in enumerate(port_rects):
                                    if pr.collidepoint(event.pos):
                                        self.selected_port_idx = i
                                        self.port = visible_ports[i].device
                                        self._stop_stream()
                                        self.setup_status = f"PUERTO SELECCIONADO // {self.port}"
                                        self.setup_status_col_key = "neon_cyan"
                        elif self.view == "hub":
                            if r_prev_arrow.collidepoint(event.pos):
                                self.selected_idx = (self.selected_idx - 1) % 3
                                self._start_stream()
                            elif r_next_arrow.collidepoint(event.pos):
                                self.selected_idx = (self.selected_idx + 1) % 3
                                self._start_stream()
                            elif r_cal.collidepoint(event.pos):
                                self.hub_banner = f"CALIBRACIÓN SELECCIONADA // {HUB_MODULES[self.selected_idx]['code']} (PROTOTIPO)"
                            elif r_launch.collidepoint(event.pos):
                                self.hub_banner = f"INICIANDO // {HUB_MODULES[self.selected_idx]['code']} (PROTOTIPO)"
                            else:
                                for i, _, _, cx_i, cy_i, rad_i in carousel_slots:
                                    if math.hypot(event.pos[0] - cx_i, event.pos[1] - cy_i) <= rad_i:
                                        if self.selected_idx != i:
                                            self.selected_idx = i
                                            self._start_stream()
                                        break

                # Interpolación cíclica suave del carrusel hacia selected_idx
                diff = ((self.selected_idx - self.carousel_pos + 1.5) % 3.0) - 1.5
                self.carousel_pos = (self.carousel_pos + diff * (1.0 - math.exp(-dt * 11.0))) % 3.0

                # =========================================================
                # RENDERIZADO LIMPIO (SIN FRANJA INFERIOR SATURADA)
                # =========================================================
                self.screen.blit(self.backdrops[self.theme_name], (0, 0))
                self._render_header(pal, is_dark, mouse_pos, r_theme, r_hdr_aux)

                if self.view == "setup":
                    self._render_setup(
                        pal, is_dark, mouse_pos, stream_on, fs_eff, env_now, mvc_pct,
                        r_sim_toggle, r_rescan, visible_ports, port_rects, r_notch, r_bits, r_csv, r_test_btn, r_enter_hub,
                    )
                else:
                    self._render_hub(pal, is_dark, mouse_pos, carousel_slots, r_prev_arrow, r_next_arrow, r_cal, r_launch, level_01)

                # Pie de página minimalista (1 sola línea limpia)
                pygame.draw.line(self.screen, pal["hairline"], (40, FOOTER_Y), (WIN_W - 40, FOOTER_Y), 1)
                foot_txt = (
                    self.setup_status
                    if self.view == "setup"
                    else self.hub_banner
                )
                foot_col = pal[self.setup_status_col_key] if self.view == "setup" else pal["fg_muted"]
                self.screen.blit(self.fonts["micro"].render(foot_txt[:96], True, foot_col), (40, FOOTER_Y + 14))
                r_hint = "[T] TEMA  ·  [ESC] SALIR" if self.view == "setup" else "[←/→] CARRUSEL  ·  [T] TEMA  ·  [H] HARDWARE"
                rh_s = self.fonts["micro"].render(r_hint, True, pal["fg_muted"])
                self.screen.blit(rh_s, (WIN_W - 40 - rh_s.get_width(), FOOTER_Y + 14))

                pygame.display.flip()
        finally:
            self._stop_stream()
            pygame.quit()

    def _render_header(self, pal, is_dark, mouse_pos, r_theme, r_hdr_aux):
        glitch = 2 if (int(self.t * 3.0) % 19 == 0) else 0
        if is_dark:
            self.screen.blit(self.fonts["hero"].render("NEUROSPIKER", True, pal["neon_magenta"]), (42 - glitch, 16))
            self.screen.blit(self.fonts["hero"].render("NEUROSPIKER", True, pal["neon_cyan"]), (44 + glitch, 16))
        self.screen.blit(self.fonts["hero"].render("NEUROSPIKER", True, pal["fg_primary"]), (43, 16))

        sub = "// 00 CONFIGURACIÓN SPIKERBOX" if self.view == "setup" else "// 01 HUB DE JUEGOS"
        self.screen.blit(self.fonts["micro"].render(sub, True, pal["neon_cyan"]), (276, 29))

        aux_txt = (
            f"[M] MODO: {'SIMULADOR' if self.simulate else 'USB REAL'}"
            if self.view == "setup"
            else "[H] CONFIG HARDWARE"
        )
        aux_col = (
            (pal["neon_amber"] if self.simulate else pal["neon_green"])
            if self.view == "setup"
            else (pal["neon_cyan"] if r_hdr_aux.collidepoint(mouse_pos) else pal["fg_muted"])
        )
        thm_txt = f"[T] TEMA: {self.theme_name.upper()}"
        self.screen.blit(self.fonts["micro"].render(aux_txt, True, aux_col), (r_hdr_aux.x, 26))
        self.screen.blit(
            self.fonts["micro"].render(thm_txt, True, pal["neon_cyan"] if r_theme.collidepoint(mouse_pos) else pal["fg_primary"]),
            (r_theme.x, 26),
        )
        draw_tick_ruler(self.screen, 40, WIN_W - 40, 62, pal["hairline"], step=32, major_every=4)

    def _render_setup(
        self, pal, is_dark, mouse_pos, stream_on, fs_eff, env_now, mvc_pct,
        r_sim_toggle, r_rescan, visible_ports, port_rects, r_notch, r_bits, r_csv, r_test_btn, r_enter_hub,
    ):
        self.screen.blit(self.fonts["title"].render("00 // CONEXIÓN DEL SPIKERBOX", True, pal["fg_primary"]), (48, 92))

        # 01: Toggle Simulador vs USB Real
        sim_hov = r_sim_toggle.collidepoint(mouse_pos)
        if sim_hov:
            draw_cyber_reticle(self.screen, r_sim_toggle.x + 10, r_sim_toggle.centery, 6, pal["neon_cyan"], self.t)
        self.screen.blit(self.fonts["mono_b"].render("01", True, pal["neon_cyan"]), (r_sim_toggle.x + 26, r_sim_toggle.y + 10))
        self.screen.blit(self.fonts["mono"].render("FUENTE EMG", True, pal["fg_primary"]), (r_sim_toggle.x + 62, r_sim_toggle.y + 11))
        src_val = "SIMULADOR (SIN HARDWARE)" if self.simulate else "HUMAN SPIKERBOX (USB)"
        src_col = pal["neon_amber"] if self.simulate else pal["neon_green"]
        self.screen.blit(self.fonts["mono_b"].render(src_val, True, src_col), (r_sim_toggle.x + 206, r_sim_toggle.y + 10))
        pygame.draw.line(self.screen, pal["neon_cyan"] if sim_hov else pal["hairline"], (r_sim_toggle.x + 26, r_sim_toggle.bottom), (r_sim_toggle.right, r_sim_toggle.bottom), 1)

        # 02: Puertos seriales detectados
        self.screen.blit(self.fonts["mono_b"].render("02", True, pal["neon_cyan"]), (74, 208))
        self.screen.blit(self.fonts["mono"].render("PUERTOS SERIALES", True, pal["fg_primary"]), (110, 209))
        res_col = pal["neon_cyan"] if r_rescan.collidepoint(mouse_pos) else pal["fg_muted"]
        self.screen.blit(self.fonts["micro"].render("↻ AUTODETECTAR [R]", True, res_col), (r_rescan.x + 14, r_rescan.y + 5))

        if self.simulate:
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

        # 03 / 04 / 05 Parámetros rápidos
        for rect, idx_s, key_s, val_s, vcol in (
            (r_notch, "03", "NOTCH", f"{int(self.notch_freq)} HZ", pal["fg_primary"]),
            (r_bits, "04", "ADC", f"{self.res_bits}-BIT", pal["fg_primary"]),
            (r_csv, "05", "LOG CSV", "ACTIVO" if self.record_csv else "OFF", pal["neon_green"] if self.record_csv else pal["fg_muted"]),
        ):
            hov = rect.collidepoint(mouse_pos)
            self.screen.blit(self.fonts["mono_b"].render(idx_s, True, pal["neon_cyan"] if hov else pal["fg_muted"]), (rect.x + 8, rect.y + 9))
            self.screen.blit(self.fonts["micro"].render(key_s, True, pal["fg_muted"]), (rect.x + 42, rect.y + 11))
            self.screen.blit(self.fonts["mono_b"].render(val_s, True, vcol), (rect.x + 126, rect.y + 9))
            pygame.draw.line(self.screen, pal["neon_cyan"] if hov else pal["hairline"], (rect.x + 8, rect.bottom), (rect.right, rect.bottom), 1)

        # Botones abiertos (esquinas tipo mira HUD)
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

        # Divisor vertical 1px con ticks
        pygame.draw.line(self.screen, pal["hairline"], (600, 90), (600, FOOTER_Y - 22), 1)
        for ty in range(114, FOOTER_Y - 24, 52):
            pygame.draw.line(self.screen, pal["neon_cyan"], (597, ty), (603, ty), 1)

        # Columna derecha: Registro EMG en tiempo real (Doble traza, más amplio ahora sin barra inferior)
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

        if stream_on and self.stream is not None:
            _, filt_w, env_w = self.stream.get_windows(2.5)
            if filt_w.size > 4:
                n_pts = 340
                idx = np.linspace(0, filt_w.size - 1, n_pts).astype(int)
                yf, ye = filt_w[idx], env_w[idx]
                xs = np.linspace(rx0, rx1, n_pts)

                f_peak = max(float(np.max(np.abs(yf))) * 1.15, 80.0)
                ys_f = t1_mid - np.clip(yf / f_peak, -1.0, 1.0) * t1_half
                draw_glow_polyline(self.screen, [(float(x), float(y)) for x, y in zip(xs, ys_f)], pal["neon_cyan"], is_dark, thickness=1)

                e_max = max(self.threshold * 2.1, float(np.max(ye)) * 1.18, 40.0)
                thr_y = max(t2_top + 14, min(t2_bot - 4, t2_bot - int(min(self.threshold / e_max, 1.0) * t2_h)))
                draw_dashed_hline(self.screen, rx0, rx1, thr_y, pal["neon_magenta"], dash=8, gap=6)
                ttag = self.fonts["micro"].render(f"THR {self.threshold:04.0f}", True, pal["neon_magenta"])
                self.screen.blit(ttag, (rx1 - ttag.get_width(), thr_y - 14))

                ys_e = t2_bot - np.clip(ye / e_max, 0.0, 1.0) * t2_h
                seg_pts: List[Tuple[float, float]] = [(float(xs[0]), float(ys_e[0]))]
                seg_act = bool(ye[0] >= self.threshold)
                for i in range(1, n_pts):
                    pt = (float(xs[i]), float(ys_e[i]))
                    cur_act = bool(ye[i] >= self.threshold)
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

        # Métricas flotantes debajo del registro
        metrics = [
            ("RMS ACTUAL", f"{env_now:05.1f}", pal["neon_green"] if (stream_on and env_now >= self.threshold) else pal["neon_cyan"]),
            ("FS EFECTIVA", f"{fs_eff:06.1f} HZ", pal["neon_green"] if fs_eff > 100 else pal["fg_muted"]),
            ("MUESTRAS", f"{(self.stream.total_samples if stream_on and self.stream else 0):07d}", pal["fg_primary"]),
            ("MVC EST.", f"{int(mvc_pct):03d} %", pal["neon_amber"] if stream_on else pal["fg_muted"]),
        ]
        col_w = rw // 4
        for idx, (mk, mv, mc) in enumerate(metrics):
            mx = rx0 + idx * col_w
            self.screen.blit(self.fonts["micro"].render(mk, True, pal["fg_muted"]), (mx, 560))
            self.screen.blit(self.fonts["h2"].render(mv, True, mc), (mx, 582))
            pygame.draw.line(self.screen, pal["hairline"], (mx, 610), (mx + col_w - 18, 610), 1)

        if self.simulate and stream_on:
            sp = self.fonts["micro"].render("MODO SIMULADOR // PULSA [ESPACIO] PARA INYECTAR PULSO EMG", True, pal["neon_amber"])
            self.screen.blit(sp, (rx0 + rw // 2 - sp.get_width() // 2, 636))

    def _render_hub(self, pal, is_dark, mouse_pos, carousel_slots, r_prev, r_next, r_cal, r_launch, level_01):
        # Indicador superior discreto
        top_lbl = self.fonts["micro"].render("SELECCIONA UN JUEGO  //  USA ← / → O HAZ CLIC EN LOS PORTALES", True, pal["fg_muted"])
        self.screen.blit(top_lbl, (WIN_W // 2 - top_lbl.get_width() // 2, 82))

        # Ordenar por profundidad: los laterales primero y el central seleccionado al final
        ordered = sorted(carousel_slots, key=lambda item: -abs(item[1]))

        for i, rel, sc, cx, cy, _ in ordered:
            m = HUB_MODULES[i]
            is_center = abs(rel) < 0.25

            # Renderizar escena real del juego y aplicar máscara circular difuminada
            self.preview_surf.fill((0, 0, 0, 255))
            m["scene"](self.preview_surf, self.t + i * 0.6, level_01 if is_center else 0.0)
            alpha_arr = pygame.surfarray.pixels_alpha(self.preview_surf)
            alpha_scale = 1.0 - 0.42 * min(abs(rel), 1.0)
            if alpha_scale >= 0.99:
                alpha_arr[:] = self.feather_mask
            else:
                alpha_arr[:] = (self.feather_mask.astype(np.float32) * alpha_scale).astype(np.uint8)
            del alpha_arr

            target_sz = max(64, int(self.preview_size * sc))
            if target_sz != self.preview_size:
                draw_surf = pygame.transform.smoothscale(self.preview_surf, (target_sz, target_sz))
            else:
                draw_surf = self.preview_surf

            # Anillo técnico cyberpunk alrededor del portal seleccionado (y línea sutil en laterales)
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

            # Etiqueta discreta debajo de los portales laterales
            if not is_center:
                side_lbl = self.fonts["mono_b"].render(f"{m['idx']} {m['code']}", True, pal["fg_muted"])
                self.screen.blit(side_lbl, (cx - side_lbl.get_width() // 2, cy + target_sz // 2 + 16))

        # Flechas laterales minimalistas tipo HUD (sin caja)
        for rect, is_left in ((r_prev, True), (r_next, False)):
            hov = rect.collidepoint(mouse_pos)
            col = pal["neon_cyan"] if hov else pal["fg_muted"]
            mx, my = rect.centerx, rect.centery
            dx = 10 if is_left else -10
            pts = [(mx + dx, my - 20), (mx - dx, my), (mx + dx, my + 20)]
            draw_glow_polyline(self.screen, pts, col, is_dark, thickness=2)

        # Información centrada del juego seleccionado
        sel = HUB_MODULES[self.selected_idx]
        idx_title = f"{sel['idx']} // {sel['code']}"
        t_surf = self.fonts["index"].render(idx_title, True, pal["fg_primary"])
        self.screen.blit(t_surf, (WIN_W // 2 - t_surf.get_width() // 2, 476))

        # Línea acento cyberpunk centrada debajo del título
        lw = max(280, t_surf.get_width() + 40)
        lx0, lx1, ly = WIN_W // 2 - lw // 2, WIN_W // 2 + lw // 2, 520
        draw_glow_polyline(self.screen, [(lx0, ly), (lx1 - 12, ly), (lx1, ly - 8)], pal["neon_cyan"], is_dark, thickness=2)

        sub_s = self.fonts["micro"].render(f"{sel['sub']}   ·   RÉCORD HI {sel['hi']}", True, pal["neon_cyan"])
        cal_s = self.fonts["micro"].render(f"CALIBRACIÓN: {sel['cal']}", True, pal["fg_muted"])
        self.screen.blit(sub_s, (WIN_W // 2 - sub_s.get_width() // 2, 532))
        self.screen.blit(cal_s, (WIN_W // 2 - cal_s.get_width() // 2, 554))

        # Indicadores de posición del carrusel (3 puntos / marcas)
        for i in range(3):
            px = WIN_W // 2 + (i - 1) * 24
            py = 579
            if i == self.selected_idx:
                pygame.draw.line(self.screen, pal["neon_cyan"], (px - 7, py), (px + 7, py), 3)
            else:
                pygame.gfxdraw.filled_circle(self.screen, px, py, 2, pal["fg_muted"])

        # Acciones abiertas centradas (esquinas tipo mira HUD)
        cal_hov = r_cal.collidepoint(mouse_pos)
        lch_hov = r_launch.collidepoint(mouse_pos)
        draw_corner_brackets(self.screen, r_cal, pal["neon_cyan"] if cal_hov else pal["hairline"], length=10)
        draw_corner_brackets(self.screen, r_launch, pal["neon_green"] if lch_hov else pal["neon_cyan"], length=10)
        self.screen.blit(self.fonts["mono_b"].render("◢ [C] CALIBRAR", True, pal["neon_cyan"] if cal_hov else pal["fg_primary"]), (r_cal.x + 28, r_cal.y + 13))
        self.screen.blit(self.fonts["mono_b"].render("◢ [ENTER] JUGAR →", True, pal["neon_green"] if lch_hov else pal["neon_cyan"]), (r_launch.x + 24, r_launch.y + 13))

        hint_space = "MANTÉN [ESPACIO] PARA FUERZA CONTINUA" if self.selected_idx == 2 else "PULSA [ESPACIO] PARA PROBAR EL PULSO"
        hs = self.fonts["micro"].render(hint_space if self.simulate else "SPIKERBOX CONECTADO EN VIVO", True, pal["fg_muted"])
        self.screen.blit(hs, (WIN_W // 2 - hs.get_width() // 2, 654))


if __name__ == "__main__":
    CyberpunkHubProto().run()
