"""Componentes visuales y paleta de diseño para NeuroSpiker Games."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pygame

# Paleta oscura estilo neuro-tech / arcade limpio
THEME = {
    "bg": (14, 18, 26),
    "surface": (22, 28, 40),
    "card": (28, 36, 52),
    "card_hover": (35, 45, 65),
    "border": (52, 66, 92),
    "border_bright": (84, 112, 160),
    "text": (236, 242, 250),
    "muted": (148, 164, 188),
    "primary": (56, 189, 248),
    "primary_hover": (96, 206, 252),
    "primary_dark": (14, 116, 168),
    "success": (52, 211, 153),
    "success_hover": (82, 226, 174),
    "warning": (251, 191, 36),
    "danger": (244, 63, 94),
    "danger_hover": (252, 92, 118),
    "purple": (167, 139, 250),
    "scope_bg": (10, 14, 20),
    "scope_grid": (26, 34, 48),
}


def load_fonts() -> Dict[str, pygame.font.Font]:
    """Carga fuentes limpias disponibles en Linux/Windows/macOS."""
    sans = "dejavusans,liberationsans,segoeui,arial"
    mono = "dejavusansmono,consolas,liberationmono,monospace"
    return {
        "title": pygame.font.SysFont(sans, 32, bold=True),
        "h1": pygame.font.SysFont(sans, 24, bold=True),
        "h2": pygame.font.SysFont(sans, 19, bold=True),
        "body": pygame.font.SysFont(sans, 15),
        "body_b": pygame.font.SysFont(sans, 15, bold=True),
        "small": pygame.font.SysFont(sans, 13),
        "small_b": pygame.font.SysFont(sans, 13, bold=True),
        "mono": pygame.font.SysFont(mono, 14),
        "mono_b": pygame.font.SysFont(mono, 16, bold=True),
        "mono_lg": pygame.font.SysFont(mono, 26, bold=True),
        "mono_xl": pygame.font.SysFont(mono, 40, bold=True),
    }


@dataclass
class Button:
    rect: pygame.Rect
    label: str
    variant: str = "secondary"  # primary, success, danger, secondary, ghost
    enabled: bool = True
    active: bool = False

    def draw(self, surface: pygame.Surface, font: pygame.font.Font, mouse_pos: Tuple[int, int]):
        hovered = self.enabled and self.rect.collidepoint(mouse_pos)
        if not self.enabled:
            bg = (30, 36, 48)
            fg = (96, 108, 128)
            border = (44, 52, 68)
        elif self.variant == "primary":
            bg = THEME["primary_hover"] if hovered else THEME["primary"]
            fg = (10, 18, 28)
            border = bg
        elif self.variant == "success":
            bg = THEME["success_hover"] if hovered else THEME["success"]
            fg = (10, 22, 18)
            border = bg
        elif self.variant == "danger":
            bg = THEME["danger_hover"] if hovered else THEME["danger"]
            fg = (255, 255, 255)
            border = bg
        elif self.variant == "ghost":
            bg = THEME["card_hover"] if hovered else THEME["surface"]
            fg = THEME["text"]
            border = THEME["border_bright"] if hovered else THEME["border"]
        else:  # secondary
            if self.active:
                bg = (24, 72, 102) if not hovered else (30, 88, 124)
                fg = THEME["primary"]
                border = THEME["primary"]
            else:
                bg = THEME["card_hover"] if hovered else THEME["card"]
                fg = THEME["text"]
                border = THEME["border_bright"] if hovered else THEME["border"]

        pygame.draw.rect(surface, bg, self.rect, border_radius=8)
        pygame.draw.rect(surface, border, self.rect, 1 if not self.active else 2, border_radius=8)

        txt = font.render(self.label, True, fg)
        surface.blit(txt, (self.rect.centerx - txt.get_width() // 2, self.rect.centery - txt.get_height() // 2))

    def is_clicked(self, event: pygame.event.Event) -> bool:
        return (
            self.enabled
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        )


def draw_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    bg=None,
    border=None,
    radius: int = 12,
    border_width: int = 1,
):
    pygame.draw.rect(surface, bg or THEME["surface"], rect, border_radius=radius)
    pygame.draw.rect(surface, border or THEME["border"], rect, border_width, border_radius=radius)


def draw_badge(
    surface: pygame.Surface,
    x: int,
    y: int,
    text: str,
    font: pygame.font.Font,
    color: Tuple[int, int, int],
    bg: Optional[Tuple[int, int, int]] = None,
) -> int:
    txt = font.render(text, True, color)
    pad_x, pad_y = 10, 4
    rect = pygame.Rect(x, y, txt.get_width() + 2 * pad_x, txt.get_height() + 2 * pad_y)
    fill = bg if bg is not None else (color[0] // 5, color[1] // 5, color[2] // 5)
    pygame.draw.rect(surface, fill, rect, border_radius=12)
    pygame.draw.rect(surface, color, rect, 1, border_radius=12)
    surface.blit(txt, (x + pad_x, y + pad_y))
    return rect.right


def draw_emg_scope(
    surface: pygame.Surface,
    rect: pygame.Rect,
    values: np.ndarray,
    y_max: float,
    hlines: Optional[List[Tuple[float, Tuple[int, int, int], bool]]] = None,
    line_color: Tuple[int, int, int] = (56, 189, 248),
):
    """Dibuja un osciloscopio limpio con cuadrícula y líneas horizontales de referencia."""
    pygame.draw.rect(surface, THEME["scope_bg"], rect, border_radius=8)
    # Cuadrícula sutil
    for frac in (0.25, 0.5, 0.75):
        gy = rect.top + int(rect.height * frac)
        pygame.draw.line(surface, THEME["scope_grid"], (rect.left + 2, gy), (rect.right - 2, gy), 1)
    for frac in (0.2, 0.4, 0.6, 0.8):
        gx = rect.left + int(rect.width * frac)
        pygame.draw.line(surface, THEME["scope_grid"], (gx, rect.top + 2), (gx, rect.bottom - 2), 1)

    y_max = max(float(y_max), 10.0)
    if hlines:
        for val, col, dashed in hlines:
            yy = rect.bottom - 4 - int(min(val / y_max, 1.0) * (rect.height - 8))
            yy = max(rect.top + 4, min(rect.bottom - 4, yy))
            if dashed:
                for dx in range(rect.left + 4, rect.right - 6, 12):
                    pygame.draw.line(surface, col, (dx, yy), (min(dx + 6, rect.right - 4), yy), 1)
            else:
                pygame.draw.line(surface, col, (rect.left + 2, yy), (rect.right - 2, yy), 2)

    n = len(values)
    if n > 1:
        pts = []
        w_eff = rect.width - 8
        h_eff = rect.height - 8
        for i, val in enumerate(values):
            px = rect.left + 4 + int((i / (n - 1)) * w_eff)
            py = rect.bottom - 4 - int(min(max(float(val), 0.0) / y_max, 1.0) * h_eff)
            pts.append((px, py))
        pygame.draw.lines(surface, line_color, False, pts, 2)

    pygame.draw.rect(surface, THEME["border"], rect, 1, border_radius=8)


def draw_dino_preview(surface: pygame.Surface, rect: pygame.Rect):
    """Miniatura ilustrativa para la tarjeta de EMG Dino Runner."""
    pygame.draw.rect(surface, (238, 242, 246), rect, border_radius=8)
    gy = rect.bottom - 26
    pygame.draw.line(surface, (80, 86, 96), (rect.left + 12, gy), (rect.right - 12, gy), 2)
    # Dino simple
    dx, dy = rect.left + 48, gy - 42
    col = (56, 62, 74)
    pygame.draw.rect(surface, col, (dx + 8, dy + 14, 20, 18))
    pygame.draw.rect(surface, col, (dx + 16, dy, 20, 14))
    pygame.draw.rect(surface, (238, 242, 246), (dx + 22, dy + 3, 4, 4))
    pygame.draw.rect(surface, col, (dx, dy + 18, 9, 8))
    pygame.draw.rect(surface, col, (dx + 10, dy + 32, 5, 10))
    pygame.draw.rect(surface, col, (dx + 20, dy + 32, 5, 8))
    # Cactus
    cx = rect.right - 74
    pygame.draw.rect(surface, (48, 134, 78), (cx, gy - 36, 9, 36))
    pygame.draw.rect(surface, (48, 134, 78), (cx - 7, gy - 26, 6, 12))
    pygame.draw.rect(surface, (48, 134, 78), (cx - 7, gy - 16, 8, 4))
    pygame.draw.rect(surface, (48, 134, 78), (cx + 10, gy - 28, 6, 12))
    pygame.draw.rect(surface, (48, 134, 78), (cx + 8, gy - 18, 8, 4))


def draw_flappy_preview(surface: pygame.Surface, rect: pygame.Rect):
    """Miniatura ilustrativa para la tarjeta de EMG Flappy Bird."""
    pygame.draw.rect(surface, (118, 198, 232), rect, border_radius=8)
    gy = rect.bottom - 18
    pygame.draw.rect(surface, (112, 194, 72), (rect.left, gy, rect.width, 6))
    pygame.draw.rect(surface, (218, 206, 148), (rect.left, gy + 6, rect.width, 12), border_bottom_left_radius=8, border_bottom_right_radius=8)
    # Tuberías
    px = rect.right - 82
    pygame.draw.rect(surface, (74, 186, 68), (px, rect.top, 26, 34))
    pygame.draw.rect(surface, (46, 134, 48), (px - 3, rect.top + 24, 32, 10))
    pygame.draw.rect(surface, (74, 186, 68), (px, gy - 34, 26, 34))
    pygame.draw.rect(surface, (46, 134, 48), (px - 3, gy - 34, 32, 10))
    # Pájaro
    bx, by = rect.left + 72, rect.centery - 6
    pygame.draw.ellipse(surface, (248, 200, 56), (bx - 14, by - 11, 28, 22))
    pygame.draw.polygon(surface, (242, 100, 48), [(bx + 12, by - 3), (bx + 22, by + 1), (bx + 12, by + 6)])
    pygame.draw.circle(surface, (255, 255, 255), (bx + 6, by - 4), 4)
    pygame.draw.circle(surface, (30, 30, 30), (bx + 7, by - 4), 2)


def draw_car_preview(surface: pygame.Surface, rect: pygame.Rect):
    """Miniatura ilustrativa para la tarjeta de EMG Car Steering."""
    pygame.draw.rect(surface, (66, 148, 72), rect, border_radius=8)
    road = pygame.Rect(rect.left, rect.top + 16, rect.width, rect.height - 32)
    pygame.draw.rect(surface, (52, 58, 68), road)
    # Líneas de carril
    for frac in (1 / 3, 2 / 3):
        ly = road.top + int(road.height * frac)
        for dx in range(rect.left + 10, rect.right - 20, 34):
            pygame.draw.rect(surface, (230, 206, 92), (dx, ly - 1, 18, 3))
    # Carro rojo
    cx, cy = rect.left + 58, road.centery
    pygame.draw.rect(surface, (220, 48, 56), (cx - 20, cy - 10, 40, 20), border_radius=5)
    pygame.draw.rect(surface, (132, 206, 245), (cx + 2, cy - 7, 10, 14), border_radius=2)
    # Monedas y cono
    pygame.draw.circle(surface, (255, 214, 58), (rect.centerx + 16, road.top + 18), 6)
    pygame.draw.circle(surface, (255, 214, 58), (rect.centerx + 38, road.top + 26), 6)
    pygame.draw.circle(surface, (235, 108, 36), (rect.right - 46, road.bottom - 18), 8)
    pygame.draw.circle(surface, (245, 245, 245), (rect.right - 46, road.bottom - 18), 4)
