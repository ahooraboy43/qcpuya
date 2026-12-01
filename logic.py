import hashlib
import hmac
import json
import os
import secrets
import sys
import mimetypes
import shutil
import uuid
from contextlib import contextmanager
from datetime import datetime

import pyodbc


# ═══════════════════════════════════════════════════════════════
# بخش ۱: تنظیمات و اتصال به دیتابیس
# ═══════════════════════════════════════════════════════════════

def get_config_path():
    base = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) \
        else os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "config.json")


CONFIG_FILE = get_config_path()
DEFAULT_CONFIG = {"server": ".", "database": "QCPuyaDB", "user": "", "password": "", "font_family": "Vazirmatn"}


def load_config():
    cfg = DEFAULT_CONFIG.copy()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
    return cfg


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


CONFIG = load_config()


def update_db_config(server, database, user, password):
    global CONFIG, _driver
    CONFIG.update({"server": server, "database": database, "user": user, "password": password})
    save_config(CONFIG)
    _driver = None


# ── خطاها ──
class AppError(Exception): pass
class DBError(AppError): pass
class ValidationError(AppError): pass
class AccessDenied(AppError): pass


# ── درایور و اتصال ──
_PREFERRED_DRIVERS = [
    "ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server",
    "ODBC Driver 13 for SQL Server", "ODBC Driver 11 for SQL Server",
    "SQL Server Native Client 11.0", "SQL Server",
]
_driver = None


def _find_driver():
    installed = pyodbc.drivers()
    for name in _PREFERRED_DRIVERS:
        if name in installed:
            return name
    raise DBError("هیچ درایور ODBC نصب نیست.")


def _conn_string(driver):
    parts = [f"DRIVER={{{driver}}}", f"SERVER={CONFIG['server']}", f"DATABASE={CONFIG['database']}"]
    if CONFIG.get("user"):
        pwd = CONFIG.get("password", "").replace("}", "}}")
        parts += [f"UID={CONFIG['user']}", f"PWD={{{pwd}}}"]
    else:
        parts.append("Trusted_Connection=yes")
    if "ODBC Driver" in driver:
        parts.append("TrustServerCertificate=yes")
    return ";".join(parts) + ";"


def connect(timeout=5):
    global _driver
    driver = _driver or _find_driver()
    try:
        conn = pyodbc.connect(_conn_string(driver), timeout=timeout)
    except pyodbc.Error as e:
        raise DBError(f"اتصال برقرار نشد:\n{e}") from e
    _driver = driver
    return conn


def test_connection():
    connect().close()


def get_available_databases(server, user, password):
    try:
        driver = _find_driver()
    except DBError as e:
        return False, str(e)

    parts = [
        f"DRIVER={{{driver}}}", f"SERVER={server}", "DATABASE=master",
        "Connection Timeout=3", "Login Timeout=3",
        "TrustServerCertificate=yes", "Encrypt=no",
    ]
    if user:
        pwd = (password or "").replace("}", "}}")
        parts += [f"UID={user}", f"PWD={{{pwd}}}"]
    else:
        parts.append("Trusted_Connection=yes")

    try:
        conn = pyodbc.connect(";".join(parts) + ";", timeout=3)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sys.databases WHERE database_id > 4 ORDER BY name")
        dbs = [row[0] for row in cur.fetchall()]
        conn.close()
        return True, dbs
    except Exception as e:
        return False, f"خطا در اتصال:\n{e}"


@contextmanager
def db():
    conn = connect()
    try:
        yield conn.cursor()
        conn.commit()
    except pyodbc.Error as e:
        conn.rollback()
        raise DBError(f"خطای دیتابیس:\n{e}") from e
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _dicts(cur):
    if cur.description is None:
        return []
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


# ═══════════════════════════════════════════════════════════════
# بخش ۲: رمز عبور و نقش‌ها
# ═══════════════════════════════════════════════════════════════

_ITER = 200_000


def hash_password(pw):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), _ITER).hex()
    return f"pbkdf2${_ITER}${salt}${dk}"


def verify_password(pw, stored):
    stored = (stored or "").strip()
    if not stored:
        return False
    if stored.startswith("pbkdf2$"):
        try:
            _, it, salt, dk = stored.split("$")
            test = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it)).hex()
        except ValueError:
            return False
        return hmac.compare_digest(test.encode(), dk.encode())
    return hmac.compare_digest(pw.encode(), stored.encode())


ROLE_MANAGER, ROLE_TESTER, ROLE_DEV = "Manager", "Tester", "Developer"
ROLES = {ROLE_MANAGER: "مدیر تولید", ROLE_TESTER: "تستر", ROLE_DEV: "توسعه‌دهنده"}
STATUSES = ["Open", "In Progress", "Testing", "Ready for Re-test", "Resolved", "Re-Opened", "Rejected", "Closed", "Cancelled"]
SEVERITIES = ["Low", "Medium", "High", "Critical"]
BUG_TYPES = {"Bug": "باگ", "Feature": "توسعه", "Suggestion": "پیشنهاد"}
STATUS_DRAFT = "Draft"

STATUS_GROUPS = {
    "new": ["Open", "Re-Opened"],
    "active": ["In Progress", "Testing", "Ready for Re-test"],
    "done": ["Resolved", "Closed"],
    "dropped": ["Rejected", "Cancelled"],
}

STATUS_BY_ROLE = {
    ROLE_MANAGER: STATUSES,
    ROLE_DEV: ["In Progress", "Testing", "Ready for Re-test", "Resolved", "Rejected"],
    ROLE_TESTER: ["Testing", "Re-Opened", "Closed", "Cancelled"],
}


def can_assign(user): return user["role"] == ROLE_MANAGER
def can_manage_settings(user): return user["role"] == ROLE_MANAGER
def can_edit_bug(user, bug): return user["role"] == ROLE_MANAGER or bug["creator_id"] == user["id"]


def allowed_statuses(user, bug):
    if bug.get("is_draft"):
        return []
    if user["role"] == ROLE_DEV and bug["assignee_id"] != user["id"]:
        return []
    return [s for s in STATUS_BY_ROLE.get(user["role"], []) if s != bug["status"]]


def _require(cond, msg):
    if not cond:
        raise AccessDenied(msg)


def authenticate(username, password):
    with db() as cur:
        cur.execute("SELECT UserID, Username, UserRole, Password, IsActive FROM dbo.Users WHERE Username=?",
                    username.strip())
        r = cur.fetchone()
        if not r or not r.IsActive or not verify_password(password, r.Password):
            return None
        if not (r.Password or "").strip().startswith("pbkdf2$"):
            cur.execute("UPDATE dbo.Users SET Password=? WHERE UserID=?", hash_password(password), r.UserID)
        return {"id": r.UserID, "username": r.Username, "role": r.UserRole}


# ═══════════════════════════════════════════════════════════════
# بخش ۳: مدیریت کاربران
# ═══════════════════════════════════════════════════════════════

def list_users(active_only=False):
    sql = "SELECT UserID AS id, Username AS username, UserRole AS role, IsActive AS active FROM dbo.Users"
    if active_only:
        sql += " WHERE IsActive = 1"
    with db() as cur:
        cur.execute(sql + " ORDER BY Username")
        return _dicts(cur)


def create_user(user, username, password, role):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    if not username or not password:
        raise ValidationError("نام کاربری و رمز الزامی است.")
    with db() as cur:
        cur.execute("SELECT 1 FROM dbo.Users WHERE Username=?", username)
        if cur.fetchone():
            raise ValidationError("نام کاربری تکراری است.")
        cur.execute("INSERT INTO dbo.Users (Username, Password, UserRole) VALUES (?, ?, ?)",
                    username, hash_password(password), role)


def update_user(user, user_id, username, role, password=None):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    if not username:
        raise ValidationError("نام کاربری الزامی است.")
    if role not in ROLES:
        raise ValidationError("نقش نامعتبر است.")
    with db() as cur:
        cur.execute("SELECT 1 FROM dbo.Users WHERE Username=? AND UserID<>?", username, user_id)
        if cur.fetchone():
            raise ValidationError("نام کاربری تکراری است.")
        cur.execute("UPDATE dbo.Users SET Username=?, UserRole=? WHERE UserID=?", username, role, user_id)
        if password:
            cur.execute("UPDATE dbo.Users SET Password=? WHERE UserID=?", hash_password(password), user_id)


def delete_user(user, user_id):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    if user_id == user["id"]:
        raise ValidationError("خودتان را نمی‌توانید حذف کنید.")
    with db() as cur:
        cur.execute("SELECT COUNT(*) FROM dbo.Bugs WHERE CreatorID=? OR AssignedToUserID=?", user_id, user_id)
        if cur.fetchone()[0] > 0:
            raise ValidationError("این کاربر در باگ‌ها استفاده شده و قابل حذف نیست.")
        cur.execute("DELETE FROM dbo.Users WHERE UserID=?", user_id)


def toggle_user_active(user, user_id, active):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    if user_id == user["id"] and not active:
        raise ValidationError("خودتان را نمی‌توانید غیرفعال کنید.")
    with db() as cur:
        cur.execute("UPDATE dbo.Users SET IsActive=? WHERE UserID=?", 1 if active else 0, user_id)


# ═══════════════════════════════════════════════════════════════
# بخش ۴: کاتالوگ‌ها (نرم‌افزار، تیم، دسته‌بندی)
# ═══════════════════════════════════════════════════════════════

_CATALOGS = {"software": ("Softwares", "SoftwareID"), "team": ("Teams", "TeamID")}


def list_catalog(kind, active_only=True):
    table, idcol = _CATALOGS[kind]
    sql = f"SELECT {idcol} AS id, Name AS name, IsActive AS active FROM dbo.{table}"
    if active_only:
        sql += " WHERE IsActive = 1"
    with db() as cur:
        cur.execute(sql + " ORDER BY Name")
        return _dicts(cur)


def save_catalog_item(user, kind, name, item_id=None):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    name = (name or "").strip()
    if not name:
        raise ValidationError("نام خالی است.")
    table, idcol = _CATALOGS[kind]
    with db() as cur:
        if item_id is None:
            cur.execute(f"INSERT INTO dbo.{table} (Name) VALUES (?)", name)
        else:
            cur.execute(f"UPDATE dbo.{table} SET Name=? WHERE {idcol}=?", name, item_id)


def update_software(user, software_id, name):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    if not name:
        raise ValidationError("نام نرم‌افزار الزامی است.")
    with db() as cur:
        cur.execute("SELECT Name FROM dbo.Softwares WHERE SoftwareID=?", software_id)
        old = cur.fetchone()
        if not old:
            raise ValidationError("نرم‌افزار یافت نشد.")
        old_name = old[0]
        cur.execute("UPDATE dbo.Softwares SET Name=? WHERE SoftwareID=?", name, software_id)
        if old_name != name:
            cur.execute("UPDATE dbo.Bugs SET Module_L1=? WHERE Module_L1=?", name, old_name)


def delete_software(user, software_id):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    with db() as cur:
        cur.execute("SELECT Name FROM dbo.Softwares WHERE SoftwareID=?", software_id)
        row = cur.fetchone()
        if not row:
            raise ValidationError("نرم‌افزار یافت نشد.")
        name = row[0]
        cur.execute("SELECT COUNT(*) FROM dbo.Bugs WHERE Module_L1=?", name)
        if cur.fetchone()[0] > 0:
            raise ValidationError("این نرم‌افزار در باگ‌ها استفاده شده و قابل حذف نیست.")
        cur.execute("DELETE FROM dbo.SoftwareCategories WHERE SoftwareID=?", software_id)
        cur.execute("DELETE FROM dbo.Softwares WHERE SoftwareID=?", software_id)


def list_categories(software=None):
    sql = ("SELECT DISTINCT c.Name FROM dbo.SoftwareCategories c "
           "JOIN dbo.Softwares s ON s.SoftwareID = c.SoftwareID WHERE c.IsActive = 1")
    params = []
    if software:
        sql += " AND s.Name = ?"
        params.append(software)
    with db() as cur:
        cur.execute(sql + " ORDER BY c.Name", *params)
        return [r[0] for r in cur.fetchall()]


def list_category_items(software_id):
    with db() as cur:
        cur.execute("SELECT CategoryID AS id, Name AS name FROM dbo.SoftwareCategories "
                    "WHERE SoftwareID=? AND IsActive=1 ORDER BY Name", software_id)
        return _dicts(cur)


def save_category(user, software_id, name, category_id=None):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    name = (name or "").strip()
    if not name:
        raise ValidationError("نام بخش خالی است.")
    with db() as cur:
        cur.execute("SELECT Name FROM dbo.Softwares WHERE SoftwareID=?", software_id)
        soft = cur.fetchone()
        if not soft:
            raise ValidationError("نرم‌افزار یافت نشد.")
        cur.execute("SELECT 1 FROM dbo.SoftwareCategories WHERE SoftwareID=? AND Name=? AND CategoryID<>?",
                    software_id, name, category_id or 0)
        if cur.fetchone():
            raise ValidationError("این بخش قبلاً برای این نرم‌افزار تعریف شده است.")
        if category_id is None:
            cur.execute("INSERT INTO dbo.SoftwareCategories (SoftwareID, Name) VALUES (?, ?)", software_id, name)
        else:
            cur.execute("SELECT Name FROM dbo.SoftwareCategories WHERE CategoryID=? AND SoftwareID=?",
                        category_id, software_id)
            old = cur.fetchone()
            if not old:
                raise ValidationError("بخش یافت نشد.")
            cur.execute("UPDATE dbo.SoftwareCategories SET Name=? WHERE CategoryID=?", name, category_id)
            if old[0] != name:
                cur.execute("UPDATE dbo.Bugs SET Category=? WHERE Module_L1=? AND Category=?",
                            name, soft[0], old[0])


def delete_category(user, category_id):
    _require(can_manage_settings(user), "دسترسی ندارید.")
    with db() as cur:
        cur.execute("SELECT c.Name, s.Name FROM dbo.SoftwareCategories c "
                    "JOIN dbo.Softwares s ON s.SoftwareID=c.SoftwareID WHERE c.CategoryID=?", category_id)
        row = cur.fetchone()
        if not row:
            raise ValidationError("بخش یافت نشد.")
        cur.execute("SELECT COUNT(*) FROM dbo.Bugs WHERE Module_L1=? AND Category=?", row[1], row[0])
        if cur.fetchone()[0] > 0:
            raise ValidationError("این بخش در باگ‌ها استفاده شده و قابل حذف نیست.")
        cur.execute("DELETE FROM dbo.SoftwareCategories WHERE CategoryID=?", category_id)


def _validate_category(cur, software, category, required):
    category = (category or "").strip() or None
    if not software:
        return None
    cur.execute("SELECT c.Name FROM dbo.SoftwareCategories c "
                "JOIN dbo.Softwares s ON s.SoftwareID=c.SoftwareID "
                "WHERE s.Name=? AND c.IsActive=1", software)
    names = [r[0] for r in cur.fetchall()]
    if not names:
        return None
    if not category:
        if required:
            raise ValidationError("بخش اصلی نرم‌افزار (دسته‌بندی) را انتخاب کنید.")
        return None
    if category not in names:
        raise ValidationError("این دسته‌بندی برای نرم‌افزار انتخاب‌شده تعریف نشده است.")
    return category


# ═══════════════════════════════════════════════════════════════
# بخش ۵: تاریخچه و رویدادهای گردش کار
# ═══════════════════════════════════════════════════════════════

_EDIT_LABELS = {"دسته‌بندی", "نوع", "عنوان", "توضیحات", "نرم‌افزار", "تیم", "اهمیت", "مسیر ماژول"}


def _log(cur, bug_id, user_id, change_type, old="", new=""):
    cur.execute("INSERT INTO dbo.BugHistory (BugID, ChangedBy, ChangeType, OldValue, NewValue) "
                "VALUES (?,?,?,?,?)", bug_id, user_id, change_type, str(old)[:250], str(new)[:250])


def describe_change(change_type, old, new):
    old, new = old or "", new or ""
    if change_type == "Create":
        return "باگ ثبت شد."
    if change_type == "Status":
        return f"وضعیت از «{old}» به «{new}» تغییر کرد."
    if change_type == "Assign":
        return f"مسئول از «{old or 'بدون مسئول'}» به «{new or 'بدون مسئول'}» تغییر کرد."
    if change_type == "Comment":
        return "کامنت: " + (new[:40] + "…" if len(new) > 40 else new)
    if change_type == "Edit":
        label, _, _ = old.partition("|")
        return f"«{label}» ویرایش شد." if label in _EDIT_LABELS else "اطلاعات ویرایش شد."
    return change_type


def bug_history(bug_id, user=None):
    ensure_upgrade_schema()
    _check_bug_access(user, get_bug(bug_id, user))
    with db() as cur:
        cur.execute("""
            SELECT * FROM (
                SELECT h.ChangeType AS change_type, h.OldValue AS old_value, h.NewValue AS new_value,
                       u.Username AS username, h.ChangeDate AS changed_at
                FROM dbo.BugHistory h JOIN dbo.Users u ON h.ChangedBy = u.UserID
                WHERE h.BugID = ?
                UNION ALL
                SELECT w.EventType AS change_type, '' AS old_value, ISNULL(w.Note,'') AS new_value,
                       ISNULL(u.Username,N'سیستم') AS username, w.CreatedAt AS changed_at
                FROM dbo.WorkflowEvents w LEFT JOIN dbo.Users u ON u.UserID=w.ActorUserID
                WHERE w.BugID=? AND w.EventType IN ('view','attachment','comment')
            ) activity ORDER BY changed_at DESC""", bug_id, bug_id)
        rows = _dicts(cur)
    for r in rows:
        if r["change_type"] == "view":
            r["text"] = "جزئیات باگ مشاهده شد."
        elif r["change_type"] == "attachment":
            r["text"] = "پیوست جدید: " + (r["new_value"] or "")
        elif r["change_type"] == "comment":
            r["text"] = "کامنت: " + (r["new_value"] or "")
        else:
            r["text"] = describe_change(r["change_type"], r["old_value"], r["new_value"])
    return rows


def timeline(limit=20, user=None):
    sql = f"""
        SELECT TOP {int(limit)} * FROM (
            SELECT h.BugID AS bug_id, b.Title AS title, h.ChangeType AS change_type,
                   h.OldValue AS old_value, h.NewValue AS new_value, u.Username AS username,
                   h.ChangeDate AS changed_at
            FROM dbo.BugHistory h
            JOIN dbo.Bugs b ON h.BugID = b.BugID
            JOIN dbo.Users u ON h.ChangedBy = u.UserID
            UNION ALL
            SELECT b.BugID AS bug_id, b.Title AS title, 'Create' AS change_type,
                   '' AS old_value, '' AS new_value, u.Username AS username,
                   b.CreatedAt AS changed_at
            FROM dbo.Bugs b
            JOIN dbo.Users u ON b.CreatorID = u.UserID
            WHERE NOT EXISTS (SELECT 1 FROM dbo.BugHistory h WHERE h.BugID = b.BugID)
        ) t
        JOIN dbo.Bugs bx ON bx.BugID = t.bug_id
        WHERE bx.IsDraft = 0 """
    vis_sql, vis_params = _visibility_clause(user, "bx")
    sql += vis_sql + " ORDER BY changed_at DESC"
    with db() as cur:
        cur.execute(sql, *vis_params)
        rows = _dicts(cur)
    for r in rows:
        r["text"] = describe_change(r["change_type"], r["old_value"], r["new_value"])
    return rows


# ═══════════════════════════════════════════════════════════════
# بخش ۶: باگ‌ها (کوئری پایه مشترک)
# ═══════════════════════════════════════════════════════════════

_BUG_COLUMNS = """
    b.BugID AS id, b.Title AS title, b.Description AS description,
    b.Module_L1 AS software, b.Category AS category, b.BugType AS bug_type, b.IsDraft AS is_draft,
    b.Module_L2, b.Module_L3, b.Module_L4, b.Module_L5,
    b.AssignedTeam AS team, b.Severity AS severity, b.Status AS status,
    b.CreatorID AS creator_id, b.VerifierID AS verifier_id, c.Username AS creator,
    b.CreatedAt AS created_at, b.AssignedToUserID AS assignee_id, a.Username AS assignee,
    (SELECT MAX(h.ChangeDate) FROM dbo.BugHistory h WHERE h.BugID = b.BugID) AS last_change
"""
_BUG_JOINS = """
    LEFT JOIN dbo.Users c ON b.CreatorID = c.UserID
    LEFT JOIN dbo.Users a ON b.AssignedToUserID = a.UserID
"""
_BUG_SELECT = f"SELECT {_BUG_COLUMNS} FROM dbo.Bugs b {_BUG_JOINS}"


def _shape(bug):
    bug["modules"] = [bug.pop(f"Module_L{i}") for i in range(2, 6)]
    bug["path"] = " > ".join(m for m in bug["modules"] if m)
    return bug


def _load_bug(cur, bug_id):
    cur.execute(_BUG_SELECT + " WHERE b.BugID = ?", bug_id)
    rows = _dicts(cur)
    if not rows:
        raise ValidationError("باگ یافت نشد.")
    return _shape(rows[0])


def get_bug(bug_id, user=None):
    with db() as cur:
        bug = _load_bug(cur, bug_id)
        _check_bug_access(user, bug)
        return bug


def _qmarks(items): return ",".join("?" * len(items))


def list_bugs(user, search="", software=None, category=None, bug_type=None, team=None,
              status=None, severity=None, assignee_id=None, creator_id=None,
              start_date=None, end_date=None, quick="all", limit=500):
    sql = _BUG_SELECT + " WHERE b.IsDraft = 0"
    params = []
    vis_sql, vis_params = _visibility_clause(user, "b")
    sql += vis_sql
    params.extend(vis_params)
    if search:
        sql += (" AND (b.Title LIKE ? OR b.Description LIKE ? OR CAST(b.BugID AS VARCHAR(20)) = ? "
                "OR b.Module_L2 LIKE ? OR b.Module_L3 LIKE ? OR b.Category LIKE ?)")
        params += [f"%{search}%", f"%{search}%", search, f"%{search}%", f"%{search}%", f"%{search}%"]
    if software: sql += " AND b.Module_L1 = ?"; params.append(software)
    if category: sql += " AND b.Category = ?"; params.append(category)
    if bug_type: sql += " AND b.BugType = ?"; params.append(bug_type)
    if team: sql += " AND b.AssignedTeam = ?"; params.append(team)
    if status: sql += " AND b.Status = ?"; params.append(status)
    if severity: sql += " AND b.Severity = ?"; params.append(severity)
    if assignee_id: sql += " AND b.AssignedToUserID = ?"; params.append(assignee_id)
    if creator_id: sql += " AND b.CreatorID = ?"; params.append(creator_id)
    if start_date: sql += " AND b.CreatedAt >= ?"; params.append(start_date)
    if end_date: sql += " AND b.CreatedAt <= ?"; params.append(end_date)

    if quick == "new":
        sql += f" AND b.Status IN ({_qmarks(STATUS_GROUPS['new'])})"; params += STATUS_GROUPS["new"]
    elif quick == "unassigned":
        closed = STATUS_GROUPS["done"] + STATUS_GROUPS["dropped"]
        sql += f" AND b.AssignedToUserID IS NULL AND b.Status NOT IN ({_qmarks(closed)})"; params += closed
    elif quick == "mine":
        sql += " AND b.AssignedToUserID = ?"; params.append(user["id"])
    elif quick in STATUSES:
        sql += " AND b.Status = ?"; params.append(quick)

    limit = max(1, min(int(limit), 2000))
    sql = sql.replace("SELECT b.BugID", f"SELECT TOP {limit} b.BugID", 1) + " ORDER BY b.BugID DESC"
    with db() as cur:
        cur.execute(sql, *params)
        return [_shape(r) for r in _dicts(cur)]


def board_data(user, limit=2000, **filters):
    """برگرداندن باگ‌ها گروه‌بندی شده بر اساس وضعیت برای نمایش در بورد کانبان."""
    bugs = list_bugs(user, limit=limit, **filters)
    columns = {status: [] for status in STATUSES}
    for b in bugs:
        if b["status"] in columns:
            columns[b["status"]].append(b)
    return columns


def quick_counts(user):
    closed = STATUS_GROUPS["done"] + STATUS_GROUPS["dropped"]
    new = STATUS_GROUPS["new"]
    vis_sql, vis_params = _visibility_clause(user, "b")
    sql = f"""
        SELECT COUNT(*), SUM(CASE WHEN b.Status IN ({_qmarks(new)}) THEN 1 ELSE 0 END),
               SUM(CASE WHEN b.AssignedToUserID IS NULL AND b.Status NOT IN ({_qmarks(closed)}) THEN 1 ELSE 0 END),
               SUM(CASE WHEN b.AssignedToUserID = ? THEN 1 ELSE 0 END)
        FROM dbo.Bugs b WHERE b.IsDraft = 0{vis_sql}"""
    with db() as cur:
        cur.execute(sql, *new, *closed, user["id"], *vis_params)
        r = cur.fetchone()
    return {"all": r[0] or 0, "new": r[1] or 0, "unassigned": r[2] or 0, "mine": r[3] or 0}


def dashboard_stats(user=None):
    with db() as cur:
        vis_sql, vis_params = _visibility_clause(user, "b")
        cur.execute("SELECT b.Status, COUNT(*) FROM dbo.Bugs b WHERE b.IsDraft = 0" + vis_sql +
                    " GROUP BY b.Status", *vis_params)
        counts = {r[0]: r[1] for r in cur.fetchall()}
    stats = {g: sum(counts.get(s, 0) for s in sts) for g, sts in STATUS_GROUPS.items()}
    stats["total"] = sum(counts.values())
    stats["open"] = stats["new"] + stats["active"]
    stats["closed"] = stats["done"] + stats["dropped"]
    stats["reopened"] = counts.get("Re-Opened", 0) + counts.get("Ready for Re-test", 0)
    return stats


def module_suggestions():
    out = []
    with db() as cur:
        for i in range(2, 6):
            cur.execute(f"SELECT DISTINCT Module_L{i} FROM dbo.Bugs WHERE Module_L{i} IS NOT NULL ORDER BY 1")
            out.append([r[0] for r in cur.fetchall()])
    return out


def _username(cur, user_id):
    cur.execute("SELECT Username FROM dbo.Users WHERE UserID=? AND IsActive=1", user_id)
    r = cur.fetchone()
    return r[0] if r else None


def _validate_bug_fields(severity, bug_type):
    if severity not in SEVERITIES:
        raise ValidationError("اهمیت نامعتبر است.")
    if bug_type not in BUG_TYPES:
        raise ValidationError("نوع نامعتبر است.")


def _normalize_modules(modules):
    mods = (list(modules or []) + [None] * 4)[:4]
    return [(m or "").strip() or None for m in mods]


def create_bug(user, title, description, software, category, modules, team, severity,
               bug_type="Bug", assignee_id=None, is_draft=False):
    _require(can_create_bug(user), "اجازه ثبت باگ ندارید.")
    title, description = (title or "").strip(), (description or "").strip()
    if is_draft:
        if not (title and software):
            raise ValidationError("برای چرک‌نویس حداقل عنوان و نرم‌افزار لازم است.")
        assignee_id = None
    elif not (title and description and software):
        raise ValidationError("عنوان، نرم‌افزار و توضیحات الزامی است.")
    _validate_bug_fields(severity, bug_type)
    if assignee_id:
        _require(can_assign(user), "دسترسی ندارید.")

    mods = _normalize_modules(modules)

    with db() as cur:
        category = _validate_category(cur, software, category, required=not is_draft)
        cur.execute("""
            SET NOCOUNT ON;
            INSERT INTO dbo.Bugs (Title, Description, Module_L1, Category, BugType,
                                  Module_L2, Module_L3, Module_L4, Module_L5,
                                  AssignedTeam, Severity, Status, CreatorID, AssignedToUserID,
                                  AssignedAt, IsDraft)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?);
            SELECT CAST(SCOPE_IDENTITY() AS INT);""",
                    title, description, software, category, bug_type, *mods,
                    team or None, severity, STATUS_DRAFT if is_draft else "Open",
                    user["id"], assignee_id, datetime.now() if assignee_id else None,
                    1 if is_draft else 0)
        bug_id = cur.fetchone()[0]
        if not is_draft:
            _log(cur, bug_id, user["id"], "Create", "", "ایجاد شد")
            _workflow_event(cur, bug_id, user["id"], "created", None, "Open", None,
                            assignee_id, team, "ثبت اولیه باگ")
            if assignee_id:
                name = _username(cur, assignee_id)
                if not name:
                    raise ValidationError("کاربر یافت نشد.")
                _log(cur, bug_id, user["id"], "Assign", "", name)
        return bug_id


_EDIT_FIELDS = {
    "category": ("Category", "دسته‌بندی"),
    "bug_type": ("BugType", "نوع"),
    "title": ("Title", "عنوان"),
    "description": ("Description", "توضیحات"),
    "software": ("Module_L1", "نرم‌افزار"),
    "team": ("AssignedTeam", "تیم"),
    "severity": ("Severity", "اهمیت"),
}
_EDIT_REQUIRED = {"title", "software", "description"}


def update_bug(user, bug_id, **changes):
    with db() as cur:
        bug = _load_bug(cur, bug_id)
        _require(can_edit_bug(user, bug), "دسترسی ندارید.")
        is_draft = bool(bug.get("is_draft"))
        if "bug_type" in changes and changes["bug_type"] not in BUG_TYPES:
            raise ValidationError("نوع نامعتبر است.")
        if "software" in changes or "category" in changes:
            soft = (changes.get("software", bug["software"]) or "").strip()
            changes["category"] = _validate_category(
                cur, soft, changes.get("category", bug["category"]), required=not is_draft)
        sets, params = [], []
        for key, new in changes.items():
            if key == "modules":
                continue
            col, label = _EDIT_FIELDS[key]
            new = (new or "").strip()
            if key != "description":
                new = new or None
            old = bug.get(key)
            if (old or None) == (new or None):
                continue
            if key in _EDIT_REQUIRED and not new and not (is_draft and key == "description"):
                raise ValidationError(f"«{label}» الزامی است.")
            sets.append(f"{col}=?")
            params.append(new)
            if not is_draft:
                _log(cur, bug_id, user["id"], "Edit", f"{label}|{old or ''}", new or "")
        if "modules" in changes:
            new_mods = _normalize_modules(changes["modules"])
            old_mods = bug.get("modules", [None] * 4)
            if old_mods != new_mods:
                for i, (o, n) in enumerate(zip(old_mods, new_mods), start=2):
                    if o != n:
                        sets.append(f"Module_L{i}=?")
                        params.append(n)
                if not is_draft:
                    _log(cur, bug_id, user["id"], "Edit", f"مسیر ماژول|{bug['path']}",
                         " > ".join(m for m in new_mods if m))
        if sets:
            cur.execute(f"UPDATE dbo.Bugs SET {', '.join(sets)} WHERE BugID=?", *params, bug_id)
            if not is_draft:
                _workflow_event(cur, bug_id, user["id"], "edit", note="ویرایش اطلاعات باگ")


def change_status(user, bug_id, new_status):
    with db() as cur:
        bug = _load_bug(cur, bug_id)
        if new_status not in allowed_statuses(user, bug):
            raise AccessDenied("دسترسی ندارید.")
        cur.execute("UPDATE dbo.Bugs SET Status=? WHERE BugID=?", new_status, bug_id)
        _log(cur, bug_id, user["id"], "Status", bug["status"], new_status)
        _workflow_event(cur, bug_id, user["id"], "status", bug["status"], new_status,
                        bug["assignee_id"], bug["assignee_id"], bug["team"], "تغییر وضعیت")
        _notify_reporter(cur, bug_id, user["id"], f"وضعیت باگ به {new_status} تغییر کرد.")
        if bug["assignee_id"] and bug["assignee_id"] != user["id"]:
            cur.execute("INSERT INTO dbo.BugNotifications (BugID, UserID, Message) VALUES (?,?,?)",
                        bug_id, bug["assignee_id"], f"وضعیت باگ #{bug_id} به {new_status} تغییر کرد.")


def assign_bug(user, bug_id, assignee_id):
    _require(can_assign(user), "دسترسی ندارید.")
    with db() as cur:
        bug = _load_bug(cur, bug_id)
        if bug.get("is_draft"):
            raise ValidationError("چرک‌نویس را ابتدا امضا و ارسال کنید، بعد می‌توانید مسئول تعیین کنید.")
        if bug["assignee_id"] == assignee_id:
            return
        new_name = ""
        if assignee_id:
            new_name = _username(cur, assignee_id)
            if not new_name:
                raise ValidationError("کاربر یافت نشد.")
        cur.execute("UPDATE dbo.Bugs SET AssignedToUserID=?, AssignedAt=? WHERE BugID=?",
                    assignee_id, datetime.now() if assignee_id else None, bug_id)
        _log(cur, bug_id, user["id"], "Assign", bug["assignee"] or "", new_name)
        _workflow_event(cur, bug_id, user["id"], "assign", bug["status"], bug["status"],
                        bug["assignee_id"], assignee_id, bug["team"],
                        f"تخصیص به {new_name or 'بدون مسئول'}")
        _notify_reporter(cur, bug_id, user["id"], f"مسئول باگ تغییر کرد: {new_name or 'بدون مسئول'}")
        if assignee_id:
            cur.execute("INSERT INTO dbo.BugNotifications (BugID, UserID, Message) VALUES (?,?,?)",
                        bug_id, assignee_id, f"شما به عنوان مسئول باگ #{bug_id} انتخاب شدید.")


def assign_bugs(user, bug_ids, assignee_id):
    for bid in bug_ids:
        assign_bug(user, bid, assignee_id)


# ═══════════════════════════════════════════════════════════════
# بخش ۷: کامنت‌ها
# ═══════════════════════════════════════════════════════════════

def list_comments(bug_id, user=None):
    _check_bug_access(user, get_bug(bug_id, user))
    with db() as cur:
        cur.execute("""SELECT u.Username AS username, c.CommentText AS text, c.CreatedAt AS created_at
            FROM dbo.Comments c JOIN dbo.Users u ON c.UserID = u.UserID
            WHERE c.BugID = ? ORDER BY c.CommentID""", bug_id)
        return _dicts(cur)


def add_comment(user, bug_id, text):
    _check_bug_access(user, get_bug(bug_id, user))
    text = (text or "").strip()
    if not text:
        raise ValidationError("متن خالی است.")
    with db() as cur:
        cur.execute("INSERT INTO dbo.Comments (BugID, UserID, CommentText) VALUES (?,?,?)",
                    bug_id, user["id"], text)
        _log(cur, bug_id, user["id"], "Comment", "", text)
        _workflow_event(cur, bug_id, user["id"], "comment", note="ثبت کامنت")
        _notify_reporter(cur, bug_id, user["id"], "برای باگ شما کامنت جدید ثبت شد.")


# ═══════════════════════════════════════════════════════════════
# بخش ۸: گزارش‌گیری
# ═══════════════════════════════════════════════════════════════

def get_report_data(start_date=None, end_date=None, team=None, software=None, status=None,
                    severity=None, assignee_id=None, creator_id=None, only_open=False,
                    user=None, bug_type=None, category=None):
    sql = f"""
        SELECT {_BUG_COLUMNS.replace(' AS id', '').replace(' AS title', '').replace(' AS description', '')}
        FROM dbo.Bugs b {_BUG_JOINS}
        WHERE b.IsDraft = 0
    """
    params = []
    vis_sql, vis_params = _visibility_clause(user, "b")
    sql += vis_sql
    params.extend(vis_params)
    if start_date: sql += " AND b.CreatedAt >= ?"; params.append(start_date)
    if end_date: sql += " AND b.CreatedAt <= ?"; params.append(end_date)
    if team: sql += " AND b.AssignedTeam = ?"; params.append(team)
    if software: sql += " AND b.Module_L1 = ?"; params.append(software)
    if category: sql += " AND b.Category = ?"; params.append(category)
    if bug_type: sql += " AND b.BugType = ?"; params.append(bug_type)
    if status: sql += " AND b.Status = ?"; params.append(status)
    if severity: sql += " AND b.Severity = ?"; params.append(severity)
    if assignee_id: sql += " AND b.AssignedToUserID = ?"; params.append(assignee_id)
    if creator_id: sql += " AND b.CreatorID = ?"; params.append(creator_id)
    if only_open:
        closed = STATUS_GROUPS["done"] + STATUS_GROUPS["dropped"]
        sql += f" AND b.Status NOT IN ({_qmarks(closed)})"; params.extend(closed)
    sql += " ORDER BY b.BugID DESC"
    with db() as cur:
        cur.execute(sql, *params)
        rows = _dicts(cur)
        for r in rows:
            mods = [r.pop(f"Module_L{i}") for i in range(2, 6)]
            r["Path"] = " > ".join(m for m in mods if m)
        return rows


def delete_bug(user, bug_id):
    with db() as cur:
        bug = _load_bug(cur, bug_id)
    if bug.get("is_draft"):
        _require(user["role"] == ROLE_MANAGER or bug["creator_id"] == user["id"],
                 "فقط صاحب چرک‌نویس یا مدیر می‌تواند آن را حذف کند.")
    elif user["role"] not in (ROLE_TESTER, ROLE_MANAGER):
        raise AccessDenied("فقط تستر و مدیر می‌توانند باگ را حذف کنند.")
    with db() as cur:
        try:
            cur.execute("SELECT StoredName FROM dbo.BugAttachments WHERE BugID=?", bug_id)
            stored_files = [r[0] for r in cur.fetchall()]
            cur.execute("DELETE FROM dbo.BugAttachments WHERE BugID=?", bug_id)
            cur.execute("DELETE FROM dbo.BugNotifications WHERE BugID=?", bug_id)
            cur.execute("DELETE FROM dbo.WorkflowEvents WHERE BugID=?", bug_id)
        except pyodbc.ProgrammingError:
            stored_files = []
        cur.execute("DELETE FROM dbo.Comments WHERE BugID=?", bug_id)
        cur.execute("DELETE FROM dbo.BugHistory WHERE BugID=?", bug_id)
        cur.execute("DELETE FROM dbo.Bugs WHERE BugID=?", bug_id)
    for name in stored_files:
        try:
            os.remove(os.path.join(ATTACHMENT_DIR, name))
        except OSError:
            pass


# ═══════════════════════════════════════════════════════════════
# بخش ۹: اسکیمای نسخه ۲، تنظیمات، اعلان‌ها
# ═══════════════════════════════════════════════════════════════

ATTACHMENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "attachments")

_UPGRADE_STATEMENTS = [
    """IF OBJECT_ID('dbo.BugNotifications','U') IS NULL
    CREATE TABLE dbo.BugNotifications (
        NotificationID BIGINT IDENTITY(1,1) PRIMARY KEY, BugID INT NULL, UserID INT NOT NULL,
        Message NVARCHAR(500) NOT NULL,
        CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_BugNotifications_Created DEFAULT SYSDATETIME(),
        ReadAt DATETIME2 NULL,
        CONSTRAINT FK_BugNotifications_User FOREIGN KEY(UserID) REFERENCES dbo.Users(UserID))""",
    """IF OBJECT_ID('dbo.AppSettings','U') IS NULL
    CREATE TABLE dbo.AppSettings (
        AppId INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        [Key] NVARCHAR(100) NOT NULL UNIQUE,
        [Value] NVARCHAR(MAX) NULL,
        [Name] NVARCHAR(200) NULL)""",
    """IF OBJECT_ID('dbo.WorkflowEvents','U') IS NULL
    CREATE TABLE dbo.WorkflowEvents (
        EventID BIGINT IDENTITY(1,1) PRIMARY KEY, BugID INT NOT NULL, ActorUserID INT NULL,
        EventType NVARCHAR(40) NOT NULL, FromStatus NVARCHAR(30) NULL, ToStatus NVARCHAR(30) NULL,
        FromAssigneeID INT NULL, ToAssigneeID INT NULL, TeamName NVARCHAR(100) NULL,
        Note NVARCHAR(2000) NULL,
        CycleNo INT NOT NULL CONSTRAINT DF_WorkflowEvents_Cycle DEFAULT(1),
        CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_WorkflowEvents_Created DEFAULT SYSDATETIME(),
        CONSTRAINT FK_WorkflowEvents_Bugs FOREIGN KEY(BugID) REFERENCES dbo.Bugs(BugID),
        CONSTRAINT FK_WorkflowEvents_Actor FOREIGN KEY(ActorUserID) REFERENCES dbo.Users(UserID))""",
    """IF OBJECT_ID('dbo.BugAttachments','U') IS NULL
    CREATE TABLE dbo.BugAttachments (
        AttachmentID BIGINT IDENTITY(1,1) PRIMARY KEY, BugID INT NOT NULL, UploadedBy INT NOT NULL,
        OriginalName NVARCHAR(260) NOT NULL, StoredName NVARCHAR(100) NOT NULL,
        ContentType NVARCHAR(150) NULL, FileSize BIGINT NOT NULL,
        AttachmentKind NVARCHAR(20) NOT NULL CONSTRAINT DF_BugAttachments_Kind DEFAULT('file'),
        CodeLanguage NVARCHAR(40) NULL,
        CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_BugAttachments_Created DEFAULT SYSDATETIME(),
        CONSTRAINT FK_BugAttachments_Bugs FOREIGN KEY(BugID) REFERENCES dbo.Bugs(BugID),
        CONSTRAINT FK_BugAttachments_User FOREIGN KEY(UploadedBy) REFERENCES dbo.Users(UserID))""",
    """IF OBJECT_ID('dbo.ChatGroups','U') IS NULL
    CREATE TABLE dbo.ChatGroups (
        GroupID INT IDENTITY(1,1) PRIMARY KEY, GroupName NVARCHAR(100) NOT NULL,
        CreatedBy INT NOT NULL, CreatedAt DATETIME2 DEFAULT SYSDATETIME(), IsPrivate BIT DEFAULT 0,
        CONSTRAINT FK_ChatGroups_User FOREIGN KEY(CreatedBy) REFERENCES dbo.Users(UserID))""",
    """IF OBJECT_ID('dbo.ChatGroupMembers','U') IS NULL
    CREATE TABLE dbo.ChatGroupMembers (
        GroupID INT NOT NULL, UserID INT NOT NULL,
        JoinedAt DATETIME2 DEFAULT SYSDATETIME(), IsMuted BIT DEFAULT 0,
        PRIMARY KEY (GroupID, UserID),
        FOREIGN KEY (GroupID) REFERENCES dbo.ChatGroups(GroupID),
        FOREIGN KEY (UserID) REFERENCES dbo.Users(UserID))""",
    """IF OBJECT_ID('dbo.ChatMessages','U') IS NULL
    CREATE TABLE dbo.ChatMessages (
        MessageID BIGINT IDENTITY(1,1) PRIMARY KEY, GroupID INT NOT NULL, SenderID INT NOT NULL,
        MessageText NVARCHAR(MAX) NOT NULL, SentAt DATETIME2 DEFAULT SYSDATETIME(),
        FOREIGN KEY (GroupID) REFERENCES dbo.ChatGroups(GroupID),
        FOREIGN KEY (SenderID) REFERENCES dbo.Users(UserID))""",
    """IF NOT EXISTS (SELECT 1 FROM dbo.AppSettings WHERE [Key]='developers_can_view_all_bugs')
    INSERT dbo.AppSettings(AppId,[Key],[Value],[Name])
    SELECT ISNULL(MAX(AppId),0)+1,'developers_can_view_all_bugs','0',N'امکان مشاهده همه باگ‌ها توسط توسعه‌دهندگان'
    FROM dbo.AppSettings WITH (UPDLOCK,HOLDLOCK)""",
    """IF NOT EXISTS (SELECT 1 FROM dbo.AppSettings WHERE [Key]='developers_can_create_bugs')
    INSERT dbo.AppSettings(AppId,[Key],[Value],[Name])
    SELECT ISNULL(MAX(AppId),0)+1,'developers_can_create_bugs','0',N'امکان ثبت باگ توسط توسعه‌دهندگان'
    FROM dbo.AppSettings WITH (UPDLOCK,HOLDLOCK)""",
    """IF NOT EXISTS (SELECT 1 FROM dbo.AppSettings WHERE [Key]='testers_only_related_bugs')
    INSERT dbo.AppSettings(AppId,[Key],[Value],[Name])
    SELECT ISNULL(MAX(AppId),0)+1,'testers_only_related_bugs','1',N'تسترها فقط باگ‌های مرتبط با خود را ببینند'
    FROM dbo.AppSettings WITH (UPDLOCK,HOLDLOCK)""",
    """IF NOT EXISTS (SELECT 1 FROM dbo.AppSettings WHERE [Key]='developers_only_related_bugs')
    INSERT dbo.AppSettings(AppId,[Key],[Value],[Name])
    SELECT ISNULL(MAX(AppId),0)+1,'developers_only_related_bugs','1',N'توسعه‌دهندگان فقط باگ‌های تخصیص‌یافته به خود را ببینند'
    FROM dbo.AppSettings WITH (UPDLOCK,HOLDLOCK)""",
    """IF NOT EXISTS (SELECT * FROM sys.columns WHERE object_id = OBJECT_ID('dbo.Bugs') AND name = 'Category')
    ALTER TABLE dbo.Bugs ADD Category NVARCHAR(100) NULL""",
    """IF NOT EXISTS (SELECT * FROM sys.columns WHERE object_id = OBJECT_ID('dbo.Bugs') AND name = 'BugType')
    ALTER TABLE dbo.Bugs ADD BugType NVARCHAR(20) NOT NULL DEFAULT 'Bug'""",
    """IF NOT EXISTS (SELECT * FROM sys.columns WHERE object_id = OBJECT_ID('dbo.Bugs') AND name = 'IsDraft')
    ALTER TABLE dbo.Bugs ADD IsDraft BIT NOT NULL DEFAULT 0""",
    """IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name='CK_Status'
        AND parent_object_id=OBJECT_ID('dbo.Bugs') AND definition NOT LIKE '%Draft%')
    BEGIN
        ALTER TABLE dbo.Bugs DROP CONSTRAINT CK_Status;
        ALTER TABLE dbo.Bugs WITH NOCHECK ADD CONSTRAINT CK_Status CHECK (Status IN
            ('Open','In Progress','Testing','Ready for Re-test','Resolved','Re-Opened',
             'Rejected','Closed','Cancelled','Draft'));
    END""",
    """IF OBJECT_ID('dbo.SoftwareCategories','U') IS NULL
    CREATE TABLE dbo.SoftwareCategories (
        CategoryID INT IDENTITY(1,1) PRIMARY KEY, SoftwareID INT NOT NULL,
        Name NVARCHAR(100) NOT NULL,
        IsActive BIT NOT NULL CONSTRAINT DF_SoftwareCategories_Active DEFAULT 1,
        CONSTRAINT FK_SoftwareCategories_Software FOREIGN KEY(SoftwareID) REFERENCES dbo.Softwares(SoftwareID),
        CONSTRAINT UQ_SoftwareCategories UNIQUE(SoftwareID, Name))""",
]


def ensure_upgrade_schema():
    with db() as cur:
        for sql in _UPGRADE_STATEMENTS:
            cur.execute(sql)
        cur.execute("""IF NOT EXISTS (SELECT 1 FROM dbo.AppSettings WHERE [Key]='workflow_history_imported')
            BEGIN
                INSERT dbo.WorkflowEvents(BugID,ActorUserID,EventType,ToStatus,Note,CreatedAt)
                SELECT b.BugID,b.CreatorID,'created',b.Status,N'ثبت اولیه باگ',b.CreatedAt FROM dbo.Bugs b;
                INSERT dbo.WorkflowEvents(BugID,ActorUserID,EventType,FromStatus,ToStatus,Note,CreatedAt)
                SELECT h.BugID,h.ChangedBy,
                    CASE WHEN h.ChangeType='Status' THEN 'status'
                         WHEN h.ChangeType='Assign' THEN 'assign' ELSE 'legacy' END,
                    CASE WHEN h.ChangeType='Status' THEN h.OldValue END,
                    CASE WHEN h.ChangeType='Status' THEN h.NewValue END,
                    CONCAT(N'مهاجرت از تاریخچه قدیمی: ',ISNULL(h.ChangeType,N''),N' ',ISNULL(h.NewValue,N'')),
                    h.ChangeDate
                FROM dbo.BugHistory h;
                INSERT dbo.AppSettings(AppId,[Key],[Value],[Name])
                SELECT ISNULL(MAX(AppId),0)+1,'workflow_history_imported','1',N'وضعیت انتقال تاریخچه'
                FROM dbo.AppSettings WITH (UPDLOCK,HOLDLOCK);
            END""")


def get_app_settings(user=None):
    ensure_upgrade_schema()
    with db() as cur:
        cur.execute("SELECT [Key],[Value] FROM dbo.AppSettings")
        return {r[0]: str(r[1] or '0') == '1' for r in cur.fetchall()}


def save_app_settings(user, testers_only_related_bugs=True, developers_only_related_bugs=True,
                      developers_can_create_bugs=False):
    _require(can_manage_settings(user), "فقط مدیر می‌تواند تنظیمات دسترسی را تغییر دهد.")
    ensure_upgrade_schema()
    values = {
        "testers_only_related_bugs": "1" if testers_only_related_bugs else "0",
        "developers_only_related_bugs": "1" if developers_only_related_bugs else "0",
        "developers_can_view_all_bugs": "0" if developers_only_related_bugs else "1",
        "developers_can_create_bugs": "1" if developers_can_create_bugs else "0",
    }
    with db() as cur:
        for key, value in values.items():
            cur.execute("UPDATE dbo.AppSettings SET [Value]=? WHERE [Key]=?", value, key)
            if cur.rowcount == 0:
                cur.execute("INSERT dbo.AppSettings(AppId,[Key],[Value],[Name]) "
                            "SELECT ISNULL(MAX(AppId),0)+1,?,?,? FROM dbo.AppSettings WITH (UPDLOCK,HOLDLOCK)",
                            key, value, key)


def _tester_only_related():
    try:
        return get_app_settings().get("testers_only_related_bugs", True)
    except Exception:
        return True


def _developer_only_related():
    try:
        settings = get_app_settings()
        return settings.get("developers_only_related_bugs",
                            not settings.get("developers_can_view_all_bugs", False))
    except Exception:
        return True


def _visibility_clause(user, alias="b"):
    if not user:
        return "", []
    if user["role"] == ROLE_DEV and _developer_only_related():
        return f" AND {alias}.AssignedToUserID = ?", [user["id"]]
    if user["role"] == ROLE_TESTER and _tester_only_related():
        return f" AND ({alias}.CreatorID = ? OR {alias}.VerifierID = ?)", [user["id"], user["id"]]
    return "", []


def _developer_can_view_all():
    return not _developer_only_related()


def can_create_bug(user):
    if user["role"] in (ROLE_MANAGER, ROLE_TESTER):
        return True
    if user["role"] == ROLE_DEV:
        return get_app_settings().get("developers_can_create_bugs", False)
    return False


def _workflow_event(cur, bug_id, actor_id, event_type, from_status=None, to_status=None,
                    from_assignee=None, to_assignee=None, team=None, note=None):
    cur.execute("SELECT ISNULL(MAX(CycleNo),1) FROM dbo.WorkflowEvents WHERE BugID=?", bug_id)
    cycle = cur.fetchone()[0]
    if event_type == 'status' and to_status == 'Re-Opened':
        cycle += 1
    cur.execute("""INSERT dbo.WorkflowEvents
        (BugID,ActorUserID,EventType,FromStatus,ToStatus,FromAssigneeID,ToAssigneeID,TeamName,Note,CycleNo)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",
                bug_id, actor_id, event_type, from_status, to_status,
                from_assignee, to_assignee, team, (note or '')[:2000], cycle)


def _notify_reporter(cur, bug_id, actor_id, message):
    cur.execute("SELECT CreatorID FROM dbo.Bugs WHERE BugID=?", bug_id)
    row = cur.fetchone()
    if row and row[0] and row[0] != actor_id:
        cur.execute("INSERT dbo.BugNotifications(BugID,UserID,Message) VALUES(?,?,?)",
                    bug_id, row[0], message[:500])


def unread_notifications(user):
    ensure_upgrade_schema()
    with db() as cur:
        cur.execute("SELECT COUNT(*) FROM dbo.BugNotifications WHERE UserID=? AND ReadAt IS NULL", user['id'])
        return cur.fetchone()[0]


def list_notifications(user, mark_read=False):
    ensure_upgrade_schema()
    with db() as cur:
        cur.execute("""SELECT n.NotificationID AS id, n.BugID AS bug_id,
            ISNULL(b.Title, N'چت') AS title, n.Message AS message, n.CreatedAt AS created_at
            FROM dbo.BugNotifications n LEFT JOIN dbo.Bugs b ON b.BugID=n.BugID
            WHERE n.UserID=? ORDER BY n.CreatedAt DESC""", user['id'])
        rows = _dicts(cur)
        if mark_read:
            cur.execute("UPDATE dbo.BugNotifications SET ReadAt=SYSDATETIME() "
                        "WHERE UserID=? AND ReadAt IS NULL", user['id'])
        return rows


def _check_bug_access(user, bug):
    if not user:
        return
    if bug.get("is_draft") and user["role"] != ROLE_MANAGER:
        _require(bug["creator_id"] == user["id"], "این چرک‌نویس متعلق به شما نیست.")
        return
    if user["role"] == ROLE_DEV and _developer_only_related():
        _require(bug["assignee_id"] == user["id"], "این باگ به شما تخصیص داده نشده است.")
    elif user["role"] == ROLE_TESTER and _tester_only_related():
        _require(bug["creator_id"] == user["id"] or bug.get("verifier_id") == user["id"],
                 "این باگ در فهرست موارد مرتبط با شما نیست.")


def record_bug_view(user, bug_id):
    bug = get_bug(bug_id, user)
    if bug.get("is_draft"):
        return
    ensure_upgrade_schema()
    with db() as cur:
        _workflow_event(cur, bug_id, user["id"], "view", bug["status"], bug["status"],
                        bug["assignee_id"], bug["assignee_id"], bug["team"], "مشاهده جزئیات باگ")


def workflow_timeline(bug_id, user=None):
    _check_bug_access(user, get_bug(bug_id, user))
    ensure_upgrade_schema()
    with db() as cur:
        cur.execute("""WITH e AS (
                SELECT w.*, u.Username AS Actor,
                       LAG(w.CreatedAt) OVER(ORDER BY w.CreatedAt,w.EventID) AS PreviousAt
                FROM dbo.WorkflowEvents w LEFT JOIN dbo.Users u ON u.UserID=w.ActorUserID
                WHERE w.BugID=? AND w.EventType IN ('created','status','assign','edit'))
            SELECT EventID,EventType,FromStatus,ToStatus,Actor,TeamName,Note,CycleNo,CreatedAt,PreviousAt,
                   CASE WHEN PreviousAt IS NULL THEN NULL
                        ELSE DATEDIFF_BIG(SECOND,PreviousAt,CreatedAt) END AS DurationSeconds
            FROM e ORDER BY CreatedAt,EventID""", bug_id)
        return _dicts(cur)


# ═══════════════════════════════════════════════════════════════
# بخش ۱۰: پیوست‌ها (با محدودیت کد فقط در ویرایش)
# ═══════════════════════════════════════════════════════════════

MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024


def attachment_preview_path(attachment_id, user=None):
    ensure_upgrade_schema()
    with db() as cur:
        cur.execute("SELECT StoredName, BugID FROM dbo.BugAttachments WHERE AttachmentID=?", attachment_id)
        row = cur.fetchone()
    if not row:
        raise ValidationError("پیوست یافت نشد.")
    if user:
        _check_bug_access(user, get_bug(row[1], user))
    path = os.path.join(ATTACHMENT_DIR, row[0])
    if not os.path.isfile(path):
        raise ValidationError("فایل پیوست روی دیسک پیدا نشد.")
    return path


def list_attachments(bug_id, user=None):
    _check_bug_access(user, get_bug(bug_id, user))
    ensure_upgrade_schema()
    with db() as cur:
        cur.execute("""SELECT a.AttachmentID AS id, a.OriginalName AS name,
            a.ContentType AS content_type, a.FileSize AS size,
            a.AttachmentKind AS kind, a.CodeLanguage AS language,
            a.CreatedAt AS created_at, u.Username AS uploader
            FROM dbo.BugAttachments a JOIN dbo.Users u ON u.UserID=a.UploadedBy
            WHERE a.BugID=? ORDER BY a.CreatedAt DESC""", bug_id)
        return _dicts(cur)


def add_attachment(user, bug_id, source_path=None, kind='file', language=None, code_text=None,
                   allow_code=True):
    """افزودن پیوست. اگر allow_code=False باشد، فقط فایل مجاز است.

    در ثبت باگ (create) با allow_code=False صدا بزنید.
    در ویرایش باگ (edit) با allow_code=True صدا بزنید.
    """
    if kind == 'code' and not allow_code:
        raise ValidationError("در مرحله ثبت باگ فقط می‌توانید فایل یا تصویر پیوست کنید. "
                              "قطعه‌کد را بعد از ثبت و در حالت ویرایش اضافه کنید.")
    ensure_upgrade_schema()
    bug = get_bug(bug_id)
    _require(user['role'] == ROLE_MANAGER
             or bug['creator_id'] == user['id']
             or bug['assignee_id'] == user['id'],
             "برای افزودن پیوست به این باگ دسترسی ندارید.")
    os.makedirs(ATTACHMENT_DIR, exist_ok=True)

    if kind == 'code':
        original = 'code-snippet.txt'
        payload = (code_text or '').encode('utf-8')
        if not payload:
            raise ValidationError('قطعه‌کد خالی است.')
        content_type = 'text/plain; charset=utf-8'
    else:
        if not source_path or not os.path.isfile(source_path):
            raise ValidationError('فایل انتخاب‌شده معتبر نیست.')
        original = os.path.basename(source_path)
        with open(source_path, 'rb') as f:
            payload = f.read()
        content_type = mimetypes.guess_type(original)[0] or 'application/octet-stream'

    if len(payload) > MAX_ATTACHMENT_SIZE:
        raise ValidationError('حداکثر حجم هر پیوست ۲۵ مگابایت است.')

    stored = uuid.uuid4().hex + '.bin'
    target = os.path.join(ATTACHMENT_DIR, stored)
    with open(target, 'wb') as f:
        f.write(payload)
    try:
        with db() as cur:
            cur.execute("""INSERT dbo.BugAttachments
                (BugID,UploadedBy,OriginalName,StoredName,ContentType,FileSize,AttachmentKind,CodeLanguage)
                VALUES(?,?,?,?,?,?,?,?)""",
                        bug_id, user['id'], original, stored, content_type,
                        len(payload), kind, language)
            _workflow_event(cur, bug_id, user['id'], 'attachment', bug['status'], bug['status'],
                            note=f'پیوست: {original}')
            _notify_reporter(cur, bug_id, user['id'], f'پیوست جدید اضافه شد: {original}')
    except Exception:
        try:
            os.remove(target)
        except OSError:
            pass
        raise


def add_attachment_on_create(user, bug_id, source_path):
    """پیوست هنگام ثبت باگ: فقط فایل/تصویر، بدون قطعه‌کد."""
    return add_attachment(user, bug_id, source_path=source_path, kind='file', allow_code=False)


def add_attachment_on_edit(user, bug_id, source_path=None, kind='file', language=None, code_text=None):
    """پیوست هنگام ویرایش باگ: فایل یا قطعه‌کد مجاز است."""
    return add_attachment(user, bug_id, source_path=source_path, kind=kind,
                          language=language, code_text=code_text, allow_code=True)


def open_attachment(attachment_id, destination=None, user=None):
    ensure_upgrade_schema()
    with db() as cur:
        cur.execute("SELECT StoredName,OriginalName,BugID FROM dbo.BugAttachments WHERE AttachmentID=?",
                    attachment_id)
        row = cur.fetchone()
    if not row:
        raise ValidationError('پیوست یافت نشد.')
    if user:
        _check_bug_access(user, get_bug(row[2], user))
    source = os.path.join(ATTACHMENT_DIR, row[0])
    if not os.path.isfile(source):
        raise ValidationError('فایل پیوست روی دیسک پیدا نشد.')
    if destination is None:
        destination = os.path.join(os.path.expanduser('~'), 'Downloads', row[1])
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    shutil.copy2(source, destination)
    return destination


def get_attachment_content(attachment_id, user=None):
    ensure_upgrade_schema()
    with db() as cur:
        cur.execute("SELECT StoredName,OriginalName,BugID,AttachmentKind "
                    "FROM dbo.BugAttachments WHERE AttachmentID=?", attachment_id)
        row = cur.fetchone()
    if not row:
        raise ValidationError('پیوست یافت نشد.')
    if user:
        _check_bug_access(user, get_bug(row[2], user))
    source = os.path.join(ATTACHMENT_DIR, row[0])
    if not os.path.isfile(source):
        raise ValidationError('فایل پیوست روی دیسک پیدا نشد.')
    if row[3] == 'code' or row[1].lower().endswith(('.txt', '.py', '.sql', '.js', '.html', '.css', '.json', '.xml', '.cs', '.java')):
        with open(source, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()
    if row[1].lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")):
        return attachment_preview_path(attachment_id, user)
    return f"[فایل باینری: {row[1]}]"


# ═══════════════════════════════════════════════════════════════
# بخش ۱۱: چت
# ═══════════════════════════════════════════════════════════════

def create_chat_group(user, name, member_ids, is_private=False):
    with db() as cur:
        cur.execute("INSERT INTO dbo.ChatGroups (GroupName, CreatedBy, IsPrivate) "
                    "OUTPUT INSERTED.GroupID VALUES (?, ?, ?)",
                    name, user["id"], 1 if is_private else 0)
        group_id = cur.fetchone()[0]
        for uid in set(member_ids + [user["id"]]):
            cur.execute("INSERT INTO dbo.ChatGroupMembers (GroupID, UserID) VALUES (?, ?)",
                        group_id, uid)
        return group_id


def list_chat_groups(user):
    with db() as cur:
        cur.execute("""SELECT g.GroupID AS id, g.GroupName AS name,
            g.IsPrivate AS is_private, m.IsMuted AS is_muted
            FROM dbo.ChatGroups g JOIN dbo.ChatGroupMembers m ON g.GroupID = m.GroupID
            WHERE m.UserID = ? ORDER BY g.GroupName""", user["id"])
        return _dicts(cur)


def get_chat_messages(group_id, user, limit=50):
    with db() as cur:
        cur.execute("SELECT 1 FROM dbo.ChatGroupMembers WHERE GroupID=? AND UserID=?",
                    group_id, user["id"])
        if not cur.fetchone():
            raise AccessDenied("عضو این گروه نیستید.")
        limit = max(1, min(int(limit), 500))
        cur.execute(f"""
            SELECT m.MessageID AS id, m.MessageText AS text, m.SentAt AS sent_at,
                   u.Username AS sender, m.SenderID AS sender_id
            FROM dbo.ChatMessages m JOIN dbo.Users u ON m.SenderID = u.UserID
            WHERE m.GroupID = ?
            ORDER BY m.SentAt DESC
            OFFSET 0 ROWS FETCH NEXT {limit} ROWS ONLY
        """, group_id)
        return list(reversed(_dicts(cur)))


def send_chat_message(user, group_id, text):
    with db() as cur:
        cur.execute("SELECT 1 FROM dbo.ChatGroupMembers WHERE GroupID=? AND UserID=?",
                    group_id, user["id"])
        if not cur.fetchone():
            raise AccessDenied("عضو این گروه نیستید.")
        cur.execute("INSERT INTO dbo.ChatMessages (GroupID, SenderID, MessageText) VALUES (?, ?, ?)",
                    group_id, user["id"], text)
        cur.execute("SELECT UserID FROM dbo.ChatGroupMembers "
                    "WHERE GroupID=? AND UserID<>? AND IsMuted=0", group_id, user["id"])
        for (uid,) in cur.fetchall():
            cur.execute("INSERT INTO dbo.BugNotifications (BugID, UserID, Message) VALUES (NULL, ?, ?)",
                        uid, f"پیام جدید در چت: {text[:30]}...")
        return True


def create_private_chat(user, other_user_id):
    with db() as cur:
        cur.execute("""SELECT g.GroupID, u.Username FROM dbo.ChatGroups g
            JOIN dbo.ChatGroupMembers m1 ON g.GroupID = m1.GroupID AND m1.UserID = ?
            JOIN dbo.ChatGroupMembers m2 ON g.GroupID = m2.GroupID AND m2.UserID = ?
            JOIN dbo.Users u ON u.UserID = m2.UserID
            WHERE g.IsPrivate = 1""", user["id"], other_user_id)
        row = cur.fetchone()
        if row:
            return row[0], row[1]
        group_id = create_chat_group(user, "چت خصوصی", [other_user_id], is_private=True)
        cur.execute("SELECT Username FROM dbo.Users WHERE UserID=?", other_user_id)
        other_name = cur.fetchone()[0]
        return group_id, other_name


def toggle_mute(user, group_id):
    with db() as cur:
        cur.execute("SELECT IsMuted FROM dbo.ChatGroupMembers WHERE GroupID=? AND UserID=?",
                    group_id, user["id"])
        row = cur.fetchone()
        if row:
            new_val = 0 if row[0] else 1
            cur.execute("UPDATE dbo.ChatGroupMembers SET IsMuted=? WHERE GroupID=? AND UserID=?",
                        new_val, group_id, user["id"])
            return new_val
    return 0


def edit_chat_message(user, message_id, new_text):
    with db() as cur:
        cur.execute("SELECT SenderID FROM dbo.ChatMessages WHERE MessageID=?", message_id)
        row = cur.fetchone()
        if not row or row[0] != user["id"]:
            raise AccessDenied("فقط فرستنده می‌تواند پیام را ویرایش کند.")
        cur.execute("UPDATE dbo.ChatMessages SET MessageText=? WHERE MessageID=?",
                    new_text, message_id)
        return True


def delete_chat_group(user, group_id):
    with db() as cur:
        cur.execute("SELECT CreatedBy FROM dbo.ChatGroups WHERE GroupID=?", group_id)
        row = cur.fetchone()
        if not row or (row[0] != user["id"] and user["role"] != ROLE_MANAGER):
            raise AccessDenied("شما اجازه حذف این گفتگو را ندارید.")
        cur.execute("DELETE FROM dbo.ChatMessages WHERE GroupID=?", group_id)
        cur.execute("DELETE FROM dbo.ChatGroupMembers WHERE GroupID=?", group_id)
        cur.execute("DELETE FROM dbo.ChatGroups WHERE GroupID=?", group_id)
        return True


def get_private_chat_partner(group_id, current_user_id):
    with db() as cur:
        cur.execute("""SELECT u.Username FROM dbo.ChatGroupMembers m
            JOIN dbo.Users u ON u.UserID = m.UserID
            WHERE m.GroupID = ? AND m.UserID <> ?""", group_id, current_user_id)
        row = cur.fetchone()
    return row[0] if row else None


# ═══════════════════════════════════════════════════════════════
# بخش ۱۲: چرک‌نویس‌ها
# ═══════════════════════════════════════════════════════════════

def draft_owner_counts(user):
    _require(user["role"] == ROLE_MANAGER, "دسترسی ندارید.")
    with db() as cur:
        cur.execute("""SELECT u.UserID AS id, u.Username AS username, COUNT(b.BugID) AS cnt
            FROM dbo.Users u
            LEFT JOIN dbo.Bugs b ON b.CreatorID = u.UserID AND b.IsDraft = 1
            WHERE u.IsActive = 1
            GROUP BY u.UserID, u.Username
            HAVING COUNT(b.BugID) > 0 OR u.UserID = ?
            ORDER BY u.Username""", user["id"])
        return _dicts(cur)


def list_drafts(user, target_user_id=None, bug_type=None):
    target_id = target_user_id if (user["role"] == ROLE_MANAGER and target_user_id) else user["id"]
    sql = _BUG_SELECT + " WHERE b.IsDraft = 1 AND b.CreatorID = ?"
    params = [target_id]
    if bug_type:
        sql += " AND b.BugType = ?"
        params.append(bug_type)
    with db() as cur:
        cur.execute(sql + " ORDER BY b.CreatedAt DESC", *params)
        return [_shape(r) for r in _dicts(cur)]


def _sign_one(cur, user, bug_id):
    bug = _load_bug(cur, bug_id)
    tag = f"#{bug_id}: "
    if not bug.get("is_draft"):
        raise ValidationError(tag + "این مورد چرک‌نویس نیست.")
    if user["role"] != ROLE_MANAGER and user["id"] != bug["creator_id"]:
        raise AccessDenied(tag + "فقط صاحب چرک‌نویس یا مدیر می‌تواند آن را امضا کند.")
    if not (bug["description"] or "").strip():
        raise ValidationError(tag + "پیش از امضا، توضیحات را کامل کنید.")
    try:
        _validate_category(cur, bug["software"], bug["category"], required=True)
    except ValidationError as e:
        raise ValidationError(tag + str(e)) from None
    cur.execute("UPDATE dbo.Bugs SET IsDraft=0, Status='Open', CreatedAt=SYSDATETIME() WHERE BugID=?", bug_id)
    _log(cur, bug_id, user["id"], "Create", "", "از چرک‌نویس امضا و ثبت شد")
    _workflow_event(cur, bug_id, user["id"], "created", STATUS_DRAFT, "Open",
                    None, None, bug["team"], "امضای چرک‌نویس")
    _notify_reporter(cur, bug_id, user["id"], "چرک‌نویس شما امضا و ارسال شد.")
    return bug["bug_type"]


def sign_drafts(user, bug_ids):
    if not bug_ids:
        raise ValidationError("چرک‌نویسی انتخاب نشده است.")
    with db() as cur:
        return [_sign_one(cur, user, bid) for bid in bug_ids]


def sign_draft(user, bug_id):
    return sign_drafts(user, [bug_id])[0]