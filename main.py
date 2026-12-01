import tkinter as tk
from tkinter import messagebox, ttk
import json
import os
import sys
import ui
from ui import App, lbl, entry, btn, BG, CARD, BORDER, MUTED, GREEN
import logic as L

def get_config_path():
    if getattr(sys, 'frozen', False):
        base_path = os.path.dirname(sys.executable)
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, "config.json")

CONFIG_FILE = get_config_path()

def ensure_config_exists():
    """اگر فایل کانفیگ وجود نداشت، پنجره تنظیمات اولیه رو باز میکنه."""
    if os.path.exists(CONFIG_FILE):
        return True
        
    root = tk.Tk()
    root.title("QCPuya - تنظیمات اولیه")
    root.geometry("450x450")
    root.configure(bg=BG)
    root.resizable(False, False)
    
    root.update_idletasks()
    x = (root.winfo_screenwidth() // 2) - (450 // 2)
    y = (root.winfo_screenheight() // 2) - (450 // 2)
    root.geometry(f"+{x}+{y}")
    
    card = tk.Frame(root, bg=CARD, padx=25, pady=25, highlightbackground=BORDER, highlightthickness=1)
    card.place(relx=0.5, rely=0.5, anchor="center")
    
    lbl(card, "خوش آمدید به QCPuya", 16, True, bg=CARD).pack(pady=(0, 5))
    lbl(card, "برای شروع، اطلاعات اتصال به دیتابیس را وارد کنید:", 10, fg=MUTED, bg=CARD).pack(pady=(0, 20))
    
    form = tk.Frame(card, bg=CARD)
    form.pack(fill="x")
    form.grid_columnconfigure(1, weight=1)

    # ── سرور ──
    lbl(form, "سرور:", 10, fg=MUTED, bg=CARD).grid(row=0, column=0, sticky="e", padx=(0, 10), pady=5)
    e_server = entry(form, 10)
    e_server.insert(0, ".")
    e_server.grid(row=0, column=1, sticky="ew", ipady=3, pady=5)

    # ── کاربر ──
    lbl(form, "کاربر:", 10, fg=MUTED, bg=CARD).grid(row=1, column=0, sticky="e", padx=(0, 10), pady=5)
    e_user = entry(form, 10)
    e_user.grid(row=1, column=1, sticky="ew", ipady=3, pady=5)

    # ── پسورد ──
    lbl(form, "پسورد:", 10, fg=MUTED, bg=CARD).grid(row=2, column=0, sticky="e", padx=(0, 10), pady=5)
    e_pass = entry(form, 10)
    e_pass.config(show="*")
    e_pass.grid(row=2, column=1, sticky="ew", ipady=3, pady=5)

    # ── دیتابیس (Combobox) ──
    lbl(form, "دیتابیس:", 10, fg=MUTED, bg=CARD).grid(row=3, column=0, sticky="e", padx=(0, 10), pady=5)
    cb_db = ttk.Combobox(form, font=("Vazirmatn", 10), state="readonly")
    cb_db.grid(row=3, column=1, sticky="ew", ipady=3, pady=5)

    # ── دکمه دریافت لیست دیتابیس‌ها ──
    def load_databases():
        srv = e_server.get().strip()
        usr = e_user.get().strip()
        pwd = e_pass.get().strip()
        if not srv:
            messagebox.showwarning("خطا", "ابتدا نام سرور را وارد کنید.", parent=root)
            return

        b_load.config(text="در حال دریافت...", state="disabled")
        root.update()

        # فراخوانی تابع جدید در logic.py
        ok, result = L.get_available_databases(srv, usr, pwd)
        
        b_load.config(text="دریافت لیست دیتابیس‌ها", state="normal")
        
        if ok:
            if result:
                cb_db['values'] = result
                cb_db.current(0)
            else:
                messagebox.showinfo("توجه", "هیچ دیتابیسی روی این سرور یافت نشد.", parent=root)
        else:
            messagebox.showerror("خطا در اتصال", str(result), parent=root)

    b_load = btn(form, "دریافت لیست دیتابیس‌ها", load_databases, bg=MUTED, size=9, pady=4)
    b_load.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))

    # ── دکمه ذخیره ──
    def save_config():
        if not e_server.get().strip() or not cb_db.get().strip():
            messagebox.showwarning("توجه", "وارد کردن سرور و انتخاب دیتابیس الزامی است.", parent=root)
            return
            
        data = {
            "server": e_server.get().strip(),
            "database": cb_db.get().strip(),
            "user": e_user.get().strip(),
            "password": e_pass.get().strip()
        }

        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
            
            # آپدیت کانفیگ در حافظه (حل مشکل خطای ورود)
            L.CONFIG.update(data)
            L._driver = None 
            
            messagebox.showinfo("موفقیت", "تنظیمات با موفقیت ذخیره شد. برنامه اجرا می‌شود.", parent=root)
            root.destroy()
        except Exception as ex:
            messagebox.showerror("خطا", f"خطا در ذخیره تنظیمات:\n{ex}", parent=root)

    btn(card, "ذخیره و ورود به برنامه", save_config, bg=GREEN, size=11, pady=8).pack(fill="x", pady=(20, 0))
    
    root.mainloop()
    return os.path.exists(CONFIG_FILE)


def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

if __name__ == "__main__":
    if ensure_config_exists():
        root = tk.Tk()
        try:
            root.iconbitmap(resource_path("images/icon.ico"))
        except Exception:
            pass
        App(root)
        root.mainloop()
    else:
        print("برنامه بدون تنظیمات اجرا نمی‌شود.")