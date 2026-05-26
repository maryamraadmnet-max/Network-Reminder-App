import tkinter as tk
from tkinter import messagebox, ttk, simpledialog
from tkinter.filedialog import asksaveasfilename
import sqlite3
import datetime
import threading
import time
import os
import winsound
import pandas as pd
import speedtest
import requests
import socket
import subprocess

# ======== إعداد قاعدة البيانات ========
conn = sqlite3.connect("network_reminders.db", check_same_thread=False)
c = conn.cursor()
c.execute("""CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, date TEXT, time TEXT, type TEXT, notes TEXT, status TEXT
            )""")
conn.commit()

# حالة الصوت
sound_enabled = True

# ======== كلاس EVE-NG (المحرك) ========
class EVENGManager:
    def __init__(self, host, username="admin", password="eve"):
        self.base_url = f"http://{host}/api"
        self.auth = {"username": username, "password": password, "html5": "-1"}
        self.session = requests.Session()
        self.host = host

    def login(self):
        try:
            response = self.session.post(f"{self.base_url}/auth/login", json=self.auth, timeout=5)
            return response.status_code == 200, response.status_code
        except:
            return False, "Connection Error"

    def get_labs(self):
        try:
            res = self.session.get(f"{self.base_url}/folders/", timeout=5)
            return [l.get('file') for l in res.json().get('data', {}).get('labs', [])]
        except:
            return []

    def get_nodes(self, lab_path):
        try:
            res = self.session.get(f"{self.base_url}/labs/{lab_path}/nodes", timeout=5)
            return res.json().get('data', {})
        except:
            return {}

    def control_nodes(self, lab_path, action):
        try:
            res = self.session.get(f"{self.base_url}/labs/{lab_path}/nodes/{action}", timeout=10)
            return res.status_code == 200
        except:
            return False


eve_manager = None


def control_single_node(self, lab_path, node_id, action):
    """تشغيل أو إيقاف جهاز واحد فقط"""
    try:
        # action: start أو stop
        url = f"{self.base_url}/labs/{lab_path}/nodes/{node_id}/{action}"
        res = self.session.get(url, timeout=5)
        return res.status_code == 200
    except:
        return False

# ======== دوال EVE-NG  ========
def connect_eve():
    global eve_manager
    ip = simpledialog.askstring("🔌 ربط EVE-NG", "أدخل عنوان IP المحاكي:", parent=root)
    if not ip: return

    mgr = EVENGManager(ip.strip())
    success, msg = mgr.login()
    if success:
        eve_manager = mgr
        messagebox.showinfo("✅ نجاح", f"تم الاتصال بـ {ip}")
    else:
        messagebox.showerror("❌ خطأ", f"فشل الاتصال: {msg}")


def lab_control_panel():
    if not eve_manager:
        messagebox.showwarning("⚠️", "يرجى الاتصال بالمحاكي أولاً")
        return

    labs = eve_manager.get_labs()
    win = tk.Toplevel(root)
    win.title("التحكم التفصيلي بالمعمل")
    win.geometry("600x600")

    # --- الجزء العلوي: اختيار المعمل ---
    tk.Label(win, text="1. اختر المعمل:", font=("Arial", 10, "bold")).pack(pady=5)
    lb_labs = tk.Listbox(win, height=5);
    lb_labs.pack(fill=tk.X, padx=20)
    for l in labs: lb_labs.insert(tk.END, l)

    # --- الجزء الأوسط: عرض الأجهزة داخل المعمل ---
    tk.Label(win, text="2. أجهزة المعمل (Nodes):", font=("Arial", 10, "bold")).pack(pady=10)

    # جدول لعرض الأجهزة وحالتها
    cols = ("ID", "الاسم", "الحالة")
    tree_nodes = ttk.Treeview(win, columns=cols, show="headings", height=8)
    for col in cols: tree_nodes.heading(col, text=col)
    tree_nodes.pack(fill=tk.X, padx=20)

    def refresh_nodes():
        if not lb_labs.curselection(): return
        lab = lb_labs.get(lb_labs.curselection())
        for row in tree_nodes.get_children(): tree_nodes.delete(row)
        nodes = eve_manager.get_nodes(lab)
        for nid, ninfo in nodes.items():
            status = "Online ✅" if ninfo.get('status') == 2 else "Offline 🔴"
            tree_nodes.insert("", tk.END, values=(nid, ninfo.get('name'), status))

    tk.Button(win, text="🔄 تحديث قائمة الأجهزة", command=refresh_nodes, bg="#17a2b8", fg="white").pack(pady=5)

    # --- الجزء السفلي: أزرار التحكم ---
    btn_frame = tk.LabelFrame(win, text="لوحة التحكم", padx=10, pady=10)
    btn_frame.pack(fill=tk.X, padx=20, pady=10)

    # دوال التحكم
    def do_action(scope, action):
        if not lb_labs.curselection(): return
        lab = lb_labs.get(lb_labs.curselection())

        if scope == "all":
            if eve_manager.control_nodes(lab, action):
                messagebox.showinfo("تم", f"تم إرسال أمر {action} لجميع الأجهزة")

        elif scope == "single":
            selected_node = tree_nodes.selection()
            if not selected_node:
                messagebox.showwarning("!", "اختر جهازاً من الجدول أولاً")
                return
            node_id = tree_nodes.item(selected_node[0])['values'][0]
            if eve_manager.control_single_node(lab, node_id, action):
                messagebox.showinfo("تم", f"تم تنفيذ {action} على الجهاز المختار")

        refresh_nodes()  # تحديث الحالة بعد الأمر

    # أزرار التحكم الجماعي
    tk.Button(btn_frame, text="▶️ تشغيل الكل", command=lambda: do_action("all", "start"), bg="green", fg="white",
              width=15).grid(row=0, column=0, padx=5)
    tk.Button(btn_frame, text="⏹️ إيقاف الكل", command=lambda: do_action("all", "stop"), bg="red", fg="white",
              width=15).grid(row=0, column=1, padx=5)




# ======== دوال الأدوات الأصلية  ========
def check_network():
    target = simpledialog.askstring("🔍 فحص", "أدخل IP للجهاز المراد فحصه (راوتر أو جهاز محاكي):")
    if target:
        res = os.system(f"ping -n 1 {target} >nul 2>&1")
        messagebox.showinfo("النتيجة", f"الجهاز {target} {'متصل ✅' if res == 0 else 'غير متصل ❌'}")


def check_speed():
    def run():
        try:
            st = speedtest.Speedtest();
            st.get_best_server()
            res = f"Download: {st.download() / 1e6:.1f} Mbps\nUpload: {st.upload() / 1e6:.1f} Mbps"
            messagebox.showinfo("🚀 السرعة", res)
        except:
            messagebox.showerror("خطأ", "فشل الفحص")

    threading.Thread(target=run, daemon=True).start()


def advanced_tools():
    tools_win = tk.Toplevel(root)
    tools_win.title("🔧 أدوات إضافية")
    tools_win.geometry("400x300")
    tk.Button(tools_win, text="💻 معلومات النظام", command=system_info, bg="#6f42c1", fg="white", width=20).pack(
        pady=10)
    tk.Button(tools_win, text="🔄 تتبع المسار", command=trace_route, bg="#fd7e14", fg="white", width=20).pack(pady=10)


def trace_route():
    target = simpledialog.askstring("Trace", "أدخل الـ IP:")
    if target:
        res = subprocess.getoutput(f"tracert -d -h 10 {target}")
        win = tk.Toplevel(root);
        txt = tk.Text(win);
        txt.pack();
        txt.insert(tk.END, res)


def system_info():
    import platform
    info = f"OS: {platform.system()}\nIP: {socket.gethostbyname(socket.gethostname())}"
    messagebox.showinfo("System Info", info)


def check_password_strength():
    pwd = entry_password.get()
    res = "قوية ✅" if len(pwd) > 8 else "ضعيفة ❌"
    messagebox.showinfo("كلمة المرور", res)


def backup_database():
    import shutil
    import os
    from datetime import datetime

    try:
        # 1. إنشاء مجلد للنسخ الاحتياطية إذا لم يكن موجوداً
        if not os.path.exists("backups"):
            os.makedirs("backups")

        # 2. صيغة الاسم: backup_2026-03-19_14-30.db
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
        backup_name = f"backups/backup_{timestamp}.db"

        # 3. تنفيذ النسخ
        shutil.copy2("network_reminders.db", backup_name)

        messagebox.showinfo("✅ نجاح", f"تم الحفظ في مجلد backups باسم:\n{os.path.basename(backup_name)}")

    except Exception as e:
        messagebox.showerror("❌ خطأ", f"فشل النسخ الاحتياطي: {e}")


def reports_dashboard():
    c.execute("SELECT status, COUNT(*) FROM reminders GROUP BY status")
    data = c.fetchall()
    messagebox.showinfo("📊 التقارير", "\n".join([f"{row[0]}: {row[1]}" for row in data]))



# ======== إدارة المواعيد ========

def on_type_change(event):
                    selected = combo_type.get()
                    text_notes.delete("1.0", tk.END)

                    # ضبط المحاذاة لليمين ليدعم العربي بشكل صحيح
                    text_notes.tag_configure("right", justify='right')

                    tasks = {
                        "Security check": "🔒 مراجعة كلمات السر الافتراضية\n🔒 إغلاق منافذ تيلنت المفتوحة\n🔒 فحص قوائم الوصول ACLs",
                        "Firmware Update": "🌐 التأكد من نسخة نظام IOS\n🌐 البحث عن ثغرات أمنية للنسخة",
                        "Port Audit": "🔌 فحص المنافذ النشطة حالياً\n🔌 إغلاق الخدمات غير الضرورية",
                        "Speed Test": "🚀 قياس عرض النطاق Bandwidth\n🚀 فحص التأخير والارتجاج Latency",
                        "EVE-NG Lab Task": "✅ فحص استهلاك موارد الرام\n✅ تأمين بروتوكولات التوجيه\n✅ تصدير الإعدادات Export Config"
                    }

                    if selected in tasks:
                        text_notes.insert(tk.END, tasks[selected])
                        # تطبيق المحاذاة لليمين على كل النص
                        text_notes.tag_add("right", "1.0", "end")


def add_reminder():
    name = entry_name.get().strip()
    date = entry_date.get().strip()
    time_ = entry_time.get().strip()
    type_ = combo_type.get()
    notes = text_notes.get("1.0", tk.END).strip()

    if name and date and time_:
        try:
            # 1. حفظ البيانات
            c.execute("INSERT INTO reminders (name, date, time, type, notes, status) VALUES (?,?,?,?,?,?)",
                      (name, date, time_, type_, notes, "Pending"))
            conn.commit()

            # 2. مسح الحقول (التنظيف)
            entry_name.delete(0, tk.END)
            entry_date.delete(0, tk.END)
            entry_time.delete(0, tk.END)
            text_notes.delete("1.0", tk.END)


            # 4. تحديث الجدول ورسالة التأكيد
            load_reminders()
            messagebox.showinfo("✅", "تم الاظافة")

        except Exception as e:
            messagebox.showerror("❌ خطأ", f"حدث خطأ: {e}")
    else:
        messagebox.showwarning("⚠️ تنبيه", "يرجى ملء الاسم والتاريخ والوقت")


def delete_reminder():
    # 1. جلب العناصر المحددة من الجدول
    selected_items = tree.selection()

    if not selected_items:
        messagebox.showwarning("تنبيه", "لم تقم بتحديد أي سطر! (استخدم Ctrl للتحديد المتعدد)")
        return

    confirm = messagebox.askyesno("تأكيد الحذف", f"هل أنت متأكد من حذف {len(selected_items)} عنصر؟")

    if confirm:
        try:
            # استخدام نفس اسم قاعدة البيانات الموجودة في أعلى الكود
            temp_conn = sqlite3.connect("network_reminders.db")
            cursor = temp_conn.cursor()

            for item in selected_items:
                values = tree.item(item, 'values')
                if values:
                    # جلب الـ ID (أول عمود)
                    item_id = values[0]

                    # تنفيذ الحذف من القاعدة
                    cursor.execute("DELETE FROM reminders WHERE id=?", (item_id,))

                    # الحذف من واجهة الجدول (الشاشة)
                    tree.delete(item)

            temp_conn.commit()
            temp_conn.close()
            messagebox.showinfo("نجاح", "تم حذف المواعيد المحددة بنجاح ✅")

        except Exception as e:
            messagebox.showerror("خطأ", f"حدثت مشكلة أثناء الحذف: {e}")




def load_reminders():
    for row in tree.get_children(): tree.delete(row)
    c.execute("SELECT * FROM reminders")
    for row in c.fetchall(): tree.insert("", tk.END, values=row)


def check_reminders_loop():
    while True:
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        c.execute("SELECT id, name FROM reminders WHERE status='Pending' AND (date || ' ' || time) <= ?", (now,))
        for rid, name in c.fetchall():
            if sound_enabled: winsound.Beep(1000, 500)
            messagebox.showinfo("⏰ تذكير", f"حان موعد: {name}")
            c.execute("UPDATE reminders SET status='Done' WHERE id=?", (rid,))
            conn.commit()
            root.after(0, load_reminders)
        time.sleep(30)


def open_settings():
    settings_win = tk.Toplevel(root)
    settings_win.title("⚙️ إعدادات البرنامج")
    settings_win.geometry("400x450")
    settings_win.resizable(False, False)
    settings_win.grab_set()  # تجعل التركيز على نافذة الإعدادات فقط

    # --- 1. قسم الصوت ---
    tk.Label(settings_win, text="🔔 تنبيهات النظام", font=("Arial", 10, "bold")).pack(pady=10)

    global sound_enabled
    sound_var = tk.BooleanVar(value=sound_enabled)

    def toggle_sound():
        global sound_enabled
        sound_enabled = sound_var.get()

    tk.Checkbutton(settings_win, text="تفعيل صوت التنبيه (Beep)", variable=sound_var, command=toggle_sound).pack()

    # خط فاصل
    ttk.Separator(settings_win, orient='horizontal').pack(fill='x', padx=30, pady=15)

    # --- 2. قسم عنوان IP (EVE-NG) ---
    tk.Label(settings_win, text="🔌 إعدادات المحاكي", font=("Arial", 10, "bold")).pack(pady=5)
    tk.Label(settings_win, text="عنوان IP الافتراضي لـ EVE-NG:").pack()

    ip_entry = tk.Entry(settings_win, justify='center', width=25)
    ip_entry.insert(0, "192.168.0.109")
    ip_entry.pack(pady=5)

    # خط فاصل
    ttk.Separator(settings_win, orient='horizontal').pack(fill='x', padx=30, pady=15)

# ======== الواجهة الرسومية (نفس تصميمك) ========
root = tk.Tk()
root.title("🎀 تذكير فحوصات الشبكات 🎀")
root.geometry("1000x750")

# ----- Frame للمدخلات -----
frame_inputs = tk.LabelFrame(root, text="إضافة موعد", padx=10, pady=10)
frame_inputs.pack(fill=tk.X, padx=10, pady=5)

tk.Label(frame_inputs, text="اسم الفحص:").grid(row=0, column=0)
entry_name = tk.Entry(frame_inputs);
entry_name.grid(row=0, column=1, padx=5)
tk.Label(frame_inputs, text="التاريخ(YYYY-MM-DD):").grid(row=0, column=2)
entry_date = tk.Entry(frame_inputs);
entry_date.grid(row=0, column=3, padx=5)
tk.Label(frame_inputs, text="الوقت(HH:MM):").grid(row=0, column=4)
entry_time = tk.Entry(frame_inputs);
entry_time.grid(row=0, column=5, padx=5)


tk.Label(frame_inputs, text="نوع الفحص:").grid(row=1, column=0, sticky="w")
combo_type = ttk.Combobox(frame_inputs, values=["Ping Test", "Speed Test", "Security check", "Firmware Update","Port Audit"],state="readonly")
combo_type.current(0);
combo_type.grid(row=1, column=1)
# --- سطر الربط (هذه هي الدالة الثانية التي تشغل كل شيء) ---
combo_type.bind("<<ComboboxSelected>>", on_type_change)

tk.Label(frame_inputs, text="ملاحظات:").grid(row=1, column=2, sticky="w")
text_notes = tk.Text(frame_inputs, width=40, height=2);
text_notes.grid(row=1, column=3, columnspan=3)

tk.Label(frame_inputs, text="كلمة المرور:").grid(row=2, column=0)
entry_password = tk.Entry(frame_inputs, show="*");
entry_password.grid(row=2, column=1)


# إطار الأزرار (نفس ترتيبك)
frame_buttons = tk.LabelFrame(root, text="العمليات", padx=15, pady=15)
frame_buttons.pack(fill=tk.X, padx=10, pady=5)

tk.Button(frame_buttons, text="➕ إضافة", command=add_reminder, bg="#0b74de", fg="white", width=15).grid(row=0, column=0,
                                                                                                        padx=2, pady=2)
tk.Button(frame_buttons, text="🗑️ حذف", command=delete_reminder, bg="#e53e3e", fg="white", width=15).grid(row=0, column=1, padx=2, pady=2)
tk.Button(frame_buttons, text="🔍 فحص الشبكة", command=check_network, bg="#28a745", fg="white", width=15).grid(row=0,
                                                                                                               column=2)

tk.Button(frame_buttons, text="⚙️ إعدادات", command=open_settings, width=15).grid(row=0, column=3)

tk.Button(frame_buttons, text="📤 Excel", command=lambda: messagebox.showinfo("Excel", "تم التصدير"), width=15).grid(
    row=1, column=0, pady=2)
tk.Button(frame_buttons, text="🔐 فحص كلمة المرور", command=check_password_strength, bg="#6f42c1", fg="white",
          width=15).grid(row=1, column=1)
tk.Button(frame_buttons, text="🚀 فحص السرعة", command=check_speed, bg="#fd7e14", fg="white", width=15).grid(row=1,
                                                                                                             column=2)
tk.Button(frame_buttons, text="📀 نسخة احتياطية", command=backup_database, bg="#ffc107", width=15).grid(row=1, column=3)

# أزرار EVE-NG المدمجة في تصميمك
tk.Button(frame_buttons, text="🔌 ربط EVE-NG", command=connect_eve, bg="#9c27b0", fg="white", width=15).grid(row=2,
                                                                                                             column=0,
                                                                                                             pady=2)
tk.Button(frame_buttons, text="🖥️ تحكم المعامل", command=lab_control_panel, bg="#ff9800", fg="white", width=15).grid(
    row=2, column=1)
tk.Button(frame_buttons, text="🔧 أدوات إضافية", command=advanced_tools, bg="#343a40", fg="white", width=15).grid(row=2,
                                                                                                                  column=2)
tk.Button(frame_buttons, text="📝 تقارير", command=reports_dashboard, bg="#343a40", fg="white", width=15).grid(row=2,
                                                                                                               column=3)

# الجدول
cols = ("ID", "الاسم", "التاريخ", "الوقت", "النوع", "ملاحظات", "الحالة")
tree = ttk.Treeview(root, columns=cols, show="headings", selectmode="extended")
for col in cols: tree.heading(col, text=col); tree.column(col, width=100)
tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

load_reminders()
threading.Thread(target=check_reminders_loop, daemon=True).start()
tree.configure(selectmode="extended")
root.mainloop()
conn.close()