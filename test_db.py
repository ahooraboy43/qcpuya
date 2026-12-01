import pyodbc

print("--- شروع تست ---")
# چاپ تنظیماتی که قرار است استفاده شود
print("سرور: .")
print("دیتابیس: QCPuyaDB")
print("یوزر: puya")
print("پسورد: 123")

try:
    # استفاده از درایور SQL Server با صراحت کامل
    conn_str = (
        "DRIVER={SQL Server};"
        "SERVER=.;"               # نقطه به جای localhost
        "DATABASE=QCPuyaDB;"
        "UID=puya;"
        "PWD=123;"
        "Trusted_Connection=no;"
    )
    print("در حال تلاش برای اتصال با رشته زیر:")
    print(conn_str)
    
    conn = pyodbc.connect(conn_str, timeout=5)
    print("✅ اتصال موفق بود!")
    conn.close()
except Exception as e:
    print("❌ خطا:", e)