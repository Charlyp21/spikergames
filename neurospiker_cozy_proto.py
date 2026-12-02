#!/usr/bin/env python3
"""NeuroSpiker Games — Prototipo UI 'Organic & Soft Tactile' (skill: emg-organic-cozy).

Características:
- Cero cajas rígidas, cero bordes duros, cero cuadrículas técnicas.
- Dual-Theme (dark / light) con transición suave al pulsar la tecla T (o el botón de tema).
- Carrusel horizontal elástico (1.15x) con iconos ilustrados flotantes para Flappy, Dino y Carros.
- Indicador EMG orgánico: píldora vertical fluida en el margen izquierdo + halo/arco diegético.
- Compatible con Human SpikerBox real o Modo Simulación (pulsa o mantén ESPACIO).
"""

from __future__ import annotations

import math
import time
from typing import Dict, List, Optional, Tuple

import pygame

from neurospiker.emg import HumanSpikerBoxStream, PortInfo, detectar_spikerbox, listar_puertos_serial

WIN_W, WIN_H = 1240, 740


# =====================================================================
# 1. SISTEMA DUAL-THEME CON TRANSICIÓN SUAVE (TECLA T)
# =====================================================================

THEMES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "dark": {
        "bg": (0x1E, 0x20, 0x29),            # #1E2029 Pizarra nocturno suave
        "surface_soft": (0x29, 0x2C, 0x38),  # #292C38 Elevación sutil sin borde
        "fg_primary": (0xF3, 0xEF, 0xEA),    # #F3EFEA Crema cálido
        "fg_muted": (0x9C, 0xA0, 0xB0),      # #9CA0B0 Lavanda apagado
        "emg_fill": (0x8B, 0xD5, 0xCA),      # #8BD5CA Menta suave
        "emg_trigger": (0xF5, 0xA9, 0x7F),   # #F5A97F Durazno cálido
        "horizon": (0x36, 0x3A, 0x4A),       # #363A4A Elementos ambientales
    },
    "light": {
        "bg": (0xFA, 0xF6, 0xF0),            # #FAF6F0 Crema papel ilustrado
        "surface_soft": (0xEF, 0xE8, 0xDC),  # #EFE8DC Arena suave sin bordes
        "fg_primary": (0x2C, 0x2A, 0x29),    # #2C2A29 Carbón cálido
        "fg_muted": (0x7A, 0x74, 0x6C),      # #7A746C Topo suave
        "emg_fill": (0x2A, 0x9D, 0x8F),      # #2A9D8F Verde azulado vibrante
        "emg_trigger": (0xE7, 0x6F, 0x51),   # #E76F51 Terracota brillante
        "horizon": (0xE6, 0xDE, 0xC8),       # #E6DEC8 Siluetas suaves de fondo
    },
}


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    return (
        int(lerp(c1[0], c2[0], t)),
        int(lerp(c1[1], c2[1], t)),
        int(lerp(c1[2], c2[2], t)),
    )


class ThemeController:
    """Gestiona el cambio suave entre tema dark y light con tecla T."""

    def __init__(self, initial: str = "dark"):
        self.mode = initial
        self.current: Dict[str, Tuple[float, float, float]] = {
            k: (float(v[0]), float(v[1]), float(v[2])) for k, v in THEMES[initial].items()
        }

    def toggle(self):
        self.mode = "light" if self.mode == "dark" else "dark"

    def update(self, dt: float):
        target = THEMES[self.mode]
        k = 1.0 - math.exp(-dt * 9.0)
        for name, tgt in target.items():
            cur = self.current[name]
            self.current[name] = (
                lerp(cur[0], tgt[0], k),
                lerp(cur[1], tgt[1], k),
                lerp(cur[2], tgt[2], k),
            )

    def col(self, name: str) -> Tuple[int, int, int]:
        c = self.current[name]
        return (int(round(c[0])), int(round(c[1])), int(round(c[2])))


# =====================================================================
# 2. UTILIDADES ORGÁNICAS (SOMBRAS SUAVES, PÍLDORAS, PAISAJE, FUENTES)
# =====================================================================

def load_cozy_fonts() -> Dict[str, pygame.font.Font]:
    """Fuentes geométricas/redondeadas limpias."""
    fam = "nunito,quicksand,dejavusans,liberationsans,arial"
    return {
        "hero": pygame.font.SysFont(fam, 42, bold=True),
        "score": pygame.font.SysFont(fam, 54, bold=True),
        "h1": pygame.font.SysFont(fam, 28, bold=True),
        "h2": pygame.font.SysFont(fam, 21, bold=True),
        "body": pygame.font.SysFont(fam, 16),
        "body_b": pygame.font.SysFont(fam, 16, bold=True),
        "small": pygame.font.SysFont(fam, 14),
        "small_b": pygame.font.SysFont(fam, 14, bold=True),
    }


def draw_soft_shadow_pill(surface: pygame.Surface, rect: pygame.Rect, is_dark: bool, spread: int = 10, offset_y: int = 6):
    """Dibuja una sombra difusa multicapa sin contorno."""
    base_alpha = 26 if is_dark else 16
    for i in range(3, 0, -1):
        pad = int(spread * (i / 3.0))
        s_rect = pygame.Rect(0, 0, rect.width + pad * 2, rect.height + pad * 2)
        shad = pygame.Surface(s_rect.size, pygame.SRCALPHA)
        rad = s_rect.height // 2
        pygame.draw.rect(shad, (12, 14, 20, base_alpha // i), s_rect, border_radius=rad)
        surface.blit(shad, (rect.x - pad, rect.y - pad + offset_y))


def draw_soft_shadow_circle(surface: pygame.Surface, center: Tuple[int, int], radius: int, is_dark: bool, offset_y: int = 10):
    base_alpha = 32 if is_dark else 18
    for i in range(3, 0, -1):
        r = radius + i * 6
        shad = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
        pygame.draw.circle(shad, (12, 14, 20, base_alpha // i), (r + 1, r + 1), r)
        surface.blit(shad, (center[0] - r - 1, center[1] - r - 1 + offset_y))


def draw_pill_button(
    surface: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    font: pygame.font.Font,
    bg: Tuple[int, int, int],
    fg: Tuple[int, int, int],
    is_dark: bool,
    hovered: bool = False,
    shadow: bool = True,
) -> pygame.Rect:
    """Píldora totalmente redondeada (border_radius = height // 2), sin bordes duros."""
    draw_rect = rect.move(0, -2 if hovered else 0)
    if shadow:
        draw_soft_shadow_pill(surface, draw_rect, is_dark, spread=9 if hovered else 6, offset_y=7 if hovered else 4)
    col = lerp_color(bg, (255, 255, 255) if is_dark else (0, 0, 0), 0.08 if hovered else 0.0)
    pygame.draw.rect(surface, col, draw_rect, border_radius=draw_rect.height // 2)
    txt = font.render(label, True, fg)
    surface.blit(txt, (draw_rect.centerx - txt.get_width() // 2, draw_rect.centery - txt.get_height() // 2))
    return draw_rect


def draw_organic_landscape(surface: pygame.Surface, theme: ThemeController, t: float):
    """Paisaje suave con colinas onduladas y nubes orgánicas sin líneas duras."""
    bg = theme.col("bg")
    horizon = theme.col("horizon")
    soft_hill = lerp_color(bg, horizon, 0.52)

    surface.fill(bg)

    # Nubes orgánicas flotantes (píldoras muy tenues)
    cloud_col = lerp_color(bg, horizon, 0.35)
    for idx, (base_x, cy, cw, ch, spd) in enumerate(
        [(180, 120, 140, 32, 8.0), (620, 92, 170, 36, 6.0), (1020, 145, 130, 28, 10.0)]
    ):
        cx = int((base_x + t * spd) % (WIN_W + cw + 80)) - cw
        pygame.draw.rect(surface, cloud_col, (cx, cy, cw, ch), border_radius=ch // 2)
        pygame.draw.rect(surface, cloud_col, (cx + cw // 4, cy - ch // 2, cw // 2, ch), border_radius=ch // 2)

    # Colina trasera suave
    pts_back = [(0, WIN_H)]
    for x in range(0, WIN_W + 40, 40):
        y = WIN_H - 135 + math.sin(x * 0.0045 + t * 0.15) * 30 + math.cos(x * 0.009) * 14
        pts_back.append((x, int(y)))
    pts_back.append((WIN_W, WIN_H))
    pygame.draw.polygon(surface, soft_hill, pts_back)

    # Colina frontal suave
    pts_front = [(0, WIN_H)]
    for x in range(0, WIN_W + 40, 40):
        y = WIN_H - 72 + math.sin(x * 0.006 - t * 0.22 + 1.2) * 22
        pts_front.append((x, int(y)))
    pts_front.append((WIN_W, WIN_H))
    pygame.draw.polygon(surface, horizon, pts_front)


def draw_fluid_emg_pill(
    surface: pygame.Surface,
    x: int,
    y: int,
    w: int,
    h: int,
    level_01: float,
    threshold_01: float,
    triggered: bool,
    theme: ThemeController,
    fonts: Dict[str, pygame.font.Font],
    label: str = "EMG",
):
    """Indicador EMG orgánico: píldora vertical fluida sin borde en el margen izquierdo."""
    track = pygame.Rect(x, y, w, h)
    draw_soft_shadow_pill(surface, track, theme.mode == "dark", spread=8, offset_y=5)
    pygame.draw.rect(surface, theme.col("surface_soft"), track, border_radius=w // 2)

    # Relleno fluido suave
    level_01 = max(0.0, min(1.0, level_01))
    fill_h = int(level_01 * (h - 8))
    fill_col = theme.col("emg_trigger") if triggered else theme.col("emg_fill")
    if fill_h > 4:
        fill_rect = pygame.Rect(x + 4, y + h - 4 - fill_h, w - 8, fill_h)
        pygame.draw.rect(surface, fill_col, fill_rect, border_radius=(w - 8) // 2)

    # Marca suave del umbral (pequeño punto flotante en el borde derecho de la píldora)
    thr_y = y + h - 4 - int(max(0.05, min(0.95, threshold_01)) * (h - 8))
    dot_col = theme.col("emg_trigger") if triggered else theme.col("fg_muted")
    pygame.draw.circle(surface, dot_col, (x + w + 10, thr_y), 4)

    # Etiqueta limpia debajo (sin contenedor)
    lbl = fonts["small_b"].render(label, True, theme.col("fg_muted"))
    surface.blit(lbl, (track.centerx - lbl.get_width() // 2, track.bottom + 10))


def draw_diegetic_halo(
    surface: pygame.Surface,
    center: Tuple[int, int],
    base_radius: int,
    level_01: float,
    triggered: bool,
    theme: ThemeController,
):
    """Halo y arco progresivo orgánico alrededor de un personaje/icono."""
    level_01 = max(0.0, min(1.0, level_01))
    col = theme.col("emg_trigger") if triggered else theme.col("emg_fill")
    expand = int(base_radius + 10 + level_01 * 28)

    # Resplandor translúcido suave
    halo_surf = pygame.Surface((expand * 2 + 12, expand * 2 + 12), pygame.SRCALPHA)
    hc = (expand + 6, expand + 6)
    alpha_outer = int(28 + level_01 * 55)
    pygame.draw.circle(halo_surf, (*col, alpha_outer), hc, expand)
    pygame.draw.circle(halo_surf, (*col, int(alpha_outer * 0.65)), hc, max(10, expand - 10))
    surface.blit(halo_surf, (center[0] - hc[0], center[1] - hc[1]))

    # Arco progresivo suave (sin borde duro)
    arc_r = base_radius + 14
    arc_rect = pygame.Rect(center[0] - arc_r, center[1] - arc_r, arc_r * 2, arc_r * 2)
    sweep = max(0.05, level_01 * math.tau)
    pygame.draw.arc(surface, col, arc_rect, math.pi / 2 - sweep, math.pi / 2, 5)


# =====================================================================
# 3. ICONOS ILUSTRADOS MINIMALISTAS PARA EL CARRUSEL
# =====================================================================

def draw_icon_flappy(surface: pygame.Surface, center: Tuple[int, int], scale: float, theme: ThemeController, t: float):
    cx, cy = center
    r = int(68 * scale)
    draw_soft_shadow_circle(surface, (cx, cy), r, theme.mode == "dark", offset_y=int(10 * scale))
    pygame.draw.circle(surface, theme.col("surface_soft"), (cx, cy), r)

    # Pájaro minimalista flotante
    bob = math.sin(t * 4.0) * 4 * scale
    bx, by = cx - int(4 * scale), int(cy + bob)
    body_r = int(24 * scale)
    pygame.draw.circle(surface, theme.col("emg_trigger"), (bx, by), body_r)
    # Ala suave
    wing_off = int(math.sin(t * 8.0) * 4 * scale)
    pygame.draw.ellipse(
        surface,
        theme.col("fg_primary"),
        (bx - int(18 * scale), by - int(2 * scale) + wing_off, int(22 * scale), int(13 * scale)),
    )
    # Pico redondeado
    pygame.draw.polygon(
        surface,
        theme.col("emg_fill"),
        [
            (bx + int(19 * scale), by - int(5 * scale)),
            (bx + int(34 * scale), by + int(1 * scale)),
            (bx + int(19 * scale), by + int(8 * scale)),
        ],
    )
    # Ojo
    pygame.draw.circle(surface, theme.col("bg"), (bx + int(10 * scale), by - int(7 * scale)), max(2, int(4 * scale)))


def draw_icon_dino(surface: pygame.Surface, center: Tuple[int, int], scale: float, theme: ThemeController, t: float):
    cx, cy = center
    r = int(68 * scale)
    draw_soft_shadow_circle(surface, (cx, cy), r, theme.mode == "dark", offset_y=int(10 * scale))
    pygame.draw.circle(surface, theme.col("surface_soft"), (cx, cy), r)

    hop = abs(math.sin(t * 3.0)) * 5 * scale
    col = theme.col("emg_fill")
    dx, dy = cx - int(18 * scale), int(cy - int(20 * scale) - hop)
    s = scale
    # Silueta orgánica redondeada de T-Rex
    pygame.draw.rect(surface, col, (dx + int(6 * s), dy + int(16 * s), int(24 * s), int(22 * s)), border_radius=int(8 * s))
    pygame.draw.rect(surface, col, (dx + int(16 * s), dy, int(24 * s), int(18 * s)), border_radius=int(7 * s))
    pygame.draw.rect(surface, col, (dx - int(4 * s), dy + int(20 * s), int(14 * s), int(9 * s)), border_radius=int(5 * s))
    pygame.draw.rect(surface, col, (dx + int(10 * s), dy + int(34 * s), int(7 * s), int(12 * s)), border_radius=int(3 * s))
    pygame.draw.rect(surface, col, (dx + int(21 * s), dy + int(34 * s), int(7 * s), int(10 * s)), border_radius=int(3 * s))
    pygame.draw.circle(surface, theme.col("bg"), (dx + int(28 * s), dy + int(7 * s)), max(2, int(3 * s)))


def draw_icon_car(surface: pygame.Surface, center: Tuple[int, int], scale: float, theme: ThemeController, t: float):
    cx, cy = center
    r = int(68 * scale)
    draw_soft_shadow_circle(surface, (cx, cy), r, theme.mode == "dark", offset_y=int(10 * scale))
    pygame.draw.circle(surface, theme.col("surface_soft"), (cx, cy), r)

    drift = math.sin(t * 2.5) * 4 * scale
    s = scale
    car_x = cx - int(30 * s)
    car_y = int(cy - int(14 * s) + drift)
    # Carrocería cápsula suave
    pygame.draw.rect(surface, theme.col("emg_trigger"), (car_x, car_y, int(60 * s), int(28 * s)), border_radius=int(13 * s))
    # Cabina
    pygame.draw.rect(surface, theme.col("bg"), (car_x + int(28 * s), car_y + int(5 * s), int(14 * s), int(18 * s)), border_radius=int(6 * s))
    # Faros suaves
    pygame.draw.circle(surface, theme.col("fg_primary"), (car_x + int(56 * s), car_y + int(8 * s)), max(2, int(3 * s)))
    pygame.draw.circle(surface, theme.col("fg_primary"), (car_x + int(56 * s), car_y + int(20 * s)), max(2, int(3 * s)))
    # Estela orgánica detrás
    pygame.draw.rect(surface, theme.col("emg_fill"), (car_x - int(16 * s), car_y + int(11 * s), int(11 * s), int(6 * s)), border_radius=int(3 * s))


GAMES_META = [
    {
        "id": "flappy",
        "title": "Flappy",
        "subtitle": "Pulsos breves · Saltitos suaves en el aire",
        "draw_icon": draw_icon_flappy,
        "cal_hint": "Haz 3 o 4 pulsos suaves y rápidos",
    },
    {
        "id": "dino",
        "title": "Dino",
        "subtitle": "Contracción firme · Salto con histéresis",
        "draw_icon": draw_icon_dino,
        "cal_hint": "Haz 2 o 3 contracciones firmes y breves",
    },
    {
        "id": "car",
        "title": "Carros",
        "subtitle": "Fuerza continua · Reposo ↑  Media →  Fuerza ↓",
        "draw_icon": draw_icon_car,
        "cal_hint": "Sostén una contracción cómoda durante 3–4 s",
    },
]


# =====================================================================
# 4. PROTOTIPO INTERACTIVO COMPLETO (SETUP -> HUB -> CALIBRACIÓN -> HUD)
# =====================================================================

class OrganicProtoApp:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        pygame.display.set_caption("NeuroSpiker Games — Prototipo Organic & Soft Tactile")
        self.clock = pygame.time.Clock()
        self.fonts = load_cozy_fonts()
        self.theme = ThemeController("dark")

        # Estado de hardware / simulación
        self.simulate = True
        self.notch_freq = 60.0
        self.ports: List[PortInfo] = listar_puertos_serial()
        self.port: Optional[str] = detectar_spikerbox() or (self.ports[0].device if self.ports else None)
        if any(p.is_backyard_brains for p in self.ports):
            self.simulate = False

        self.stream: Optional[HumanSpikerBoxStream] = None
        self.env_smooth = 0.0
        self.threshold = 95.0
        self.sim_hold = 0.0

        # Navegación: "setup", "hub", "calibrate", "hud_demo"
        self.view = "setup"
        self.selected_idx = 0
        self.card_scales = [1.15, 1.0, 1.0]
        self.t = 0.0

        # Estado de calibración
        self.cal_running = False
        self.cal_done = False
        self.cal_t0 = 0.0

        # Estado de demo HUD diegético
        self.demo_score = 0
        self.demo_char_y = WIN_H * 0.52
        self.demo_char_vy = 0.0
        self.demo_armed = True

        self._restart_stream()

    def _stop_stream(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream = None

    def _restart_stream(self):
        self._stop_stream()
        sim_mode = "continuous" if (self.view == "hud_demo" and GAMES_META[self.selected_idx]["id"] == "car") else "burst"
        try:
            self.stream = HumanSpikerBoxStream(
                port=self.port,
                simulate=self.simulate,
                sim_mode=sim_mode,
                notch_freq=self.notch_freq,
                env_window_ms=70.0,
            )
            if self.simulate:
                self.stream.set_sim_auto_bursts(False)
                self.stream.set_sim_auto_wave(False)
            self.stream.start()
        except Exception:
            self.simulate = True
            self.stream = HumanSpikerBoxStream(simulate=True, sim_mode=sim_mode, notch_freq=self.notch_freq, env_window_ms=70.0)
            self.stream.start()

    def _draw_top_pills(self, mouse_pos: Tuple[int, int]):
        """Píldoras discretas flotantes en la esquina superior derecha."""
        is_dark = self.theme.mode == "dark"
        theme_lbl = "☾ Nocturno (T)" if is_dark else "☀ Día (T)"
        r_theme = pygame.Rect(WIN_W - 186, 26, 154, 38)
        draw_pill_button(
            self.screen,
            r_theme,
            theme_lbl,
            self.fonts["small_b"],
            self.theme.col("surface_soft"),
            self.theme.col("fg_primary"),
            is_dark,
            hovered=r_theme.collidepoint(mouse_pos),
        )
        r_back = None
        if self.view != "setup":
            r_back = pygame.Rect(WIN_W - 332, 26, 134, 38)
            back_lbl = "⚙ Conexión" if self.view == "hub" else "← Hub"
            draw_pill_button(
                self.screen,
                r_back,
                back_lbl,
                self.fonts["small_b"],
                self.theme.col("surface_soft"),
                self.theme.col("fg_muted"),
                is_dark,
                hovered=r_back.collidepoint(mouse_pos),
            )
        return r_theme, r_back

    def run(self):
        try:
            running = True
            while running:
                dt = min(self.clock.tick(60) / 1000.0, 0.05)
                self.t += dt
                self.theme.update(dt)
                mouse_pos = pygame.mouse.get_pos()

                # Actualizar señal EMG suavizada con interpolación exponencial (Juice)
                raw_env = self.stream.current_envelope if self.stream else 0.0
                self.env_smooth = lerp(self.env_smooth, raw_env, 1.0 - math.exp(-dt * 12.0))
                level_01 = min(1.0, self.env_smooth / max(self.threshold * 1.8, 120.0))
                thr_01 = min(0.9, self.threshold / max(self.threshold * 1.8, 120.0))
                triggered = self.env_smooth >= self.threshold

                # Simulación continua con ESPACIO mantenido en modo Carros
                if self.simulate and self.stream and self.view == "hud_demo" and GAMES_META[self.selected_idx]["id"] == "car":
                    keys = pygame.key.get_pressed()
                    self.sim_hold = min(1.0, self.sim_hold + 1.8 * dt) if keys[pygame.K_SPACE] else max(0.0, self.sim_hold - 1.8 * dt)
                    self.stream.set_sim_force_level(self.sim_hold)

                # Botones por vista
                r_theme = pygame.Rect(WIN_W - 186, 26, 154, 38)
                r_back = pygame.Rect(WIN_W - 332, 26, 134, 38) if self.view != "setup" else None

                # Rects de Setup
                r_sim = pygame.Rect(140, 250, 360, 50)
                r_port = pygame.Rect(140, 320, 360, 50)
                r_notch = pygame.Rect(140, 390, 172, 44)
                r_pulse = pygame.Rect(328, 390, 172, 44)
                r_enter = pygame.Rect(140, 476, 360, 56)

                # Rects de Hub
                r_hub_cal = pygame.Rect(WIN_W // 2 - 210, 566, 200, 50)
                r_hub_demo = pygame.Rect(WIN_W // 2 + 10, 566, 200, 50)
                carousel_centers = [(WIN_W // 2 - 310, 336), (WIN_W // 2, 336), (WIN_W // 2 + 310, 336)]

                # Rects de Calibración
                r_cal_action = pygame.Rect(WIN_W // 2 - 140, 586, 280, 52)

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_t:
                            self.theme.toggle()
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
                            if self.view == "hud_demo" and GAMES_META[self.selected_idx]["id"] != "car":
                                self.demo_char_vy = -320.0
                                self.demo_score += 1
                        elif self.view == "hub":
                            if event.key == pygame.K_LEFT:
                                self.selected_idx = (self.selected_idx - 1) % 3
                            elif event.key == pygame.K_RIGHT:
                                self.selected_idx = (self.selected_idx + 1) % 3
                            elif event.key == pygame.K_RETURN:
                                self.view = "calibrate"
                                self.cal_running = False
                                self.cal_done = False
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        if r_theme.collidepoint(event.pos):
                            self.theme.toggle()
                        elif r_back and r_back.collidepoint(event.pos):
                            self.view = "setup" if self.view == "hub" else "hub"
                            self._restart_stream()
                        elif self.view == "setup":
                            if r_sim.collidepoint(event.pos):
                                self.simulate = not self.simulate
                                self._restart_stream()
                            elif r_port.collidepoint(event.pos) and not self.simulate:
                                self.ports = listar_puertos_serial()
                                if self.ports:
                                    devs = [p.device for p in self.ports]
                                    cur = devs.index(self.port) if self.port in devs else -1
                                    self.port = devs[(cur + 1) % len(devs)]
                                    self._restart_stream()
                            elif r_notch.collidepoint(event.pos):
                                self.notch_freq = 50.0 if self.notch_freq == 60.0 else 60.0
                                self._restart_stream()
                            elif r_pulse.collidepoint(event.pos) and self.simulate and self.stream:
                                self.stream.inject_simulated_burst(0.26)
                            elif r_enter.collidepoint(event.pos):
                                self.view = "hub"
                        elif self.view == "hub":
                            for i, (cx, cy) in enumerate(carousel_centers):
                                if math.hypot(event.pos[0] - cx, event.pos[1] - cy) <= 84:
                                    self.selected_idx = i
                            if r_hub_cal.collidepoint(event.pos):
                                self.view = "calibrate"
                                self.cal_running = False
                                self.cal_done = False
                            elif r_hub_demo.collidepoint(event.pos):
                                self.view = "hud_demo"
                                self.demo_score = 0
                                self.demo_char_y = WIN_H * 0.52
                                self.demo_char_vy = 0.0
                                self._restart_stream()
                        elif self.view == "calibrate":
                            if r_cal_action.collidepoint(event.pos):
                                if not self.cal_running and not self.cal_done:
                                    self.cal_running = True
                                    self.cal_t0 = time.perf_counter()
                                elif self.cal_done:
                                    self.view = "hud_demo"
                                    self.demo_score = 0
                                    self._restart_stream()

                # Actualizar escalas elásticas del carrusel (1.15x seleccionado)
                for i in range(3):
                    target_s = 1.15 if i == self.selected_idx else 0.94
                    self.card_scales[i] = lerp(self.card_scales[i], target_s, 1.0 - math.exp(-dt * 11.0))

                # Actualizar calibración orgánica
                if self.view == "calibrate" and self.cal_running:
                    el = time.perf_counter() - self.cal_t0
                    if self.simulate and self.stream and el >= 4.0:
                        if int((el - 4.0) * 10) in (8, 22, 36):
                            self.stream.inject_simulated_burst(0.22)
                    if el >= 9.0:
                        self.cal_running = False
                        self.cal_done = True

                # Actualizar física suave del demo HUD
                if self.view == "hud_demo":
                    gid = GAMES_META[self.selected_idx]["id"]
                    if gid == "car":
                        # Reposo -> sube, Fuerza -> baja
                        u = level_01
                        vy = (u - 0.45) * 340.0
                        self.demo_char_y = max(160.0, min(WIN_H - 180.0, self.demo_char_y + vy * dt))
                    else:
                        if not self.demo_armed and not triggered:
                            self.demo_armed = True
                        elif self.demo_armed and triggered:
                            self.demo_armed = False
                            self.demo_char_vy = -320.0
                            self.demo_score += 1
                        self.demo_char_vy += 880.0 * dt
                        self.demo_char_y += self.demo_char_vy * dt
                        floor_y = WIN_H - 175.0
                        if self.demo_char_y > floor_y:
                            self.demo_char_y = floor_y
                            self.demo_char_vy = 0.0
                        if self.demo_char_y < 140.0:
                            self.demo_char_y = 140.0
                            self.demo_char_vy = 0.0

                # =========================================================
                # RENDERIZADO ORGÁNICO
                # =========================================================
                draw_organic_landscape(self.screen, self.theme, self.t)
                is_dark = self.theme.mode == "dark"
                self._draw_top_pills(mouse_pos)

                # Indicador EMG: píldora vertical fluida en el margen izquierdo
                draw_fluid_emg_pill(
                    self.screen, 38, 175, 24, 340, level_01, thr_01, triggered, self.theme, self.fonts, label="EMG"
                )

                if self.view == "setup":
                    self._render_setup(mouse_pos, r_sim, r_port, r_notch, r_pulse, r_enter, level_01, triggered, is_dark)
                elif self.view == "hub":
                    self._render_hub(mouse_pos, carousel_centers, r_hub_cal, r_hub_demo, level_01, triggered, is_dark)
                elif self.view == "calibrate":
                    self._render_calibration(mouse_pos, r_cal_action, level_01, triggered, is_dark)
                elif self.view == "hud_demo":
                    self._render_hud_demo(level_01, triggered, is_dark)

                pygame.display.flip()
        finally:
            self._stop_stream()
            pygame.quit()

    def _render_setup(self, mouse_pos, r_sim, r_port, r_notch, r_pulse, r_enter, level_01, triggered, is_dark):
        t = self.theme
        self.screen.blit(self.fonts["hero"].render("NeuroSpiker Games", True, t.col("fg_primary")), (140, 118))
        self.screen.blit(
            self.fonts["body"].render("Conexión orgánica y prueba rápida de tu señal EMG", True, t.col("fg_muted")),
            (142, 174),
        )

        sim_lbl = "Modo Simulación: ACTIVO" if self.simulate else "Modo Hardware: Human SpikerBox"
        sim_bg = t.col("emg_fill") if self.simulate else t.col("surface_soft")
        sim_fg = t.col("bg") if self.simulate else t.col("fg_primary")
        draw_pill_button(self.screen, r_sim, sim_lbl, self.fonts["body_b"], sim_bg, sim_fg, is_dark, r_sim.collidepoint(mouse_pos))

        port_lbl = "Sin puerto USB (Simulador)" if self.simulate else f"Puerto: {self.port or 'Autodetectar'}"
        draw_pill_button(
            self.screen, r_port, port_lbl, self.fonts["body"], t.col("surface_soft"), t.col("fg_muted") if self.simulate else t.col("fg_primary"),
            is_dark, (not self.simulate) and r_port.collidepoint(mouse_pos),
        )

        draw_pill_button(
            self.screen, r_notch, f"Notch: {int(self.notch_freq)} Hz", self.fonts["small_b"],
            t.col("surface_soft"), t.col("fg_primary"), is_dark, r_notch.collidepoint(mouse_pos),
        )
        draw_pill_button(
            self.screen, r_pulse, "Probar pulso (ESPACIO)", self.fonts["small_b"],
            t.col("surface_soft"), t.col("emg_trigger") if self.simulate else t.col("fg_muted"), is_dark,
            self.simulate and r_pulse.collidepoint(mouse_pos),
        )
        draw_pill_button(
            self.screen, r_enter, "Entrar al Hub  →", self.fonts["h2"],
            t.col("emg_trigger"), t.col("bg"), is_dark, r_enter.collidepoint(mouse_pos),
        )

        # Halo orgánico de prueba de señal a la derecha (sin caja ni cuadrícula)
        orb_center = (870, 370)
        draw_diegetic_halo(self.screen, orb_center, 82, level_01, triggered, t)
        draw_soft_shadow_circle(self.screen, orb_center, 78, is_dark)
        pygame.draw.circle(self.screen, t.col("surface_soft"), orb_center, 78)

        val_txt = self.fonts["h1"].render(f"{self.env_smooth:4.0f}", True, t.col("emg_trigger") if triggered else t.col("fg_primary"))
        sub_txt = self.fonts["small"].render("RMS en vivo", True, t.col("fg_muted"))
        self.screen.blit(val_txt, (orb_center[0] - val_txt.get_width() // 2, orb_center[1] - 24))
        self.screen.blit(sub_txt, (orb_center[0] - sub_txt.get_width() // 2, orb_center[1] + 12))

        fs = self.stream.get_effective_fs() if self.stream else 0.0
        hint = self.fonts["small"].render(f"Señal activa · ~{fs:.0f} Hz · Pulsa T para cambiar tema", True, t.col("fg_muted"))
        self.screen.blit(hint, (orb_center[0] - hint.get_width() // 2, orb_center[1] + 130))

    def _render_hub(self, mouse_pos, centers, r_cal, r_demo, level_01, triggered, is_dark):
        t = self.theme
        title = self.fonts["hero"].render("NeuroSpiker Games", True, t.col("fg_primary"))
        self.screen.blit(title, (WIN_W // 2 - title.get_width() // 2, 76))
        sub = self.fonts["body"].render("Usa ← / → o haz clic en un icono para elegir tu experiencia", True, t.col("fg_muted"))
        self.screen.blit(sub, (WIN_W // 2 - sub.get_width() // 2, 130))

        # Carrusel horizontal de iconos flotantes (sin cajas)
        for i, g in enumerate(GAMES_META):
            cx, cy = centers[i]
            sc = self.card_scales[i]
            lift = int((sc - 0.94) * 75)
            pos = (cx, cy - lift)
            if i == self.selected_idx:
                draw_diegetic_halo(self.screen, pos, int(68 * sc), level_01, triggered, t)
            g["draw_icon"](self.screen, pos, sc, t, self.t + i * 0.8)

            # Título redondeado flotando debajo del icono
            lbl_font = self.fonts["h1"] if i == self.selected_idx else self.fonts["h2"]
            lbl_col = t.col("fg_primary") if i == self.selected_idx else t.col("fg_muted")
            lbl = lbl_font.render(g["title"], True, lbl_col)
            self.screen.blit(lbl, (cx - lbl.get_width() // 2, cy + 104))

        # Descripción suave del juego seleccionado
        sel = GAMES_META[self.selected_idx]
        desc = self.fonts["body"].render(sel["subtitle"], True, t.col("fg_muted"))
        self.screen.blit(desc, (WIN_W // 2 - desc.get_width() // 2, 502))

        draw_pill_button(
            self.screen, r_cal, "Calibrar y Jugar", self.fonts["body_b"],
            t.col("emg_fill"), t.col("bg"), is_dark, r_cal.collidepoint(mouse_pos),
        )
        draw_pill_button(
            self.screen, r_demo, "Probar HUD Vivo", self.fonts["body_b"],
            t.col("surface_soft"), t.col("fg_primary"), is_dark, r_demo.collidepoint(mouse_pos),
        )

    def _render_calibration(self, mouse_pos, r_action, level_01, triggered, is_dark):
        t = self.theme
        sel = GAMES_META[self.selected_idx]
        hdr = self.fonts["h1"].render(f"Calibración · {sel['title']}", True, t.col("fg_primary"))
        self.screen.blit(hdr, (WIN_W // 2 - hdr.get_width() // 2, 84))

        center = (WIN_W // 2, 345)
        if not self.cal_running and not self.cal_done:
            draw_diegetic_halo(self.screen, center, 92, level_01, triggered, t)
            draw_soft_shadow_circle(self.screen, center, 88, is_dark)
            pygame.draw.circle(self.screen, t.col("surface_soft"), center, 88)
            sel["draw_icon"](self.screen, center, 1.0, t, self.t)
            hint = self.fonts["body"].render(f"4s en reposo · luego 5s: {sel['cal_hint']}", True, t.col("fg_muted"))
            self.screen.blit(hint, (WIN_W // 2 - hint.get_width() // 2, 502))
            draw_pill_button(
                self.screen, r_action, "Iniciar calibración (9s)", self.fonts["body_b"],
                t.col("emg_fill"), t.col("bg"), is_dark, r_action.collidepoint(mouse_pos),
            )
        elif self.cal_running:
            el = time.perf_counter() - self.cal_t0
            in_rest = el < 4.0
            rem = (4.0 - el) if in_rest else max(0.0, 9.0 - el)
            phase_txt = "Relaja el brazo..." if in_rest else sel["cal_hint"]
            draw_diegetic_halo(self.screen, center, 98, level_01, not in_rest, t)
            draw_soft_shadow_circle(self.screen, center, 94, is_dark)
            pygame.draw.circle(self.screen, t.col("surface_soft"), center, 94)

            # Arco de progreso global alrededor del orbe
            prog = min(1.0, el / 9.0)
            arc_r = 104
            pygame.draw.arc(
                self.screen,
                t.col("emg_fill") if in_rest else t.col("emg_trigger"),
                (center[0] - arc_r, center[1] - arc_r, arc_r * 2, arc_r * 2),
                math.pi / 2 - prog * math.tau,
                math.pi / 2,
                7,
            )
            num = self.fonts["score"].render(f"{rem:.1f}", True, t.col("fg_primary"))
            self.screen.blit(num, (center[0] - num.get_width() // 2, center[1] - num.get_height() // 2))
            ph = self.fonts["h2"].render(phase_txt, True, t.col("emg_fill") if in_rest else t.col("emg_trigger"))
            self.screen.blit(ph, (WIN_W // 2 - ph.get_width() // 2, 514))
        else:
            draw_diegetic_halo(self.screen, center, 92, 0.55, False, t)
            draw_soft_shadow_circle(self.screen, center, 88, is_dark)
            pygame.draw.circle(self.screen, t.col("surface_soft"), center, 88)
            ok = self.fonts["h1"].render("¡Listo!", True, t.col("emg_fill"))
            self.screen.blit(ok, (center[0] - ok.get_width() // 2, center[1] - ok.get_height() // 2))
            hint = self.fonts["body"].render("Tu perfil EMG quedó calibrado con suavidad para esta sesión.", True, t.col("fg_muted"))
            self.screen.blit(hint, (WIN_W // 2 - hint.get_width() // 2, 502))
            draw_pill_button(
                self.screen, r_action, "Ver HUD Diegético  →", self.fonts["body_b"],
                t.col("emg_trigger"), t.col("bg"), is_dark, r_action.collidepoint(mouse_pos),
            )

    def _render_hud_demo(self, level_01, triggered, is_dark):
        t = self.theme
        sel = GAMES_META[self.selected_idx]

        # Número de puntuación grande y limpio flotando sin contenedor detrás
        score_txt = self.fonts["score"].render(f"{self.demo_score:03d}", True, t.col("fg_primary"))
        self.screen.blit(score_txt, (112, 34))

        # Personaje central con halo diegético que se expande al contraer
        pos = (WIN_W // 2, int(self.demo_char_y))
        draw_diegetic_halo(self.screen, pos, 54, level_01, triggered, t)
        sel["draw_icon"](self.screen, pos, 0.78, t, self.t)

        # Indicaciones minimalistas flotantes al pie
        action_hint = (
            "Mantén ESPACIO (o contrae) para bajar · Suelta para subir"
            if sel["id"] == "car"
            else "Pulsa ESPACIO (o contrae tu músculo) para sentir el halo y el salto"
        )
        h1 = self.fonts["body_b"].render(f"Vista previa HUD · {sel['title']}", True, t.col("fg_primary"))
        h2 = self.fonts["small"].render(f"{action_hint}  ·  Tecla T: Tema  ·  ESC: Hub", True, t.col("fg_muted"))
        self.screen.blit(h1, (WIN_W // 2 - h1.get_width() // 2, WIN_H - 96))
        self.screen.blit(h2, (WIN_W // 2 - h2.get_width() // 2, WIN_H - 66))


if __name__ == "__main__":
    OrganicProtoApp().run()
