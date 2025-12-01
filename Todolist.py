"""
Personal TO DO LIST — Windows-safe Neo-Teal Soft-Rounded UI (Final)
- Uses a Windows-safe rounded-rectangle drawing method (rect + corner ovals)
- Mixed rounded style: sidebar pills + soft-rounded cards
- Day-by-day tasks, subtasks, icons, search, save/load (JSON per-date)
- Times New Roman typography
- Deferred heavy canvas drawing to avoid startup rendering issues
"""

import tkinter as tk
from tkinter import ttk, simpledialog, filedialog, messagebox, font
import datetime, json, os

# ---------------- Theme / constants ----------------
BG = "#0b0f12"        # app background
PANEL = "#0f1416"     # panel inner
CARD = "#121619"      # card background
TEXT = "#e7f1f0"      # text color
TEAL = "#19a892"      # primary accent
MUTED = "#90a0a2"
FONT_FAMILY = "Times New Roman"
FONT_SIZE = 12
DATA_FILE = "tasks_by_date.json"
ICONS = ["📝", "📚", "💼", "🏃", "🛒", "🎯", "📅", "⭐", "⚠️", "✅"]

# ---------------- Utilities ----------------
def iso_date(d):
    return d.strftime("%Y-%m-%d")

def week_start(d):
    return d - datetime.timedelta(days=d.weekday())

def format_day_label(d):
    return d.strftime("%a %d %b")

# ---------------- Safe rounded rectangle helper ----------------
def draw_rounded_rect(canvas, x1, y1, x2, y2, r=12, fill="", outline="", outline_width=1):
    """
    Windows-safe rounded rectangle using rectangles + corner ovals.
    Avoids smooth/spline polygons which can crash on some systems.
    """
    # limit radius to half of smallest dimension
    r = max(0, min(r, (x2 - x1)//2, (y2 - y1)//2))
    # main center rectangle
    canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=outline, width=0)
    # left and right rectangles to fill between top/bottom arcs
    canvas.create_rectangle(x1, y1 + r, x1 + r, y2 - r, fill=fill, outline=outline, width=0)
    canvas.create_rectangle(x2 - r, y1 + r, x2, y2 - r, fill=fill, outline=outline, width=0)
    # corner ovals
    canvas.create_oval(x1, y1, x1 + 2*r, y1 + 2*r, fill=fill, outline=outline, width=outline_width)
    canvas.create_oval(x2 - 2*r, y1, x2, y1 + 2*r, fill=fill, outline=outline, width=outline_width)
    canvas.create_oval(x1, y2 - 2*r, x1 + 2*r, y2, fill=fill, outline=outline, width=outline_width)
    canvas.create_oval(x2 - 2*r, y2 - 2*r, x2, y2, fill=fill, outline=outline, width=outline_width)
    # optional outline rectangle edges (thin)
    if outline:
        # top/bottom center lines
        canvas.create_line(x1 + r, y1, x2 - r, y1, fill=outline, width=outline_width)
        canvas.create_line(x1 + r, y2, x2 - r, y2, fill=outline, width=outline_width)
        # left/right center lines
        canvas.create_line(x1, y1 + r, x1, y2 - r, fill=outline, width=outline_width)
        canvas.create_line(x2, y1 + r, x2, y2 - r, fill=outline, width=outline_width)

# ---------------- Simple canvas button using rounded rect ----------------
class CanvasButton(tk.Canvas):
    def __init__(self, master, text, width=110, height=36, radius=10,
                 bg_fill=TEAL, bg_hover="#149c86", fg="white", command=None, font_spec=None, **kwargs):
        super().__init__(master, width=width, height=height, bg=master["bg"], highlightthickness=0, **kwargs)
        self.w = width; self.h = height; self.r = radius
        self.bg_fill = bg_fill; self.bg_hover = bg_hover; self.fg = fg
        self.command = command
        self.font = font_spec or (FONT_FAMILY, 11, "bold")
        self.text = text
        self._draw(normal=True)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def _draw(self, normal=True):
        self.delete("all")
        fill = self.bg_fill if normal else self.bg_hover
        # shadow
        draw_rounded_rect(self, 3, 4, self.w - 1, self.h - 2, r=self.r, fill="#071217", outline="")
        # main
        draw_rounded_rect(self, 0, 0, self.w - 6, self.h - 8, r=self.r, fill=fill, outline="#072a23")
        self.create_text((self.w//2 - 3, self.h//2 - 4), text=self.text, fill=self.fg, font=self.font)

    def _on_enter(self, e):
        self._draw(normal=False)

    def _on_leave(self, e):
        self._draw(normal=True)

    def _on_click(self, e):
        if callable(self.command):
            self.command()

# ---------------- Scrollable ----------------
class Scrollable(ttk.Frame):
    def __init__(self, master):
        super().__init__(master)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.win = self.canvas.create_window((0,0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))

# ---------------- Task Card (uses safe rounded drawing) ----------------
class TaskCard:
    def __init__(self, parent_frame, app, text="", icon="📝", done=False):
        self.app = app
        self.parent = parent_frame
        self.text = text
        self.icon = icon
        self.done_var = tk.BooleanVar(value=done)
        self.children = []
        self.expanded = True

        # create canvas container; defer heavy draw to after() to avoid startup issues
        self.canvas = tk.Canvas(self.parent, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="x", pady=8, padx=6)
        # draw placeholder then actual after idle
        self.card_h = 84
        self.canvas.create_rectangle(0, 0, 10, 10, fill=CARD, outline="")
        self.canvas.after(10, self._draw_card_and_build)

    def _draw_card_and_build(self):
        w = max(820, self.canvas.winfo_width() or 820)
        h = self.card_h
        # clear
        self.canvas.delete("all")
        # shadow + card (Windows safe)
        draw_rounded_rect(self.canvas, 6, 6, w - 10, h - 6, r=12, fill="#071217", outline="")
        draw_rounded_rect(self.canvas, 0, 0, w - 18, h - 18, r=12, fill=CARD, outline="#16302a")
        # create inner frame sitting on top of the canvas
        self.inner = tk.Frame(self.canvas, bg=CARD)
        self.win = self.canvas.create_window(12, 10, anchor="nw", window=self.inner, width=w - 40, height=h - 28)
        # build widgets
        self._build_inner_widgets()

    def _build_inner_widgets(self):
        header = tk.Frame(self.inner, bg=CARD)
        header.pack(fill="x", padx=8, pady=8)

        # toggle
        self.toggle_btn = tk.Button(header, text="▾", bg=CARD, fg=TEXT, bd=0, relief="flat", command=self.toggle)
        self.toggle_btn.pack(side="left", padx=(0,8))
        self._bind_hover(self.toggle_btn)

        # checkbox
        self.chk = ttk.Checkbutton(header, variable=self.done_var, command=self._on_check)
        self.chk.pack(side="left", padx=(0,8))

        # icon
        self.icon_label = tk.Label(header, text=self.icon, bg=CARD, fg=TEXT, font=(FONT_FAMILY, FONT_SIZE))
        self.icon_label.pack(side="left", padx=(0,8))

        # label
        self.label = tk.Label(header, text=self.text, bg=CARD, fg=TEXT, font=(FONT_FAMILY, FONT_SIZE), anchor="w", justify="left", wraplength=600)
        self.label.pack(side="left", fill="x", expand=True)
        self.label.bind("<Double-1>", lambda e: self.edit())

        # action buttons
        actions = tk.Frame(header, bg=CARD)
        actions.pack(side="right")
        self._small_btn(actions, "Icon", self.change_icon).pack(side="right", padx=4)
        self._small_btn(actions, "Add Sub", self.add_sub).pack(side="right", padx=4)
        self._small_btn(actions, "Edit", self.edit).pack(side="right", padx=4)
        self._small_btn(actions, "Del", self.delete).pack(side="right", padx=4)

        # children container
        self.child_container = tk.Frame(self.inner, bg=CARD)
        self.child_container.pack(fill="x", padx=(40,8), pady=(2,8))

        self._update_visual()

    def _small_btn(self, parent, text, cmd):
        b = tk.Button(parent, text=text, command=cmd, bg=BG, fg=TEXT, bd=0, relief="flat", font=(FONT_FAMILY, 10))
        self._bind_hover(b)
        return b

    def _bind_hover(self, widget):
        widget.bind("<Enter>", lambda e: widget.configure(bg=PANEL))
        widget.bind("<Leave>", lambda e: widget.configure(bg=BG))

    def _on_check(self):
        self.label.configure(fg=TEAL if self.done_var.get() else TEXT)
        self.app.root.after(180, lambda: self.label.configure(fg=TEXT))
        self._update_visual()

    def _update_visual(self):
        if self.done_var.get():
            self.label.configure(font=(FONT_FAMILY, FONT_SIZE, "overstrike"))
        else:
            self.label.configure(font=(FONT_FAMILY, FONT_SIZE))

    def toggle(self):
        self.expanded = not self.expanded
        self.toggle_btn.configure(text="▸" if not self.expanded else "▾")
        if self.expanded:
            self.child_container.pack(fill="x", padx=(40,8), pady=(2,8))
        else:
            self.child_container.forget()

    def add_sub(self):
        txt = simpledialog.askstring("Subtask", "Enter subtask text:")
        if not txt:
            return
        sub = TaskCard(self.child_container, self.app, text=txt, icon=self.icon, done=False)
        self.children.append(sub)
        if not self.expanded:
            self.toggle()

    def edit(self):
        new = simpledialog.askstring("Edit task", "Edit text:", initialvalue=self.text)
        if new is None:
            return
        self.text = new.strip()
        self.label.configure(text=self.text)

    def delete(self):
        if not messagebox.askyesno("Confirm", "Delete this task and its subtasks?"):
            return
        self._destroy()
        self.app.remove_task(self)

    def _destroy(self):
        for c in self.children[:]:
            c._destroy()
        try:
            self.canvas.destroy()
        except:
            pass

    def change_icon(self):
        pick = simpledialog.askstring("Icon", f"Choose icon from: {' '.join(ICONS)}\nOr type/paste emoji:")
        if pick:
            self.icon = pick.strip().split()[0]
            self.icon_label.configure(text=self.icon)

    def to_dict(self):
        return {"text": self.text, "icon": self.icon, "done": bool(self.done_var.get()), "children": [c.to_dict() for c in self.children]}

    def collect_checked(self, out):
        if self.done_var.get():
            out.append(self)
        for c in self.children:
            c.collect_checked(out)

    def collect_all(self, out):
        out.append(self)
        for c in self.children:
            c.collect_all(out)

# ---------------- Main App ----------------
class ToDoApp:
    def __init__(self, root):
        self.root = root
        root.title("Personal TO DO LIST")
        root.configure(bg=BG)
        self.root_font = font.Font(family=FONT_FAMILY, size=FONT_SIZE)

        # data
        self.data_file = DATA_FILE
        self.tasks_by_date = {}
        self.selected_date = datetime.date.today()
        self.week_start = week_start(self.selected_date)

        # configure ttk style for checkbuttons, etc.
        self._configure_styles()

        # build UI
        self._build_ui()

        # try load existing file
        self._load_if_exists()
        # refresh week and tasks
        self.refresh_week()
        self.load_tasks_for_selected_date()

    def _configure_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except:
            pass
        style.configure("TEntry", fieldbackground=PANEL, background=PANEL, foreground=TEXT, insertcolor=TEXT)
        style.configure("TCheckbutton", background=CARD)

    def _build_ui(self):
        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True)

        # Left sidebar (canvas pills)
        sidebar = tk.Frame(main, bg=BG, width=240)
        sidebar.pack(side="left", fill="y", padx=(12,6), pady=12)

        nav = tk.Frame(sidebar, bg=BG)
        nav.pack(fill="x", pady=(4,10))
        CanvasButton(nav, "◀", width=48, height=28, bg_fill="#07302a", bg_hover="#05221f", command=self.prev_week).pack(side="left")
        CanvasButton(nav, "▶", width=48, height=28, bg_fill="#07302a", bg_hover="#05221f", command=self.next_week).pack(side="right")

        # day pill canvases
        self.day_pills = []
        for i in range(7):
            c = tk.Canvas(sidebar, height=56, bg=BG, highlightthickness=0)
            c.pack(fill="x", pady=6, ipadx=6)
            c.bind("<Button-1>", lambda e, idx=i: self.on_day_click(idx))
            c.bind("<Enter>", lambda e, cv=c: cv.configure(cursor="hand2"))
            self.day_pills.append(c)

        tk.Button(sidebar, text="Save All", bg=BG, fg=TEXT, bd=0, command=self.save_all).pack(fill="x", pady=(10,3))
        tk.Button(sidebar, text="Load File", bg=BG, fg=TEXT, bd=0, command=self.load_from_dialog).pack(fill="x")

        # Workspace (main)
        workspace = tk.Frame(main, bg=BG)
        workspace.pack(side="left", fill="both", expand=True, padx=(6,12), pady=12)

        header = tk.Frame(workspace, bg=BG)
        header.pack(fill="x")
        self.date_label = tk.Label(header, text=self.selected_date.strftime("%A, %d %B %Y"), font=(FONT_FAMILY, 16, "bold"), bg=BG, fg=TEXT)
        self.date_label.pack(side="left", anchor="w")
        underline = tk.Frame(workspace, bg="#05221c", height=4)
        underline.pack(fill="x", pady=(6,14))
        tk.Frame(underline, bg=TEAL, height=4, width=160).place(x=0, y=0)

        # input row
        input_row = tk.Frame(workspace, bg=BG)
        input_row.pack(fill="x", pady=(0,10))
        self.entry = ttk.Entry(input_row, font=(FONT_FAMILY, 12))
        self.entry.pack(side="left", fill="x", expand=True, padx=(0,12), ipady=8)
        self.entry.bind("<Return>", lambda e: self.add_task())

        self.icon_var = tk.StringVar(value=ICONS[0])
        icon_menu = ttk.OptionMenu(input_row, self.icon_var, ICONS[0], *ICONS)
        icon_menu.pack(side="left", padx=(0,8))

        add_btn = CanvasButton(input_row, "Add Task", width=110, height=36, bg_fill=TEAL, bg_hover="#149c86", command=self.add_task)
        add_btn.pack(side="left")

        self.search_var = tk.StringVar()
        sbox = ttk.Entry(input_row, textvariable=self.search_var, width=22)
        sbox.pack(side="right", padx=(8,0), ipady=6)
        sbox.insert(0, "Search...")
        sbox.bind("<FocusIn>", lambda e: sbox.delete(0,"end") if sbox.get().startswith("Search") else None)
        self.search_var.trace_add("write", lambda *a: self.filter_tasks())

        # tasks area (scrollable)
        self.canvas_scroll = Scrollable(workspace)
        self.canvas_scroll.pack(fill="both", expand=True)

        # bottom
        bottom = tk.Frame(workspace, bg=BG)
        bottom.pack(fill="x", pady=(8,0))
        tk.Button(bottom, text="Delete Checked", bg=BG, fg=TEXT, bd=0, command=self.delete_checked).pack(side="left", padx=8)
        tk.Button(bottom, text="Delete All", bg=BG, fg=TEXT, bd=0, command=self.delete_all).pack(side="left", padx=8)
        tk.Button(bottom, text="Edit Selected", bg=BG, fg=TEXT, bd=0, command=self.edit_selected).pack(side="right", padx=8)

    # ---------------- sidebar rendering ----------------
    def refresh_week(self):
        ws = week_start(self.selected_date)
        self.week_start = ws
        for i in range(7):
            d = ws + datetime.timedelta(days=i)
            canvas = self.day_pills[i]
            canvas.delete("all")
            w = canvas.winfo_width() or 200
            h = 56
            # choose fill & fg
            if d == self.selected_date:
                fill = TEAL; fg = "#04221f"
            elif d == datetime.date.today():
                fill = "#0b1c17"; fg = TEXT
            else:
                fill = BG; fg = TEXT
            # draw pill (safe)
            draw_rounded_rect(canvas, 8, 6, w - 12, h - 8, r=12, fill=fill, outline="#072a23" if fill == TEAL else "")
            # day text
            canvas.create_text(24, h//2 - 6, anchor="w", text=d.strftime("%a"), fill=fg, font=(FONT_FAMILY, 10, "bold"))
            canvas.create_text(24, h//2 + 10, anchor="w", text=d.strftime("%d %b"), fill=fg, font=(FONT_FAMILY, 9))
            # event bindings
            canvas.bind("<Button-1>", lambda e, idx=i: self.on_day_click(idx))
            canvas.bind("<Enter>", lambda e, cv=canvas: cv.configure(cursor="hand2"))

    def on_day_click(self, idx):
        self.selected_date = self.week_start + datetime.timedelta(days=idx)
        self.date_label.configure(text=self.selected_date.strftime("%A, %d %B %Y"))
        self.refresh_week()
        self.load_tasks_for_selected_date()

    def prev_week(self):
        self.selected_date -= datetime.timedelta(days=7)
        self.refresh_week()
        self.load_tasks_for_selected_date()

    def next_week(self):
        self.selected_date += datetime.timedelta(days=7)
        self.refresh_week()
        self.load_tasks_for_selected_date()

    # ---------------- task CRUD & UI ----------------
    def add_task(self):
        text = self.entry.get().strip()
        if not text:
            messagebox.showwarning("Empty", "Please type a task.")
            return
        icon = self.icon_var.get()
        card = TaskCard(self.canvas_scroll.inner, self, text=text, icon=icon, done=False)
        self._store_card(card)
        self.entry.delete(0, "end")
        self.filter_tasks()

    def _store_card(self, card):
        key = iso_date(self.selected_date)
        if key not in self.tasks_by_date:
            self.tasks_by_date[key] = []
        self.tasks_by_date[key].append(card)

    def remove_task(self, card):
        key = iso_date(self.selected_date)
        if key in self.tasks_by_date and card in self.tasks_by_date[key]:
            self.tasks_by_date[key].remove(card)
        card._destroy()

    def load_tasks_for_selected_date(self):
        # clear UI area quickly
        for w in self.canvas_scroll.inner.winfo_children():
            w.destroy()
        key = iso_date(self.selected_date)
        items = self.tasks_by_date.get(key, [])
        converted = []
        for it in items:
            if isinstance(it, TaskCard):
                converted.append(it)
            else:
                nd = self._dict_to_card(self.canvas_scroll.inner, it)
                converted.append(nd)
        self.tasks_by_date[key] = converted
        # after UI created, filter to apply search
        self.filter_tasks()

    def _dict_to_card(self, parent, d):
        card = TaskCard(parent, self, text=d.get("text",""), icon=d.get("icon","📝"), done=d.get("done", False))
        for c in d.get("children", []):
            child = self._dict_to_card(card.child_container, c)
            card.children.append(child)
        return card

    # ---------------- filter ----------------
    def filter_tasks(self):
        q = self.search_var.get().strip().lower()
        key = iso_date(self.selected_date)
        nodes = self.tasks_by_date.get(key, [])
        for n in nodes:
            if isinstance(n, TaskCard):
                show = self._matches(n, q)
                if show:
                    n.canvas.pack(fill="x", pady=8, padx=6)
                else:
                    n.canvas.forget()

    def _matches(self, card, q):
        if not q or q.startswith("search"):
            return True
        if q in card.text.lower() or q in card.icon:
            return True
        for c in card.children:
            if self._matches(c, q):
                return True
        return False

    # ---------------- edit / delete helpers ----------------
    def delete_checked(self):
        key = iso_date(self.selected_date)
        nodes = list(self.tasks_by_date.get(key, []))
        removed = 0
        for n in nodes:
            if isinstance(n, TaskCard) and getattr(n, "done_var", None) and n.done_var.get():
                n._destroy()
                if n in self.tasks_by_date[key]:
                    self.tasks_by_date[key].remove(n)
                removed += 1
        messagebox.showinfo("Deleted", f"Deleted {removed} checked tasks.")

    def delete_all(self):
        if not messagebox.askyesno("Confirm", "Delete ALL tasks for this day?"):
            return
        key = iso_date(self.selected_date)
        for n in list(self.tasks_by_date.get(key, [])):
            if isinstance(n, TaskCard):
                n._destroy()
        self.tasks_by_date[key] = []
        self.filter_tasks()

    def edit_selected(self):
        key = iso_date(self.selected_date)
        flat = []
        for n in self.tasks_by_date.get(key, []):
            if isinstance(n, TaskCard):
                n.collect_all(flat)
        if not flat:
            messagebox.showinfo("None", "No tasks to edit.")
            return
        choices = "\n".join([f"{i+1}. {nd.text}" for i, nd in enumerate(flat)])
        idx = simpledialog.askinteger("Edit", "Choose task number:\n\n" + choices, minvalue=1, maxvalue=len(flat))
        if idx:
            flat[idx-1].edit()

    # ---------------- save/load ----------------
    def save_all(self):
        out = {}
        for k, nodes in self.tasks_by_date.items():
            arr = []
            for n in nodes:
                if isinstance(n, TaskCard):
                    arr.append(n.to_dict())
                else:
                    arr.append(n)
            out[k] = arr
        try:
            with open(self.data_file, "w", encoding="utf-8") as f:
                json.dump(out, f, indent=2, ensure_ascii=False)
            messagebox.showinfo("Saved", f"Saved to {self.data_file}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save: {e}")

    def _load_if_exists(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                self.tasks_by_date = raw
            except:
                self.tasks_by_date = {}

    def load_from_dialog(self):
        file = filedialog.askopenfilename(filetypes=[("JSON","*.json"),("All files","*.*")])
        if not file:
            return
        try:
            with open(file, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.tasks_by_date = raw
            self.data_file = file
            self.load_tasks_for_selected_date()
            messagebox.showinfo("Loaded", f"Loaded {os.path.basename(file)}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load: {e}")

# ---------------- Run ----------------
if __name__ == "__main__":
    root = tk.Tk()
    root.geometry("1100x760")
    app = ToDoApp(root)
    root.mainloop()
