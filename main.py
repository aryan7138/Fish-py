import asyncio
import json
import random
import time
import traceback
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

DARK_BG     = "#0f0e0d"
DARK_CARD   = "#141312"
DARK_BORDER = "#2a2826"
TEXT_MAIN   = "#f4f0ea"
TEXT_MUTED  = "#8a857d"
ACCENT      = "#e6dac7"
GREEN       = "#a3e635"

CREAM         = "#E6D9C6"
CREAM_BORDER  = "#D4C4B0"
CREAM_CARD    = "#FAF6F0"
CREAM_ICON_BG = "#EFE9DF"
CREAM_TEXT    = "#2C2825"
CREAM_MUTED   = "#7A6F65"
DANGER        = "#C94F4F"

STORE_SW       = "chonky_sw_v2"
STORE_TASKS    = "chonky_tasks_v2"
STORE_FEED_END = "chonky_feed_end_v2"

FRAME_DELAY = 0.1  # 10 FPS
DRAWER_W    = 340

# ══════════════════════════════════════════════════════════════════
#  UTILITIES & DATA MODEL
# ══════════════════════════════════════════════════════════════════
def split_time(ms: int):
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
#  APP STATE
# ══════════════════════════════════════════════════════════════════
class AppState:
    def __init__(self, page: ft.Page):
        self.page = page
        self.sw_accumulated = 0
        self.sw_start_time  = int(time.time() * 1000)
        self.tasks = []
        self.feed_end_time = 0
        self.sw_labels = {}
        self.task_rows = {}
        self.task_list_col = None
        self.new_task_field = None
        self.feed_btn = None
        self.status_text = None
        self.drawer = None
        self.tab_wrapper = None
        self.tab_icon = None
        self.aquarium = None
        self.bubble_layer = None
        self.fish_ctrl = None
        self.fish_text = None
        self.bubble_pool = []
        
        self.fish_x = 80.0
        self.fish_y = 100.0
        self.fish_vx = 2.0
        self.fish_vy = 1.0
        self.fish_facing = 1
        self.is_fat = False
        self.drawer_open = False
        self._load()

    def _load(self):
        try:
            raw = self.page.client_storage.get(STORE_SW)
            if raw:
                d = json.loads(raw)
                self.sw_accumulated = int(d.get("accumulated", 0))
                self.sw_start_time  = int(d.get("start_time", self.sw_start_time))
        except Exception: pass
        try:
            raw = self.page.client_storage.get(STORE_TASKS)
            if raw:
                self.tasks = [Task.deserialize(x) for x in json.loads(raw)]
        except Exception: self.tasks = []
        try:
            self.feed_end_time = int(self.page.client_storage.get(STORE_FEED_END) or 0)
        except Exception: self.feed_end_time = 0

    def _save_sw(self):
        try:
            self.page.client_storage.set(STORE_SW, json.dumps({
                "accumulated": self.sw_accumulated,
                "start_time":  self.sw_start_time,
            }))
        except Exception: pass

    def _save_tasks(self):
        try:
            self.page.client_storage.set(STORE_TASKS, json.dumps([t.serialize() for t in self.tasks]))
        except Exception: pass

    def _save_feed(self):
        try:
            self.page.client_storage.set(STORE_FEED_END, self.feed_end_time)
        except Exception: pass

    def build(self):
        page = self.page
        page.title = "Chonky Aquarium"
        page.bgcolor = DARK_BG
        page.padding = 0
        page.theme_mode = ft.ThemeMode.DARK
        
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
                    content=ft.Column([sw_card, aqua, feed], spacing=20, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    padding=ft.padding.symmetric(horizontal=16, vertical=20),
                    expand=True,
                ),
            ],
            spacing=0,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
        )

        page.controls.clear()
        page.add(main_col)
        page.overlay.extend([drawer, tab])
        self._render_tasks()
        self._refresh_feed_ui()

    def _build_navbar(self):
        return ft.Container(
            content=ft.Row(
                [
                    ft.Row([
                        ft.Icon(ft.Icons.SET_MEAL_OUTLINED, color=ACCENT, size=26),
                        ft.Text("Chonky Aquarium", size=18, color=ACCENT, weight=ft.FontWeight.W_600),
                    ], spacing=10),
                    ft.IconButton(ft.Icons.ADD_CIRCLE_OUTLINE, icon_color=ACCENT, icon_size=28, on_click=self._on_add_clicked),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            padding=ft.padding.symmetric(horizontal=20, vertical=14),
            border=ft.border.only(bottom=ft.BorderSide(1, DARK_BORDER)),
            bgcolor=DARK_BG,
        )

    def _build_stopwatch_card(self):
        self.sw_labels = {}
        segments = []
        for key, label in [("mo", "MONTH"), ("wk", "WEEK"), ("d", "DAY"), ("h", "HOUR"), ("m", "MIN"), ("s", "SEC"), ("ms", "MS")]:
            is_ms = key == "ms"
            txt = ft.Text("000" if is_ms else "00", size=18 if is_ms else 22, color=TEXT_MUTED if is_ms else ACCENT, weight=ft.FontWeight.W_500)
            self.sw_labels[key] = txt
            segments.append(ft.Column([txt, ft.Text(label, size=9, color=TEXT_MUTED, weight=ft.FontWeight.W_600)], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True))

        return ft.Container(
            content=ft.Column([
                ft.Row([ft.Container(width=10, height=10, bgcolor=GREEN, border_radius=5), ft.Text("RUNNING", size=11, color=TEXT_MUTED, weight=ft.FontWeight.W_600)], spacing=10),
                ft.Divider(height=1, color=DARK_BORDER),
                ft.Row(segments, spacing=0),
            ], spacing=16),
            bgcolor=DARK_CARD,
            border=ft.border.all(1, DARK_BORDER),
            border_radius=20,
            padding=22,
            width=float("inf"),
        )

    def _build_aquarium(self):
        sand = ft.Container(height=36, left=0, right=0, bottom=0, bgcolor="#3d352c", border_radius=ft.border_radius.only(top_left=200, top_right=200))
        seaweeds = [ft.Container(width=8, height=h, bgcolor="#234f32", left=left, bottom=16, border_radius=ft.border_radius.only(top_left=5, top_right=5), opacity=0.85) for left, h in [(40, 55), (58, 85), (76, 65)]] + \
                   [ft.Container(width=8, height=h, bgcolor="#234f32", right=right, bottom=16, border_radius=ft.border_radius.only(top_left=5, top_right=5), opacity=0.85) for right, h in [(50, 70), (70, 50)]]
        
        self.bubble_layer = ft.Stack(expand=True)
        
        self.bubble_pool = []
        for _ in range(12):
            size = random.uniform(6, 12)
            b = ft.Container(
                width=size, height=size, 
                border_radius=size / 2, 
                bgcolor=ft.Colors.with_opacity(0.35, "#ffffff"), 
                border=ft.border.all(1, ft.Colors.with_opacity(0.25, ACCENT)),
                left=random.uniform(20, 300), 
                top=300 + random.uniform(0, 100),
                opacity=0
            )
            self.bubble_layer.controls.append(b)
            self.bubble_pool.append({"ctrl": b, "speed": random.uniform(15.0, 30.0), "active": False})

        self.fish_text = ft.Text(FISH_LEFT, size=28, color=ACCENT)
        self.fish_ctrl = ft.Container(content=self.fish_text, left=self.fish_x, top=self.fish_y)

        self.aquarium = ft.Stack([
            ft.Container(gradient=ft.LinearGradient(begin=ft.alignment.top_center, end=ft.alignment.bottom_center, colors=["#0a1628", "#0f2c59", "#081424"]), expand=True, border_radius=22),
            sand, *seaweeds, self.bubble_layer, self.fish_ctrl,
        ], expand=True)

        return ft.Container(
            content=self.aquarium, height=300, border=ft.border.all(2, DARK_BORDER), border_radius=24, clip_behavior=ft.ClipBehavior.ANTI_ALIAS, width=float("inf"),
            shadow=ft.BoxShadow(blur_radius=24, color=ft.Colors.with_opacity(0.5, "#000000"), offset=ft.Offset(0, 8)),
        )

    def _build_feed_section(self):
        self.feed_btn = ft.ElevatedButton(
            content=ft.Row([ft.Icon(ft.Icons.RESTAURANT, size=20), ft.Text("FEED FISH", weight=ft.FontWeight.W_600, size=14)], spacing=12, alignment=ft.MainAxisAlignment.CENTER),
            style=ft.ButtonStyle(bgcolor={"": ACCENT, "disabled": DARK_BORDER}, color={"": "#111111", "disabled": TEXT_MUTED}, padding=ft.padding.symmetric(horizontal=40, vertical=18), shape=ft.RoundedRectangleBorder(radius=14)),
            on_click=self._on_feed_clicked, width=float("inf"),
        )
        self.status_text = ft.Text("Fish is hungry. Feed me!", italic=True, size=16, color=ACCENT, text_align=ft.TextAlign.CENTER)
        return ft.Column([
            self.feed_btn,
            ft.Row([
                ft.Container(height=1, expand=True, bgcolor=DARK_BORDER),
                ft.Icon(ft.Icons.PETS, size=20, color=TEXT_MUTED),
                ft.Container(content=self.status_text, width=240, alignment=ft.alignment.center),
                ft.Icon(ft.Icons.PETS, size=20, color=TEXT_MUTED),
                ft.Container(height=1, expand=True, bgcolor=DARK_BORDER),
            ], spacing=12),
        ], spacing=24, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def _build_drawer(self):
        self.new_task_field = ft.TextField(hint_text="New task name…", border_color=CREAM_BORDER, color=CREAM_TEXT, hint_style=ft.TextStyle(color=CREAM_MUTED), bgcolor="#FFFFFF", border_radius=12, dense=True, content_padding=ft.padding.symmetric(horizontal=14, vertical=12), on_submit=self._add_new_task, expand=True, text_size=14)
        
        # ULTRA FAST: ft.ListView instead of ft.Column
        self.task_list_col = ft.ListView([], spacing=16, expand=True)
        
        self.drawer = ft.Container(
            width=DRAWER_W, bgcolor=CREAM, right=-DRAWER_W, top=0, bottom=0, animate_position=ft.Animation(280, ft.AnimationCurve.EASE_OUT),
            shadow=ft.BoxShadow(blur_radius=30, color=ft.Colors.with_opacity(0.35, "#000000"), offset=ft.Offset(-4, 0)),
            content=ft.Column([
                ft.Container(content=ft.Row([ft.Text("Tasks", size=22, color=CREAM_TEXT, weight=ft.FontWeight.W_600), ft.IconButton(ft.Icons.CLOSE, icon_color=CREAM_MUTED, icon_size=22, on_click=lambda e: self._close_drawer())], alignment=ft.MainAxisAlignment.SPACE_BETWEEN), padding=ft.padding.symmetric(horizontal=20, vertical=16), border=ft.border.only(bottom=ft.BorderSide(2, CREAM_BORDER))),
                ft.Container(content=ft.Row([self.new_task_field, ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=CREAM_TEXT, icon_size=28, on_click=self._add_new_task)], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=ft.padding.symmetric(horizontal=16, vertical=12)),
                ft.Container(content=self.task_list_col, padding=ft.padding.symmetric(horizontal=16), expand=True),
                ft.Container(height=16),
            ], spacing=0, expand=True),
        )
        return self.drawer

    def _build_swipe_tab(self):
        self.tab_icon = ft.Icon(ft.Icons.CHEVRON_LEFT, color=CREAM_TEXT, size=18)
        inner = ft.Container(width=24, height=80, bgcolor=CREAM, border_radius=ft.border_radius.only(top_left=10, bottom_left=10), content=self.tab_icon, alignment=ft.alignment.center, on_click=lambda e: self._toggle_drawer(), shadow=ft.BoxShadow(blur_radius=8, color=ft.Colors.with_opacity(0.15, "#000000"), offset=ft.Offset(-2, 0)))
        self.tab_wrapper = ft.Container(content=inner, right=0, top=0, bottom=0, width=24, alignment=ft.alignment.center, animate_position=ft.Animation(280, ft.AnimationCurve.EASE_OUT))
        return self.tab_wrapper

    def _open_drawer(self):
        if self.drawer_open: return
        self.drawer_open = True
        self.drawer.right = 0
        self.tab_wrapper.right = DRAWER_W
        self.tab_icon.name = ft.Icons.CHEVRON_RIGHT
        
        # Force update task timers instantly when opening
        self._tick_tasks()
        self.page.update()

    def _close_drawer(self):
        if not self.drawer_open: return
        self.drawer_open = False
        self.drawer.right = -DRAWER_W
        self.tab_wrapper.right = 0
        self.tab_icon.name = ft.Icons.CHEVRON_LEFT
        self.page.update()

    def _toggle_drawer(self):
        (self._close_drawer if self.drawer_open else self._open_drawer)()

    def _on_add_clicked(self, e):
        self._open_drawer()
        async def focus_later():
            await asyncio.sleep(0.35)
            try: self.new_task_field.focus()
            except Exception: pass
        self.page.run_task(focus_later)

    def _add_new_task(self, e=None):
        name = (self.new_task_field.value or "").strip()
        if not name: return
        task = Task(id=int(time.time() * 1000), name=name)
        self.tasks.insert(0, task)
        self._save_tasks()
        self.new_task_field.value = ""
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
        dialog = ft.AlertDialog(title=ft.Text("Delete this task?"), content=ft.Text("This action cannot be undone."), actions=[ft.TextButton("Cancel", on_click=lambda e: self.page.close(dialog)), ft.TextButton("Delete", on_click=do_delete)])
        self.page.open(dialog)

    def _render_tasks(self):
        self.task_list_col.controls.clear()
        self.task_rows.clear()
        if not self.tasks:
            self.task_list_col.controls.append(ft.Container(content=ft.Text("No tasks yet.\nAdd one above to begin.", italic=True, size=15, color=CREAM_MUTED, text_align=ft.TextAlign.CENTER), alignment=ft.alignment.center, padding=40))
        else:
            for t in self.tasks:
                self.task_list_col.controls.append(self._build_task_card(t))
        self.page.update()

    def _build_task_card(self, task: Task):
        labels = {}
        segs = []
        for key, lbl in [("mo", "MO"), ("wk", "WK"), ("d", "DAY"), ("h", "HRS"), ("m", "MIN"), ("s", "SEC"), ("ms", "MS")]:
            is_ms = key == "ms"
            txt = ft.Text("000" if is_ms else "00", size=12, color=CREAM_TEXT, weight=ft.FontWeight.W_500)
            labels[key] = txt
            segs.append(ft.Column([ft.Text(lbl, size=9, color=CREAM_MUTED, weight=ft.FontWeight.W_600), txt], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True))
        self.task_rows[task.id] = labels

        if task.running:
            action = ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_color=DANGER, icon_size=22, tooltip="Delete task", on_click=lambda e, tid=task.id: self._confirm_delete(tid))
        else:
            action = ft.IconButton(ft.Icons.PLAY_CIRCLE_FILLED, icon_color=CREAM_TEXT, icon_size=26, tooltip="Start timer", on_click=lambda e, tid=task.id: self._start_task(tid))

        return ft.Container(
            bgcolor=CREAM_CARD, border=ft.border.all(1, CREAM), border_radius=20, padding=18,
            content=ft.Column([
                ft.Row([
                    ft.Container(width=44, height=44, bgcolor=CREAM_ICON_BG, border_radius=12, content=ft.Icon(ft.Icons.CALENDAR_TODAY, color=CREAM_TEXT, size=22)),
                    ft.Text(task.name, size=18, weight=ft.FontWeight.W_600, color=CREAM_TEXT, overflow=ft.TextOverflow.ELLIPSIS, expand=True),
                    action,
                ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Row(segs, spacing=0),
            ], spacing=14),
        )

    def _on_feed_clicked(self, e):
        now = int(time.time() * 1000)
        if self.feed_end_time > now: return
        self.feed_end_time = now + FEED_COOLDOWN_MS
        self._save_feed()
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

    def _get_bounds(self):
        page_w = self.page.width or 380
        aqua_w = max(200, page_w - 40)
        fish_w = 200 if self.is_fat else 120
        return max(0, aqua_w - fish_w), 240

    def _tick_fish(self, dt):
        max_x, max_y = self._get_bounds()
        if random.random() < 0.05:
            self.fish_vx += (random.random() - 0.5) * 4
            self.fish_vy += (random.random() - 0.5) * 3
            self.fish_vx = max(-15, min(15, self.fish_vx))
            self.fish_vy = max(-10, min(10, self.fish_vy))
        
        if abs(self.fish_vx) < 2: self.fish_vx = 2 if self.fish_vx >= 0 else -2
        if abs(self.fish_vy) < 1: self.fish_vy = 1 if self.fish_vy >= 0 else -1
        
        self.fish_x += self.fish_vx * dt
        self.fish_y += self.fish_vy * dt
        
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
        self.fish_ctrl.update()

    def _tick_bubbles(self, dt):
        for b in self.bubble_pool:
            if not b["active"]:
                if random.random() < 0.1:
                    b["active"] = True
                    b["ctrl"].opacity = 0.35
                    b["ctrl"].top = 300
                    b["ctrl"].left = random.uniform(20, 300)
            else:
                b["ctrl"].top -= b["speed"] * dt
                if b["ctrl"].top < -10:
                    b["active"] = False
                    b["ctrl"].opacity = 0
                    b["ctrl"].top = 300
        self.bubble_layer.update()

    def _tick_main_timer(self):
        elapsed = self.sw_accumulated + (int(time.time() * 1000) - self.sw_start_time)
        mo, wk, d, h, m, s, ms = split_time(elapsed)
        
        self.sw_labels["mo"].value = pad(mo)
        self.sw_labels["wk"].value = pad(wk)
        self.sw_labels["d"].value  = pad(d)
        self.sw_labels["h"].value  = pad(h)
        self.sw_labels["m"].value  = pad(m)
        self.sw_labels["s"].value  = pad(s)
        self.sw_labels["ms"].value = pad(ms, 3)

        for lbl in self.sw_labels.values():
            lbl.update()

    def _tick_tasks(self):
        # ONLY update if drawer is open!
        if not self.drawer_open:
            return

        for task in self.tasks:
            if not task.running: continue
            labels = self.task_rows.get(task.id)
            if not labels: continue
            t = task.elapsed_ms()
            tmo, twk, td, th, tm, ts, tms = split_time(t)
            labels["mo"].value = pad(tmo)
            labels["wk"].value = pad(twk)
            labels["d"].value  = pad(td)
            labels["h"].value  = pad(th)
            labels["m"].value  = pad(tm)
            labels["s"].value  = pad(ts)
            labels["ms"].value = pad(tms, 3)
            
            for lbl in labels.values():
                lbl.update()

    # ══════════════════════════════════════════════════════════════════
    #  ULTRA-LIGHT MAIN LOOP (No page.update)
    # ══════════════════════════════════════════════════════════════════
    async def main_loop(self):
        tick = 0
        last_time = time.time()
        
        while True:
            try:
                now = time.time()
                dt = now - last_time
                last_time = now

                self._tick_fish(dt)
                self._tick_bubbles(dt)
                self._tick_main_timer()
                self._tick_tasks()
                
                if tick % 10 == 0:
                    self._refresh_feed_ui()
                    self.feed_btn.update()
                    self.status_text.update()

                if tick % 100 == 0 and tick > 0:
                    self._save_tasks()
                    self._save_sw()

            except Exception as exc:
                print(f"[main_loop] {exc}")
            
            tick += 1
            await asyncio.sleep(FRAME_DELAY)

# ══════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════
def main(page: ft.Page):
    try:
        page.bgcolor = DARK_BG
        page.vertical_alignment = ft.MainAxisAlignment.CENTER
        page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
        
        loading_spinner = ft.ProgressRing(color=GREEN)
        loading_text = ft.Text("Loading Aquarium...", color=ACCENT, size=16)
        
        page.add(loading_spinner, loading_text)
        page.update()

        state = AppState(page)
        state.build()
        page.update()
        
        page.run_task(state.main_loop)
        
    except Exception as e:
        err_msg = traceback.format_exc()
        page.controls.clear()
        page.add(ft.Text(f"ERROR FOUND:\n{err_msg}", color="red", size=12, selectable=True))
        page.update()

if __name__ == "__main__":
    ft.app(target=main)