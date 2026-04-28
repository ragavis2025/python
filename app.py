"""
AI Student Support System — Hostel Complaint Management
Flask Backend with Block-wise Warden Access
"""

from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import sqlite3, hashlib, os
from datetime import datetime

app = Flask(__name__)
app.secret_key = "student_support_hostel_2024"
DB = "support.db"

def hash_pw(pw): return hashlib.sha256(pw.strip().encode()).hexdigest()
def check_pw(pw, h): return hash_pw(pw) == h

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            roll_no    TEXT UNIQUE NOT NULL,
            department TEXT NOT NULL,
            block      TEXT NOT NULL,
            room_no    TEXT NOT NULL,
            phone      TEXT NOT NULL,
            password   TEXT NOT NULL,
            role       TEXT DEFAULT 'student'
        );
        CREATE TABLE IF NOT EXISTS tickets (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id   TEXT UNIQUE NOT NULL,
            roll_no     TEXT NOT NULL,
            student_name TEXT NOT NULL,
            phone       TEXT NOT NULL,
            block       TEXT NOT NULL,
            room_no     TEXT NOT NULL,
            department  TEXT NOT NULL,
            category    TEXT NOT NULL,
            description TEXT NOT NULL,
            status      TEXT DEFAULT 'Pending',
            priority    TEXT DEFAULT 'Normal',
            remarks     TEXT DEFAULT '',
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS admins (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role     TEXT NOT NULL,
            block    TEXT DEFAULT ''
        );
    """)
    # Seed admin accounts
    admins = [
        ("warden_a",  "warden@A123",  "block_warden", "A"),
        ("warden_b",  "warden@B123",  "block_warden", "B"),
        ("warden_c",  "warden@C123",  "block_warden", "C"),
        ("admin1234", "admin@86086",  "chief_admin",  "ALL"),
    ]
    for u, p, r, b in admins:
        conn.execute("INSERT OR IGNORE INTO admins (username,password,role,block) VALUES (?,?,?,?)",
                     (u, hash_pw(p), r, b))
    conn.commit()
    conn.close()

def gen_ticket_id():
    return f"TKT-{datetime.now().strftime('%Y%m%d%H%M%S')}-{os.urandom(2).hex().upper()}"

def detect_category(msg):
    m = msg.lower()
    if any(k in m for k in ["water","pipe","tap","leak"]): return "Water Issue"
    if any(k in m for k in ["food","mess","meal","canteen"]): return "Food Issue"
    if any(k in m for k in ["clean","sweep","garbage","waste"]): return "Cleaning Issue"
    if any(k in m for k in ["room","furniture","bed","door","window"]): return "Room Maintenance"
    if any(k in m for k in ["electricity","light","fan","power","switch"]): return "Electricity Issue"
    if any(k in m for k in ["wifi","internet","network","connection"]): return "WiFi Issue"
    if any(k in m for k in ["security","safe","theft","guard"]): return "Security Issue"
    return "General"

def chatbot_reply(category):
    replies = {
        "Water Issue":      "💧 Water issue logged. Maintenance team will be notified within 2 hours.",
        "Food Issue":       "🍽️ Food complaint recorded. Mess supervisor will be informed immediately.",
        "Cleaning Issue":   "🧹 Cleaning complaint raised. Housekeeping will attend shortly.",
        "Room Maintenance": "🔧 Room maintenance request created. Facilities team will visit soon.",
        "Electricity Issue":"⚡ Electrical issue logged. Electrician will be dispatched urgently.",
        "WiFi Issue":       "📶 WiFi complaint raised. IT team will resolve within 4 hours.",
        "Security Issue":   "🔒 Security concern noted. Security supervisor has been alerted.",
        "General":          "📋 Your complaint has been recorded. Block warden will respond shortly.",
    }
    return replies.get(category, replies["General"])

# ── Landing ───────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

# ── Student Register ──────────────────────────────────────────────────────────
@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name  = request.form.get("name","").strip()
        roll  = request.form.get("roll_no","").strip().upper()
        dept  = request.form.get("department","").strip()
        block = request.form.get("block","").strip()
        room  = request.form.get("room_no","").strip()
        phone = request.form.get("phone","").strip()
        pw    = request.form.get("password","").strip()
        if not all([name, roll, dept, block, room, phone, pw]):
            return render_template("register.html", error="All fields are required.")
        if len(pw) < 6:
            return render_template("register.html", error="Password must be at least 6 characters.")
        if not phone.isdigit() or len(phone) != 10:
            return render_template("register.html", error="Enter a valid 10-digit phone number.")
        conn = get_db()
        try:
            conn.execute("INSERT INTO students VALUES (NULL,?,?,?,?,?,?,?,'student')",
                         (name, roll, dept, block, room, phone, hash_pw(pw)))
            conn.commit()
            return redirect(url_for("student_login", success="Registered successfully! Please login."))
        except sqlite3.IntegrityError:
            return render_template("register.html", error="Roll number already registered.")
        finally:
            conn.close()
    return render_template("register.html")

# ── Student Login ─────────────────────────────────────────────────────────────
@app.route("/login", methods=["GET","POST"])
def student_login():
    success = request.args.get("success")
    if request.method == "POST":
        roll = request.form.get("roll_no","").strip().upper()
        pw   = request.form.get("password","").strip()
        if not roll or not pw:
            return render_template("login.html", error="All fields required.", success=success)
        conn = get_db()
        s = conn.execute("SELECT * FROM students WHERE roll_no=?", (roll,)).fetchone()
        conn.close()
        if s and check_pw(pw, s["password"]):
            session.clear()
            session.update({"role":"student","roll_no":s["roll_no"],"name":s["name"],
                            "block":s["block"],"room_no":s["room_no"],"department":s["department"],
                            "phone":s["phone"]})
            return redirect(url_for("student_dashboard"))
        return render_template("login.html", error="Invalid roll number or password.", success=success)
    return render_template("login.html", success=success)

# ── Student Dashboard ─────────────────────────────────────────────────────────
@app.route("/student/dashboard")
def student_dashboard():
    if session.get("role") != "student":
        return redirect(url_for("student_login"))
    conn = get_db()
    tickets = conn.execute("SELECT * FROM tickets WHERE roll_no=? ORDER BY id DESC",
                           (session["roll_no"],)).fetchall()
    stats = {
        "total":    len(tickets),
        "pending":  sum(1 for t in tickets if t["status"]=="Pending"),
        "progress": sum(1 for t in tickets if t["status"]=="In Progress"),
        "resolved": sum(1 for t in tickets if t["status"]=="Resolved"),
    }
    conn.close()
    return render_template("student_dashboard.html", tickets=tickets, stats=stats)

# ── Submit Ticket (AJAX) ──────────────────────────────────────────────────────
@app.route("/submit", methods=["POST"])
def submit():
    if session.get("role") != "student":
        return jsonify({"error": "Not logged in"}), 401
    message = request.json.get("message","").strip()
    if not message:
        return jsonify({"error": "Empty message"}), 400
    category = detect_category(message)
    reply    = chatbot_reply(category)
    now      = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    tid      = gen_ticket_id()
    conn     = get_db()
    conn.execute("""INSERT INTO tickets VALUES
        (NULL,?,?,?,?,?,?,?,?,?,'Pending','Normal','',?,?)""",
        (tid, session["roll_no"], session["name"], session.get("phone",""),
         session["block"], session["room_no"], session["department"], category, message, now, now))
    conn.commit()
    conn.close()
    return jsonify({"reply": reply, "category": category, "ticket_id": tid,
                    "status": "Pending", "date": now})

# ── Admin Login ───────────────────────────────────────────────────────────────
@app.route("/admin-login", methods=["GET","POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username","").strip()
        pw       = request.form.get("password","").strip()
        if not username or not pw:
            return render_template("admin_login.html", error="All fields required.")
        conn = get_db()
        a = conn.execute("SELECT * FROM admins WHERE username=?", (username,)).fetchone()
        conn.close()
        if a and check_pw(pw, a["password"]):
            session.clear()
            session.update({"role": a["role"], "username": a["username"], "block": a["block"]})
            if a["role"] == "block_warden":
                return redirect(url_for("warden_dashboard"))
            return redirect(url_for("chief_dashboard"))
        return render_template("admin_login.html", error="Invalid credentials.")
    return render_template("admin_login.html")

# ── Block Warden Dashboard ────────────────────────────────────────────────────
@app.route("/warden/dashboard")
def warden_dashboard():
    if session.get("role") != "block_warden":
        return redirect(url_for("admin_login"))
    block = session["block"]
    conn  = get_db()
    tickets = conn.execute("SELECT * FROM tickets WHERE block=? ORDER BY id DESC", (block,)).fetchall()
    stats = {
        "total":    len(tickets),
        "pending":  sum(1 for t in tickets if t["status"]=="Pending"),
        "progress": sum(1 for t in tickets if t["status"]=="In Progress"),
        "resolved": sum(1 for t in tickets if t["status"]=="Resolved"),
    }
    conn.close()
    return render_template("warden_dashboard.html", tickets=tickets, stats=stats, block=block)

@app.route("/warden/update/<int:tid>", methods=["POST"])
def warden_update(tid):
    if session.get("role") != "block_warden":
        return redirect(url_for("admin_login"))
    status   = request.form.get("status","Pending")
    remarks  = request.form.get("remarks","")
    priority = request.form.get("priority","Normal")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    # Ensure warden only updates their block's tickets
    conn.execute("""UPDATE tickets SET status=?,remarks=?,priority=?,updated_at=?
                    WHERE id=? AND block=?""",
                 (status, remarks, priority, now, tid, session["block"]))
    conn.commit()
    conn.close()
    return redirect(url_for("warden_dashboard"))

# ── Chief Admin Dashboard ─────────────────────────────────────────────────────
@app.route("/admin/dashboard")
def chief_dashboard():
    if session.get("role") != "chief_admin":
        return redirect(url_for("admin_login"))
    block = request.args.get("block","ALL")
    conn  = get_db()
    all_t = conn.execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
    if block != "ALL":
        tickets = [t for t in all_t if t["block"] == block]
    else:
        tickets = all_t
    stats = {
        "total":    len(all_t),
        "pending":  sum(1 for t in all_t if t["status"]=="Pending"),
        "progress": sum(1 for t in all_t if t["status"]=="In Progress"),
        "resolved": sum(1 for t in all_t if t["status"]=="Resolved"),
        "a_count":  sum(1 for t in all_t if t["block"]=="A"),
        "b_count":  sum(1 for t in all_t if t["block"]=="B"),
        "c_count":  sum(1 for t in all_t if t["block"]=="C"),
    }
    conn.close()
    return render_template("chief_dashboard.html", tickets=tickets, stats=stats, selected_block=block)

# ── Logout ────────────────────────────────────────────────────────────────────
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
