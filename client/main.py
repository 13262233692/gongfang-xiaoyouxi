import pygame
import json
import threading
import asyncio
import math
import sys
import time
from collections import deque

try:
    import websockets
except ImportError:
    websockets = None

SCREEN_W, SCREEN_H = 1200, 700
FPS = 60
WS_URL = "ws://localhost:8080/ws"

BG_COLOR = (10, 10, 26)
GRID_COLOR = (26, 26, 58)
CYAN = (0, 255, 255)
WHITE = (255, 255, 255)
RED = (255, 50, 50)
GREEN = (0, 255, 100)
YELLOW = (255, 255, 0)
GOLD = (255, 215, 0)
DARK_PANEL = (10, 10, 30, 200)
LOG_GREEN = (0, 230, 100)
DIM_CYAN = (0, 80, 80)
TERM_BLACK = (0, 0, 0)
TERM_GREEN = (0, 255, 60)
TERM_DARKGREEN = (0, 120, 30)
TERM_AMBER = (255, 170, 0)
TERM_YELLOW = (255, 255, 100)
TERM_WHITE = (200, 255, 210)


class NetworkClient:
    def __init__(self):
        self.state = None
        self.lock = threading.Lock()
        self.out_queue = deque()
        self.connected = False
        self._stop = threading.Event()

    def start(self):
        t = threading.Thread(target=self._run_loop, daemon=True)
        t.start()

    def stop(self):
        self._stop.set()

    def send(self, msg):
        self.out_queue.append(msg)

    def _run_loop(self):
        while not self._stop.is_set():
            try:
                asyncio.run(self._connect())
            except Exception:
                pass
            self.connected = False
            if not self._stop.is_set():
                time.sleep(2)

    async def _connect(self):
        if websockets is None:
            while not self._stop.is_set():
                time.sleep(1)
            return
        async with websockets.connect(WS_URL) as ws:
            self.connected = True
            recv_task = asyncio.ensure_future(self._recv_loop(ws))
            send_task = asyncio.ensure_future(self._send_loop(ws))
            done, pending = await asyncio.wait(
                [recv_task, send_task],
                return_when=asyncio.FIRST_EXCEPTION,
            )
            for t in pending:
                t.cancel()
            for t in done:
                try:
                    t.result()
                except Exception:
                    pass

    async def _recv_loop(self, ws):
        async for msg in ws:
            if self._stop.is_set():
                break
            try:
                data = json.loads(msg)
                with self.lock:
                    self.state = data
            except json.JSONDecodeError:
                pass

    async def _send_loop(self, ws):
        while not self._stop.is_set():
            while self.out_queue:
                msg = self.out_queue.popleft()
                try:
                    await ws.send(json.dumps(msg))
                except Exception:
                    self.out_queue.appendleft(msg)
                    return
            await asyncio.sleep(0.016)


def lerp_color(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def safe_circle(surface, color, center, radius, width=0):
    try:
        if radius <= 0:
            return
        cx, cy = center
        if cx + radius < 0 or cx - radius > SCREEN_W or cy + radius < 0 or cy - radius > SCREEN_H:
            if not (0 <= cx <= SCREEN_W and 0 <= cy <= SCREEN_H):
                return
        rect = pygame.draw.circle(surface, color, center, radius, width)
        if rect is None:
            rect = pygame.Rect(int(cx - radius), int(cy - radius), int(radius * 2), int(radius * 2))
        return rect
    except Exception:
        return pygame.Rect(int(center[0] - radius), int(center[1] - radius), int(radius * 2), int(radius * 2))


def safe_rect(surface, color, rect, width=0):
    try:
        if isinstance(rect, pygame.Rect):
            r = rect
        else:
            r = pygame.Rect(rect)
        if r.w <= 0 or r.h <= 0:
            return pygame.Rect(r)
        if r.right < 0 or r.left > SCREEN_W or r.bottom < 0 or r.top > SCREEN_H:
            return pygame.Rect(r)
        result = pygame.draw.rect(surface, color, r, width)
        if result is None:
            result = pygame.Rect(r)
        return result
    except Exception:
        if isinstance(rect, pygame.Rect):
            return pygame.Rect(rect)
        return pygame.Rect(rect)


def safe_line(surface, color, start, end, width=1):
    try:
        if width <= 0:
            return None
        result = pygame.draw.line(surface, color, start, end, width)
        if result is None:
            x1, y1 = start
            x2, y2 = end
            return pygame.Rect(int(min(x1, x2)), int(min(y1, y2)), int(abs(x2 - x1) + width), int(abs(y2 - y1) + width))
        return result
    except Exception:
        return None


def safe_polygon(surface, color, points, width=0):
    try:
        if len(points) < 3:
            return None
        result = pygame.draw.polygon(surface, color, points, width)
        if result is None:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            return pygame.Rect(int(min(xs)), int(min(ys)), int(max(xs) - min(xs)), int(max(ys) - min(ys)))
        return result
    except Exception:
        return None


def safe_render(font, text, antialias, color, background=None):
    try:
        if font is None or text is None:
            return None
        surf = font.render(text, antialias, color, background)
        if surf is None:
            s = pygame.Surface((max(1, len(text) * 8), max(1, font.get_height())), pygame.SRCALPHA)
            return s
        return surf
    except Exception:
        if font is not None:
            try:
                h = font.get_height()
            except Exception:
                h = 16
        else:
            h = 16
        s = pygame.Surface((max(1, len(str(text)) * 8), max(1, h)), pygame.SRCALPHA)
        return s


def safe_blit(surface, source, dest):
    try:
        if source is None:
            return None
        rect = surface.blit(source, dest)
        if rect is None:
            if isinstance(dest, tuple):
                return pygame.Rect(int(dest[0]), int(dest[1]), source.get_width(), source.get_height())
            else:
                return pygame.Rect(dest)
        return rect
    except Exception:
        return None


def draw_glow_circle(surface, color, center, radius, intensity=3):
    for i in range(intensity, 0, -1):
        alpha = max(10, 60 // i)
        r = radius + i * 3
        size = r * 2
        if size <= 0:
            continue
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        c = (color[0], color[1], color[2], alpha)
        safe_circle(s, c, (r, r), r)
        safe_blit(surface, s, (center[0] - r, center[1] - r))
    safe_circle(surface, color, center, radius)


def draw_glow_line(surface, color, start, end, width=1, intensity=2):
    for i in range(intensity, 0, -1):
        alpha = max(10, 50 // i)
        w = width + i * 2
        s = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        c = (color[0], color[1], color[2], alpha)
        safe_line(s, c, start, end, w)
        safe_blit(surface, s, (0, 0))
    safe_line(surface, color, start, end, width)


def draw_hexagon(surface, color, center, size):
    points = []
    for i in range(6):
        angle = math.radians(60 * i - 30)
        px = center[0] + size * math.cos(angle)
        py = center[1] + size * math.sin(angle)
        points.append((px, py))
    safe_polygon(surface, color, points)
    safe_polygon(surface, WHITE, points, 1)


def draw_diamond(surface, color, center, size):
    points = [
        (center[0], center[1] - size),
        (center[0] + size * 0.7, center[1]),
        (center[0], center[1] + size),
        (center[0] - size * 0.7, center[1]),
    ]
    safe_polygon(surface, color, points)
    safe_polygon(surface, WHITE, points, 1)


def draw_triangle(surface, color, center, size):
    points = [
        (center[0] - size, center[1] - size * 0.6),
        (center[0] + size, center[1]),
        (center[0] - size, center[1] + size * 0.6),
    ]
    safe_polygon(surface, color, points)
    safe_polygon(surface, WHITE, points, 1)


class GameRenderer:
    def __init__(self, screen):
        self.screen = screen
        self.font_large = pygame.font.SysFont("consolas,couriernew,monospace", 36, bold=True)
        self.font_medium = pygame.font.SysFont("consolas,couriernew,monospace", 22, bold=True)
        self.font_small = pygame.font.SysFont("consolas,couriernew,monospace", 14)
        self.font_tiny = pygame.font.SysFont("consolas,couriernew,monospace", 11)
        self.font_log = pygame.font.SysFont("consolas,couriernew,monospace", 13)
        self.font_terminal = pygame.font.SysFont("consolas,couriernew,monospace", 16)
        font_sizes = {"font_large": 36, "font_medium": 22, "font_small": 14, "font_tiny": 11, "font_log": 13, "font_terminal": 16}
        for attr, size in font_sizes.items():
            if getattr(self, attr) is None:
                setattr(self, attr, pygame.font.Font(None, size))
        self.scanline_offset = 0
        self.combo_anim_time = 0
        self.prev_combo = 0
        self.bullet_trails = {}
        self.particles = []
        self.effect_particles = []
        self.terminal_view = False
        self.terminal_lines = []
        self.typewriter_index = {}
        self.last_sop_hash = 0

    def draw_background(self):
        self.screen.fill(BG_COLOR)
        for x in range(0, SCREEN_W, 50):
            safe_line(self.screen, GRID_COLOR, (x, 0), (x, SCREEN_H), 1)
        for y in range(0, SCREEN_H, 50):
            safe_line(self.screen, GRID_COLOR, (0, y), (SCREEN_W, y), 1)
        self.scanline_offset = (self.scanline_offset + 1) % 4
        scan_surf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        for y in range(0, SCREEN_H, 4):
            if (y // 4) % 3 == 0:
                safe_line(scan_surf, (0, 0, 0, 15), (0, y), (SCREEN_W, y))
        safe_blit(self.screen, scan_surf, (0, 0))

    def draw_cluster_zone(self, state):
        hpa = state.get("hpa", {}) if state else {}
        critical = hpa.get("critical", False)
        pods = hpa.get("pods", 0)
        max_pods = hpa.get("max_pods", 10)
        ticks = pygame.time.get_ticks()
        wall_color = (40, 60, 80)
        if critical and (ticks // 200) % 2 == 0:
            wall_color = (180, 30, 30)
        safe_rect(self.screen, wall_color, (0, 0, 60, SCREEN_H))
        safe_rect(self.screen, (80, 120, 160), (0, 0, 60, SCREEN_H), 2)
        label = safe_render(self.font_small, "K8s", True, CYAN)
        safe_blit(self.screen, label, (15, 8))
        label2 = safe_render(self.font_small, "CLUSTER", True, CYAN)
        safe_blit(self.screen, label2, (4, 24))
        pod_h = 12
        pod_w = 20
        start_y = 55
        for i in range(max_pods):
            row = i // 2
            col = i % 2
            px = 10 + col * 26
            py = start_y + row * (pod_h + 4)
            if py + pod_h > SCREEN_H - 10:
                break
            is_active = i < pods
            is_overloaded = critical and is_active and i >= pods - 2
            if is_overloaded:
                c = RED
            elif is_active:
                c = GREEN
            else:
                c = (30, 30, 50)
            safe_rect(self.screen, c, (px, py, pod_w, pod_h))
            safe_rect(self.screen, (60, 60, 80), (px, py, pod_w, pod_h), 1)
        if critical:
            pulse = abs(math.sin(ticks / 300.0)) * 0.5 + 0.3
            s = pygame.Surface((60, SCREEN_H), pygame.SRCALPHA)
            s.fill((255, 0, 0, int(pulse * 60)))
            safe_blit(self.screen, s, (0, 0))

    def draw_player(self, player_y, player_hp):
        px, py = 80, int(player_y)
        ship_h = 30
        points = [
            (px + 25, py),
            (px - 12, py - ship_h // 2),
            (px - 5, py),
            (px - 12, py + ship_h // 2),
        ]
        glow_surf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        safe_polygon(glow_surf, (0, 255, 255, 40), points)
        safe_blit(self.screen, glow_surf, (0, 0))
        safe_polygon(self.screen, CYAN, points)
        safe_polygon(self.screen, WHITE, points, 2)
        shield_rect = pygame.Rect(55, py - 40, 8, 80)
        shield_surf = pygame.Surface((8, 80), pygame.SRCALPHA)
        for i in range(80):
            alpha = int(80 + 40 * math.sin(i * 0.15 + pygame.time.get_ticks() / 200.0))
            c = (0, 255, 255, max(0, min(255, alpha)))
            safe_line(shield_surf, c, (0, i), (7, i))
        safe_blit(self.screen, shield_surf, (55, py - 40))
        if player_hp < 100:
            bar_w = 40
            bar_h = 4
            bx = px - bar_w // 2
            by = py - ship_h // 2 - 10
            ratio = max(0, player_hp / 100.0)
            safe_rect(self.screen, (40, 40, 40), (bx, by, bar_w, bar_h))
            c = GREEN if ratio > 0.5 else YELLOW if ratio > 0.25 else RED
            safe_rect(self.screen, c, (bx, by, int(bar_w * ratio), bar_h))

    def draw_bullets(self, bullets):
        new_trails = {}
        for b in bullets:
            bid = b["id"]
            bx, by = int(b["x"]), int(b["y"])
            if bid in self.bullet_trails:
                trail = self.bullet_trails[bid]
                trail.append((bx, by))
                if len(trail) > 6:
                    trail.pop(0)
            else:
                trail = [(bx, by)]
            new_trails[bid] = trail
            if len(trail) > 1:
                for i in range(len(trail) - 1):
                    alpha = int(60 * (i + 1) / len(trail))
                    c = (0, min(255, 180 + alpha), min(255, 200 + alpha // 2))
                    safe_line(self.screen, c, trail[i], trail[i + 1], 1)
            draw_glow_circle(self.screen, (200, 255, 255), (bx, by), 3, 2)
        self.bullet_trails = new_trails

    def _parse_color(self, color_str):
        if not color_str:
            return RED
        try:
            if color_str.startswith("#"):
                h = color_str.lstrip("#")
                return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
            if color_str.startswith("rgb"):
                parts = color_str.strip("rgb()").split(",")
                return tuple(int(p.strip()) for p in parts[:3])
            return RED
        except Exception:
            return RED

    def draw_traffic(self, traffic):
        for t in traffic:
            try:
                tx, ty = int(t["x"]), int(t["y"])
                size = int(t.get("size", 10))
                if size <= 0:
                    continue
                hp = t.get("hp", 1)
                max_hp = t.get("max_hp", 1)
                ttype = t.get("type", "http")
                color = self._parse_color(t.get("color", ""))
                margin = size + 50
                if tx < -margin or tx > SCREEN_W + margin or ty < -margin or ty > SCREEN_H + margin:
                    continue
                if ttype == "http":
                    safe_circle(self.screen, color, (tx, ty), size)
                    safe_circle(self.screen, WHITE, (tx, ty), size, 1)
                elif ttype == "api":
                    draw_hexagon(self.screen, color, (tx, ty), size)
                elif ttype == "db":
                    r = pygame.Rect(tx - size, ty - size, size * 2, size * 2)
                    safe_rect(self.screen, color, r)
                    safe_rect(self.screen, WHITE, r, 1)
                    inner_w = size * 2 - 6
                    if inner_w > 0:
                        inner = pygame.Rect(tx - size + 3, ty - size + 3, inner_w, inner_w)
                        safe_rect(self.screen, (min(255, color[0] + 40), min(255, color[1] + 40), min(255, color[2] + 40)), inner, 1)
                        line_len = size - 3
                        if line_len > 0:
                            safe_line(self.screen, WHITE, (tx - line_len, ty), (tx + line_len, ty), 1)
                elif ttype == "ddos":
                    draw_triangle(self.screen, color, (tx, ty), size)
                elif ttype == "ws":
                    draw_diamond(self.screen, color, (tx, ty), size)
                else:
                    safe_circle(self.screen, color, (tx, ty), size)
                if max_hp > 1:
                    bar_w = size * 2 + 4
                    bar_h = 3
                    bx = tx - bar_w // 2
                    by = ty - size - 10
                    ratio = max(0, hp / max_hp) if max_hp > 0 else 0
                    safe_rect(self.screen, (40, 40, 40), (bx, by, bar_w, bar_h))
                    fill_w = int(bar_w * ratio)
                    if fill_w > 0:
                        c = GREEN if ratio > 0.5 else YELLOW if ratio > 0.25 else RED
                        safe_rect(self.screen, c, (bx, by, fill_w, bar_h))
                lbl = safe_render(self.font_tiny, ttype.upper(), True, (160, 160, 180))
                if lbl is not None:
                    try:
                        lw = lbl.get_width()
                    except Exception:
                        lw = 0
                    safe_blit(self.screen, lbl, (tx - lw // 2, ty + size + 4))
            except Exception:
                continue

    def draw_hpa_panel(self, hpa):
        if not hpa:
            return
        px, py = 70, 10
        pw, ph = 250, 130
        panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
        panel.fill((10, 10, 30, 200))
        safe_blit(self.screen, panel, (px, py))
        critical = hpa.get("critical", False)
        scaling = hpa.get("scaling", False)
        ticks = pygame.time.get_ticks()
        if critical:
            alpha = int(abs(math.sin(ticks / 200.0)) * 180)
            border_surf = pygame.Surface((pw, ph), pygame.SRCALPHA)
            safe_rect(border_surf, (255, 0, 0, alpha), (0, 0, pw, ph), 3)
            safe_blit(self.screen, border_surf, (px, py))
        else:
            safe_rect(self.screen, (60, 80, 120), (px, py, pw, ph), 1)
        title = safe_render(self.font_small, "HPA STATUS", True, CYAN)
        safe_blit(self.screen, title, (px + 8, py + 6))
        if scaling:
            st = safe_render(self.font_tiny, "SCALING", True, YELLOW)
            safe_blit(self.screen, st, (px + pw - 60, py + 8))
        cpu = hpa.get("cpu", 0)
        mem = hpa.get("memory", 0)
        pods = hpa.get("pods", 0)
        max_pods = hpa.get("max_pods", 10)
        cy = py + 30
        cpu_lbl = safe_render(self.font_tiny, f"CPU  {cpu:.0f}%", True, WHITE)
        safe_blit(self.screen, cpu_lbl, (px + 8, cy))
        bar_x = px + 90
        bar_w = pw - 100
        bar_h = 12
        safe_rect(self.screen, (30, 30, 50), (bar_x, cy + 1, bar_w, bar_h))
        cpu_ratio = min(1.0, cpu / 100.0)
        if cpu < 50:
            cpu_c = GREEN
        elif cpu < 80:
            cpu_c = YELLOW
        else:
            cpu_c = RED
        cpu_fill_w = int(bar_w * cpu_ratio)
        if cpu_fill_w > 0:
            safe_rect(self.screen, cpu_c, (bar_x, cy + 1, cpu_fill_w, bar_h))
        safe_rect(self.screen, (60, 60, 80), (bar_x, cy + 1, bar_w, bar_h), 1)
        cy += 24
        mem_lbl = safe_render(self.font_tiny, f"MEM  {mem:.0f}%", True, WHITE)
        safe_blit(self.screen, mem_lbl, (px + 8, cy))
        safe_rect(self.screen, (30, 30, 50), (bar_x, cy + 1, bar_w, bar_h))
        mem_ratio = min(1.0, mem / 100.0)
        mem_c = lerp_color((30, 120, 255), (255, 80, 80), mem_ratio)
        mem_fill_w = int(bar_w * mem_ratio)
        if mem_fill_w > 0:
            safe_rect(self.screen, mem_c, (bar_x, cy + 1, mem_fill_w, bar_h))
        safe_rect(self.screen, (60, 60, 80), (bar_x, cy + 1, bar_w, bar_h), 1)
        cy += 28
        pod_lbl = safe_render(self.font_tiny, f"Pods: {pods}/{max_pods}", True, WHITE)
        safe_blit(self.screen, pod_lbl, (px + 8, cy))
        pod_start_x = px + 90
        pod_size = 10
        for i in range(max_pods):
            ppx = pod_start_x + i * (pod_size + 3)
            if ppx + pod_size > px + pw - 8:
                break
            if i < pods:
                pc = GREEN if not critical else (YELLOW if i < pods - 2 else RED)
            else:
                pc = (30, 30, 50)
            safe_rect(self.screen, pc, (ppx, cy + 2, pod_size, pod_size))
            safe_rect(self.screen, (60, 60, 80), (ppx, cy + 2, pod_size, pod_size), 1)

    def draw_score_wave(self, state):
        score = state.get("score", 0)
        wave = state.get("wave", 0)
        wave_name = state.get("wave_name", "")
        wave_progress = state.get("wave_progress", 0.0)
        combo = state.get("combo", 0)
        max_combo = state.get("max_combo", 0)
        rx = SCREEN_W - 280
        score_txt = safe_render(self.font_medium, f"SCORE: {score:,}", True, WHITE)
        safe_blit(self.screen, score_txt, (rx, 10))
        if combo > 0:
            mult = 1 + combo * 0.1
            combo_txt = safe_render(self.font_small, f"x{mult:.1f}", True, GOLD)
            if score_txt is not None:
                try:
                    sw = score_txt.get_width()
                except Exception:
                    sw = 0
                safe_blit(self.screen, combo_txt, (rx + sw + 10, 14))
            else:
                safe_blit(self.screen, combo_txt, (rx + 180, 14))
        wave_txt = safe_render(self.font_small, f"WAVE {wave}: {wave_name}", True, CYAN)
        safe_blit(self.screen, wave_txt, (rx, 38))
        bar_x = rx
        bar_y = 60
        bar_w = 260
        bar_h = 8
        safe_rect(self.screen, (30, 30, 50), (bar_x, bar_y, bar_w, bar_h))
        prog = max(0, min(1, wave_progress))
        prog_fill_w = int(bar_w * prog)
        if prog_fill_w > 0:
            safe_rect(self.screen, CYAN, (bar_x, bar_y, prog_fill_w, bar_h))
        safe_rect(self.screen, (60, 60, 80), (bar_x, bar_y, bar_w, bar_h), 1)
        pct_txt = safe_render(self.font_tiny, f"{prog*100:.0f}%", True, WHITE)
        safe_blit(self.screen, pct_txt, (bar_x + bar_w + 6, bar_y - 2))

    def draw_combo(self, combo):
        if combo <= 0:
            self.prev_combo = 0
            return
        if combo != self.prev_combo:
            self.combo_anim_time = pygame.time.get_ticks()
        self.prev_combo = combo
        elapsed = pygame.time.get_ticks() - self.combo_anim_time
        scale = 1.0 + max(0, 0.5 - elapsed / 300.0) * 0.8
        if combo < 5:
            c = WHITE
        elif combo < 15:
            t = (combo - 5) / 10.0
            c = lerp_color(WHITE, GOLD, t)
        else:
            t = min(1.0, (combo - 15) / 15.0)
            c = lerp_color(GOLD, RED, t)
        font_size = int(48 * scale)
        font_size = max(20, min(80, font_size))
        f = pygame.font.SysFont("consolas,couriernew,monospace", font_size, bold=True)
        if f is None:
            f = pygame.font.Font(None, font_size)
        txt = safe_render(f, f"COMBO x{combo}", True, c)
        if txt is None:
            return
        try:
            tw = txt.get_width()
            th = txt.get_height()
        except Exception:
            return
        cx = SCREEN_W // 2 - tw // 2
        cy = 120
        if scale > 1.1:
            glow_size = (tw + 20, th + 20)
            if glow_size[0] > 0 and glow_size[1] > 0:
                glow = pygame.Surface(glow_size, pygame.SRCALPHA)
                glow.fill((c[0], c[1], c[2], 30))
                safe_blit(self.screen, glow, (cx - 10, cy - 10))
        safe_blit(self.screen, txt, (cx, cy))

    def draw_effects(self, effects):
        ticks = pygame.time.get_ticks()
        for e in effects:
            try:
                ex, ey = int(e["x"]), int(e["y"])
                etype = e.get("type", "")
                frame = e.get("frame", 0)
                max_frame = e.get("max_frame", 1)
                color = self._parse_color(e.get("color", "")) if "color" in e else CYAN
                progress = frame / max(max_frame, 1)
                if etype == "destroy":
                    radius = int(10 + progress * 40)
                    if radius <= 0:
                        continue
                    alpha = max(0, int(200 * (1 - progress)))
                    s_size = radius * 2 + 4
                    if s_size <= 0:
                        continue
                    s = pygame.Surface((s_size, s_size), pygame.SRCALPHA)
                    c = (color[0], color[1], color[2], alpha)
                    safe_circle(s, c, (radius + 2, radius + 2), radius, 3)
                    safe_blit(self.screen, s, (ex - radius - 2, ey - radius - 2))
                    for i in range(6):
                        angle = math.radians(60 * i + progress * 180)
                        dist = progress * 35
                        px = ex + math.cos(angle) * dist
                        py = ey + math.sin(angle) * dist
                        palpha = max(0, int(180 * (1 - progress)))
                        ps = pygame.Surface((6, 6), pygame.SRCALPHA)
                        safe_circle(ps, (color[0], color[1], color[2], palpha), (3, 3), 3)
                        safe_blit(self.screen, ps, (int(px) - 3, int(py) - 3))
                elif etype == "hit":
                    for i in range(4):
                        angle = math.radians(90 * i + frame * 30)
                        dist = progress * 15
                        px = ex + math.cos(angle) * dist
                        py = ey + math.sin(angle) * dist
                        alpha = max(0, int(200 * (1 - progress)))
                        ps = pygame.Surface((4, 4), pygame.SRCALPHA)
                        safe_circle(ps, (255, 200, 100, alpha), (2, 2), 2)
                        safe_blit(self.screen, ps, (int(px) - 2, int(py) - 2))
                elif etype == "hit_cluster":
                    alpha = max(0, int(150 * (1 - progress)))
                    s = pygame.Surface((60, SCREEN_H), pygame.SRCALPHA)
                    s.fill((255, 0, 0, alpha))
                    safe_blit(self.screen, s, (0, 0))
                elif etype == "muzzle":
                    alpha = max(0, int(200 * (1 - progress)))
                    radius = int(5 + progress * 8)
                    if radius <= 0:
                        continue
                    s_size = radius * 2
                    if s_size <= 0:
                        continue
                    s = pygame.Surface((s_size, s_size), pygame.SRCALPHA)
                    safe_circle(s, (200, 255, 255, alpha), (radius, radius), radius)
                    safe_blit(self.screen, s, (80 - radius, int(e.get("y", 0)) - radius))
            except Exception:
                continue

    def draw_log_panel(self, log_lines):
        px, py = 0, SCREEN_H - 100
        pw, ph = SCREEN_W, 100
        panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
        panel.fill((5, 5, 20, 210))
        safe_blit(self.screen, panel, (px, py))
        safe_line(self.screen, (40, 60, 80), (px, py), (px + pw, py), 1)
        if log_lines:
            lines = log_lines[-5:]
            for i, line in enumerate(lines):
                txt = safe_render(self.font_log, f"> {line}", True, LOG_GREEN)
                safe_blit(self.screen, txt, (px + 12, py + 8 + i * 18))
        else:
            txt = safe_render(self.font_log, "> Awaiting cluster telemetry...", True, (60, 100, 60))
            safe_blit(self.screen, txt, (px + 12, py + 8))

    def draw_game_over(self, state):
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        safe_blit(self.screen, overlay, (0, 0))
        ticks = pygame.time.get_ticks()
        pulse = abs(math.sin(ticks / 500.0))
        title_c = lerp_color(RED, (255, 100, 100), pulse)
        title = safe_render(self.font_large, "CLUSTER OVERLOADED", True, title_c)
        if title is not None:
            try:
                tw = title.get_width()
            except Exception:
                tw = 0
            cx = SCREEN_W // 2 - tw // 2
            safe_blit(self.screen, title, (cx, 200))
        score = state.get("score", 0)
        wave = state.get("wave", 0)
        max_combo = state.get("max_combo", 0)
        s1 = safe_render(self.font_medium, f"Final Score: {score:,}", True, WHITE)
        if s1 is not None:
            try:
                s1w = s1.get_width()
            except Exception:
                s1w = 0
            safe_blit(self.screen, s1, (SCREEN_W // 2 - s1w // 2, 280))
        s2 = safe_render(self.font_medium, f"Wave Reached: {wave}", True, CYAN)
        if s2 is not None:
            try:
                s2w = s2.get_width()
            except Exception:
                s2w = 0
            safe_blit(self.screen, s2, (SCREEN_W // 2 - s2w // 2, 320))
        s3 = safe_render(self.font_medium, f"Max Combo: {max_combo}", True, GOLD)
        if s3 is not None:
            try:
                s3w = s3.get_width()
            except Exception:
                s3w = 0
            safe_blit(self.screen, s3, (SCREEN_W // 2 - s3w // 2, 360))
        blink = (ticks // 500) % 2 == 0
        if blink:
            s4 = safe_render(self.font_medium, "[ Click to Restart ]", True, WHITE)
            if s4 is not None:
                try:
                    s4w = s4.get_width()
                except Exception:
                    s4w = 0
                safe_blit(self.screen, s4, (SCREEN_W // 2 - s4w // 2, 440))

    def draw_connection_status(self, connected):
        c = GREEN if connected else RED
        txt = "ONLINE" if connected else "OFFLINE"
        lbl = safe_render(self.font_tiny, txt, True, c)
        safe_blit(self.screen, lbl, (SCREEN_W - 70, SCREEN_H - 20))
        safe_circle(self.screen, c, (SCREEN_W - 78, SCREEN_H - 13), 4)

    def get_sop_color(self, line_type):
        if line_type == "prompt":
            return TERM_GREEN
        elif line_type == "command":
            return TERM_WHITE
        elif line_type == "output":
            return (180, 255, 200)
        elif line_type == "info":
            return TERM_AMBER
        elif line_type == "success":
            return (100, 255, 150)
        elif line_type == "error":
            return (255, 100, 100)
        else:
            return TERM_GREEN

    def draw_terminal_view(self, state):
        self.screen.fill(TERM_BLACK)
        
        scan_surf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        for y in range(0, SCREEN_H, 3):
            pygame.draw.line(scan_surf, (0, 30, 0, 40), (0, y), (SCREEN_W, y))
        self.screen.blit(scan_surf, (0, 0))
        
        glow_surf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        glow_surf.fill((0, 255, 50, 4))
        self.screen.blit(glow_surf, (0, 0))
        
        crt_surf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        for x in range(SCREEN_W):
            for y in range(SCREEN_H):
                dx = (x - SCREEN_W/2) / (SCREEN_W/2)
                dy = (y - SCREEN_H/2) / (SCREEN_H/2)
                dist = dx*dx + dy*dy
                if dist < 1:
                    v = int(255 * (1 - dist * 0.3))
                    pygame.draw.rect(crt_surf, (v, v, v, 5), (x, y, 1, 1))
        self.screen.blit(crt_surf, (0, 0))
        
        title = "═" * 58
        title_surf = safe_render(self.font_terminal, title, True, TERM_GREEN)
        safe_blit(self.screen, title_surf, (50, 20))
        
        header = "║        OPEN CLAW ALB - AUTO SOP EXECUTION TERMINAL         ║"
        header_surf = safe_render(self.font_terminal, header, True, TERM_GREEN)
        safe_blit(self.screen, header_surf, (50, 40))
        
        title2 = "═" * 58
        title2_surf = safe_render(self.font_terminal, title2, True, TERM_GREEN)
        safe_blit(self.screen, title2_surf, (50, 60))
        
        hint = "[TAB] 切换视图 | [ESC] 退出"
        hint_surf = safe_render(self.font_small, hint, True, TERM_DARKGREEN)
        safe_blit(self.screen, hint_surf, (SCREEN_W - 280, 10))
        
        y = 100
        line_height = 20
        x = 50
        
        welcome_lines = [
            ("prompt", "root@open-claw-alb-01:~# "),
            ("output", "Welcome to Open Claw ALB Management Terminal v2.4.1"),
            ("info", "System ready. Monitoring traffic patterns..."),
            ("output", ""),
        ]
        
        for line_type, content in welcome_lines:
            color = self.get_sop_color(line_type)
            surf = safe_render(self.font_terminal, content, True, color)
            safe_blit(self.screen, surf, (x, y))
            y += line_height
        
        if state:
            sop_lines = state.get("sop_current", [])
            if sop_lines:
                current_sop_hash = hash(tuple(sorted([(l.get("step", 0), l.get("content", "")) for l in sop_lines])))
                if current_sop_hash != self.last_sop_hash:
                    self.last_sop_hash = current_sop_hash
                
                for i, line in enumerate(sop_lines[-35:]):
                    line_type = line.get("type", "output")
                    content = line.get("content", "")
                    color = self.get_sop_color(line_type)
                    
                    if line_type == "command":
                        prefix = "$ "
                        surf = safe_render(self.font_terminal, prefix + content, True, color)
                    elif line_type == "prompt":
                        surf = safe_render(self.font_terminal, content, True, color)
                    else:
                        surf = safe_render(self.font_terminal, "  " + content, True, color)
                    
                    safe_blit(self.screen, surf, (x, y))
                    y += line_height
                    if y > SCREEN_H - 60:
                        break
            else:
                idle_msg = safe_render(self.font_terminal, "  [IDLE] Awaiting traffic events to trigger SOP...", True, TERM_DARKGREEN)
                safe_blit(self.screen, idle_msg, (x, y))
                y += line_height * 2
                
                tips = [
                    "  Tips:",
                    "  - Kill 1 traffic unit to trigger SOP",
                    "  - Kill 5 combo to trigger enhanced SOP",
                    "  - DDoS and DB types always trigger SOP",
                ]
                for tip in tips:
                    tip_surf = safe_render(self.font_terminal, tip, True, (80, 120, 80))
                    safe_blit(self.screen, tip_surf, (x, y))
                    y += line_height
        
        cursor_y = y
        blink = (pygame.time.get_ticks() // 500) % 2 == 0
        if blink:
            cursor_surf = safe_render(self.font_terminal, "█", True, TERM_GREEN)
            safe_blit(self.screen, cursor_surf, (x, cursor_y))

    def render(self, state, connected):
        try:
            if self.terminal_view:
                self.draw_terminal_view(state)
                return
            self.draw_background()
            if state:
                try:
                    self.draw_cluster_zone(state)
                except Exception:
                    pass
                try:
                    self.draw_player(state.get("player_y", SCREEN_H // 2), state.get("player_hp", 100))
                except Exception:
                    pass
                try:
                    self.draw_bullets(state.get("bullets", []))
                except Exception:
                    pass
                try:
                    self.draw_traffic(state.get("traffic", []))
                except Exception:
                    pass
                try:
                    self.draw_hpa_panel(state.get("hpa", {}))
                except Exception:
                    pass
                try:
                    self.draw_score_wave(state)
                except Exception:
                    pass
                try:
                    self.draw_combo(state.get("combo", 0))
                except Exception:
                    pass
                try:
                    self.draw_effects(state.get("effects", []))
                except Exception:
                    pass
                try:
                    self.draw_log_panel(state.get("log_lines", []))
                except Exception:
                    pass
                try:
                    if state.get("game_over", False):
                        self.draw_game_over(state)
                except Exception:
                    pass
            else:
                try:
                    self.draw_cluster_zone(None)
                    waiting = safe_render(self.font_medium, "CONNECTING TO CLUSTER...", True, CYAN)
                    self.draw_log_panel([])
                    if waiting is not None:
                        try:
                            ww = waiting.get_width()
                        except Exception:
                            ww = 0
                        safe_blit(self.screen, waiting, (SCREEN_W // 2 - ww // 2, SCREEN_H // 2 - 20))
                except Exception:
                    pass
            try:
                self.draw_connection_status(connected)
            except Exception:
                pass
        except Exception:
            pass


def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    pygame.display.set_caption("Open Claw Agent - 集群防御战")
    clock = pygame.time.Clock()
    renderer = GameRenderer(screen)
    net = NetworkClient()
    net.start()

    running = True
    frame_error_count = 0
    while running:
        try:
            mouse_x, mouse_y = pygame.mouse.get_pos()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_TAB:
                        renderer.terminal_view = not renderer.terminal_view
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        if renderer.terminal_view:
                            pass
                        else:
                            try:
                                with net.lock:
                                    state = net.state
                                if state and state.get("game_over", False):
                                    net.send({"action": "restart"})
                                else:
                                    net.send({"action": "shoot", "target_x": float(mouse_x), "target_y": float(mouse_y)})
                            except Exception:
                                pass

            try:
                net.send({"action": "move", "player_y": float(mouse_y)})
            except Exception:
                pass

            try:
                with net.lock:
                    state = net.state
                    connected = net.connected
            except Exception:
                state = None
                connected = False

            try:
                renderer.render(state, connected)
                pygame.display.flip()
                frame_error_count = 0
            except Exception as e:
                frame_error_count += 1
                if frame_error_count > 10:
                    try:
                        screen.fill(BG_COLOR)
                        err_msg = safe_render(renderer.font_medium, f"Render Error: {type(e).__name__}", True, RED)
                        if err_msg:
                            try:
                                ew = err_msg.get_width()
                            except Exception:
                                ew = 0
                            safe_blit(screen, err_msg, (SCREEN_W // 2 - ew // 2, SCREEN_H // 2 - 20))
                        pygame.display.flip()
                    except Exception:
                        pass
                    frame_error_count = 0
            clock.tick(FPS)
        except Exception:
            try:
                clock.tick(FPS)
            except Exception:
                pass

    try:
        net.stop()
    except Exception:
        pass
    try:
        pygame.quit()
    except Exception:
        pass
    sys.exit()


if __name__ == "__main__":
    main()
