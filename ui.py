import json
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk, filedialog
import jdatetime
import arabic_reshaper
from bidi.algorithm import get_display
import re
import os
import sys
import importlib

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None

import logic as L

try:
    import plyer
except ImportError:
    plyer = None

# ═════════════════════════ تنظیمات و تم ═════════════════════════
BG, CARD, DARK, BORDER = "#f4f6f9", "#ffffff", "#2c3e50", "#dde1e6"
MUTED, PRIMARY, GREEN, RED, ORANGE = "#7f8c8d", "#3498db", "#27ae60", "#c0392b", "#f39c12"
FONT = L.CONFIG.get("font_family", "Vazirmatn")

def font(size=10, bold=False):
    return (FONT, size, "bold" if bold else "normal")

STATUS_FA = {
    "Open": "جدید", "In Progress": "در حال انجام", "Testing": "در حال تست",
    "Ready for Re-test": "تست مجدد", "Resolved": "حل‌شده", "Re-Opened": "بازگشایی‌شده",
    "Rejected": "ردشده", "Closed": "بسته", "Cancelled": "لغوشده", "Draft": "چرک‌نویس",
}
FA_STATUS = {v: k for k, v in STATUS_FA.items()}
SEV_FA = {"Low": "کم", "Medium": "متوسط", "High": "زیاد", "Critical": "بحرانی"}
FA_SEV = {v: k for k, v in SEV_FA.items()}
TYPE_FA = dict(L.BUG_TYPES)
FA_TYPE = {v: k for k, v in TYPE_FA.items()}
TYPE_ICON = {"Bug": "🐞", "Feature": "🛠", "Suggestion": "💡"}
TYPE_PAGE = {"Bug": "bugs", "Feature": "features", "Suggestion": "suggestions"}
PAGE_TYPE = {v: k for k, v in TYPE_PAGE.items()}
TYPE_TITLE = {"Bug": "📋 لیست باگ‌ها", "Feature": "🛠 لیست توسعه‌ها", "Suggestion": "💡 لیست پیشنهادها"}

STATUS_STYLE = {
    "Open": ("#b92929", "#fce8e8"), "Re-Opened": ("#d35400", "#faece1"),
    "In Progress": ("#d68910", "#fdf6e3"), "Testing": ("#8e44ad", "#f5eff8"),
    "Ready for Re-test": ("#16a085", "#e4f6f4"), "Resolved": ("#27ae60", "#eaf6ef"),
    "Closed": ("#7f8c8d", "#f2f4f5"), "Rejected": ("#95a5a6", "#f8f9f9"),
    "Cancelled": ("#95a5a6", "#f8f9f9"), "Draft": ("#5d6d7e", "#f2f3f4"),
}
CLOSED = L.STATUS_GROUPS["done"] + L.STATUS_GROUPS["dropped"]

# ═════════════════════════ توابع کمکی ═════════════════════════
def fa(text):
    if not text: return ""
    try:
        text = str(text)
        if not re.search(r"[\u0600-\u06FF]", text): return text
        return get_display(arabic_reshaper.reshape(text))
    except: return str(text)

def to_jalali(dt):
    if not dt: return "———————"
    try: return jdatetime.datetime.fromgregorian(datetime=dt).strftime("%Y/%m/%d %H:%M")
    except: return "———————"

def to_jalali_date(dt):
    if not dt: return "———————"
    try: return jdatetime.datetime.fromgregorian(datetime=dt).strftime("%Y/%m/%d")
    except: return "———————"

def safe(parent, fn, *a, **k):
    try: return True, fn(*a, **k)
    except L.AppError as e:
        messagebox.showerror("خطا", str(e), parent=parent)
        return False, None

def age_text(dt):
    if not dt: return "———————"
    days = (datetime.now() - dt).days
    return "امروز" if days <= 0 else f"{days} روز پیش"

def assignable(users):
    return [u for u in users if u["role"] in (L.ROLE_DEV, L.ROLE_MANAGER)]

def _sel(cb, all_label):
    v = cb.get()
    return None if (not v or v == all_label or v == "همه") else v

# ═════════════════════════ کامپوننت‌های پایه ═════════════════════════
def lbl(parent, text, size=10, bold=False, fg=DARK, bg=CARD, **kw):
    return tk.Label(parent, text=text, font=font(size, bold), fg=fg, bg=bg,
                    anchor="e", justify="right", **kw)

def btn(parent, text, cmd, bg=PRIMARY, fg="white", size=10, **kw):
    padx, pady = kw.pop("padx", 14), kw.pop("pady", 6)
    return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, font=font(size, True),
                     relief="flat", bd=0, cursor="hand2", activebackground=bg,
                     activeforeground=fg, padx=padx, pady=pady, **kw)

def entry(parent, size=11, **kw):
    return tk.Entry(parent, justify="right", relief="solid", bd=1, font=font(size), **kw)

def combo(parent, values, state="readonly", **kw):
    return ttk.Combobox(parent, values=values, state=state, justify="right",
                        font=font(10), **kw)

def make_filter_combo(parent, all_label, values, width=12):
    cb = combo(parent, [all_label] + list(values), width=width)
    cb.set(all_label); cb.pack(side="right", padx=12)
    return cb, all_label

def make_tree(parent, cols, heads, widths, stretch):
    frame = tk.Frame(parent, bg=BG)
    tree = ttk.Treeview(frame, columns=cols, show="headings", selectmode="extended",
                        displaycolumns=tuple(reversed(cols)))
    for c in cols:
        tree.heading(c, text=heads[c], anchor="e")
        tree.column(c, width=widths[c], minwidth=42, anchor="e", stretch=True)
    vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    vsb.pack(side="left", fill="y"); hsb.pack(side="bottom", fill="x")
    tree.pack(side="right", fill="both", expand=True)
    return frame, tree

def install_clipboard_fix(root):
    codes = {67: "<<Copy>>", 86: "<<Paste>>", 88: "<<Cut>>", 65: "<<SelectAll>>"}
    def handler(e):
        ev = codes.get(e.keycode)
        if ev and e.keysym.lower() not in ("c", "v", "x", "a"):
            e.widget.event_generate(ev)
    root.bind_all("<Control-KeyPress>", handler)

# ═════════════════════════ RTL Text ═════════════════════════
class RTLText(tk.Text):
    def __init__(self, parent, **kw):
        kw.setdefault("wrap", "word"); kw.setdefault("font", font(11))
        super().__init__(parent, **kw)
        self.tag_configure("rtl", justify="right", rmargin=4)
        self._job = None
        for seq in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            self.bind(seq, self._schedule, add="+")

    def _schedule(self, e=None):
        if self._job is None: self._job = self.after_idle(self._apply)

    def _apply(self):
        self._job = None
        try: self.tag_add("rtl", "1.0", "end")
        except tk.TclError: pass

    def set_text(self, text):
        self.delete("1.0", "end"); self.insert("1.0", text or ""); self._apply()

    def get_text(self):
        return self.get("1.0", "end-1c").strip()

# ═════════════════════════ دیالوگ ویرایش متن ═════════════════════════
class TextEditorDialog(tk.Toplevel):
    def __init__(self, parent, title, initial_text, callback):
        super().__init__(parent)
        self.callback = callback
        self.title(title); self.geometry("600x400"); self.configure(bg=CARD)
        self.transient(parent); self.grab_set()
        lbl(self, "متن خود را وارد کنید:", 11, True).pack(fill="x", padx=15, pady=(15, 5))
        self.text = RTLText(self, relief="solid", bd=1)
        self.text.pack(fill="both", expand=True, padx=15, pady=5)
        self.text.insert("1.0", initial_text or "")
        self.text.tag_add("rtl", "1.0", "end")
        bar = tk.Frame(self, bg=CARD); bar.pack(fill="x", padx=15, pady=15)
        btn(bar, "ذخیره", self.on_save, bg=GREEN).pack(side="left")
        btn(bar, "انصراف", self.destroy, bg=MUTED).pack(side="right")

    def on_save(self):
        self.callback(self.text.get("1.0", "end-1c").strip()); self.destroy()

# ═════════════════════════ تقویم شمسی ═════════════════════════
class JalaliDatePicker(tk.Toplevel):
    def __init__(self, parent, callback, initial_date=None):
        super().__init__(parent)
        self.callback = callback
        self.title("انتخاب تاریخ"); self.geometry("320x380"); self.configure(bg=CARD)
        self.resizable(False, False); self.grab_set()
        j = jdatetime.date.fromgregorian(date=initial_date) if initial_date else jdatetime.date.today()
        self.year, self.month = j.year, j.month
        head = tk.Frame(self, bg=DARK, pady=10); head.pack(fill="x")
        btn(head, "◀", lambda: self.change_month(-1), bg=DARK, fg="white", size=12).pack(side="left", padx=10)
        self.lbl_month = tk.Label(head, text="", font=font(12, True), bg=DARK, fg="white")
        self.lbl_month.pack(side="left", expand=True)
        btn(head, "▶", lambda: self.change_month(1), bg=DARK, fg="white", size=12).pack(side="right", padx=10)
        self.days_frame = tk.Frame(self, bg=CARD, padx=10, pady=10)
        self.days_frame.pack(fill="both", expand=True)
        self.draw_calendar()

    def change_month(self, delta):
        self.month += delta
        if self.month > 12: self.month, self.year = 1, self.year + 1
        elif self.month < 1: self.month, self.year = 12, self.year - 1
        self.draw_calendar()

    def draw_calendar(self):
        for w in self.days_frame.winfo_children(): w.destroy()
        month_names = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
                       "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
        self.lbl_month.config(text=f"{month_names[self.month-1]} {self.year}")
        for i, d in enumerate(["ش", "ی", "د", "س", "چ", "پ", "ج"]):
            tk.Label(self.days_frame, text=d, font=font(10, True), bg=CARD, fg=MUTED
                     ).grid(row=0, column=i, padx=5, pady=5)
        first = jdatetime.date(self.year, self.month, 1)
        days = 31 if self.month <= 6 else 30
        if self.month == 12 and not jdatetime.date(self.year, 12, 1).isleap(): days = 29
        row, col = 1, first.weekday()
        for day in range(1, days + 1):
            tk.Button(self.days_frame, text=str(day), font=font(10), bg="white", fg=DARK,
                      relief="flat", cursor="hand2", width=4, pady=2,
                      command=lambda d=day: self.select_day(d)
                      ).grid(row=row, column=col, padx=2, pady=2)
            col += 1
            if col > 6: col, row = 0, row + 1

    def select_day(self, day):
        g = jdatetime.date(self.year, self.month, day).togregorian()
        self.callback(datetime(g.year, g.month, g.day, 0, 0, 0)); self.destroy()

# ═════════════════════════ برنامه اصلی ═════════════════════════
class App:
    def __init__(self, root):
        self.root = root
        root.title("QCPuya - سیستم مدیریت باگ")
        root.geometry("1700x760"); root.minsize(1000, 600); root.configure(bg=BG)
        root.option_add("*Font", font())
        install_clipboard_fix(root)
        self.user, self.timer, self.page, self.bug_page = None, None, None, None
        self.details = {}
        self._source_mtimes = self._get_source_mtimes()
        self._reload_job = None
        self._notification_job = None
        self.notification_button = None
        self.setup_style()
        self.show_login()
        self._schedule_live_reload()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._start_background_notifier()

    def on_close(self):
        if messagebox.askyesno("خروج", "آیا از بستن برنامه مطمئن هستید؟", parent=self.root):
            self.root.destroy()

    def _start_background_notifier(self):
        def check():
            if self.user and plyer:
                try:
                    unread = L.unread_notifications(self.user)
                    if unread > 0:
                        plyer.notification.notify(title="QCPuya", app_name="QCPuya",
                            message=f"{unread} اعلان خوانده‌نشده دارید", timeout=3)
                except Exception: pass
            self._notification_job = self.root.after(60000, check)
        check()

    def _get_source_mtimes(self):
        base = os.path.dirname(os.path.abspath(__file__))
        return {n: os.path.getmtime(os.path.join(base, n))
                for n in ("ui.py", "logic.py") if os.path.exists(os.path.join(base, n))}

    def _schedule_live_reload(self):
        try: self._reload_job = self.root.after(1200, self._check_live_reload)
        except tk.TclError: pass

    def _check_live_reload(self):
        try:
            current = self._get_source_mtimes()
            if current != self._source_mtimes:
                self._source_mtimes = current
                saved_user = self.user
                self.stop_timer()
                if self._notification_job:
                    try: self.root.after_cancel(self._notification_job)
                    except tk.TclError: pass
                importlib.reload(L)
                module = importlib.reload(sys.modules[__name__])
                rebuilt = module.App(self.root)
                if saved_user:
                    rebuilt.user = saved_user
                    rebuilt.build_shell()
                return
        except Exception as exc: print("Live UI rebuild failed:", exc)
        self._schedule_live_reload()

    def setup_style(self):
        s = ttk.Style(); s.theme_use("default")
        s.configure("Treeview", background="white", fieldbackground="white",
                    foreground="#333", rowheight=46, font=font(10), borderwidth=0)
        s.configure("Treeview.Heading", background=DARK, foreground="white",
                    font=font(10, True), padding=8)
        s.map("Treeview", background=[("selected", PRIMARY)], foreground=[("selected", "white")])
        s.configure("TNotebook.Tab", font=font(10, True), padding=(16, 8))

    def stop_timer(self):
        if self.timer:
            self.root.after_cancel(self.timer); self.timer = None

    def _cancel_notification_job(self):
        if self._notification_job:
            try: self.root.after_cancel(self._notification_job)
            except tk.TclError: pass
            self._notification_job = None

    # ── صفحه ورود ──
    def show_login(self):
        self.stop_timer(); self._cancel_notification_job()
        for w in self.root.winfo_children(): w.destroy()
        self.user = None
        box = tk.Frame(self.root, bg=CARD, padx=40, pady=35,
                       highlightbackground=BORDER, highlightthickness=1)
        box.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(box, text="QCPuya", font=font(26, True), bg=CARD, fg=DARK).pack()
        lbl(box, "سیستم مدیریت باگ", 11, fg=MUTED).pack(fill="x", pady=(0, 22))
        lbl(box, "نام کاربری").pack(fill="x")
        e_user = entry(box, width=28); e_user.pack(fill="x", ipady=5, pady=(2, 12))
        lbl(box, "رمز عبور").pack(fill="x")
        e_pass = entry(box, show="*"); e_pass.pack(fill="x", ipady=5, pady=(2, 0))
        remember_var = tk.BooleanVar()
        tk.Checkbutton(box, text="ذخیره نام کاربری و رمز", variable=remember_var,
                       bg=CARD, font=font(9)).pack(fill="x", pady=5)
        cred_file = "credentials.json"
        if os.path.exists(cred_file):
            try:
                creds = json.load(open(cred_file))
                e_user.insert(0, creds.get("username", ""))
                e_pass.insert(0, creds.get("password", ""))
                remember_var.set(True)
            except: pass

        def go():
            ok, u = safe(self.root, L.authenticate, e_user.get(), e_pass.get())
            if not ok: return
            if not u:
                messagebox.showerror("خطا", "نام کاربری یا رمز اشتباه است.", parent=self.root)
                return
            if remember_var.get():
                json.dump({"username": e_user.get(), "password": e_pass.get()}, open(cred_file, "w"))
            else:
                if os.path.exists(cred_file): os.remove(cred_file)
            self.user = u
            ok_schema, _ = safe(self.root, L.ensure_upgrade_schema)
            if not ok_schema: return
            self.build_shell()

        e_user.bind("<Return>", lambda e: e_pass.focus())
        e_pass.bind("<Return>", lambda e: go())
        btn(box, "ورود به سیستم", go, size=12, pady=9).pack(fill="x", pady=(22, 0))
        e_user.focus()

    # ── ساخت قاب اصلی ──
    def build_shell(self):
        for w in self.root.winfo_children(): w.destroy()
        side = tk.Frame(self.root, bg=DARK, width=220)
        self.side = side
        side.pack(side="right", fill="y"); side.pack_propagate(False)
        tk.Label(side, text="QCPuya", font=font(20, True), fg="white", bg=DARK).pack(pady=(28, 2))
        role = L.ROLES.get(self.user["role"], self.user["role"])
        tk.Label(side, text=f"{self.user['username']} • {role}", font=font(9),
                 fg="#bdc3c7", bg=DARK).pack(pady=(0, 26))
        self._refresh_notification_badge()
        self.nav = {}
        menus = [
            ("dash", "🏠 داشبورد", self.show_dashboard),
            ("board", "📋 بورد", self.show_board),
            ("bugs", "📋 لیست باگ‌ها", lambda: self.show_bugs(bug_type="Bug")),
            ("features", "🛠 لیست توسعه‌ها", lambda: self.show_bugs(bug_type="Feature")),
            ("suggestions", "💡 لیست پیشنهادها", lambda: self.show_bugs(bug_type="Suggestion")),
            ("drafts", "📝 چرک‌نویس‌ها", self.show_drafts),
            ("reports", "📊 گزارش‌گیری", self.show_reports),
            ("settings", "⚙ تنظیمات", self.show_settings),
        ]
        for key, text, cmd in menus:
            b = tk.Button(side, text=text, command=cmd, bg=DARK, fg="#ecf0f1",
                          relief="flat", bd=0, font=font(12), pady=9, padx=22,
                          anchor="e", cursor="hand2", activebackground="#34495e")
            b.pack(fill="x"); self.nav[key] = b
        tk.Button(side, text="🚪 خروج", command=self.show_login, bg=DARK, fg="#d64040",
                  relief="flat", bd=0, font=font(11), pady=10, padx=22,
                  anchor="e", cursor="hand2").pack(side="bottom", fill="x", pady=(0, 14))
        btn(side, "💬 چت", lambda: ChatWindow(self), bg="#8e44ad", size=11, pady=10
            ).pack(side="bottom", fill="x", padx=20, pady=5)
        if L.can_create_bug(self.user):
            btn(side, "➕ ثبت مورد جدید",
                lambda: self.open_bug_form(default_type=PAGE_TYPE.get(self.page, "Bug")),
                bg=GREEN, size=11, pady=10).pack(side="bottom", fill="x", padx=20, pady=(0, 10))
        self.main = tk.Frame(self.root, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)
        self.show_dashboard()

    def begin_page(self, name):
        self.stop_timer()
        for w in self.main.winfo_children(): w.destroy()
        self.page, self.bug_page = name, None
        for k, b in self.nav.items(): b.config(bg="#34495e" if k == name else DARK)

    def data_changed(self):
        if self.bug_page: self.bug_page.reload()
        elif self.page == "dash": self.refresh_dashboard(quiet=True)
        for bid, d in list(self.details.items()):
            if d.win.winfo_exists(): d.build()
            else: del self.details[bid]

    def open_detail(self, bug_id):
        d = self.details.get(bug_id)
        if d and d.win.winfo_exists():
            d.win.lift(); d.win.focus_force()
        else: self.details[bug_id] = BugDetail(self, bug_id)

    def open_bug_form(self, bug=None, default_type=None, as_draft=False):
        BugForm(self, bug, default_type, as_draft)

    def show_settings(self): SettingsWindow(self)
    def show_reports(self): self.begin_page("reports"); ReportsWindow(self)
    def show_bugs(self, quick="all", bug_type="Bug"):
        self.begin_page(TYPE_PAGE.get(bug_type, "bugs"))
        self.bug_page = BugList(self, quick, bug_type)
    def show_drafts(self): self.begin_page("drafts"); self.bug_page = DraftList(self)
    def show_board(self):
        self.begin_page("board"); self.bug_page = BoardView(self)

    def _refresh_notification_badge(self):
        try:
            unread = L.unread_notifications(self.user) if self.user else 0
            if unread and (not self.notification_button or not self.notification_button.winfo_exists()):
                self.notification_button = btn(self.side, "", self.show_notifications, bg="#8e44ad", size=9)
                self.notification_button.pack(fill="x", padx=12, pady=(0, 12))
            if self.notification_button and self.notification_button.winfo_exists():
                if unread: self.notification_button.config(text=f"🔔 اعلان‌های خوانده‌نشده ({unread})")
                else: self.notification_button.destroy(); self.notification_button = None
        except Exception: pass
        try:
            if self._notification_job: self.root.after_cancel(self._notification_job)
            self._notification_job = self.root.after(10000, self._refresh_notification_badge)
        except tk.TclError: pass

    def show_notifications(self):
        ok, rows = safe(self.root, L.list_notifications, self.user, True)
        if not ok: return
        self._refresh_notification_badge()
        win = tk.Toplevel(self.root)
        win.title("اعلان‌ها"); win.geometry("650x450"); win.configure(bg=BG)
        frame, tree = make_tree(win, ("when", "bug", "message"),
                                {"when": "زمان", "bug": "باگ", "message": "اعلان"},
                                {"when": 130, "bug": 220, "message": 250}, "message")
        frame.pack(fill="both", expand=True, padx=12, pady=12)
        for i, r in enumerate(rows):
            tree.insert("", "end", iid=str(i),
                        values=(to_jalali(r["created_at"]), r["title"], fa(r["message"])))
        tree.bind("<Double-1>", lambda e: (win.destroy(), self.open_detail(
            rows[int(tree.selection()[0])]["bug_id"])) if tree.selection() else None)

    # ── داشبورد ──
    def show_dashboard(self):
        self.begin_page("dash")
        lbl(self.main, f"👋 خوش آمدید، {self.user['username']} عزیز", 22, True, bg=BG
            ).pack(fill="x", padx=40, pady=(30, 16))
        self.cards = tk.Frame(self.main, bg=BG); self.cards.pack(fill="x", padx=40)
        lbl(self.main, "🕒 آخرین فعالیت‌ها", 15, True, bg=BG).pack(fill="x", padx=40, pady=(26, 8))
        frame, self.tl = make_tree(self.main, ("when", "who", "bug", "what"),
                                   {"when": "زمان", "who": "کاربر", "bug": "عنوان", "what": "تغییر"},
                                   {"when": 120, "who": 110, "bug": 280, "what": 420}, "what")
        frame.pack(fill="both", expand=True, padx=40, pady=(0, 24))
        self.tl_ids = {}
        self.tl.bind("<Double-1>", lambda e: self.open_detail(
            self.tl_ids[self.tl.selection()[0]]) if self.tl.selection() else None)
        self.refresh_dashboard()

    def refresh_dashboard(self, quiet=False):
        if self.page != "dash": return
        try: stats, rows = L.dashboard_stats(self.user), L.timeline(30, self.user)
        except L.AppError as e:
            if not quiet: messagebox.showerror("خطا", str(e), parent=self.root)
            stats = rows = None
        if stats is not None:
            for w in self.cards.winfo_children(): w.destroy()
            for title, key, color in (("باگ‌های جدید", "new", "#b92929"),
                                      ("در حال انجام", "active", "#d68910"),
                                      ("تست مجدد", "reopened", "#1087d6"),
                                      ("تمام‌شده", "done", GREEN),
                                      ("کل باگ‌ها", "total", DARK)):
                c = tk.Frame(self.cards, bg=CARD, padx=22, pady=18,
                             highlightbackground=BORDER, highlightthickness=1)
                c.pack(side="right", padx=8, fill="x", expand=True)
                lbl(c, title, 12, fg=MUTED).pack(fill="x")
                lbl(c, str(stats[key]), 28, True, fg=color).pack(fill="x")
            self.tl.delete(*self.tl.get_children()); self.tl_ids = {}
            for i, r in enumerate(rows):
                iid = str(i); self.tl_ids[iid] = r["bug_id"]
                self.tl.insert("", "end", iid=iid, values=(
                    to_jalali(r["changed_at"]), fa(r["username"]),
                    r["title"], fa(r["text"])))
        self.stop_timer()
        self.timer = self.root.after(10000, lambda: self.refresh_dashboard(quiet=True))


# ═════════════════════════ بورد کانبان ═════════════════════════
class BoardView:
    """بورد کانبان شبیه Jira. drag & drop بین ستون‌ها. باگ/توسعه/پیشنهاد با هم."""
    COLUMNS = ["Open", "In Progress", "Testing", "Ready for Re-test",
               "Resolved", "Re-Opened", "Rejected", "Closed", "Cancelled"]
    COL_WIDTH = 300  # عرض بیشتر برای خوانایی بهتر

    # رنگ‌های ملایم و چشم‌نواز
    HEADER_COLORS = {
        "Open": "#c9a4a4", "Re-Opened": "#d4b09a",
        "In Progress": "#d4c08a", "Testing": "#b9a4c4",
        "Ready for Re-test": "#8fb8b0", "Resolved": "#a4c4a8",
        "Closed": "#b0b8b8", "Rejected": "#c0c4c4", "Cancelled": "#c0c4c4",
    }
    BODY_COLORS = {
        "Open": "#faf4f4", "Re-Opened": "#faf6f0",
        "In Progress": "#faf8ee", "Testing": "#f7f2fa",
        "Ready for Re-test": "#eef7f5", "Resolved": "#f2f8f3",
        "Closed": "#f5f7f7", "Rejected": "#f8f9f9", "Cancelled": "#f8f9f9",
    }

    def __init__(self, app):
        self.app, self.user = app, app.user
        self.parent = app.main
        self._drag_bug = None
        self._ghost = None
        self._build()

    def _build(self):
        # ── نوار بالا (فیلترها) ──
        top = tk.Frame(self.parent, bg=BG)
        top.pack(fill="x", padx=20, pady=(18, 8))
        lbl(top, "📋 بورد کانبان", 20, True, bg=BG).pack(side="right")

        bar = tk.Frame(top, bg=BG); bar.pack(side="left")
        ok, softs = safe(self.parent, L.list_catalog, "software")
        self.cb_soft, self.soft_all = make_filter_combo(
            bar, "همه نرم‌افزارها", [s["name"] for s in (softs or [])], width=14)
        self.cb_soft.bind("<<ComboboxSelected>>", lambda e: self.reload())
        
        self.cb_type = combo(bar, ["همه انواع", "باگ", "توسعه", "پیشنهاد"], width=12)
        self.cb_type.set("همه انواع")
        self.cb_type.pack(side="left", padx=8)
        self.cb_type.bind("<<ComboboxSelected>>", lambda e: self.reload())
        
        lbl(bar, "برای جابه‌جایی کارت را بگیرید و روی ستون مقصد رها کنید.",
            9, fg=MUTED, bg=BG).pack(side="left", padx=8)

        # ── قاب اصلی اسکرول افقی ──
        wrap = tk.Frame(self.parent, bg=BG)
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        self.canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0)
        hsb = ttk.Scrollbar(wrap, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=hsb.set)
        hsb.pack(side="bottom", fill="x")
        self.canvas.pack(side="top", fill="both", expand=True)
        
        self.columns_frame = tk.Frame(self.canvas, bg=BG)
        self._win_id = self.canvas.create_window((0, 0), window=self.columns_frame, anchor="nw")
        
        self.canvas.bind("<Configure>", self._on_canvas_config)
        self.columns_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        # ── ساخت ستون‌ها ──
        self.columns = {}
        for status in self.COLUMNS:
            self._create_column(status)

        self.reload()

    def _on_canvas_config(self, event):
        # هم‌ارتفاع کردن فریم ستون‌ها با Canvas
        self.canvas.itemconfigure(self._win_id, height=event.height)

    def _create_column(self, status):
        head_color = self.HEADER_COLORS.get(status, MUTED)
        body_color = self.BODY_COLORS.get(status, "#f4f4f4")

        col = tk.Frame(self.columns_frame, bg=body_color, width=self.COL_WIDTH,
                       highlightbackground=head_color, highlightthickness=1)
        col.pack(side="right", fill="y", padx=4, pady=2)
        col.pack_propagate(False) # جلوگیری از تغییر عرض

        # هدر
        head = tk.Frame(col, bg=head_color, padx=8, pady=6)
        head.pack(fill="x")
        lbl(head, STATUS_FA.get(status, status), 10, True, "white", head_color).pack(side="right")
        count_lbl = lbl(head, "0", 10, True, "white", head_color)
        count_lbl.pack(side="left")

        # بدنه (بدون Canvas تو در تو، فقط یک Frame که اسکرول نمی‌خورد)
        body = tk.Frame(col, bg=body_color)
        body.pack(fill="both", expand=True, pady=4)

        self.columns[status] = {"body": body, "count": count_lbl, "col": col, "status": status}

        # رها کردن موس روی هر جای ستون (هدر، بدنه، حتی خود فریم)
        for w in (col, head, body):
            w.bind("<ButtonRelease-1>", lambda e, s=status: self._on_drop(s))

    def _sel_soft(self):
        v = self.cb_soft.get()
        return None if (not v or v == self.soft_all or v == "همه") else v

    def _sel_type(self):
        mapping = {"باگ": "Bug", "توسعه": "Feature", "پیشنهاد": "Suggestion"}
        return mapping.get(self.cb_type.get())

    def reload(self):
        soft = self._sel_soft()
        btype = self._sel_type()
        bugs = []
        
        try:
            kwargs = {"software": soft}
            if btype: kwargs["bug_type"] = btype
            
            if hasattr(L, "board_data"):
                result = L.board_data(self.user, **kwargs)
                for status in self.COLUMNS:
                    bugs.extend(result.get(status, []))
            else:
                bugs = L.list_bugs(self.user, limit=2000, **kwargs)
        except L.AppError as e:
            messagebox.showerror("خطا در بورد", str(e), parent=self.parent); return
        except Exception as e:
            messagebox.showerror("خطای غیرمنتظره", f"{type(e).__name__}: {e}", parent=self.parent); return

        grouped = {s: [] for s in self.COLUMNS}
        for b in bugs:
            if b["status"] in grouped:
                grouped[b["status"]].append(b)

        for status, info in self.columns.items():
            body = info["body"]
            for w in body.winfo_children():
                w.destroy()
                
            items = grouped.get(status, [])
            info["count"].config(text=str(len(items)))
            
            # ساخت کارت‌ها
            for b in items:
                self._make_card(body, b)

    def _make_card(self, parent, bug):
        btype = bug.get("bug_type", "Bug")
        icon = TYPE_ICON.get(btype, "🐞")
        
        # رنگ حاشیه بر اساس نوع
        type_border = {"Bug": "#c0392b", "Feature": "#2874a6",
                       "Suggestion": "#b7950b"}.get(btype, BORDER)

        card = tk.Frame(parent, bg="white", padx=10, pady=8,
                        highlightbackground=type_border, highlightthickness=2,
                        cursor="hand2")
        card.pack(fill="x", pady=4, padx=6)

        # ردیف بالا: آیکون + شماره + اهمیت
        top = tk.Frame(card, bg="white"); top.pack(fill="x")
        lbl(top, f"{icon} #{bug['id']}", 9, fg=MUTED, bg="white").pack(side="right")
        
        sev = bug.get("severity", "Medium")
        sev_color = {"Critical": "#a51c1c", "High": "#d35400",
                     "Medium": "#b7950b", "Low": "#7f8c8d"}.get(sev, MUTED)
        lbl(top, sev, 8, True, fg=sev_color, bg="white").pack(side="left")

        # عنوان
        lbl(card, bug["title"], 11, True, bg="white",
            wraplength=self.COL_WIDTH - 40, justify="right", anchor="e"
            ).pack(fill="x", pady=(6, 6))

        # اطلاعات پایین
        meta = tk.Frame(card, bg="white"); meta.pack(fill="x")
        if bug.get("assignee"):
            lbl(meta, f"👤 {bug['assignee']}", 8, fg="#2874a6", bg="white").pack(side="right")
        if bug.get("software"):
            lbl(meta, f"📦 {bug['software']}", 8, fg=MUTED, bg="white").pack(side="left")

        # رویدادهای Drag & Drop
        for w in (card, top, meta, *card.winfo_children()):
            w.bind("<ButtonPress-1>", lambda e, b=bug: self._start_drag(e, b))
            w.bind("<B1-Motion>", self._on_drag)
            w.bind("<ButtonRelease-1>", self._end_drag)
            
        card.bind("<Double-1>", lambda e, bid=bug["id"]: self.app.open_detail(bid))

    # ── مکانیزم Drag & Drop (شبح) ──
    def _start_drag(self, event, bug):
        self._drag_bug = bug
        # ساخت یک پنجره کوچک شبح که با موس حرکت می‌کند
        self._ghost = tk.Toplevel(self.app.root)
        self._ghost.overrideredirect(True) # بدون تیتر و حاشیه پنجره
        self._ghost.attributes("-alpha", 0.8) # کمی شفاف
        
        lbl_ghost = tk.Label(self._ghost, text=f"  {bug['title']}  ", 
                             bg="#e0e0e0", font=font(10, True), relief="solid", bd=1)
        lbl_ghost.pack()
        
        # قرار دادن شبح زیر موس
        x = self.app.root.winfo_pointerx() + 10
        y = self.app.root.winfo_pointery() + 10
        self._ghost.geometry(f"+{x}+{y}")

    def _on_drag(self, event):
        if self._ghost:
            x = self.app.root.winfo_pointerx() + 10
            y = self.app.root.winfo_pointery() + 10
            self._ghost.geometry(f"+{x}+{y}")

    def _end_drag(self, event):
        if self._ghost:
            self._ghost.destroy()
            self._ghost = None
            
        if not self._drag_bug:
            return
            
        # پیدا کردن ویجتی که موس روی آن رها شده است
        widget = event.widget
        target_status = None
        
        # پیمایش به بالا در درخت ویجت‌ها تا رسیدن به یک ستون
        while widget is not None:
            for status, info in self.columns.items():
                if widget == info["col"]:
                    target_status = status
                    break
            if target_status: break
            widget = widget.master
            
        if target_status and self._drag_bug["status"] != target_status:
            try:
                L.change_status(self.user, self._drag_bug["id"], target_status)
                self.reload()
            except L.AppError as e:
                messagebox.showerror("خطا", str(e), parent=self.parent)
            except Exception as e:
                messagebox.showerror("خطا", f"{type(e).__name__}: {e}", parent=self.parent)
                
        self._drag_bug = None

    def _on_drop(self, new_status):
        pass # دیگر نیازی نیست چون _end_drag همه کار را می‌کند


# ═════════════════════════ چت روم ═════════════════════════
class ChatWindow:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("گفتگوها | QCPuya")
        self.win.geometry("1120x720"); self.win.minsize(820, 560)
        self.win.configure(bg="#e9eef5")
        self.win.grid_rowconfigure(0, weight=1); self.win.grid_columnconfigure(0, weight=1)
        self.current_group_id = None; self.groups = []
        self._last_signature = None; self._refresh_job = None
        shell = tk.Frame(self.win, bg="#e9eef5")
        shell.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        shell.grid_rowconfigure(0, weight=1)
        shell.grid_columnconfigure(0, weight=1); shell.grid_columnconfigure(1, weight=0)
        # Sidebar
        sidebar = tk.Frame(shell, bg="#172638", width=280)
        sidebar.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(2, weight=1); sidebar.grid_columnconfigure(0, weight=1)
        tk.Label(sidebar, text="گفتگوها", font=font(17, True), fg="white", bg="#172638",
                 anchor="e").grid(row=0, column=0, sticky="ew", padx=18, pady=(18, 3))
        tk.Label(sidebar, text=self.app.user["username"], font=font(9), fg="#a9b8c8",
                 bg="#172638", anchor="e").grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
        list_container = tk.Frame(sidebar, bg="#203449")
        list_container.grid(row=2, column=0, sticky="nsew", padx=10, pady=4)
        list_container.grid_rowconfigure(0, weight=1); list_container.grid_columnconfigure(0, weight=1)
        self.list_canvas = tk.Canvas(list_container, bg="#203449", highlightthickness=0)
        list_scroll = ttk.Scrollbar(list_container, orient="vertical", command=self.list_canvas.yview)
        self.list_canvas.configure(yscrollcommand=list_scroll.set)
        list_scroll.pack(side="left", fill="y"); self.list_canvas.pack(side="right", fill="both", expand=True)
        self.groups_frame = tk.Frame(self.list_canvas, bg="#203449")
        self.groups_window = self.list_canvas.create_window((0, 0), window=self.groups_frame, anchor="nw")
        self.groups_frame.bind("<Configure>", lambda e: self.list_canvas.configure(scrollregion=self.list_canvas.bbox("all")))
        self.list_canvas.bind("<Configure>", lambda e: self.list_canvas.itemconfigure(self.groups_window, width=e.width))
        actions = tk.Frame(sidebar, bg="#172638")
        actions.grid(row=3, column=0, sticky="ew", padx=10, pady=12)
        actions.grid_columnconfigure((0, 1), weight=1)
        btn(actions, "＋ گروه", self.create_group, bg="#247b68", size=9, pady=8).grid(row=0, column=0, sticky="ew", padx=3)
        btn(actions, "＋ خصوصی", self.create_private, bg="#3b6d9a", size=9, pady=8).grid(row=0, column=1, sticky="ew", padx=3)
        # Content
        content = tk.Frame(shell, bg="#e9eef5")
        content.grid(row=0, column=0, sticky="nsew")
        content.grid_rowconfigure(1, weight=1); content.grid_columnconfigure(0, weight=1)
        header = tk.Frame(content, bg="white", padx=18, pady=14, highlightbackground="#dce4ed", highlightthickness=1)
        header.grid(row=0, column=0, sticky="ew"); header.grid_columnconfigure(0, weight=1)
        self.chat_title = tk.Label(header, text="یک گفتگو انتخاب کنید", font=font(14, True), bg="white", fg="#1c2b3a", anchor="e")
        self.chat_title.grid(row=0, column=0, sticky="ew")
        self.chat_subtitle = tk.Label(header, text="پیام‌های تیمی و خصوصی", font=font(9), bg="white", fg="#8391a0", anchor="e")
        self.chat_subtitle.grid(row=1, column=0, sticky="ew", pady=(3, 0))
        header_btns = tk.Frame(header, bg="white")
        header_btns.grid(row=0, column=1, rowspan=2, padx=(12, 0))
        self.mute_btn = btn(header_btns, "بی‌صدا", self.toggle_mute, bg="#738397", size=9, pady=6)
        self.mute_btn.pack(side="left", padx=3)
        btn(header_btns, "حذف", self.delete_group, bg="#c0392b", size=9, pady=6).pack(side="left", padx=3)
        messages_wrap = tk.Frame(content, bg="#e9eef5")
        messages_wrap.grid(row=1, column=0, sticky="nsew", padx=12, pady=10)
        messages_wrap.grid_rowconfigure(0, weight=1); messages_wrap.grid_columnconfigure(0, weight=1)
        self.chat_canvas = tk.Canvas(messages_wrap, bg="#e9eef5", highlightthickness=0)
        scroll = ttk.Scrollbar(messages_wrap, orient="vertical", command=self.chat_canvas.yview)
        self.chat_canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y"); self.chat_canvas.pack(side="right", fill="both", expand=True)
        self.messages_frame = tk.Frame(self.chat_canvas, bg="#e9eef5")
        self.messages_window = self.chat_canvas.create_window((0, 0), window=self.messages_frame, anchor="nw")
        self.messages_frame.bind("<Configure>", lambda e: self.chat_canvas.configure(scrollregion=self.chat_canvas.bbox("all")))
        self.chat_canvas.bind("<Configure>", lambda e: self.chat_canvas.itemconfigure(self.messages_window, width=e.width))
        composer = tk.Frame(content, bg="white", padx=12, pady=12, highlightbackground="#dce4ed", highlightthickness=1)
        composer.grid(row=2, column=0, sticky="ew"); composer.grid_columnconfigure(0, weight=1)
        self.msg_entry = tk.Entry(composer, font=font(11), justify="right", relief="flat",
                                   bg="#f2f5f8", fg="#1c2b3a", insertbackground="#1c2b3a")
        self.msg_entry.grid(row=0, column=0, sticky="ew", ipady=10, padx=(0, 10))
        self.msg_entry.bind("<Return>", lambda e: self.send_message())
        btn(composer, "ارسال پیام", self.send_message, bg="#287bb3", size=10, pady=9).grid(row=0, column=1)
        self.win.after(100, self.refresh_groups)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.auto_refresh()

    def close(self):
        if self._refresh_job:
            try: self.win.after_cancel(self._refresh_job)
            except tk.TclError: pass
        self.win.destroy()

    def auto_refresh(self):
        if not self.win.winfo_exists(): return
        if self.current_group_id: self.refresh_messages()
        self._refresh_job = self.win.after(3000, self.auto_refresh)

    def refresh_groups(self, select_group_id=None):
        try:
            ok, groups = safe(self.win, L.list_chat_groups, self.app.user)
            if not ok: return
            self.groups = groups or []
            for w in self.groups_frame.winfo_children(): w.destroy()
            selected = None
            for g in self.groups:
                name = g['name']
                if g.get("is_private"):
                    ok_p, partner = safe(self.win, L.get_private_chat_partner, g["id"], self.app.user["id"])
                    if ok_p and partner: name = f"{partner}چت با "
                icon = "👤" if g.get("is_private") else "👥"
                mute = " 🔇" if g.get("is_muted") else ""
                frame = tk.Frame(self.groups_frame, bg="#203449", cursor="hand2")
                frame.pack(fill="x", pady=2, padx=2)
                inner = tk.Frame(frame, bg="#203449"); inner.pack(side="right", fill="y", padx=10)
                label = tk.Label(inner, text=f"{icon}  {name}{mute}", font=font(10),
                                 bg="#203449", fg="#f3f6fa", anchor="e", justify="right")
                label.pack(side="right", ipady=8)
                self._bind_group_row(frame, inner, label, g)
                if g["id"] == (select_group_id or self.current_group_id):
                    selected = (frame, inner, label, g)
            if selected:
                frame, inner, label, g = selected
                for w in (frame, inner, label): w.config(bg="#3478a8")
                self.update_header(g); self.refresh_messages(force=True)
        except Exception as e: print("Error in refresh_groups:", e)

    def _bind_group_row(self, frame, inner, label, group):
        def enter(e):
            for w in (frame, inner, label): w.config(bg="#2a4057")
        def leave(e):
            color = "#3478a8" if self.current_group_id == group["id"] else "#203449"
            for w in (frame, inner, label): w.config(bg=color)
        def click(e):
            self.current_group_id = group["id"]; self._last_signature = None
            for w in self.groups_frame.winfo_children():
                for child in w.winfo_children():
                    for sub in child.winfo_children():
                        if isinstance(sub, tk.Label): sub.config(bg="#203449")
                    child.config(bg="#203449")
                w.config(bg="#203449")
            for w in (frame, inner, label): w.config(bg="#3478a8")
            self.update_header(group); self.refresh_messages(force=True)
        for w in (frame, inner, label):
            w.bind("<Enter>", enter); w.bind("<Leave>", leave); w.bind("<Button-1>", click)

    def update_header(self, group):
        if group.get("is_private"):
            ok, partner = safe(self.win, L.get_private_chat_partner, group["id"], self.app.user["id"])
            title = f"گفتگوی خصوصی با {partner}" if ok and partner else "گفتگوی خصوصی"
            subtitle = "پیام مستقیم"
        else:
            title, subtitle = group["name"], "گفتگوی گروهی"
        self.chat_title.config(text=title); self.chat_subtitle.config(text=subtitle)
        self.update_mute_button()

    def update_mute_button(self):
        g = next((g for g in self.groups if g["id"] == self.current_group_id), None)
        if g: self.mute_btn.config(text="فعال‌کردن صدا" if g.get("is_muted") else "بی‌صدا",
                                   bg="#23866e" if g.get("is_muted") else "#738397")

    def toggle_mute(self):
        if not self.current_group_id: return
        ok, _ = safe(self.win, L.toggle_mute, self.app.user, self.current_group_id)
        if ok: self.refresh_groups(self.current_group_id)

    def refresh_messages(self, force=False):
        if not self.current_group_id: return
        ok, messages = safe(self.win, L.get_chat_messages, self.current_group_id, self.app.user)
        if not ok: return
        messages = messages or []
        signature = tuple((m["id"], m["text"], m["sender_id"]) for m in messages)
        if not force and signature == self._last_signature: return
        self._last_signature = signature
        for c in self.messages_frame.winfo_children(): c.destroy()
        if not messages:
            tk.Label(self.messages_frame, text="هنوز پیامی در این گفتگو نیست. اولین پیام را بفرستید.",
                     font=font(10), bg="#e9eef5", fg="#8493a2", pady=35).pack(fill="x"); return
        for m in messages:
            mine = m["sender_id"] == self.app.user["id"]
            row = tk.Frame(self.messages_frame, bg="#e9eef5"); row.pack(fill="x", padx=10, pady=5)
            bg = "#d8f2e5" if mine else "white"
            bubble = tk.Frame(row, bg=bg, padx=12, pady=8, highlightbackground="#d5e0e8", highlightthickness=1)
            bubble.pack(side="right" if mine else "left", padx=(70, 0) if mine else (0, 70))
            if not mine:
                tk.Label(bubble, text=m["sender"], font=font(9, True), bg=bg, fg="#287bb3", anchor="e").pack(fill="x")
            tk.Label(bubble, text=m["text"], font=font(11), bg=bg, fg="#203040",
                     justify="right", anchor="e", wraplength=520).pack(fill="x", pady=(2, 3))
            tk.Label(bubble, text=to_jalali(m["sent_at"]), font=font(8), bg=bg, fg="#80909c", anchor="e").pack(fill="x")
            if mine:
                bubble.bind("<Button-3>", lambda e, mid=m["id"], old=m["text"]: self.edit_message(mid, old))
        self.chat_canvas.update_idletasks(); self.chat_canvas.yview_moveto(1.0)

    def edit_message(self, msg_id, old_text):
        dlg = tk.Toplevel(self.win); dlg.title("ویرایش پیام"); dlg.geometry("400x220")
        dlg.configure(bg=CARD); dlg.grab_set()
        lbl(dlg, "متن جدید:", 10, True).pack(pady=(15, 5), padx=15, anchor="e")
        e = RTLText(dlg, height=5, relief="solid", bd=1); e.set_text(old_text); e.pack(padx=15, fill="x")
        def save():
            t = e.get("1.0", "end-1c").strip()
            if not t or t == old_text: dlg.destroy(); return
            ok, _ = safe(dlg, L.edit_chat_message, self.app.user, msg_id, t)
            if ok: dlg.destroy(); self.refresh_messages(force=True)
        btn(dlg, "ذخیره", save, bg=GREEN, size=10).pack(pady=10)

    def send_message(self):
        if not self.current_group_id:
            messagebox.showinfo("گفتگو", "ابتدا یک گفتگو انتخاب کنید.", parent=self.win); return
        text = self.msg_entry.get().strip()
        if not text: return
        ok, _ = safe(self.win, L.send_chat_message, self.app.user, self.current_group_id, text)
        if ok:
            self.msg_entry.delete(0, "end"); self.refresh_messages(force=True)

    def delete_group(self):
        if not self.current_group_id: return
        if not messagebox.askyesno("حذف", "آیا از حذف کامل این گفتگو برای همه مطمئن هستید؟", parent=self.win): return
        ok, _ = safe(self.win, L.delete_chat_group, self.app.user, self.current_group_id)
        if ok: self.current_group_id = None; self.refresh_groups()

    def create_group(self):
        dlg = tk.Toplevel(self.win); dlg.title("گروه جدید"); dlg.geometry("420x480")
        dlg.configure(bg="white"); dlg.transient(self.win); dlg.grab_set()
        lbl(dlg, "نام گروه", 10, True).pack(fill="x", padx=20, pady=(18, 4))
        e_name = entry(dlg); e_name.pack(fill="x", padx=20, ipady=6)
        lbl(dlg, "اعضای گروه", 10, True).pack(fill="x", padx=20, pady=(14, 4))
        _, users = safe(dlg, L.list_users, True)
        users = [u for u in (users or []) if u["id"] != self.app.user["id"]]
        lb = tk.Listbox(dlg, selectmode="extended", font=font(10), relief="solid", bd=1)
        lb.pack(fill="both", expand=True, padx=20, pady=5)
        for u in users: lb.insert("end", f"{u['username']}  ·  {L.ROLES.get(u['role'], u['role'])}")
        def save():
            name = e_name.get().strip()
            if not name:
                messagebox.showwarning("نام گروه", "نام گروه را وارد کنید.", parent=dlg); return
            selected = [users[i]["id"] for i in lb.curselection()]
            ok, gid = safe(dlg, L.create_chat_group, self.app.user, name, selected)
            if ok: dlg.destroy(); self.refresh_groups(gid)
        btn(dlg, "ایجاد گروه", save, bg="#23866e").pack(pady=14)

    def create_private(self):
        dlg = tk.Toplevel(self.win); dlg.title("گفتگوی خصوصی جدید"); dlg.geometry("400x440")
        dlg.configure(bg="white"); dlg.transient(self.win); dlg.grab_set()
        lbl(dlg, "مخاطب را انتخاب کنید", 10, True).pack(fill="x", padx=20, pady=(18, 6))
        _, users = safe(dlg, L.list_users, True)
        users = [u for u in (users or []) if u["id"] != self.app.user["id"]]
        lb = tk.Listbox(dlg, selectmode="single", font=font(10), relief="solid", bd=1)
        lb.pack(fill="both", expand=True, padx=20, pady=5)
        for u in users: lb.insert("end", f"{u['username']}  ·  {L.ROLES.get(u['role'], u['role'])}")
        def save():
            sel = lb.curselection()
            if not sel: return
            target = users[sel[0]]
            ok, result = safe(dlg, L.create_private_chat, self.app.user, target["id"])
            if ok: dlg.destroy(); self.refresh_groups(result[0])
        btn(dlg, "شروع گفتگو", save, bg="#287bb3").pack(pady=14)


# ═════════════════════════ تنظیمات ═════════════════════════
class SettingsWindow:
    def __init__(self, app):
        self.app = app
        win = self.win = tk.Toplevel(app.root)
        win.title("⚙ تنظیمات سیستم"); win.geometry("700x820")
        win.configure(bg=BG); win.grab_set()
        nb = ttk.Notebook(win); nb.pack(fill="both", expand=True, padx=15, pady=15)
        self._build_connection_tab(nb)
        self._build_categories_tab(nb)
        self._build_users_tab(nb)
        if app.user["role"] == L.ROLE_MANAGER: self._build_access_tab(nb)

    def _build_connection_tab(self, nb):
        f = tk.Frame(nb, bg=BG, padx=10, pady=10); nb.add(f, text="اتصال و نرم‌افزارها")
        db_card = tk.Frame(f, bg=CARD, padx=15, pady=15,
                           highlightbackground=BORDER, highlightthickness=1)
        db_card.pack(fill="x", pady=(0, 15))
        lbl(db_card, "اطلاعات اتصال به دیتابیس", 12, True, bg=CARD
            ).grid(row=0, column=0, columnspan=2, sticky="e", pady=(0, 10))
        self.db_entries = {}
        for i, (txt, key) in enumerate([("سرور:", "server"), ("دیتابیس:", "database"),
                                        ("کاربر:", "user"), ("پسورد:", "password")], start=1):
            lbl(db_card, txt, 10, fg=MUTED, bg=CARD).grid(row=i, column=0, sticky="e", padx=(0, 10), pady=4)
            e = entry(db_card, 10); e.insert(0, L.CONFIG.get(key, ""))
            if key == "password": e.config(show="*")
            e.grid(row=i, column=1, sticky="ew", ipady=2, pady=4)
            self.db_entries[key] = e
        db_card.grid_columnconfigure(1, weight=1)
        def save_db():
            L.update_db_config(*(self.db_entries[k].get() for k in ("server", "database", "user", "password")))
            ok, _ = safe(self.win, L.test_connection)
            if ok: messagebox.showinfo("موفقیت", "تنظیمات ذخیره و اتصال تست شد.", parent=self.win)
        btn(db_card, "ذخیره و تست اتصال", save_db, bg=GREEN, size=9, pady=4
            ).grid(row=5, column=0, columnspan=2, pady=(10, 0))
        # Softwares
        soft_card = tk.Frame(f, bg=CARD, padx=15, pady=15,
                             highlightbackground=BORDER, highlightthickness=1)
        soft_card.pack(fill="both", expand=True)
        lbl(soft_card, "لیست نرم‌افزارها", 12, True, bg=CARD).pack(fill="x", pady=(0, 5))
        frame, self.soft_tree = make_tree(soft_card, ("id", "name"),
                                          {"id": "کد", "name": "نام نرم‌افزار"},
                                          {"id": 50, "name": 300}, "name")
        self.soft_tree.config(height=5); frame.pack(fill="both", expand=True, pady=5)
        bar = tk.Frame(soft_card, bg=CARD); bar.pack(fill="x", pady=(10, 0))
        e_new = entry(bar, 10); e_new.pack(side="right", fill="x", expand=True, ipady=3, padx=(0, 10))
        def refresh():
            self.soft_tree.delete(*self.soft_tree.get_children())
            ok, items = safe(self.win, L.list_catalog, "software", False)
            if ok:
                for it in items: self.soft_tree.insert("", "end", values=(it["id"], it["name"]))
        def add():
            if not e_new.get().strip(): return
            ok, _ = safe(self.win, L.save_catalog_item, self.app.user, "software", e_new.get())
            if ok: e_new.delete(0, "end"); refresh()
        def edit():
            sel = self.soft_tree.selection()
            if not sel: return
            old = self.soft_tree.item(sel[0], "values")
            w = tk.Toplevel(self.win); w.title("ویرایش"); w.geometry("300x130"); w.configure(bg=CARD)
            lbl(w, "نام جدید:", 10, bg=CARD).pack(pady=(10, 2))
            e = entry(w); e.insert(0, old[1]); e.pack(pady=5, padx=20, fill="x")
            def save():
                ok, _ = safe(w, L.update_software, self.app.user, int(old[0]), e.get())
                if ok: w.destroy(); refresh()
            btn(w, "ذخیره", save, bg=GREEN).pack(pady=8)
        def delete():
            sel = self.soft_tree.selection()
            if not sel: return
            old = self.soft_tree.item(sel[0], "values")
            if messagebox.askyesno("تأیید", f"حذف نرم‌افزار «{old[1]}»؟", parent=self.win):
                ok, _ = safe(self.win, L.delete_software, self.app.user, int(old[0]))
                if ok: refresh()
        btn(bar, "افزودن", add, bg=PRIMARY, size=9, padx=10).pack(side="left", padx=(0, 5))
        btn(bar, "ویرایش", edit, bg=DARK, size=9, padx=10).pack(side="left", padx=(0, 5))
        btn(bar, "حذف", delete, bg=RED, size=9, padx=10).pack(side="left")
        refresh()

    def _build_categories_tab(self, nb):
        f = tk.Frame(nb, bg=BG, padx=10, pady=10); nb.add(f, text="بخش‌های نرم‌افزار")
        card = tk.Frame(f, bg=CARD, padx=15, pady=15, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True)
        lbl(card, "بخش‌های اصلی هر نرم‌افزار", 12, True, bg=CARD).pack(fill="x", pady=(0, 6))
        lbl(card, "این بخش‌ها هنگام ثبت باگ برای همان نرم‌افزار قابل انتخاب هستند.", 9, fg=MUTED, bg=CARD
            ).pack(fill="x", pady=(0, 8))
        top = tk.Frame(card, bg=CARD); top.pack(fill="x", pady=(0, 6))
        lbl(top, "نرم‌افزار:", 10, True, bg=CARD).pack(side="right", padx=(0, 6))
        self.cat_soft_cb = combo(top, [], width=28); self.cat_soft_cb.pack(side="right")
        self.cat_soft_ids = {}
        frame, self.cat_tree = make_tree(card, ("id", "name"), {"id": "کد", "name": "نام بخش"},
                                         {"id": 50, "name": 300}, "name")
        self.cat_tree.config(height=8); frame.pack(fill="both", expand=True, pady=5)
        btns = tk.Frame(card, bg=CARD); btns.pack(fill="x", pady=(10, 0))
        e_new = entry(btns, 10); e_new.pack(side="right", fill="x", expand=True, ipady=3, padx=(0, 10))
        def cur_soft():
            return self.cat_soft_ids.get(self.cat_soft_cb.get())
        def refresh_softs(keep=True):
            ok, items = safe(self.win, L.list_catalog, "software", False)
            if not ok: return
            self.cat_soft_ids = {i["name"]: i["id"] for i in items}
            old = self.cat_soft_cb.get()
            self.cat_soft_cb.config(values=list(self.cat_soft_ids))
            if not (keep and old in self.cat_soft_ids):
                self.cat_soft_cb.set(next(iter(self.cat_soft_ids), ""))
            refresh_cats()
        def refresh_cats():
            self.cat_tree.delete(*self.cat_tree.get_children())
            sid = cur_soft()
            if sid is None: return
            ok, items = safe(self.win, L.list_category_items, sid)
            if ok:
                for it in items: self.cat_tree.insert("", "end", values=(it["id"], it["name"]))
        def add():
            sid = cur_soft()
            if sid is None or not e_new.get().strip(): return
            ok, _ = safe(self.win, L.save_category, self.app.user, sid, e_new.get())
            if ok: e_new.delete(0, "end"); refresh_cats()
        def edit():
            sel = self.cat_tree.selection()
            if not sel: return
            old = self.cat_tree.item(sel[0], "values")
            w = tk.Toplevel(self.win); w.title("ویرایش بخش"); w.geometry("300x130"); w.configure(bg=CARD)
            lbl(w, "نام جدید:", 10, bg=CARD).pack(pady=(10, 2))
            e = entry(w); e.insert(0, old[1]); e.pack(pady=5, padx=20, fill="x")
            def save():
                ok, _ = safe(w, L.save_category, self.app.user, cur_soft(), e.get(), int(old[0]))
                if ok: w.destroy(); refresh_cats()
            btn(w, "ذخیره", save, bg=GREEN).pack(pady=8)
        def delete():
            sel = self.cat_tree.selection()
            if not sel: return
            old = self.cat_tree.item(sel[0], "values")
            if messagebox.askyesno("تأیید", f"حذف بخش «{old[1]}»؟", parent=self.win):
                ok, _ = safe(self.win, L.delete_category, self.app.user, int(old[0]))
                if ok: refresh_cats()
        btn(btns, "افزودن", add, bg=PRIMARY, size=9, padx=10).pack(side="left", padx=(0, 5))
        btn(btns, "ویرایش", edit, bg=DARK, size=9, padx=10).pack(side="left", padx=(0, 5))
        btn(btns, "حذف", delete, bg=RED, size=9, padx=10).pack(side="left")
        self.cat_soft_cb.bind("<<ComboboxSelected>>", lambda e: refresh_cats())
        nb.bind("<<NotebookTabChanged>>", lambda e: refresh_softs() if nb.select() == str(f) else None)
        refresh_softs(keep=False)

    def _build_users_tab(self, nb):
        f = tk.Frame(nb, bg=BG, padx=10, pady=10); nb.add(f, text="کاربران")
        card = tk.Frame(f, bg=CARD, padx=15, pady=15, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True)
        lbl(card, "لیست کاربران", 12, True, bg=CARD).pack(fill="x", pady=(0, 5))
        frame, self.user_tree = make_tree(card, ("id", "username", "role", "active"),
                                          {"id": "کد", "username": "نام کاربری", "role": "نقش", "active": "فعال"},
                                          {"id": 50, "username": 150, "role": 150, "active": 80}, "username")
        frame.pack(fill="both", expand=True, pady=5)
        bar = tk.Frame(card, bg=CARD); bar.pack(fill="x", pady=(10, 0))
        def refresh():
            self.user_tree.delete(*self.user_tree.get_children())
            ok, users = safe(self.win, L.list_users)
            if ok:
                for u in users:
                    self.user_tree.insert("", "end", values=(
                        u["id"], u["username"], L.ROLES.get(u["role"], u["role"]),
                        "✓" if u["active"] else "✗"))
        def add():
            w = tk.Toplevel(self.win); w.title("ایجاد کاربر"); w.geometry("320x260"); w.configure(bg=CARD)
            lbl(w, "نام کاربری:", 10, bg=CARD).pack(pady=(10, 2))
            e_u = entry(w); e_u.pack(pady=2, padx=20, fill="x")
            lbl(w, "رمز:", 10, bg=CARD).pack(pady=(8, 2))
            e_p = entry(w, show="*"); e_p.pack(pady=2, padx=20, fill="x")
            lbl(w, "نقش:", 10, bg=CARD).pack(pady=(8, 2))
            c_r = combo(w, list(L.ROLES.values())); c_r.pack(pady=2, padx=20, fill="x")
            def save():
                role = [k for k, v in L.ROLES.items() if v == c_r.get()][0]
                ok, _ = safe(w, L.create_user, self.app.user, e_u.get(), e_p.get(), role)
                if ok: w.destroy(); refresh()
            btn(w, "ذخیره", save, bg=GREEN).pack(pady=15)
        def edit():
            sel = self.user_tree.selection()
            if not sel: return
            old = self.user_tree.item(sel[0], "values")
            w = tk.Toplevel(self.win); w.title("ویرایش کاربر"); w.geometry("320x260"); w.configure(bg=CARD)
            lbl(w, "نام کاربری:", 10, bg=CARD).pack(pady=(10, 2))
            e_u = entry(w); e_u.insert(0, old[1]); e_u.pack(pady=2, padx=20, fill="x")
            lbl(w, "رمز جدید (خالی=بدون تغییر):", 10, bg=CARD).pack(pady=(8, 2))
            e_p = entry(w, show="*"); e_p.pack(pady=2, padx=20, fill="x")
            lbl(w, "نقش:", 10, bg=CARD).pack(pady=(8, 2))
            c_r = combo(w, list(L.ROLES.values())); c_r.set(old[2]); c_r.pack(pady=2, padx=20, fill="x")
            def save():
                role = [k for k, v in L.ROLES.items() if v == c_r.get()][0]
                ok, _ = safe(w, L.update_user, self.app.user, int(old[0]), e_u.get(), role, e_p.get() or None)
                if ok: w.destroy(); refresh()
            btn(w, "ذخیره", save, bg=GREEN).pack(pady=15)
        def delete():
            sel = self.user_tree.selection()
            if not sel: return
            old = self.user_tree.item(sel[0], "values")
            if messagebox.askyesno("تأیید", f"حذف کاربر «{old[1]}»؟", parent=self.win):
                ok, _ = safe(self.win, L.delete_user, self.app.user, int(old[0]))
                if ok: refresh()
        btn(bar, "افزودن", add, bg=PRIMARY, size=9, padx=10).pack(side="left", padx=(0, 5))
        btn(bar, "ویرایش", edit, bg=DARK, size=9, padx=10).pack(side="left", padx=(0, 5))
        btn(bar, "حذف", delete, bg=RED, size=9, padx=10).pack(side="left")
        refresh()

    def _build_access_tab(self, nb):
        f = tk.Frame(nb, bg=BG, padx=10, pady=10); nb.add(f, text="دسترسی‌ها")
        card = tk.Frame(f, bg=CARD, padx=20, pady=20, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True)
        lbl(card, "محدودیت مشاهده باگ‌ها", 14, True, bg=CARD).pack(fill="x", pady=(0, 15))
        _, settings = safe(self.win, L.get_app_settings)
        settings = settings or {}
        v_t = tk.BooleanVar(value=settings.get("testers_only_related_bugs", True))
        v_d = tk.BooleanVar(value=settings.get("developers_only_related_bugs",
                              not settings.get("developers_can_view_all_bugs", False)))
        v_c = tk.BooleanVar(value=settings.get("developers_can_create_bugs", False))
        for txt, var in (("تسترها فقط باگ‌های مرتبط با خود را ببینند", v_t),
                         ("توسعه‌دهندگان فقط باگ‌های تخصیص‌یافته را ببینند", v_d),
                         ("توسعه‌دهندگان اجازه ثبت باگ داشته باشند", v_c)):
            tk.Checkbutton(card, text=txt, variable=var, bg=CARD, font=font(10),
                           anchor="e").pack(fill="x", pady=6)
        lbl(card, "مدیر به تمام باگ‌ها دسترسی دارد.", 9, fg=MUTED, bg=CARD).pack(fill="x", pady=(10, 0))
        def save():
            ok, _ = safe(self.win, L.save_app_settings, self.app.user, v_t.get(), v_d.get(), v_c.get())
            if ok: messagebox.showinfo("ذخیره شد", "تنظیمات دسترسی ذخیره شد.", parent=self.win)
        btn(card, "ذخیره دسترسی‌ها", save, bg=GREEN).pack(anchor="e", pady=15)


# ═════════════════════════ لیست باگ‌ها ═════════════════════════
class BugList:
    COLS = ("id", "title", "software", "category", "desc", "severity",
            "status", "assignee", "creator", "team", "age", "last")
    HEADS = {"id": "کد", "software": "نرم‌افزار", "category": "بخش", "title": "عنوان",
             "desc": "توضیحات", "severity": "اهمیت", "status": "وضعیت", "assignee": "مسئول",
             "creator": "ثبت‌کننده", "team": "تیم", "age": "سن باگ", "last": "آخرین تغییر"}
    WIDTHS = {"id": 45, "software": 100, "category": 90, "title": 120, "desc": 300,
              "severity": 40, "status": 60, "assignee": 70, "creator": 50, "team": 50,
              "age": 50, "last": 50}
    QUICK = (("all", "همه"), ("mine", "باگ‌های من"), ("new", "جدید"), ("unassigned", "بدون مسئول"),
             ("Open", "باز"), ("In Progress", "در حال انجام"), ("Testing", "در حال تست"),
             ("Ready for Re-test", "تست مجدد"), ("Resolved", "حل‌شده"),
             ("Re-Opened", "بازگشایی‌شده"), ("Rejected", "ردشده"),
             ("Closed", "بسته"), ("Cancelled", "لغوشده"))

    def __init__(self, app, quick="all", bug_type="Bug"):
        self.app, self.user = app, app.user
        self.bug_type = bug_type; parent = app.main
        self.quick = tk.StringVar(value=quick)
        self._after, self._rev = None, {}
        self.start_date = self.end_date = None
        top = tk.Frame(parent, bg=BG); top.pack(fill="x", padx=28, pady=(22, 8))
        lbl(top, TYPE_TITLE.get(bug_type, "📋 لیست"), 20, True, bg=BG).pack(side="right")
        bar = tk.Frame(top, bg=BG); bar.pack(side="left")
        options = list(self.QUICK)
        self.quick_labels = {text: key for key, text in options}
        self.quick_combo = combo(bar, [t for _, t in options], width=17)
        self.quick_combo.set(dict(options).get(quick, "همه"))
        self.quick_combo.pack(side="left", padx=4)
        self.quick_combo.bind("<<ComboboxSelected>>",
            lambda e: (self.quick.set(self.quick_labels.get(self.quick_combo.get(), "all")), self.reload()))
        lbl(bar, "نمایش سریع:", 9, fg=MUTED, bg=BG).pack(side="left", padx=4)
        fb = tk.Frame(parent, bg=CARD, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        fb.pack(fill="x", padx=28, pady=4)
        r1 = tk.Frame(fb, bg=CARD); r1.pack(fill="x", pady=2)
        lbl(r1, ":جستجو", 10, True).pack(side="right", padx=4)
        self.ent = entry(r1, 10); self.ent.pack(side="right", fill="x", expand=True, padx=4, ipady=3)
        self.ent.bind("<KeyRelease>", self.on_key)
        r2 = tk.Frame(fb, bg=CARD); r2.pack(fill="x", pady=(16, 2))
        _, users = safe(parent, L.list_users, True)
        _, softs = safe(parent, L.list_catalog, "software")
        _, teams = safe(parent, L.list_catalog, "team")
        self.cb_soft, self.soft_all = make_filter_combo(r2, "همه نرم‌افزارها", [s["name"] for s in (softs or [])], 12)
        self.cb_cat, self.cat_all = make_filter_combo(r2, "همه بخش‌ها", safe(parent, L.list_categories)[1] or [], 12)
        self.cb_sev, self.sev_all = make_filter_combo(r2, "همه اهمیت‌ها", [SEV_FA[s] for s in L.SEVERITIES], 12)
        self.cb_stat, self.stat_all = make_filter_combo(r2, "همه وضعیت‌ها", [STATUS_FA[s] for s in L.STATUSES], 12)
        self.cb_assignee, self.asg_all = make_filter_combo(r2, "همه مسئول‌ها", [u["username"] for u in assignable(users or [])], 12)
        self.cb_creator, self.crt_all = make_filter_combo(r2, "همه ثبت‌کننده‌ها", [u["username"] for u in (users or [])], 14)
        self.cb_team, self.team_all = make_filter_combo(r2, "همه تیم‌ها", [t["name"] for t in (teams or [])], 10)
        self.btn_start = btn(r2, "انتخاب", lambda: self.pick_date("start"), bg="#95a5a6", size=8, pady=2)
        lbl(r2, ":از تاریخ", 9).pack(side="right", padx=(8, 2)); self.btn_start.pack(side="right", padx=2)
        self.lbl_start = lbl(r2, "———————", 9, fg=MUTED); self.lbl_start.pack(side="right", padx=2)
        self.btn_end = btn(r2, "انتخاب", lambda: self.pick_date("end"), bg="#95a5a6", size=8, pady=2)
        lbl(r2, ":تا تاریخ", 9).pack(side="right", padx=(8, 2)); self.btn_end.pack(side="right", padx=2)
        self.lbl_end = lbl(r2, "———————", 9, fg=MUTED); self.lbl_end.pack(side="right", padx=2)
        btn(r2, "پاک‌کردن فیلترها", self.clear_filters, bg="#7f8c8d", size=8, pady=3).pack(side="left", padx=4)
        for cb in (self.cb_cat, self.cb_team, self.cb_stat, self.cb_sev, self.cb_creator, self.cb_assignee):
            cb.bind("<<ComboboxSelected>>", lambda e: self.reload())
        self.cb_soft.bind("<<ComboboxSelected>>", lambda e: self.on_soft_change())
        frame, self.tree = make_tree(parent, self.COLS, self.HEADS, self.WIDTHS, "title")
        frame.pack(fill="both", expand=True, padx=28, pady=(8, 20))
        def fit_columns(event=None):
            available = max(420, frame.winfo_width() - 22)
            total = sum(self.WIDTHS.values()); scale = available / total
            for col in self.COLS:
                self.tree.column(col, width=max(48, int(self.WIDTHS[col] * scale)), minwidth=48, stretch=True)
        frame.bind("<Configure>", fit_columns)
        for c in self.COLS: self.tree.heading(c, command=lambda c=c: self.sort_by(c))
        self.setup_tags()
        self.tree.bind("<Double-1>", lambda e: self.open_selected())
        self.tree.bind("<Return>", lambda e: self.open_selected())
        self.reload()

    def on_soft_change(self):
        soft = _sel(self.cb_soft, self.soft_all)
        ok, cats = safe(self.tree, L.list_categories, soft)
        self.cb_cat.config(values=[self.cat_all] + (cats or [])); self.cb_cat.set(self.cat_all)
        self.reload()

    def clear_filters(self):
        self.ent.delete(0, "end")
        for cb, all_label in ((self.cb_soft, self.soft_all), (self.cb_cat, self.cat_all),
                              (self.cb_team, self.team_all), (self.cb_stat, self.stat_all),
                              (self.cb_sev, self.sev_all), (self.cb_creator, self.crt_all),
                              (self.cb_assignee, self.asg_all)):
            cb.set(all_label)
        self.start_date = self.end_date = None
        self.lbl_start.config(text="—"); self.lbl_end.config(text="—")
        self.quick.set("all"); self.quick_combo.set("همه")
        self.cb_cat.config(values=[self.cat_all] + (safe(self.tree, L.list_categories)[1] or []))
        self.cb_cat.set(self.cat_all); self.reload()

    def pick_date(self, which):
        def set_date(dt):
            if dt:
                if which == "start":
                    dt = dt.replace(hour=0, minute=0, second=0, microsecond=0)
                    self.start_date = dt; self.lbl_start.config(text=to_jalali_date(dt))
                else:
                    dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
                    self.end_date = dt; self.lbl_end.config(text=to_jalali_date(dt))
            else:
                if which == "start": self.start_date = None; self.lbl_start.config(text="—")
                else: self.end_date = None; self.lbl_end.config(text="—")
            self.reload()
        JalaliDatePicker(self.app.root, set_date)

    def setup_tags(self):
        for status, (_, pale) in STATUS_STYLE.items():
            self.tree.tag_configure("st_" + status, background=pale, foreground=DARK)
        self.tree.tag_configure("noassign", foreground="#a51c1c")
        self.tree.tag_configure("crit", foreground="#a51c1c")

    def on_key(self, e):
        if self._after: self.tree.after_cancel(self._after)
        self._after = self.tree.after(300, self.reload)

    def _user_id_by_name(self, name, users):
        if name == "همه": return None
        for u in users:
            if u["username"] == name: return u["id"]
        return None

    def reload(self):
        _, all_users = safe(self.tree, L.list_users, False)
        users = all_users or []
        ok, bugs = safe(self.tree, L.list_bugs, self.user,
                        search=self.ent.get().strip(),
                        software=_sel(self.cb_soft, self.soft_all),
                        category=_sel(self.cb_cat, self.cat_all),
                        bug_type=self.bug_type,
                        team=_sel(self.cb_team, self.team_all),
                        status=FA_STATUS.get(_sel(self.cb_stat, self.stat_all)),
                        severity=FA_SEV.get(_sel(self.cb_sev, self.sev_all)),
                        assignee_id=self._user_id_by_name(self.cb_assignee.get(), users),
                        creator_id=self._user_id_by_name(self.cb_creator.get(), users),
                        start_date=self.start_date, end_date=self.end_date,
                        quick=self.quick.get())
        if not ok: return
        self.tree.delete(*self.tree.get_children())
        for b in bugs:
            st = b["status"]
            tags = ["st_" + st]
            if not b["assignee"] and st not in CLOSED: tags.append("noassign")
            if b["severity"] == "Critical" and st not in CLOSED: tags.append("crit")
            desc = (b.get("description") or "")[:80] + "..." if b.get("description") else "—"
            id_disp = ("✱\u200e  " if st in L.STATUS_GROUPS["new"] else "") + str(b["id"])
            self.tree.insert("", "end", iid=str(b["id"]), tags=tags, values=(
                id_disp, fa(b["title"]), fa(b["software"] or "—"),
                fa(b.get("category") or "—"), fa(desc),
                SEV_FA.get(b["severity"], b["severity"]),
                STATUS_FA.get(st, st),
                fa(b["assignee"] or "بدون مسئول"), fa(b["creator"]),
                fa(b["team"] or "—"), age_text(b["created_at"]),
                to_jalali_date(b.get("last_change") or b["created_at"])))

    def sort_by(self, col):
        rev = self._rev.get(col, False)
        items = [(self.tree.set(k, col), k) for k in self.tree.get_children("")]
        try: items.sort(key=lambda t: int(t[0]), reverse=rev)
        except ValueError: items.sort(reverse=rev)
        for i, (_, k) in enumerate(items): self.tree.move(k, "", i)
        self._rev[col] = not rev

    def open_selected(self):
        sel = self.tree.selection()
        if sel: self.app.open_detail(int(sel[0]))


# ═════════════════════════ جزئیات باگ ═════════════════════════
class BugDetail:
    def __init__(self, app, bug_id):
        self.app, self.user, self.bug_id, self.tab = app, app.user, bug_id, 0
        self.win = tk.Toplevel(app.root)
        self.win.geometry("900x800"); self.win.configure(bg=BG)
        safe(self.win, L.record_bug_view, self.user, self.bug_id)
        self.build()

    def build(self):
        try: self.tab = self.nb.index(self.nb.select())
        except (AttributeError, tk.TclError): pass
        ok, bug = safe(self.win, L.get_bug, self.bug_id, self.user)
        if not ok: self.win.destroy(); return
        for w in self.win.winfo_children(): w.destroy()
        self.bug = bug
        self.win.title(f"{TYPE_FA.get(bug['bug_type'], 'باگ')} #{bug['id']} - {bug['title']}")
        self.win.grid_rowconfigure(1, weight=1); self.win.grid_columnconfigure(0, weight=1)
        strong, _ = STATUS_STYLE.get(bug["status"], (MUTED, "#eee"))
        head = tk.Frame(self.win, bg=strong, padx=14, pady=16)
        head.grid(row=0, column=0, sticky="ew")
        lbl(head, f"{TYPE_ICON.get(bug['bug_type'], '🐞')} {bug['title']}", 17, True, "white",
            strong, wraplength=850).pack(fill="x")
        lbl(head, f"{TYPE_FA.get(bug['bug_type'], 'باگ')} #{bug['id']}   •   "
                   f"{STATUS_FA.get(bug['status'], bug['status'])}   •   "
                   f"اهمیت: {SEV_FA.get(bug['severity'], bug['severity'])}",
            10, fg="white", bg=strong).pack(fill="x", pady=(4, 0))
        body = tk.Frame(self.win, bg=BG)
        body.grid(row=1, column=0, sticky="nsew", padx=16, pady=14)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1); body.grid_columnconfigure(1, weight=0)
        side = tk.Frame(body, bg=CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        side.grid(row=0, column=1, sticky="nse", padx=(10, 0))
        self.build_side(side)
        main = tk.Frame(body, bg=BG)
        main.grid(row=0, column=0, sticky="nsew")
        main.grid_rowconfigure(0, weight=1); main.grid_columnconfigure(0, weight=1)
        self.nb = ttk.Notebook(main); self.nb.grid(row=0, column=0, sticky="nsew")
        self.build_desc(); self.build_comments(); self.build_history()
        self.build_workflow(); self.build_attachments()
        self.nb.select(min(self.tab, 4))

    def build_side(self, side):
        b = self.bug
        if b.get("is_draft"):
            lbl(side, "📝 چرک‌نویس — هنوز به لیست اصلی ارسال نشده", 10, True,
                fg=ORANGE, wraplength=250).pack(fill="x", pady=(0, 6))
            if self.user["role"] == L.ROLE_MANAGER or b["creator_id"] == self.user["id"]:
                btn(side, "✅ امضا و ارسال", self.sign_draft, bg=GREEN, size=10, pady=5
                    ).pack(fill="x", pady=(0, 6))
        else:
            self.build_workflow_controls(side)
        self.build_side_info(side)

    def sign_draft(self):
        t = TYPE_FA.get(self.bug["bug_type"], "باگ")
        if not messagebox.askyesno("امضا و ارسال",
                                   f"این چرک‌نویس امضا و به لیست «{t}» ارسال شود؟",
                                   parent=self.win): return
        ok, _ = safe(self.win, L.sign_draft, self.user, self.bug_id)
        if ok: self.app.data_changed()

    def build_workflow_controls(self, side):
        b = self.bug
        lbl(side, "تغییر وضعیت", 9, fg=MUTED).pack(fill="x")
        allowed = L.allowed_statuses(self.user, b)
        if allowed:
            cb = combo(side, [STATUS_FA[s] for s in allowed])
            cb.set(STATUS_FA.get(b["status"], "")); cb.pack(fill="x", pady=(2, 4))
            def apply():
                if cb.get():
                    ok, _ = safe(self.win, L.change_status, self.user, self.bug_id, FA_STATUS[cb.get()])
                    if ok: self.app.data_changed()
            btn(side, "ثبت وضعیت", apply, bg=GREEN, size=9, pady=3).pack(fill="x")
        lbl(side, "مسئول", 9, fg=MUTED).pack(fill="x", pady=(8, 0))
        if L.can_assign(self.user):
            ok, users = safe(self.win, L.list_users, True)
            people = {u["username"]: u["id"] for u in assignable(users or [])}
            names = ["— بدون مسئول —"] + list(people)
            cb2 = combo(side, names); cb2.set(b["assignee"] or names[0]); cb2.pack(fill="x", pady=(2, 4))
            def do_assign():
                ok, _ = safe(self.win, L.assign_bug, self.user, self.bug_id, people.get(cb2.get()))
                if ok: self.app.data_changed()
            btn(side, "تخصیص", do_assign, size=9, pady=3).pack(fill="x")
        else:
            lbl(side, b["assignee"] or "بدون مسئول", 11, True,
                fg="#d35400" if not b["assignee"] else DARK).pack(fill="x")

    def build_side_info(self, side):
        b = self.bug
        tk.Frame(side, height=1, bg=BORDER).pack(fill="x", pady=8)
        grid = tk.Frame(side, bg=CARD); grid.pack(fill="x")
        grid.grid_columnconfigure(0, weight=1); grid.grid_columnconfigure(1, weight=1)
        ok_att, atts = safe(self.win, L.list_attachments, self.bug_id, self.user)
        att_count = len(atts) if ok_att else 0
        fields = [("نوع", fa(TYPE_FA.get(b["bug_type"], "باگ"))),
                  ("نرم‌افزار", fa(b["software"])),
                  ("بخش (دسته‌بندی)", fa(b.get("category"))),
                  ("تیم", fa(b["team"])), ("ثبت‌کننده", fa(b["creator"])),
                  ("پیوست‌ها", f"{att_count} فایل" if att_count else "ندارد"),
                  ("تاریخ ثبت", to_jalali(b["created_at"])),
                  ("آخرین تغییر", to_jalali(b["last_change"])),
                  ("مسیر ماژول", fa(b["path"]))]
        for i, (title, value) in enumerate(fields):
            r, c = divmod(i, 2)
            cell = tk.Frame(grid, bg=CARD); cell.grid(row=r, column=c, sticky="ew", padx=3, pady=3)
            lbl(cell, title, 8, fg=MUTED).pack(fill="x")
            lbl(cell, str(value or "—"), 10, True, wraplength=230).pack(fill="x")
        action = tk.Frame(side, bg=CARD); action.pack(side="bottom", fill="x", pady=(8, 0))
        if L.can_edit_bug(self.user, b):
            btn(action, "✏  ویرایش ", lambda: self.app.open_bug_form(b), bg=DARK, size=9, pady=4
                ).pack(fill="x", pady=(0, 3))
        if self.user["role"] in (L.ROLE_TESTER, L.ROLE_MANAGER) or (b.get("is_draft") and b["creator_id"] == self.user["id"]):
            btn(action, "🗑  حذف ", self.delete_bug, bg=RED, size=9, pady=4).pack(fill="x")

    def delete_bug(self):
        if not messagebox.askyesno("تأیید حذف", "آیا از حذف این باگ مطمئن هستید؟", parent=self.win): return
        ok, _ = safe(self.win, L.delete_bug, self.user, self.bug_id)
        if ok:
            messagebox.showinfo("موفقیت", "باگ حذف شد.", parent=self.win)
            self.win.destroy(); self.app.data_changed()

    def build_desc(self):
        f = tk.Frame(self.nb, bg=CARD, padx=12, pady=15); self.nb.add(f, text="📝 توضیحات")
        canvas = tk.Canvas(f, bg=CARD, highlightthickness=0)
        sb = ttk.Scrollbar(f, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); canvas.pack(side="left", fill="both", expand=True)
        label = tk.Label(canvas, text=self.bug["description"] or "—", font=font(11),
                         bg=CARD, fg=DARK, justify="right", anchor="e", wraplength=500)
        lw = canvas.create_window((0, 0), window=label, anchor="nw", width=canvas.winfo_width())
        def on_config(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfig(lw, width=event.width)
        canvas.bind("<Configure>", on_config)

    def build_comments(self):
        f = tk.Frame(self.nb, bg=CARD, padx=12, pady=12); self.nb.add(f, text="💬 کامنت‌ها")
        f.grid_rowconfigure(0, weight=1); f.grid_columnconfigure(0, weight=1)
        canvas = tk.Canvas(f, bg=CARD, highlightthickness=0)
        sb = ttk.Scrollbar(f, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky="ns"); canvas.grid(row=0, column=0, sticky="nsew")
        self.comments_frame = tk.Frame(canvas, bg=CARD)
        self.comments_window = canvas.create_window((0, 0), window=self.comments_frame, anchor="nw")
        def on_config(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfig(self.comments_window, width=event.width)
        canvas.bind("<Configure>", on_config)
        self.comments_frame.bind("<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.comments_canvas = canvas
        bar = tk.Frame(f, bg=CARD)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        bar.grid_columnconfigure(0, weight=1); bar.grid_columnconfigure(1, weight=0)
        e = entry(bar, 10); e.grid(row=0, column=0, sticky="ew", ipady=6, padx=(8, 0))
        def send():
            ok, _ = safe(self.win, L.add_comment, self.user, self.bug_id, e.get())
            if ok: e.delete(0, "end"); self.load_comments()
        e.bind("<Return>", lambda _e: send())
        btn(bar, "ارسال", send, size=9, pady=5).grid(row=0, column=1, sticky="e", padx=(8, 0))
        self.load_comments()

    def load_comments(self):
        ok, rows = safe(self.win, L.list_comments, self.bug_id, self.user)
        if not ok: return
        for w in self.comments_frame.winfo_children(): w.destroy()
        if not rows:
            lbl(self.comments_frame, "هنوز کامنتی ثبت نشده است.", 10, fg=MUTED).pack(fill="x", pady=10)
        else:
            for c in rows:
                cf = tk.Frame(self.comments_frame, bg="#fdfdfd", pady=5, padx=10, relief="solid", bd=1)
                cf.pack(fill="x", pady=5, padx=10)
                lbl(cf, f"{c['username']}  •  {to_jalali(c['created_at'])}", 9, fg=PRIMARY
                    ).pack(fill="x", anchor="e")
                msg = lbl(cf, c["text"], 11, fg=DARK, wraplength=1); msg.pack(fill="x", anchor="e")
                cf.bind("<Configure>", lambda ev, m=msg: m.configure(wraplength=max(1, ev.width - 20)))
        self.comments_canvas.update_idletasks(); self.comments_canvas.yview_moveto(1.0)

    def build_history(self):
        f = tk.Frame(self.nb, bg=CARD, padx=12, pady=12); self.nb.add(f, text="🕒 تاریخچه")
        frame, tree = make_tree(f, ("when", "who", "what"),
                                {"when": "زمان", "who": "کاربر", "what": "تغییر"},
                                {"when": 110, "who": 80, "what": 270}, "what")
        frame.pack(fill="both", expand=True)
        ok, rows = safe(self.win, L.bug_history, self.bug_id, self.user)
        for r in rows or []:
            tree.insert("", "end", values=(to_jalali(r["changed_at"]), fa(r["username"]), fa(r["text"])))

    def build_workflow(self):
        f = tk.Frame(self.nb, bg=CARD, padx=12, pady=12); self.nb.add(f, text="🔁 گردش کار")
        f.grid_rowconfigure(0, weight=1); f.grid_columnconfigure(0, weight=1)
        frame, tree = make_tree(f, ("cycle", "when", "actor", "action"),
                                {"cycle": "چرخه", "when": "زمان", "actor": "انجام‌دهنده", "action": "رویداد"},
                                {"cycle": 50, "when": 120, "actor": 100, "action": 120}, "action")
        frame.grid(row=0, column=0, sticky="nsew")
        tree.tag_configure("status_change", foreground="#1087d6")
        tree.tag_configure("assign", foreground="#27ae60")
        tree.tag_configure("comment", foreground="#7f8c8d")
        ok, rows = safe(self.win, L.workflow_timeline, self.bug_id, self.user)
        labels = {"created": "🆕 ثبت باگ", "status": "🔄 تغییر وضعیت", "assign": "👤 تخصیص",
                  "attachment": "📎 پیوست", "comment": "💬 کامنت", "edit": "✏️ ویرایش", "view": "👁️ بازدید"}
        def duration(secs):
            if secs is None: return "—"
            secs = max(0, int(secs)); d, rem = divmod(secs, 86400); h, rem = divmod(rem, 3600); m = rem // 60
            return (f"{d} روز " if d else "") + f"{h} ساعت و {m} دقیقه"
        self.workflow_details = {}
        for i, r in enumerate(rows or []):
            if r.get("FromStatus") and r.get("ToStatus"):
                st_text = (f"{STATUS_FA.get(r['FromStatus'], r['FromStatus'])} ← "
                           f"{STATUS_FA.get(r['ToStatus'], r['ToStatus'])}")
            else:
                st_text = STATUS_FA.get(r.get("ToStatus"), r.get("ToStatus") or "—")
            iid = f"wf_{i}"
            self.workflow_details[iid] = {"status": st_text,
                                          "duration": duration(r.get("DurationSeconds")),
                                          "note": fa(r.get("Note") or "") or "—"}
            tag = ("status_change" if r["EventType"] == "status"
                   else "assign" if r["EventType"] == "assign" else "comment")
            tree.insert("", "end", iid=iid, tags=(tag,), values=(
                r.get("CycleNo", 1), to_jalali(r["CreatedAt"]),
                fa(r.get("Actor") or "سیستم"), labels.get(r["EventType"], r["EventType"])))
        detail = tk.Frame(f, bg="#f8f9fa", pady=10, padx=12,
                          highlightbackground=BORDER, highlightthickness=1)
        detail.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        for i, w in enumerate((0, 1, 0, 1, 1)): detail.grid_columnconfigure(i, weight=w)
        lbl(detail, ":وضعیت", 9, fg=MUTED).grid(row=0, column=0, sticky="ne", padx=(0, 4), pady=(0, 8))
        l_status = lbl(detail, "—", 10, True, fg=DARK)
        l_status.grid(row=0, column=1, sticky="nw", padx=(0, 15), pady=(0, 8))
        lbl(detail, ":فاصله", 9, fg=MUTED).grid(row=0, column=2, sticky="ne", padx=(0, 4), pady=(0, 8))
        l_dur = lbl(detail, "—", 10, True, fg=DARK)
        l_dur.grid(row=0, column=3, sticky="nw", pady=(0, 8))
        lbl(detail, ":توضیحات", 9, fg=MUTED).grid(row=1, column=0, sticky="ne", padx=(0, 4))
        l_note = lbl(detail, "برای مشاهده جزئیات، روی یک ردیف کلیک کنید.", 10, fg=DARK, wraplength=450)
        l_note.grid(row=1, column=1, columnspan=3, sticky="nw")
        detail.bind("<Configure>", lambda e: l_note.config(wraplength=max(100, e.width - 80)))
        def on_select(event):
            sel = tree.selection()
            if sel:
                d = self.workflow_details.get(sel[0], {})
                l_status.config(text=d.get("status", "—"))
                l_dur.config(text=d.get("duration", "—"))
                l_note.config(text=d.get("note", "—"))
        tree.bind("<<TreeviewSelect>>", on_select)

    def build_attachments(self):
        f = tk.Frame(self.nb, bg=CARD, padx=12, pady=12); self.nb.add(f, text="📎 پیوست‌ها")
        f.grid_rowconfigure(0, weight=1); f.grid_columnconfigure(0, weight=1)
        try:
            list_frame = tk.Frame(f, bg=CARD)
            list_frame.grid(row=0, column=0, sticky="nsew")
            list_frame.grid_rowconfigure(0, weight=1); list_frame.grid_columnconfigure(0, weight=1)
            frame, tree = make_tree(list_frame, ("name", "kind", "size"),
                                    {"name": "نام فایل / قطعه‌کد", "kind": "نوع", "size": "حجم"},
                                    {"name": 220, "kind": 80, "size": 80}, "name")
            frame.grid(row=0, column=0, sticky="nsew")
            self.attach_tree = tree; self.attach_ids = {}
            def reload_items():
                tree.delete(*tree.get_children()); self.attach_ids = {}
                ok, rows = safe(self.win, L.list_attachments, self.bug_id, self.user)
                for r in rows or []:
                    iid = str(r["id"]); self.attach_ids[iid] = r["id"]
                    size = (f"{r['size']/1024:.1f} KB" if r["size"] < 1024*1024
                            else f"{r['size']/1024/1024:.1f} MB")
                    tree.insert("", "end", iid=iid, values=(
                        r["name"], "قطعه‌کد" if r["kind"] == "code" else "فایل", size))
            preview = tk.Frame(f, bg="white", relief="sunken", bd=1, height=250)
            preview.grid(row=1, column=0, sticky="ew", pady=(10, 0))
            preview.grid_propagate(False)
            preview.grid_rowconfigure(0, weight=1); preview.grid_columnconfigure(0, weight=1)
            container = tk.Frame(preview, bg="white")
            container.grid(row=0, column=0, sticky="nsew")
            container.grid_rowconfigure(0, weight=1); container.grid_columnconfigure(0, weight=1)
            self.preview_label = tk.Label(container, text="", font=font(10), bg="white",
                                          justify="right", anchor="e", wraplength=400)
            self.preview_label.grid(row=0, column=0, sticky="nsew")
            text_frame = tk.Frame(container, bg="white")
            text_frame.grid(row=0, column=0, sticky="nsew")
            text_frame.grid_rowconfigure(0, weight=1); text_frame.grid_columnconfigure(0, weight=1)
            self.preview_text = tk.Text(text_frame, font=("Consolas", 10), wrap="none",
                                        bg="white", relief="flat", padx=5, pady=5)
            vsb = ttk.Scrollbar(text_frame, orient="vertical", command=self.preview_text.yview)
            hsb = ttk.Scrollbar(text_frame, orient="horizontal", command=self.preview_text.xview)
            self.preview_text.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
            self.preview_text.grid(row=0, column=0, sticky="nsew")
            vsb.grid(row=0, column=1, sticky="ns"); hsb.grid(row=1, column=0, sticky="ew")
            self.preview_label.grid_remove(); text_frame.grid_remove()
            def on_select(event):
                sel = tree.selection()
                if not sel: return
                att_id = self.attach_ids.get(sel[0])
                if att_id is None: return
                ok, content = safe(self.win, L.get_attachment_content, att_id, self.user)
                self.preview_label.config(image="", text=""); self.preview_label.image = None
                self.preview_text.config(state="normal"); self.preview_text.delete("1.0", "end")
                if not ok:
                    self.preview_label.config(text="خطا در خواندن فایل")
                    self.preview_label.grid(); text_frame.grid_remove()
                elif isinstance(content, str) and os.path.isfile(content):
                    if Image is None or ImageTk is None:
                        self.preview_label.config(text="برای پیش‌نمایش تصویر، Pillow را نصب کنید.")
                        self.preview_label.grid(); text_frame.grid_remove()
                    else:
                        try:
                            img = Image.open(content); img.thumbnail((450, 220))
                            photo = ImageTk.PhotoImage(img)
                            self.preview_label.config(image=photo, text="")
                            self.preview_label.image = photo
                            self.preview_label.grid(); text_frame.grid_remove()
                        except Exception as exc:
                            self.preview_label.config(text=f"پیش‌نمایش ممکن نیست: {exc}")
                            self.preview_label.grid(); text_frame.grid_remove()
                else:
                    self.preview_text.insert("1.0", str(content))
                    self.preview_text.config(state="disabled")
                    text_frame.grid(); self.preview_label.grid_remove()
                self.preview_text.yview_moveto(0); self.preview_text.xview_moveto(0)
            tree.bind("<<TreeviewSelect>>", on_select)
            bar = tk.Frame(f, bg=CARD); bar.grid(row=2, column=0, sticky="ew", pady=(10, 0))
            def add_file():
                path = filedialog.askopenfilename(parent=self.win)
                if path:
                    # در حالت ویرایش/مشاهده، فایل مجاز است
                    ok, _ = safe(self.win, L.add_attachment_on_edit, self.user, self.bug_id,
                                 source_path=path, kind='file')
                    if ok: reload_items()
            def add_code():
                dlg = tk.Toplevel(self.win); dlg.title("افزودن قطعه‌کد")
                dlg.geometry("650x480"); dlg.configure(bg=CARD)
                lbl(dlg, "زبان برنامه‌نویسی (اختیاری)").pack(fill="x", padx=12, pady=(12, 2))
                lang = entry(dlg); lang.pack(fill="x", padx=12)
                txt = tk.Text(dlg, wrap="none", font=("Consolas", 10))
                txt.pack(fill="both", expand=True, padx=12, pady=10)
                def save_code():
                    # در حالت ویرایش، کد مجاز است
                    ok, _ = safe(dlg, L.add_attachment_on_edit, self.user, self.bug_id,
                                 kind='code', language=lang.get(),
                                 code_text=txt.get("1.0", "end-1c"))
                    if ok: dlg.destroy(); reload_items()
                btn(dlg, "ذخیره قطعه‌کد", save_code, bg=GREEN).pack(pady=(0, 12))
            def open_file():
                sel = tree.selection()
                if not sel: return
                dest = filedialog.asksaveasfilename(parent=self.win, title="ذخیره پیوست",
                                                    initialfile=tree.item(sel[0], "values")[0])
                if dest:
                    ok, path = safe(self.win, L.open_attachment, self.attach_ids[sel[0]], dest, self.user)
                    if ok and path:
                        try: os.startfile(path)
                        except Exception: messagebox.showinfo("ذخیره شد", f"فایل ذخیره شد: {path}",
                                                               parent=self.win)
            btn(bar, "افزودن فایل / تصویر", add_file).pack(side="right", padx=4)
            btn(bar, "افزودن قطعه‌کد", add_code).pack(side="right", padx=4)
            btn(bar, "باز کردن / ذخیره", open_file, bg=GREEN).pack(side="left", padx=4)
            reload_items()
        except Exception as e:
            print("ERROR in build_attachments:", e)
            lbl(f, f"خطا در بارگذاری پیوست‌ها:\n{e}", 10, fg=RED).pack(pady=20)


# ═════════════════════════ فرم ثبت / ویرایش ═════════════════════════
class BugForm:
    """فرم ثبت/ویرایش. حالت‌ها:
       جدید            -> «ثبت نهایی» / «ثبت و ایجاد بعدی» / «ذخیره در چرک‌نویس»
       جدید (as_draft) -> «ذخیره چرک‌نویس» / «ذخیره و ایجاد بعدی»
       ویرایش چرک‌نویس -> «ذخیره چرک‌نویس» / «امضا و ارسال»
       ویرایش باگ      -> «ذخیره تغییرات»"""
    def __init__(self, app, bug=None, default_type=None, as_draft=False):
        self.app, self.user, self.bug = app, app.user, bug
        self.is_draft_bug = bool(bug and bug.get("is_draft"))
        self.as_draft = as_draft
        win = self.win = tk.Toplevel(app.root)
        win.title(("ویرایش " if bug else "ثبت ") +
                  ("چرک‌نویس" if (self.is_draft_bug or as_draft) else "مورد جدید"))
        win.geometry(f"750x{min(900, max(600, win.winfo_screenheight() - 110))}")
        win.configure(bg=BG)
        _, softs = safe(win, L.list_catalog, "software")
        _, teams = safe(win, L.list_catalog, "team")
        softs = [s["name"] for s in (softs or [])]
        teams = [t["name"] for t in (teams or [])]
        if bug:
            if bug["software"] and bug["software"] not in softs: softs.append(bug["software"])
            if bug["team"] and bug["team"] not in teams: teams.append(bug["team"])
        win.grab_set()
        main_frame = tk.Frame(win, bg=BG); main_frame.pack(fill="both", expand=True, padx=15, pady=15)
        canvas = tk.Canvas(main_frame, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(main_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); canvas.pack(side="left", fill="both", expand=True)
        def on_mousewheel(event):
            try: canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            except tk.TclError: pass
        canvas.bind_all("<MouseWheel>", on_mousewheel)
        win.bind("<Destroy>", lambda e: canvas.unbind_all("<MouseWheel>") if e.widget is win else None)
        card = tk.Frame(canvas, bg=CARD, padx=20, pady=15,
                        highlightbackground=BORDER, highlightthickness=1)
        cw = canvas.create_window((0, 0), window=card, anchor="nw", width=690)
        card.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(cw, width=e.width))
        card.grid_columnconfigure(0, weight=1); card.grid_columnconfigure(1, weight=1)
        def field(text, r, c, colspan=1):
            lbl(card, text, 10, True).grid(row=r, column=c, sticky="e",
                                           padx=(0, 10), pady=(8, 2), columnspan=colspan)
        field("عنوان", 0, 0, 2)
        self.e_title = entry(card)
        self.e_title.grid(row=1, column=0, columnspan=2, sticky="ew", ipady=3, pady=(0, 5))
        field("نرم‌افزار", 2, 1)
        self.c_soft = combo(card, softs); self.c_soft.grid(row=3, column=1, sticky="ew", padx=(10, 0))
        field("تیم مسئول", 2, 0)
        self.c_team = combo(card, teams); self.c_team.grid(row=3, column=0, sticky="ew", padx=(0, 10))
        field("بخش اصلی نرم‌افزار (دسته‌بندی)", 4, 1)
        self.c_cat = combo(card, []); self.c_cat.grid(row=5, column=1, sticky="ew", padx=(10, 0))
        field("نوع", 4, 0)
        self.c_type = combo(card, [TYPE_FA[t] for t in L.BUG_TYPES])
        self.c_type.grid(row=5, column=0, sticky="ew", padx=(0, 10))
        self.c_soft.bind("<<ComboboxSelected>>", lambda e: self.refresh_categories())
        field("اهمیت", 6, 1)
        self.c_sev = combo(card, [SEV_FA[s] for s in L.SEVERITIES])
        self.c_sev.grid(row=7, column=1, sticky="ew", padx=(10, 0))
        self.c_asg, self.people = None, {}
        if not bug and not as_draft and L.can_assign(self.user):
            field("تخصیص به", 6, 0)
            _, users = safe(win, L.list_users, True)
            self.people = {u["username"]: u["id"] for u in assignable(users or [])}
            self.c_asg = combo(card, ["— بدون مسئول —"] + list(self.people))
            self.c_asg.set("— بدون مسئول —")
            self.c_asg.grid(row=7, column=0, sticky="ew", padx=(0, 10))
        field("مسیر ماژول", 8, 0, 2)
        self.path_frame = tk.Frame(card, bg=CARD)
        self.path_frame.grid(row=9, column=0, columnspan=2, sticky="ew")
        self.mod_rows = []
        _, sugg = safe(win, L.module_suggestions)
        self.sugg = sugg if sugg else [[], [], [], []]
        def add_mod_row(initial=""):
            if len(self.mod_rows) >= 4: return
            idx = len(self.mod_rows)
            row = tk.Frame(self.path_frame, bg=CARD); row.pack(fill="x", pady=1)
            lbl(row, f"سطح {idx+2}:", 9).pack(side="right", padx=5)
            c = combo(row, self.sugg[idx] if idx < len(self.sugg) else [], state="normal")
            c.set(initial); c.pack(side="right", fill="x", expand=True)
            def remove():
                row.destroy(); self.mod_rows.remove((row, c))
                for i, (r, _) in enumerate(self.mod_rows):
                    for child in r.winfo_children():
                        if isinstance(child, tk.Label): child.config(text=f"سطح {i+2}:")
            tk.Button(row, text="✖", command=remove, bg=CARD, fg=RED,
                      relief="flat", cursor="hand2").pack(side="left")
            self.mod_rows.append((row, c))
        tk.Button(self.path_frame, text="+ افزودن سطح بعدی", command=add_mod_row,
                  bg="#ecf0f1", fg=DARK, font=font(9), relief="flat").pack(anchor="e", pady=3)
        if not bug: add_mod_row()
        field("توضیحات", 10, 0, 2)
        desc_frame = tk.Frame(card, bg="white", highlightbackground=BORDER, highlightthickness=1)
        desc_frame.grid(row=11, column=0, columnspan=2, sticky="nsew", pady=5)
        self.desc_editor = RTLText(desc_frame, font=font(11), bg="white", fg="black",
                                   insertbackground="black", padx=8, pady=8,
                                   relief="flat", bd=0, height=7, undo=False)
        self.desc_editor.pack(fill="both", expand=True)
        # ── پیوست‌ها: هنگام ثبت فقط فایل، هنگام ویرایش فایل + کد ──
        field("پیوست‌ها", 12, 0, 2)
        self.attachments = []
        att_box = tk.Frame(card, bg=CARD)
        att_box.grid(row=13, column=0, columnspan=2, sticky="ew")
        att_list = tk.Frame(att_box, bg=CARD); att_list.pack(fill="x")
        def add_attachment():
            path = filedialog.askopenfilename(parent=self.win)
            if path:
                self.attachments.append(path)
                lbl(att_list, "📎 " + os.path.basename(path), 9).pack(fill="x")
        btn(att_box, "افزودن فایل", add_attachment, bg="#95a5a6").pack(anchor="e", pady=5)
        # در ویرایش، امکان افزودن قطعه‌کد هم هست (این فقط پس از ثبت اعمال می‌شود)
        if self.bug:
            lbl(att_box, "برای افزودن قطعه‌کد، پس از ذخیره از تب پیوست‌های جزئیات استفاده کنید.",
                8, fg=MUTED, bg=CARD).pack(anchor="e", pady=(0, 4))
        bar = tk.Frame(card, bg=CARD); bar.grid(row=14, column=0, columnspan=2, sticky="ew", pady=(15, 0))
        if bug:
            self.e_title.insert(0, bug["title"])
            self.c_soft.set(bug["software"] or "")
            self.refresh_categories(bug.get("category"))
            self.c_team.set(bug["team"] or "")
            self.c_sev.set(SEV_FA.get(bug["severity"], ""))
            self.c_type.set(TYPE_FA.get(bug.get("bug_type"), TYPE_FA["Bug"]))
            self.desc_editor.set_text(bug.get("description") or "")
            for p in bug.get("modules", []):
                if p: add_mod_row(p)
            if self.is_draft_bug:
                btn(bar, "✅ امضا و ارسال", lambda: self.save("sign"), bg=GREEN, size=11, pady=8
                    ).pack(side="right", padx=(0, 6))
                btn(bar, "ذخیره چرک‌نویس", lambda: self.save("draft"), bg=ORANGE, size=11, pady=8
                    ).pack(side="right")
            else:
                btn(bar, "ذخیره تغییرات", lambda: self.save("final"), bg=GREEN, size=11, pady=8
                    ).pack(side="right")
        else:
            self.c_sev.set(SEV_FA["Medium"])
            self.c_type.set(TYPE_FA.get(default_type or "Bug", TYPE_FA["Bug"]))
            self.refresh_categories()
            if as_draft:
                btn(bar, "ذخیره چرک‌نویس", lambda: self.save("draft"), bg=ORANGE, size=11, pady=8
                    ).pack(side="right", padx=(0, 6))
                btn(bar, "ذخیره و ایجاد بعدی", lambda: self.save("draft_again"), size=11, pady=8
                    ).pack(side="right")
            else:
                btn(bar, "ثبت نهایی", lambda: self.save("final"), bg=GREEN, size=11, pady=8
                    ).pack(side="right", padx=(0, 6))
                btn(bar, "ثبت و ایجاد بعدی", lambda: self.save("final_again"), size=11, pady=8
                    ).pack(side="right", padx=(0, 6))
                btn(bar, "📝 ذخیره در چرک‌نویس", lambda: self.save("draft"), bg=ORANGE, size=11, pady=8
                    ).pack(side="right")
        self.e_title.focus()

    def refresh_categories(self, select=None):
        soft = self.c_soft.get()
        ok, cats = safe(self.win, L.list_categories, soft) if soft else (True, [])
        cats = cats or []
        keep = select if select is not None else self.c_cat.get()
        if select and select not in cats: cats = cats + [select]
        self.c_cat.config(values=cats, state="readonly" if cats else "disabled")
        self.c_cat.set(keep if keep in cats else "")

    def update_desc(self, text): self.desc_editor.set_text(text)

    def save(self, mode="final"):
        title = self.e_title.get().strip()
        desc = self.desc_editor.get_text()
        soft, team = self.c_soft.get(), self.c_team.get()
        sev = FA_SEV.get(self.c_sev.get())
        cat = self.c_cat.get()
        btype = FA_TYPE.get(self.c_type.get(), "Bug")
        mods = [c.get() for _, c in self.mod_rows if c.get().strip()]
        draft = mode in ("draft", "draft_again")
        again = mode.endswith("_again")
        sent_to = None
        ok = False
        if self.bug:
            ok, _ = safe(self.win, L.update_bug, self.user, self.bug["id"],
                         title=title, description=desc, software=soft, category=cat,
                         bug_type=btype, team=team, severity=sev, modules=mods)
            if ok and mode == "sign":
                ok, sent_to = safe(self.win, L.sign_draft, self.user, self.bug["id"])
        else:
            aid = self.people.get(self.c_asg.get()) if self.c_asg else None
            ok, bug_id = safe(self.win, L.create_bug, self.user, title, desc, soft, cat, mods,
                              team, sev, bug_type=btype, assignee_id=aid,
                              is_draft=draft or self.as_draft)
            if ok and self.attachments:
                for path in self.attachments:
                    # هنگام ثبت: فقط فایل مجاز (بدون قطعه‌کد)
                    safe(self.win, L.add_attachment_on_create, self.user, bug_id, path)
        if not ok: return
        self.app.data_changed()
        if sent_to:
            messagebox.showinfo("ارسال شد",
                                f"چرک‌نویس امضا شد و به لیست «{TYPE_FA.get(sent_to, '')}» ارسال شد.",
                                parent=self.win)
        if again:
            self.e_title.delete(0, "end"); self.update_desc(""); self.attachments.clear()
            self.e_title.focus()
            messagebox.showinfo("ثبت شد",
                                "ثبت شد؛ فرم برای مورد بعدی آماده است. (نرم‌افزار، بخش، نوع و مسیرها حفظ شدند)",
                                parent=self.win)
        else:
            self.win.destroy()


# ═════════════════════════ چرک‌نویس‌ها ═════════════════════════
class DraftList:
    COLS = ("id", "type", "title", "software", "category", "severity", "created")
    HEADS = {"id": "کد", "type": "نوع", "title": "عنوان", "software": "نرم‌افزار",
             "category": "بخش", "severity": "اهمیت", "created": "تاریخ ایجاد"}
    WIDTHS = {"id": 50, "type": 70, "title": 280, "software": 110,
              "category": 110, "severity": 70, "created": 110}

    def __init__(self, app):
        self.app, self.user = app, app.user
        self.is_manager = self.user["role"] == L.ROLE_MANAGER
        self.owner_ids = {}
        parent = app.main
        top = tk.Frame(parent, bg=BG); top.pack(fill="x", padx=28, pady=(22, 8))
        lbl(top, "📝 چرک‌نویس‌ها" if self.is_manager else "📝 چرک‌نویس‌های من",
            20, True, bg=BG).pack(side="right")
        bar = tk.Frame(top, bg=BG); bar.pack(side="left")
        self.cb_type = combo(bar, ["همه انواع"] + [TYPE_FA[t] for t in L.BUG_TYPES], width=12)
        self.cb_type.set("همه انواع"); self.cb_type.pack(side="left", padx=4)
        self.cb_type.bind("<<ComboboxSelected>>", lambda e: self.reload())
        self.cb_owner = None
        if self.is_manager:
            self.cb_owner = combo(bar, [], width=24); self.cb_owner.pack(side="left", padx=4)
            lbl(bar, "کاربر:", 10, True, bg=BG).pack(side="left", padx=4)
            self.cb_owner.bind("<<ComboboxSelected>>", lambda e: self.reload(refresh_owners=False))
        lbl(parent, "چرک‌نویس‌ها فقط برای صاحبشان و مدیر قابل مشاهده‌اند و تا امضا نشوند "
                    "در لیست باگ/توسعه/پیشنهاد و گزارش‌ها نمی‌آیند.",
            9, fg=MUTED, bg=BG).pack(fill="x", padx=28)
        actions = tk.Frame(parent, bg=BG); actions.pack(fill="x", padx=28, pady=(8, 4))
        btn(actions, "➕ چرک‌نویس جدید", lambda: app.open_bug_form(as_draft=True),
            bg=PRIMARY, size=10).pack(side="right", padx=(0, 6))
        btn(actions, "✅ امضا و ارسال انتخاب‌شده‌ها", self.sign_selected,
            bg=GREEN, size=10).pack(side="right", padx=(0, 6))
        btn(actions, "✏ ویرایش", self.edit_selected, bg=DARK, size=10).pack(side="right", padx=(0, 6))
        btn(actions, "🗑 حذف", self.delete_selected, bg=RED, size=10).pack(side="right")
        frame, self.tree = make_tree(parent, self.COLS, self.HEADS, self.WIDTHS, "title")
        frame.pack(fill="both", expand=True, padx=28, pady=(8, 20))
        self.tree.bind("<Double-1>", lambda e: self.open_selected())
        self.tree.bind("<Return>", lambda e: self.open_selected())
        self.reload()

    def target_id(self):
        if self.cb_owner is None: return None
        return self.owner_ids.get(self.cb_owner.get(), self.user["id"])

    def _fill_owners(self):
        ok, owners = safe(self.tree, L.draft_owner_counts, self.user)
        if not ok: return
        self.owner_ids = {f"{o['username']} ({o['cnt']})": o["id"] for o in owners}
        old_id = self.target_id()
        self.cb_owner.config(values=list(self.owner_ids))
        pick = next((k for k, v in self.owner_ids.items()
                     if v == (old_id or self.user["id"])), None)
        self.cb_owner.set(pick or next(iter(self.owner_ids), ""))

    def selected_ids(self): return [int(i) for i in self.tree.selection()]

    def reload(self, refresh_owners=True):
        if self.cb_owner is not None and refresh_owners: self._fill_owners()
        btype = FA_TYPE.get(self.cb_type.get())
        ok, rows = safe(self.tree, L.list_drafts, self.user, self.target_id(), btype)
        if not ok: return
        keep = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for b in rows:
            self.tree.insert("", "end", iid=str(b["id"]), values=(
                b["id"], fa(TYPE_FA.get(b["bug_type"], "باگ")), fa(b["title"]),
                fa(b["software"] or "—"), fa(b.get("category") or "—"),
                SEV_FA.get(b["severity"], b["severity"]), to_jalali_date(b["created_at"])))
        for iid in keep:
            if self.tree.exists(iid): self.tree.selection_add(iid)

    def open_selected(self):
        ids = self.selected_ids()
        if ids: self.app.open_detail(ids[0])

    def edit_selected(self):
        ids = self.selected_ids()
        if not ids: return
        ok, bug = safe(self.tree, L.get_bug, ids[0], self.user)
        if ok: self.app.open_bug_form(bug)

    def sign_selected(self):
        ids = self.selected_ids()
        if not ids:
            messagebox.showinfo("امضا", "ابتدا یک یا چند چرک‌نویس را انتخاب کنید.",
                                parent=self.app.root); return
        if not messagebox.askyesno("امضا و ارسال",
            f"{len(ids)} چرک‌نویس امضا شود و به لیست مربوط به نوعش (باگ / توسعه / پیشنهاد) ارسال شود؟",
            parent=self.app.root): return
        ok, types = safe(self.app.root, L.sign_drafts, self.user, ids)
        if not ok: return
        summary = "، ".join(f"{types.count(t)} {TYPE_FA[t]}" for t in L.BUG_TYPES if t in types)
        messagebox.showinfo("ارسال شد", f"امضا و ارسال انجام شد: {summary}", parent=self.app.root)
        self.app.data_changed()

    def delete_selected(self):
        ids = self.selected_ids()
        if not ids: return
        if not messagebox.askyesno("حذف", f"{len(ids)} چرک‌نویس حذف شود؟ این کار قابل بازگشت نیست.",
                                   parent=self.app.root): return
        for bid in ids:
            ok, _ = safe(self.app.root, L.delete_bug, self.user, bid)
            if not ok: break
        self.app.data_changed()


# ═════════════════════════ گزارش‌گیری ═════════════════════════
class ReportsWindow:
    def __init__(self, app):
        self.app = app; parent = app.main; self.bugs = []
        parent.grid_rowconfigure(1, weight=1); parent.grid_columnconfigure(0, weight=1)
        top = tk.Frame(parent, bg=BG); top.grid(row=0, column=0, sticky="ew", padx=40, pady=(20, 10))
        lbl(top, "📊 گزارش‌گیری", 20, True, bg=BG).pack(side="right")
        filter_frame = tk.Frame(parent, bg=CARD, padx=15, pady=15,
                                highlightbackground=BORDER, highlightthickness=1)
        filter_frame.grid(row=0, column=0, sticky="ew", padx=40, pady=(60, 10))
        _, teams = safe(parent, L.list_catalog, "team")
        team_names = ["همه"] + [t["name"] for t in (teams or [])]
        lbl(filter_frame, "تیم:", 10, True).pack(side="right", padx=5)
        self.cb_team = combo(filter_frame, team_names, width=12)
        self.cb_team.set("همه"); self.cb_team.pack(side="right", padx=5)
        _, softs = safe(parent, L.list_catalog, "software")
        soft_names = ["همه"] + [s["name"] for s in (softs or [])]
        lbl(filter_frame, "نرم‌افزار:", 10, True).pack(side="right", padx=5)
        self.cb_soft = combo(filter_frame, soft_names, width=15)
        self.cb_soft.set("همه"); self.cb_soft.pack(side="right", padx=5)
        lbl(filter_frame, "وضعیت:", 10, True).pack(side="right", padx=5)
        self.cb_stat = combo(filter_frame, ["همه"] + [STATUS_FA[s] for s in L.STATUSES], width=12)
        self.cb_stat.set("همه"); self.cb_stat.pack(side="right", padx=5)
        lbl(filter_frame, "اهمیت:", 10, True).pack(side="right", padx=5)
        self.cb_sev = combo(filter_frame, ["همه"] + [SEV_FA[s] for s in L.SEVERITIES], width=10)
        self.cb_sev.set("همه"); self.cb_sev.pack(side="right", padx=5)
        lbl(filter_frame, "نوع:", 10, True).pack(side="right", padx=5)
        self.cb_type = combo(filter_frame, ["همه"] + [TYPE_FA[t] for t in L.BUG_TYPES], width=8)
        self.cb_type.set("همه"); self.cb_type.pack(side="right", padx=5)
        self.var_open = tk.BooleanVar(value=True)
        tk.Checkbutton(filter_frame, text="فقط باگ‌های باز", variable=self.var_open,
                       bg=CARD, font=font(10)).pack(side="right", padx=15)
        btn(filter_frame, "🔍 اعمال فیلتر", self.load_data, bg=PRIMARY).pack(side="left", padx=5)
        cols = ("id", "type", "title", "software", "category", "path", "team",
                "severity", "status", "creator", "date")
        heads = {"id": "کد", "type": "نوع", "category": "بخش", "title": "عنوان",
                 "software": "نرم‌افزار", "path": "مسیر", "team": "تیم", "severity": "اهمیت",
                 "status": "وضعیت", "creator": "ثبت‌کننده", "date": "تاریخ"}
        widths = {"id": 50, "type": 60, "category": 90, "title": 200, "software": 90,
                  "path": 150, "team": 70, "severity": 60, "status": 80, "creator": 90, "date": 90}
        self.frame, self.tree = make_tree(parent, cols, heads, widths, "title")
        self.frame.grid(row=1, column=0, sticky="nsew", padx=40, pady=10)
        bottom = tk.Frame(parent, bg=BG); bottom.grid(row=2, column=0, sticky="ew", padx=40, pady=(0, 20))
        btn(bottom, "📥 خروجی اکسل (XLSX)", self.export_excel, bg=GREEN, size=11
            ).pack(side="right", padx=10)
        btn(bottom, "🖨 چاپ گزارش", self.print_report, bg=MUTED, size=11).pack(side="right", padx=10)
        self.load_data()

    def load_data(self):
        team = self.cb_team.get() if self.cb_team.get() != "همه" else None
        software = self.cb_soft.get() if self.cb_soft.get() != "همه" else None
        status = FA_STATUS.get(self.cb_stat.get()) if self.cb_stat.get() != "همه" else None
        severity = FA_SEV.get(self.cb_sev.get()) if self.cb_sev.get() != "همه" else None
        ok, data = safe(self.frame, L.get_report_data,
                        bug_type=FA_TYPE.get(self.cb_type.get()),
                        team=team, software=software, status=status, severity=severity,
                        only_open=self.var_open.get(), user=self.app.user)
        if not ok: return
        self.bugs = data
        self.tree.delete(*self.tree.get_children())
        for b in data:
            self.tree.insert("", "end", values=(
                b["BugID"], fa(TYPE_FA.get(b.get("BugType"), "باگ")), fa(b["Title"]),
                fa(b.get("Software") or "—"), fa(b.get("Category") or "—"),
                fa(b.get("Path") or "—"), fa(b.get("AssignedTeam") or "—"),
                SEV_FA.get(b["Severity"], b["Severity"]),
                STATUS_FA.get(b["Status"], b["Status"]), fa(b["Creator"]),
                to_jalali_date(b["CreatedAt"])))

    def export_excel(self):
        if not self.bugs:
            messagebox.showwarning("اخطار", "داده‌ای برای خروجی وجود ندارد."); return
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        path = filedialog.asksaveasfilename(defaultextension=".xlsx",
                                            filetypes=[("Excel Files", "*.xlsx")],
                                            title="ذخیره گزارش اکسل")
        if not path: return
        try:
            wb = openpyxl.Workbook(); ws = wb.active
            ws.title = "گزارش باگ‌ها"; ws.sheet_view.rightToLeft = True
            headers = ["کد", "نوع", "عنوان", "توضیحات", "نرم‌افزار", "بخش", "مسیر", "تیم",
                       "اهمیت", "وضعیت", "ثبت‌کننده", "مسئول", "تاریخ ثبت", "آخرین تغییر"]
            ws.append(headers)
            hfont = Font(name="B Nazanin", size=11, bold=True, color="FFFFFF")
            hfill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
            center = Alignment(horizontal="center", vertical="center")
            for cell in ws[1]:
                cell.font = hfont; cell.fill = hfill; cell.alignment = center
            for b in self.bugs:
                ws.append([b["BugID"], TYPE_FA.get(b.get("BugType"), "باگ"), b["Title"],
                           b.get("Description") or "—", b.get("Software") or "—",
                           b.get("Category") or "—", b.get("Path") or "—",
                           b.get("AssignedTeam") or "—", SEV_FA.get(b["Severity"], b["Severity"]),
                           STATUS_FA.get(b["Status"], b["Status"]), b["Creator"],
                           b.get("Assignee") or "—", to_jalali(b["CreatedAt"]),
                           to_jalali(b.get("LastChange"))])
            for i, w in enumerate([8, 10, 30, 40, 15, 15, 20, 12, 10, 12, 15, 15, 18, 18], 1):
                ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
            dfont = Font(name="B Nazanin", size=10)
            border = Border(left=Side(style="thin"), right=Side(style="thin"),
                            top=Side(style="thin"), bottom=Side(style="thin"))
            for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=len(headers)):
                for cell in row:
                    cell.font = dfont; cell.alignment = center; cell.border = border
            wb.save(path)
            messagebox.showinfo("موفقیت", f"گزارش اکسل ذخیره شد:\n{path}")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ذخیره فایل اکسل: {e}")

    def print_report(self):
        messagebox.showinfo("راهنما", "برای چاپ، ابتدا از دکمه «خروجی اکسل» استفاده کنید و فایل را در اکسل پرینت بگیرید.")


# ═════════════════════════ ورود به سیستم ═════════════════════════
class QCPuyaLogin:
    def __init__(self, root):
        self.root = root
        self.root.title("QCPuya - ورود")
        self.root.geometry("400x450"); self.root.configure(bg=BG)
        install_clipboard_fix(root); root.option_add("*Font", font())
        container = tk.Frame(root, bg=CARD, padx=30, pady=30,
                             highlightbackground=BORDER, highlightthickness=1)
        container.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(container, text="QCPuya", font=font(24, True), bg=CARD, fg=DARK).pack(pady=(0, 20))
        lbl(container, "سیستم مدیریت باگ", 11, fg=MUTED).pack(fill="x", pady=(0, 22))
        lbl(container, "نام کاربری").pack(fill="x")
        self.ent_user = entry(container, width=28)
        self.ent_user.pack(fill="x", pady=(2, 12), ipady=5)
        self.ent_user.insert(0, "tester_1")
        lbl(container, "رمز عبور").pack(fill="x")
        self.ent_pass = entry(container, show="*")
        self.ent_pass.pack(fill="x", pady=(2, 0), ipady=5)
        self.ent_pass.insert(0, "123")
        def go():
            ok, u = safe(self.root, L.authenticate, self.ent_user.get(), self.ent_pass.get())
            if not ok: return
            if not u:
                messagebox.showerror("خطا", "نام کاربری یا رمز عبور اشتباه است.", parent=self.root); return
            self.root.destroy()
            main_root = tk.Tk(); App(main_root); main_root.mainloop()
        self.ent_user.bind("<Return>", lambda e: self.ent_pass.focus())
        self.ent_pass.bind("<Return>", lambda e: go())
        btn(container, "ورود به سیستم", go, bg=PRIMARY, size=12, pady=9).pack(fill="x", pady=(22, 0))
        self.ent_user.focus()