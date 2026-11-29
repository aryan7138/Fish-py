"""
Dynamic Chonky Aquarium — Native Mobile App
Built with Flet (Python + Flutter engine)

Features:
  • Persistent multi-unit stopwatch (Month → Millisecond)
  • Animated aquarium with swimming fish, bubbles, seaweed
  • Feed cooldown (1 day) with fat fish state
  • Task drawer with per-task stopwatches
  • Fully mobile-first, native Android/iOS build
"""

import asyncio
import json
import random
import time
from dataclasses import dataclass, asdict
from typing import Optional

import flet as ft


# ══════════════════════════════════════════════════════════════════
#  CONSTANTS
# ══════════════════════════════════════════════════════════════════
MS_SEC   = 1_000
MS_MIN   = 60 * MS_SEC
MS_HOUR  = 60 * MS_MIN
MS_DAY   = 24 * MS_HOUR
MS_WEEK  = 7 * MS_DAY
MS_MONTH = 30 * MS_DAY
FEED_COOLDOWN_MS = MS_DAY

FISH_LEFT      = "<°)))><"
FISH_RIGHT     = "><(((°>"
FISH_LEFT_FAT  = "<@((()><"
FISH_RIGHT_FAT = "><(((@>"

# Palette — dark theme
DARK_BG     = "#0f0e0d"
DARK_CARD   = "#141312"
DARK_BORDER = "#2a2826"
TEXT_MAIN   = "#f4f0ea"
TEXT_MUTED  = "#8a857d"
ACCENT      = "#e6dac7"
GREEN       = "#a3e635"

# Palette — cream drawer
CREAM         = "#E6D9C6"
CREAM_BORDER  = "#D4C4B0"
CREAM_CARD    = "#FAF6F0"
CREAM_ICON_BG = "#EFE9DF"
CREAM_TEXT    = "#2C2825"
CREAM_MUTED   = "#7A6F65"
DANGER        = "#C94F4F"

# Persistence keys
STORE_SW       = "chonky_sw_v2"
STORE_TASKS    = "chonky_tasks_v2"
STORE_FEED_END = "chonky_feed_end_v2"

FRAME_DELAY = 1.0 / 30   # 30 fps
DRAWER_W    = 340


# ══════════════════════════════════════════════════════════════════
#  UTILITIES
# ══════════════════════════════════════════════════════════════════
def split_time(ms: int):
    """Return (months, weeks, days, hours, minutes, seconds, millis)."""
    ms = max(0, int(ms))
    mo, ms = divmod(ms, MS_MONTH)
    wk, ms = divmod(ms, MS_WEEK)
    d,  ms = divmod(ms, MS_DAY)
    h,  ms = divmod(ms, MS_HOUR)
    m,  ms = divmod(ms, MS_MIN)
    s,  ms = divmod(ms, MS_SEC)
    return mo, wk, d, h, m, s, ms


def pad(n, length=2):
    return str(max(0, int(n))).zfill(length)


# ══════════════════════════════════════════════════════════════════
#  DATA MODEL
# ══════════════════════════════════════════════════════════════════
@dataclass
class Task:
    id: int
    name: str
    time_ms: int = 0
    start_time: Optional[int] = None
    running: bool = False

    def elapsed_ms(self) -> int:
        if self.running and self.start_time:
            return self.time_ms + (int(time.time() * 1000) - self.start_time)
        return self.time_ms

    def serialize(self) -> dict:
        return asdict(self)

    @classmethod
    def deserialize(cls, d: dict) -> "Task":
        return cls(
            id=d["id"],
            name=d["name"],
            time_ms=d.get("time_ms", 0),
            start_time=d.get("start_time"),
            running=d.get("running", False),
        )


# ══════════════════════════════════════════════════════════════════
#  APP STATE  (single source of truth)
# ══════════════════════════════════════════════════════════════════
class AppState:
    def __init__(self, page: ft.Page):
        self.page = page

        # ── Stopwatch persistence ──
        self.sw_accumulated = 0
        self.sw_start_time  = int(time.time() * 1000)

        # ── Tasks ──
        self.tasks: list[Task] = []

        # ── Fish feed ──
        self.feed_end_time = 0

        # ── UI references ──
        self.sw_labels: dict[str, ft.Text] = {}
        self.task_rows: dict[int, dict[str, ft.Text]] = {}
        self.task_list_col: Optional[ft.Column] = None
        self.new_task_field: Optional[ft.TextField] = None
        self.feed_btn: Optional[ft.ElevatedButton] = None
        self.status_text: Optional[ft.Text] = None
        self.drawer: Optional[ft.Container] = None
        self.tab_wrapper: Optional[ft.Container] = None
        self.tab_icon: Optional[ft.Icon] = None

        # ── Aquarium ──
        self.aquarium: Optional[ft.Stack] = None
        self.bubble_layer: Optional[ft.Stack] = None
        self.fish_ctrl: Optional[ft.Container] = None
        self.fish_text: Optional[ft.Text] = None
        self.bubbles: list[dict] = []
        self.fish_x = 80.0
        self.fish_y = 100.0
        self.fish_vx = 0.5
        self.fish_vy = 0.2
        self.fish_facing = 1        # 1 = left, -1 = right
        self.is_fat = False

        self.drawer_open = False

        self._load()

    # ─────────── Persistence ───────────
    def _load(self):
        try:
            raw = self.page.client_storage.get(STORE_SW)
            if raw:
                d = json.loads(raw)
                self.sw_accumulated = int(d.get("accumulated", 0))
                self.sw_start_time  = int(d.get("start_time", self.sw_start_time))
        except Exception:
            pass

        try:
            raw = self.page.client_storage.get(STORE_TASKS)
            if raw:
                self.tasks = [Task.deserialize(x) for x in json.loads(raw)]
        except Exception:
            self.tasks = []

        try:
            self.feed_end_time = int(self.page.client_storage.get(STORE_FEED_END) or 0)
        except Exception:
            self.feed_end_time = 0

    def _save_sw(self):
        try:
            self.page.client_storage.set(STORE_SW, json.dumps({
                "accumulated": self.sw_accumulated,
                "start_time":  self.sw_start_time,
            }))
        except Exception:
            pass

    def _save_tasks(self):
        try:
            self.page.client_storage.set(
                STORE_TASKS,
                json.dumps([t.serialize() for t in self.tasks]),
            )
        except Exception:
            pass

    def _save_feed(self):
        try:
            self.page.client_storage.set(STORE_FEED_END, self.feed_end_time)
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════
    #  UI BUILDERS
    # ══════════════════════════════════════════════════════════════
    def build(self):
        page = self.page

        page.title = "Chonky Aquarium"
        page.bgcolor = DARK_BG
        page.padding = 0
        page.theme_mode = ft.ThemeMode.DARK
        page.fonts = {
            "Playfair": "https://fonts.gstatic.com/s/playfairdisplay/v37/nuFvD-vYSZviVYUb_rj3ij__anPXJzDwcbmjWBN2PKdFvXDXbtXK-F2qC0s.woff2",
            "Inter":    "https://fonts.gstatic.com/s/inter/v18/UcCO3FwrK3iLTeHuS_nVMrMxCp50SjIw2boKoduKmMEVuLyfAZ9hiA.woff2",
        }

        # Build all pieces
        navbar  = self._build_navbar()
        sw_card = self._build_stopwatch_card()
        aqua    = self._build_aquarium()
        feed    = self._build_feed_section()
        drawer  = self._build_drawer()
        tab     = self._build_swipe_tab()

        main_col = ft.Column(
            [
                navbar,
                ft.Container(
                    content=ft.Column(
                        [sw_card, aqua, feed],
                        spacing=20,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=ft.padding.symmetric(horizontal=16, vertical=20),
                    expand=True,
                ),
            ],
            spacing=0,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

        page.add(main_col)
        page.overlay.extend([drawer, tab])
        self._render_tasks()
        self._refresh_feed_ui()

    # ─────────── Navbar ───────────
    def _build_navbar(self) -> ft.Container:
        return ft.Container(
            content=ft.Row(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.icons.SET_MEAL_OUTLINED, color=ACCENT, size=26),
                            ft.Text(
                                "Chonky Aquarium",
                                font_family="Playfair",
                                size=18,
                                color=ACCENT,
                                weight=ft.FontWeight.W_600,
                            ),
                        ],
                        spacing=10,
                    ),
                    ft.IconButton(
                        ft.icons.ADD_CIRCLE_OUTLINE,
                        icon_color=ACCENT,
                        icon_size=28,
                        on_click=self._on_add_clicked,
                        tooltip="Add task",
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            padding=ft.padding.symmetric(horizontal=20, vertical=14),
            border=ft.border.only(bottom=ft.BorderSide(1, DARK_BORDER)),
            bgcolor=DARK_BG,
        )

    # ─────────── Stopwatch card ───────────
    def _build_stopwatch_card(self) -> ft.Container:
        self.sw_labels = {}
        segments = []

        for key, label in [
            ("mo", "MONTH"), ("wk", "WEEK"), ("d", "DAY"),
            ("h", "HOUR"),  ("m", "MIN"),  ("s", "SEC"),
            ("ms", "MS"),
        ]:
            is_ms = key == "ms"
            txt = ft.Text(
                "000" if is_ms else "00",
                font_family="Playfair",
                size=18 if is_ms else 22,
                color=TEXT_MUTED if is_ms else ACCENT,
                weight=ft.FontWeight.W_500,
            )
            self.sw_labels[key] = txt
            segments.append(
                ft.Column(
                    [
                        txt,
                        ft.Text(
                            label,
                            size=9,
                            color=TEXT_MUTED,
                            weight=ft.FontWeight.W_600,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                    spacing=6,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    expand=True,
                )
            )

        return ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Container(
                                width=10, height=10,
                                bgcolor=GREEN,
                                border_radius=5,
                            ),
                            ft.Text(
                                "RUNNING",
                                size=11, color=TEXT_MUTED,
                                weight=ft.FontWeight.W_600,
                            ),
                        ],
                        spacing=10,
                    ),
                    ft.Divider(height=1, color=DARK_BORDER),
                    ft.Row(segments, spacing=0),
                ],
                spacing=16,
            ),
            bgcolor=DARK_CARD,
            border=ft.border.all(1, DARK_BORDER),
            border_radius=20,
            padding=22,
            width=float("inf"),
        )

    # ─────────── Aquarium ───────────
    def _build_aquarium(self) -> ft.Container:
        # Sand
        sand = ft.Container(
            height=36, left=0, right=0, bottom=0,
            bgcolor="#3d352c",
            border_radius=ft.border_radius.only(top_left=200, top_right=200),
        )

        # Seaweed
        seaweeds = [
            ft.Container(
                width=8, height=h, bgcolor="#234f32",
                left=left, bottom=16,
                border_radius=ft.border_radius.only(top_left=5, top_right=5),
                opacity=0.85,
            )
            for left, h in [(40, 55), (58, 85), (76, 65)]
        ] + [
            ft.Container(
                width=8, height=h, bgcolor="#234f32",
                right=right, bottom=16,
                border_radius=ft.border_radius.only(top_left=5, top_right=5),
                opacity=0.85,
            )
            for right, h in [(50, 70), (70, 50)]
        ]

        # Bubble layer
        self.bubble_layer = ft.Stack(expand=True)

        # Fish
        self.fish_text = ft.Text(
            FISH_LEFT,
            font_family="Inter",
            size=28,
            color=ACCENT,
        )
        self.fish_ctrl = ft.Container(
            content=self.fish_text,
            left=self.fish_x,
            top=self.fish_y,
        )

        self.aquarium = ft.Stack(
            [
                # water background
                ft.Container(
                    gradient=ft.LinearGradient(
                        begin=ft.alignment.top_center,
                        end=ft.alignment.bottom_center,
                        colors=["#0a1628", "#0f2c59", "#081424"],
                    ),
                    expand=True,
                    border_radius=22,
                ),
                sand,
                *seaweeds,
                self.bubble_layer,
                self.fish_ctrl,
            ],
            expand=True,
        )

        return ft.Container(
            content=self.aquarium,
            height=300,
            border=ft.border.all(2, DARK_BORDER),
            border_radius=24,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            width=float("inf"),
            shadow=ft.BoxShadow(
                blur_radius=24,
                color=ft.colors.with_opacity(0.5, "#000000"),
                offset=ft.Offset(0, 8),
            ),
        )

    # ─────────── Feed section ───────────
    def _build_feed_section(self) -> ft.Column:
        self.feed_btn = ft.ElevatedButton(
            content=ft.Row(
                [
                    ft.Icon(ft.icons.RESTAURANT, size=20),
                    ft.Text(
                        "FEED FISH",
                        weight=ft.FontWeight.W_600,
                        size=14,
                    ),
                ],
                spacing=12,
                alignment=ft.MainAxisAlignment.CENTER,
            ),
            style=ft.ButtonStyle(
                bgcolor={"": ACCENT, "disabled": DARK_BORDER},
                color={"": "#111111", "disabled": TEXT_MUTED},
                padding=ft.padding.symmetric(horizontal=40, vertical=18),
                shape=ft.RoundedRectangleBorder(radius=14),
            ),
            on_click=self._on_feed_clicked,
            width=float("inf"),
        )

        self.status_text = ft.Text(
            "Fish is hungry. Feed me!",
            font_family="Playfair",
            italic=True,
            size=16,
            color=ACCENT,
            text_align=ft.TextAlign.CENTER,
        )

        return ft.Column(
            [
                self.feed_btn,
                ft.Row(
                    [
                        ft.Container(height=1, expand=True, bgcolor=DARK_BORDER),
                        ft.Icon(ft.icons.PETS, size=20, color=TEXT_MUTED),
                        ft.Container(
                            content=self.status_text,
                            width=self._estimate_status_width(),
                            alignment=ft.alignment.center,
                        ),
                        ft.Icon(ft.icons.PETS, size=20, color=TEXT_MUTED),
                        ft.Container(height=1, expand=True, bgcolor=DARK_BORDER),
                    ],
                    spacing=12,
                ),
            ],
            spacing=24,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    @staticmethod
    def _estimate_status_width() -> int:
        return 240

    # ─────────── Drawer ───────────
    def _build_drawer(self) -> ft.Container:
        self.new_task_field = ft.TextField(
            hint_text="New task name…",
            border_color=CREAM_BORDER,
            color=CREAM_TEXT,
            hint_style=ft.TextStyle(color=CREAM_MUTED),
            bgcolor="#FFFFFF",
            border_radius=12,
            dense=True,
            content_padding=ft.padding.symmetric(horizontal=14, vertical=12),
            on_submit=self._add_new_task,
            expand=True,
            text_size=14,
        )

        self.task_list_col = ft.Column(
            [],
            spacing=16,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

        self.drawer = ft.Container(
            width=DRAWER_W,
            bgcolor=CREAM,
            right=-DRAWER_W,
            top=0,
            bottom=0,
            animate_position=ft.Animation(280, ft.AnimationCurve.EASE_OUT),
            shadow=ft.BoxShadow(
                blur_radius=30,
                color=ft.colors.with_opacity(0.35, "#000000"),
                offset=ft.Offset(-4, 0),
            ),
            content=ft.Column(
                [
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Text(
                                    "Tasks",
                                    font_family="Playfair",
                                    size=22,
                                    color=CREAM_TEXT,
                                    weight=ft.FontWeight.W_600,
                                ),
                                ft.IconButton(
                                    ft.icons.CLOSE,
                                    icon_color=CREAM_MUTED,
                                    icon_size=22,
                                    on_click=lambda e: self._close_drawer(),
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        padding=ft.padding.symmetric(horizontal=20, vertical=16),
                        border=ft.border.only(bottom=ft.BorderSide(2, CREAM_BORDER)),
                    ),
                    ft.Container(
                        content=ft.Row(
                            [
                                self.new_task_field,
                                ft.IconButton(
                                    ft.icons.ADD_CIRCLE,
                                    icon_color=CREAM_TEXT,
                                    icon_size=28,
                                    on_click=self._add_new_task,
                                ),
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        padding=ft.padding.symmetric(horizontal=16, vertical=12),
                    ),
                    ft.Container(
                        content=self.task_list_col,
                        padding=ft.padding.symmetric(horizontal=16),
                        expand=True,
                    ),
                    ft.Container(height=16),
                ],
                spacing=0,
                expand=True,
            ),
        )
        return self.drawer

    # ─────────── Swipe tab ───────────
    def _build_swipe_tab(self) -> ft.Container:
        self.tab_icon = ft.Icon(
            ft.icons.CHEVRON_LEFT,
            color=CREAM_TEXT,
            size=18,
        )

        inner = ft.Container(
            width=24, height=80,
            bgcolor=CREAM,
            border_radius=ft.border_radius.only(top_left=10, bottom_left=10),
            content=self.tab_icon,
            alignment=ft.alignment.center,
            on_click=lambda e: self._toggle_drawer(),
            shadow=ft.BoxShadow(
                blur_radius=8,
                color=ft.colors.with_opacity(0.15, "#000000"),
                offset=ft.Offset(-2, 0),
            ),
        )

        self.tab_wrapper = ft.Container(
            content=inner,
            right=0, top=0, bottom=0,
            width=24,
            alignment=ft.alignment.center,
            animate_position=ft.Animation(280, ft.AnimationCurve.EASE_OUT),
        )
        return self.tab_wrapper

    # ══════════════════════════════════════════════════════════════
    #  DRAWER
    # ══════════════════════════════════════════════════════════════
    def _open_drawer(self):
        if self.drawer_open:
            return
        self.drawer_open = True
        self.drawer.right = 0
        self.tab_wrapper.right = DRAWER_W
        self.tab_icon.name = ft.icons.CHEVRON_RIGHT
        self.drawer.update()
        self.tab_wrapper.update()

    def _close_drawer(self):
        if not self.drawer_open:
            return
        self.drawer_open = False
        self.drawer.right = -DRAWER_W
        self.tab_wrapper.right = 0
        self.tab_icon.name = ft.icons.CHEVRON_LEFT
        self.drawer.update()
        self.tab_wrapper.update()

    def _toggle_drawer(self):
        (self._close_drawer if self.drawer_open else self._open_drawer)()

    def _on_add_clicked(self, e):
        self._open_drawer()

        async def focus_later():
            await asyncio.sleep(0.35)
            try:
                self.new_task_field.focus()
            except Exception:
                pass

        self.page.run_task(focus_later)

    # ══════════════════════════════════════════════════════════════
    #  TASKS
    # ══════════════════════════════════════════════════════════════
    def _add_new_task(self, e=None):
        name = (self.new_task_field.value or "").strip()
        if not name:
            return

        task = Task(id=int(time.time() * 1000), name=name)
        self.tasks.insert(0, task)
        self._save_tasks()

        self.new_task_field.value = ""
        self.new_task_field.update()
        self._render_tasks()

    def _start_task(self, task_id: int):
        for t in self.tasks:
            if t.id == task_id and not t.running:
                t.start_time = int(time.time() * 1000)
                t.running = True
                break
        self._save_tasks()
        self._render_tasks()

    def _confirm_delete(self, task_id: int):
        def do_delete(e):
            self.tasks = [t for t in self.tasks if t.id != task_id]
            self._save_tasks()
            self._render_tasks()
            self.page.close(dialog)

        dialog = ft.AlertDialog(
            title=ft.Text("Delete this task?"),
            content=ft.Text("This action cannot be undone."),
            actions=[
                ft.TextButton("Cancel", on_click=lambda e: self.page.close(dialog)),
                ft.TextButton("Delete", on_click=do_delete),
            ],
        )
        self.page.open(dialog)

    def _render_tasks(self):
        self.task_list_col.controls.clear()
        self.task_rows.clear()

        if not self.tasks:
            self.task_list_col.controls.append(
                ft.Container(
                    content=ft.Text(
                        "No tasks yet.\nAdd one above to begin.",
                        italic=True,
                        font_family="Playfair",
                        size=15,
                        color=CREAM_MUTED,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    alignment=ft.alignment.center,
                    padding=40,
                )
            )
        else:
            for t in self.tasks:
                self.task_list_col.controls.append(self._build_task_card(t))

        try:
            self.task_list_col.update()
        except Exception:
            pass

    def _build_task_card(self, task: Task) -> ft.Container:
        # Stopwatch labels
        labels: dict[str, ft.Text] = {}
        segs = []
        for key, lbl in [
            ("mo", "MO"), ("wk", "WK"), ("d", "DAY"),
            ("h", "HRS"), ("m", "MIN"), ("s", "SEC"), ("ms", "MS"),
        ]:
            is_ms = key == "ms"
            txt = ft.Text(
                "000" if is_ms else "00",
                size=12,
                color=CREAM_TEXT,
                weight=ft.FontWeight.W_500,
                font_family="monospace" if is_ms else None,
            )
            labels[key] = txt
            segs.append(
                ft.Column(
                    [
                        ft.Text(lbl, size=9, color=CREAM_MUTED,
                                weight=ft.FontWeight.W_600),
                        txt,
                    ],
                    spacing=4,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    expand=True,
                )
            )
        self.task_rows[task.id] = labels

        # Action button
        if task.running:
            action = ft.IconButton(
                ft.icons.DELETE_OUTLINE,
                icon_color=DANGER,
                icon_size=22,
                tooltip="Delete task",
                on_click=lambda e, tid=task.id: self._confirm_delete(tid),
            )
        else:
            action = ft.IconButton(
                ft.icons.PLAY_CIRCLE_FILLED,
                icon_color=CREAM_TEXT,
                icon_size=26,
                tooltip="Start timer",
                on_click=lambda e, tid=task.id: self._start_task(tid),
            )

        return ft.Container(
            bgcolor=CREAM_CARD,
            border=ft.border.all(1, CREAM),
            border_radius=20,
            padding=18,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Container(
                                width=44, height=44,
                                bgcolor=CREAM_ICON_BG,
                                border_radius=12,
                                content=ft.Icon(
                                    ft.icons.CALENDAR_TODAY,
                                    color=CREAM_TEXT, size=22,
                                ),
                            ),
                            ft.Text(
                                task.name,
                                font_family="Playfair",
                                size=18,
                                weight=ft.FontWeight.W_600,
                                color=CREAM_TEXT,
                                overflow=ft.TextOverflow.ELLIPSIS,
                                expand=True,
                            ),
                            action,
                        ],
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Row(segs, spacing=0),
                ],
                spacing=14,
            ),
        )

    # ══════════════════════════════════════════════════════════════
    #  FEED LOGIC
    # ══════════════════════════════════════════════════════════════
    def _on_feed_clicked(self, e):
        now = int(time.time() * 1000)
        if self.feed_end_time > now:
            return
        self.feed_end_time = now + FEED_COOLDOWN_MS
        self._save_feed()

        # Food drop effect
        if self.aquarium:
            food = ft.Container(
                content=ft.Text("° *", color=ACCENT, size=14),
                left=self.fish_x + 20,
                top=8,
            )
            self.aquarium.controls.append(food)
            self.aquarium.update()

            async def drop():
                for i in range(25):
                    food.top = 8 + i * 10
                    food.opacity = max(0.0, 1.0 - i / 25)
                    food.update()
                    await asyncio.sleep(0.05)
                if food in self.aquarium.controls:
                    self.aquarium.controls.remove(food)
                    self.aquarium.update()

            self.page.run_task(drop)

        self._refresh_feed_ui()

    def _refresh_feed_ui(self):
        now = int(time.time() * 1000)
        if self.feed_end_time > now:
            rem = self.feed_end_time - now
            d, rem = divmod(rem, MS_DAY)
            h, rem = divmod(rem, MS_HOUR)
            m, s   = divmod(rem, MS_MIN)
            s_ms   = s // MS_SEC
            self.feed_btn.disabled = True
            self.status_text.value = f"Fish is full · {d}d {h}h {m}m {s_ms}s"
            self.status_text.color = "#eab308"
            self.is_fat = True
        else:
            self.feed_btn.disabled = False
            self.status_text.value = "Fish is hungry. Feed me!"
            self.status_text.color = ACCENT
            self.is_fat = False

        try:
            self.feed_btn.update()
            self.status_text.update()
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════
    #  AQUARIUM ANIMATION
    # ══════════════════════════════════════════════════════════════
    def _get_bounds(self):
        page_w = self.page.width or 380
        # aquarium inner width ≈ page width - outer padding(32) - aquarium border(4)
        aqua_w = max(200, page_w - 40)
        fish_w = 200 if self.is_fat else 120
        return max(0, aqua_w - fish_w), 240

    def _tick_fish(self):
        max_x, max_y = self._get_bounds()

        # Gentle random drift
        if random.random() < 0.03:
            self.fish_vx += (random.random() - 0.5) * 0.2
            self.fish_vy += (random.random() - 0.5) * 0.15
            self.fish_vx = max(-0.8, min(0.8, self.fish_vx))
            self.fish_vy = max(-0.35, min(0.35, self.fish_vy))

        # Keep minimum velocity
        if abs(self.fish_vx) < 0.2:
            self.fish_vx = 0.2 if self.fish_vx >= 0 else -0.2
        if abs(self.fish_vy) < 0.08:
            self.fish_vy = 0.08 if self.fish_vy >= 0 else -0.08

        self.fish_x += self.fish_vx
        self.fish_y += self.fish_vy

        # Bounce
        if self.fish_x >= max_x:
            self.fish_x = max_x
            self.fish_vx = -abs(self.fish_vx)
            self.fish_facing = -1
        elif self.fish_x <= 0:
            self.fish_x = 0
            self.fish_vx = abs(self.fish_vx)
            self.fish_facing = 1
        if self.fish_y >= max_y:
            self.fish_y = max_y
            self.fish_vy = -abs(self.fish_vy)
        elif self.fish_y <= 0:
            self.fish_y = 0
            self.fish_vy = abs(self.fish_vy)

        # Update fish char based on state
        if self.is_fat:
            self.fish_text.value = FISH_LEFT_FAT if self.fish_facing >= 0 else FISH_RIGHT_FAT
            self.fish_text.size = 50
            self.fish_text.color = "#ffffff"
        else:
            self.fish_text.value = FISH_LEFT if self.fish_facing >= 0 else FISH_RIGHT
            self.fish_text.size = 28
            self.fish_text.color = ACCENT

        self.fish_ctrl.left = self.fish_x
        self.fish_ctrl.top = self.fish_y

    def _tick_bubbles(self):
        if not self.bubble_layer:
            return

        # Spawn
        if random.random() < 0.25:
            size = random.uniform(6, 13)
            page_w = self.page.width or 380
            left = random.uniform(20, max(60, page_w - 60))
            bubble = ft.Container(
                width=size, height=size,
                left=left, top=280,
                border_radius=size / 2,
                bgcolor=ft.colors.with_opacity(0.35, "#ffffff"),
                border=ft.border.all(1, ft.colors.with_opacity(0.25, ACCENT)),
            )
            self.bubble_layer.controls.append(bubble)
            self.bubbles.append({
                "ctrl": bubble,
                "y": 280.0,
                "speed": random.uniform(2.0, 4.0),
            })

        # Move
        for b in self.bubbles[:]:
            b["y"] -= b["speed"]
            if b["y"] < -20:
                if b["ctrl"] in self.bubble_layer.controls:
                    self.bubble_layer.controls.remove(b["ctrl"])
                self.bubbles.remove(b)
            else:
                b["ctrl"].top = b["y"]

    # ══════════════════════════════════════════════════════════════
    #  TIMER UPDATES
    # ══════════════════════════════════════════════════════════════
    def _tick_timers(self):
        # Main stopwatch
        elapsed = self.sw_accumulated + (int(time.time() * 1000) - self.sw_start_time)
        mo, wk, d, h, m, s, ms = split_time(elapsed)
        self.sw_labels["mo"].value = pad(mo)
        self.sw_labels["wk"].value = pad(wk)
        self.sw_labels["d"].value  = pad(d)
        self.sw_labels["h"].value  = pad(h)
        self.sw_labels["m"].value  = pad(m)
        self.sw_labels["s"].value  = pad(s)
        self.sw_labels["ms"].value = pad(ms, 3)

        # Per-task stopwatches
        for task in self.tasks:
            labels = self.task_rows.get(task.id)
            if not labels:
                continue
            t = task.elapsed_ms()
            tmo, twk, td, th, tm, ts, tms = split_time(t)
            labels["mo"].value = pad(tmo)
            labels["wk"].value = pad(twk)
            labels["d"].value  = pad(td)
            labels["h"].value  = pad(th)
            labels["m"].value  = pad(tm)
            labels["s"].value  = pad(ts)
            labels["ms"].value = pad(tms, 3)

    # ══════════════════════════════════════════════════════════════
    #  MAIN LOOP
    # ══════════════════════════════════════════════════════════════
    async def main_loop(self):
        tick = 0
        while True:
            try:
                self._tick_fish()
                if tick % 2 == 0:
                    self._tick_bubbles()
                self._tick_timers()
                if tick % 30 == 0:
                    self._refresh_feed_ui()
                if tick % 150 == 0 and tick > 0:
                    self._save_tasks()
                    self._save_sw()

                self.page.update()
            except Exception as exc:
                print(f"[main_loop] {exc}")

            tick += 1
            await asyncio.sleep(FRAME_DELAY)


# ══════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════
def main(page: ft.Page):
    state = AppState(page)
    state.build()
    page.run_task(state.main_loop)


if __name__ == "__main__":
    ft.app(target=main)
