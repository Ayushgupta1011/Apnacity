# """NGO feature for ApnaCity: register, admin verification, take up complaints,
# activities and volunteers.  Registered from civic.py -> init_app().
# """
# import datetime
# from urllib.parse import urlparse

# from flask import request, jsonify
# from mysql.connector import Error

# CATS = {"Waste Management", "Road Damage", "Water Supply", "Drainage", "Street Light",
#         "Pollution", "Animal", "Environment", "Traffic", "Other"}
# ACTION_STATUSES = ("Taken Up", "In Progress", "Completed")


# def init_ngo_tables(get_db):
#     conn = get_db()
#     if not conn:
#         return False
#     try:
#         cur = conn.cursor()
#         cur.execute("""CREATE TABLE IF NOT EXISTS ngos (
#             id INT AUTO_INCREMENT PRIMARY KEY,
#             user_id INT NOT NULL UNIQUE,
#             name VARCHAR(120) NOT NULL,
#             focus VARCHAR(255),
#             city VARCHAR(100) NOT NULL,
#             contact_email VARCHAR(255) NOT NULL,
#             contact_phone VARCHAR(15),
#             website VARCHAR(255),
#             description TEXT,
#             status VARCHAR(10) NOT NULL DEFAULT 'pending',
#             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
#         cur.execute("""CREATE TABLE IF NOT EXISTS ngo_actions (
#             id INT AUTO_INCREMENT PRIMARY KEY,
#             ngo_id INT NOT NULL,
#             complaint_id VARCHAR(40) NOT NULL,
#             status VARCHAR(20) NOT NULL DEFAULT 'Taken Up',
#             note VARCHAR(300),
#             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
#             updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
#             UNIQUE KEY uq_ngo_complaint (ngo_id, complaint_id))""")
#         cur.execute("""CREATE TABLE IF NOT EXISTS ngo_activities (
#             id INT AUTO_INCREMENT PRIMARY KEY,
#             ngo_id INT NOT NULL,
#             title VARCHAR(150) NOT NULL,
#             description TEXT,
#             category VARCHAR(100),
#             city VARCHAR(100) NOT NULL,
#             location VARCHAR(255) NOT NULL,
#             event_date DATETIME NOT NULL,
#             max_volunteers INT NULL,
#             complaint_id VARCHAR(40) NULL,
#             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
#         cur.execute("""CREATE TABLE IF NOT EXISTS activity_volunteers (
#             activity_id INT NOT NULL,
#             user_id INT NOT NULL,
#             joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
#             PRIMARY KEY (activity_id, user_id))""")
#         conn.commit()
#         cur.close()
#         return True
#     except Error as e:
#         print(f"NGO tables error: {e}")
#         return False
#     finally:
#         conn.close()


# def _clean(v, n):
#     return (str(v).strip() if v is not None else "")[:n]


# def _safe_url(u):
#     u = _clean(u, 255)
#     if not u:
#         return ""
#     p = urlparse(u)
#     return u if p.scheme in ("http", "https") and p.netloc else None  # None = invalid


# def _iso(rows):
#     for r in rows:
#         for k, v in list(r.items()):
#             if isinstance(v, (datetime.datetime, datetime.date)):
#                 r[k] = v.isoformat()
#     return rows


# def register_ngo_routes(app, verify_token, get_db, notify=None):
#     init_ngo_tables(get_db)

#     def fail(msg, code=400):
#         return jsonify({"success": False, "message": msg}), code

#     def db_call(fn):
#         """Run fn(cursor, conn) with a dict cursor; handle connection/DB errors."""
#         conn = get_db()
#         if not conn:
#             return fail("Database connection failed", 500)
#         cur = conn.cursor(dictionary=True)
#         try:
#             return fn(cur, conn)
#         except Error as e:
#             conn.rollback()
#             print(f"NGO route error: {e}")
#             return fail("Something went wrong. Please try again.", 500)
#         finally:
#             cur.close()
#             conn.close()

#     def my_ngo(cur, uid):
#         cur.execute("SELECT * FROM ngos WHERE user_id = %s", (uid,))
#         return cur.fetchone()

#     # ---------- public ----------
#     @app.route("/api/ngos/overview", methods=["GET"])
#     def ngo_overview():
#         def run(cur, conn):
#             cur.execute("SELECT COUNT(*) c FROM ngos WHERE status='verified'")
#             n = cur.fetchone()["c"]
#             cur.execute("""SELECT COUNT(*) c FROM ngo_actions a JOIN ngos g ON g.id=a.ngo_id
#                            WHERE g.status='verified'""")
#             issues = cur.fetchone()["c"]
#             cur.execute("SELECT COUNT(*) c FROM ngo_activities WHERE event_date >= NOW()")
#             up = cur.fetchone()["c"]
#             cur.execute("SELECT COUNT(DISTINCT user_id) c FROM activity_volunteers")
#             vol = cur.fetchone()["c"]

#             cur.execute("""SELECT a.id, a.status, a.created_at, c.Category, c.Issue,
#                                   c.Area_Locality, c.City, g.name AS ngo_name
#                            FROM ngo_actions a
#                            JOIN ngos g ON g.id=a.ngo_id AND g.status='verified'
#                            JOIN civic_complaints c ON c.Complaint_ID=a.complaint_id
#                            ORDER BY a.updated_at DESC LIMIT 50""")
#             actions = _iso(cur.fetchall())

#             cur.execute("""SELECT g.id, g.name, g.city, g.focus, g.description,
#                                   g.contact_email, g.website,
#                                   (SELECT COUNT(*) FROM ngo_actions x WHERE x.ngo_id=g.id) AS issues_taken,
#                                   (SELECT COUNT(*) FROM ngo_actions x WHERE x.ngo_id=g.id
#                                       AND x.status='Completed') AS issues_completed,
#                                   (SELECT COUNT(*) FROM ngo_activities y WHERE y.ngo_id=g.id) AS activities
#                            FROM ngos g WHERE g.status='verified' ORDER BY g.name""")
#             return jsonify({"success": True,
#                             "stats": {"ngos": n, "issues": issues, "upcoming": up, "volunteers": vol},
#                             "actions": actions, "ngos": cur.fetchall()})
#         return db_call(run)

#     @app.route("/api/ngos/activities", methods=["GET"])
#     def ngo_activities():
#         payload = verify_token()
#         uid = payload["user_id"] if payload else -1

#         def run(cur, conn):
#             cur.execute("""SELECT t.id, t.title, t.description, t.category, t.city, t.location,
#                                   t.event_date, t.max_volunteers,
#                                   (t.complaint_id IS NOT NULL) AS linked_issue,
#                                   g.name AS ngo_name,
#                                   (SELECT COUNT(*) FROM activity_volunteers v WHERE v.activity_id=t.id) AS joined,
#                                   EXISTS(SELECT 1 FROM activity_volunteers v
#                                          WHERE v.activity_id=t.id AND v.user_id=%s) AS i_joined
#                            FROM ngo_activities t JOIN ngos g ON g.id=t.ngo_id AND g.status='verified'
#                            WHERE t.event_date >= NOW() ORDER BY t.event_date LIMIT 100""", (uid,))
#             rows = _iso(cur.fetchall())
#             for r in rows:
#                 r["i_joined"] = bool(r["i_joined"])
#                 r["linked_issue"] = bool(r["linked_issue"])
#             return jsonify({"success": True, "activities": rows})
#         return db_call(run)

#     # ---------- volunteers ----------
#     def join_leave(activity_id, joining):
#         payload = verify_token()
#         if not payload:
#             return fail("Please log in first", 401)

#         def run(cur, conn):
#             cur.execute("SELECT max_volunteers, event_date FROM ngo_activities WHERE id=%s", (activity_id,))
#             act = cur.fetchone()
#             if not act:
#                 return fail("Activity not found", 404)
#             if joining:
#                 if act["event_date"] < datetime.datetime.now():
#                     return fail("This activity has already happened")
#                 if act["max_volunteers"]:
#                     cur.execute("SELECT COUNT(*) c FROM activity_volunteers WHERE activity_id=%s", (activity_id,))
#                     if cur.fetchone()["c"] >= act["max_volunteers"]:
#                         return fail("This activity is full", 409)
#                 cur.execute("INSERT IGNORE INTO activity_volunteers (activity_id, user_id) VALUES (%s,%s)",
#                             (activity_id, payload["user_id"]))
#             else:
#                 cur.execute("DELETE FROM activity_volunteers WHERE activity_id=%s AND user_id=%s",
#                             (activity_id, payload["user_id"]))
#             conn.commit()
#             return jsonify({"success": True, "message": "You joined this activity" if joining
#                             else "You left this activity"})
#         return db_call(run)

#     @app.route("/api/ngos/activities/<int:activity_id>/join", methods=["POST"])
#     def ngo_join(activity_id):
#         return join_leave(activity_id, True)

#     @app.route("/api/ngos/activities/<int:activity_id>/leave", methods=["POST"])
#     def ngo_leave(activity_id):
#         return join_leave(activity_id, False)

#     # ---------- register + dashboard ----------
#     @app.route("/api/ngos/register", methods=["POST"])
#     def ngo_register():
#         payload = verify_token()
#         if not payload:
#             return fail("Please log in first", 401)
#         d = request.get_json(silent=True) or {}
#         name, city = _clean(d.get("name"), 120), _clean(d.get("city"), 100)
#         email, phone = _clean(d.get("contact_email"), 255), _clean(d.get("contact_phone"), 15)
#         focus = [c for c in (d.get("focus") or []) if c in CATS] if isinstance(d.get("focus"), list) else []
#         web = _safe_url(d.get("website"))
#         if not name or not city or "@" not in email:
#             return fail("Name, city and a valid contact email are required")
#         if not focus:
#             return fail("Select at least one area you work in")
#         if web is None:
#             return fail("Website must start with http:// or https://")

#         def run(cur, conn):
#             if my_ngo(cur, payload["user_id"]):
#                 return fail("You have already registered an NGO", 409)
#             cur.execute("""INSERT INTO ngos (user_id, name, focus, city, contact_email,
#                                              contact_phone, website, description)
#                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
#                         (payload["user_id"], name, ",".join(focus), city, email,
#                          phone or None, web or None, _clean(d.get("description"), 1000) or None))
#             conn.commit()
#             return jsonify({"success": True, "message": "Submitted. An admin will review your NGO."}), 201
#         return db_call(run)

#     @app.route("/api/ngos/mine", methods=["GET"])
#     def ngo_mine():
#         payload = verify_token()
#         if not payload:
#             return fail("Please log in first", 401)

#         def run(cur, conn):
#             ngo = my_ngo(cur, payload["user_id"])
#             if not ngo:
#                 return jsonify({"success": True, "ngo": None, "actions": [], "activities": []})
#             _iso([ngo])
#             cur.execute("""SELECT a.id, a.status, a.note, c.Complaint_ID, c.Category, c.Issue,
#                                   c.Area_Locality, c.City, c.Complaint_Status
#                            FROM ngo_actions a JOIN civic_complaints c ON c.Complaint_ID=a.complaint_id
#                            WHERE a.ngo_id=%s ORDER BY a.updated_at DESC""", (ngo["id"],))
#             actions = cur.fetchall()
#             cur.execute("""SELECT t.id, t.title, t.city, t.location, t.event_date, t.max_volunteers,
#                                   (SELECT COUNT(*) FROM activity_volunteers v WHERE v.activity_id=t.id) AS joined
#                            FROM ngo_activities t WHERE t.ngo_id=%s ORDER BY t.event_date DESC""", (ngo["id"],))
#             return jsonify({"success": True, "ngo": ngo, "actions": actions,
#                             "activities": _iso(cur.fetchall())})
#         return db_call(run)

#     def verified_ngo(cur, payload):
#         ngo = my_ngo(cur, payload["user_id"])
#         return ngo if ngo and ngo["status"] == "verified" else None

#     @app.route("/api/ngos/open-issues", methods=["GET"])
#     def ngo_open_issues():
#         payload = verify_token()
#         if not payload:
#             return fail("Please log in first", 401)
#         city = _clean(request.args.get("city"), 100)

#         def run(cur, conn):
#             ngo = verified_ngo(cur, payload)
#             if not ngo:
#                 return fail("Only verified NGOs can see complaints", 403)
#             sql = """SELECT c.Complaint_ID, c.Category, c.Issue, c.Area_Locality, c.City, c.Severity,
#                             c.Citizen_Support_Count,
#                             (SELECT COUNT(*) FROM ngo_actions x WHERE x.complaint_id=c.Complaint_ID) AS ngos_on_it
#                      FROM civic_complaints c
#                      WHERE c.Share_With_NGOs = 1
#                        AND c.Complaint_Status IN ('Pending','In Progress')
#                        AND NOT EXISTS (SELECT 1 FROM ngo_actions x
#                                        WHERE x.complaint_id=c.Complaint_ID AND x.ngo_id=%s)"""
#             args = [ngo["id"]]
#             if city:
#                 sql += " AND c.City LIKE %s"
#                 args.append(f"%{city}%")
#             sql += " ORDER BY c.Priority_Score DESC, c.Citizen_Support_Count DESC LIMIT 50"
#             cur.execute(sql, args)
#             return jsonify({"success": True, "issues": cur.fetchall()})
#         return db_call(run)

#     @app.route("/api/ngos/issues/<complaint_id>/take", methods=["POST"])
#     def ngo_take(complaint_id):
#         payload = verify_token()
#         if not payload:
#             return fail("Please log in first", 401)

#         def run(cur, conn):
#             ngo = verified_ngo(cur, payload)
#             if not ngo:
#                 return fail("Only verified NGOs can take up complaints", 403)
#             cur.execute("""SELECT Complaint_ID FROM civic_complaints
#                            WHERE Complaint_ID=%s AND Share_With_NGOs=1
#                              AND Complaint_Status IN ('Pending','In Progress')""", (complaint_id,))
#             if not cur.fetchone():
#                 return fail("This complaint is not available", 404)
#             cur.execute("INSERT IGNORE INTO ngo_actions (ngo_id, complaint_id) VALUES (%s,%s)",
#                         (ngo["id"], complaint_id))
#             cur.execute("UPDATE civic_complaints SET NGO_Involved='Yes' WHERE Complaint_ID=%s", (complaint_id,))
#             conn.commit()
#             return jsonify({"success": True, "message": "You have taken up this issue"})
#         return db_call(run)

#     @app.route("/api/ngos/actions/<int:action_id>/status", methods=["POST"])
#     def ngo_action_status(action_id):
#         payload = verify_token()
#         if not payload:
#             return fail("Please log in first", 401)
#         d = request.get_json(silent=True) or {}
#         status = d.get("status")
#         if status not in ACTION_STATUSES:
#             return fail("Invalid status")

#         def run(cur, conn):
#             ngo = verified_ngo(cur, payload)
#             if not ngo:
#                 return fail("Not allowed", 403)
#             cur.execute("UPDATE ngo_actions SET status=%s, note=%s WHERE id=%s AND ngo_id=%s",
#                         (status, _clean(d.get("note"), 300) or None, action_id, ngo["id"]))
#             conn.commit()
#             # TODO: call your notify module here to tell the citizen (its API is not in civic.py)
#             return jsonify({"success": True, "message": "Updated"})
#         return db_call(run)

#     @app.route("/api/ngos/activities", methods=["POST"])
#     def ngo_create_activity():
#         payload = verify_token()
#         if not payload:
#             return fail("Please log in first", 401)
#         d = request.get_json(silent=True) or {}
#         title, city, loc = _clean(d.get("title"), 150), _clean(d.get("city"), 100), _clean(d.get("location"), 255)
#         try:
#             when = datetime.datetime.fromisoformat(str(d.get("event_date")).replace("Z", "")).replace(tzinfo=None)
#         except ValueError:
#             return fail("Enter a valid date and time")
#         if not title or not city or not loc:
#             return fail("Title, city and location are required")
#         if when < datetime.datetime.now():
#             return fail("The date must be in the future")
#         try:
#             mx = int(d["max_volunteers"]) if d.get("max_volunteers") not in (None, "") else None
#             if mx is not None and not 1 <= mx <= 10000:
#                 raise ValueError
#         except (ValueError, TypeError):
#             return fail("Max volunteers must be between 1 and 10000")
#         cat = d.get("category") if d.get("category") in CATS else None

#         def run(cur, conn):
#             ngo = verified_ngo(cur, payload)
#             if not ngo:
#                 return fail("Only verified NGOs can create activities", 403)
#             cid = _clean(d.get("complaint_id"), 40) or None
#             if cid:  # may only link to a complaint this NGO actually took up
#                 cur.execute("SELECT 1 FROM ngo_actions WHERE ngo_id=%s AND complaint_id=%s", (ngo["id"], cid))
#                 if not cur.fetchone():
#                     return fail("You can only link complaints you took up")
#             cur.execute("""INSERT INTO ngo_activities (ngo_id, title, description, category, city,
#                                                        location, event_date, max_volunteers, complaint_id)
#                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
#                         (ngo["id"], title, _clean(d.get("description"), 1500) or None, cat, city, loc,
#                          when, mx, cid))
#             conn.commit()
#             return jsonify({"success": True, "message": "Activity published"}), 201
#         return db_call(run)

#     # ---------- admin ----------
#     @app.route("/api/admin/ngos", methods=["GET"])
#     def admin_ngos():
#         payload = verify_token()
#         if not payload or payload.get("role") != "admin":
#             return fail("Admins only", 403)

#         def run(cur, conn):
#             cur.execute("""SELECT id, name, focus, city, contact_email, contact_phone, website,
#                                   description, status FROM ngos
#                            ORDER BY FIELD(status,'pending','verified','rejected'), created_at DESC""")
#             return jsonify({"success": True, "ngos": cur.fetchall()})
#         return db_call(run)

#     @app.route("/api/admin/ngos/<int:ngo_id>/status", methods=["POST"])
#     def admin_ngo_status(ngo_id):
#         payload = verify_token()
#         if not payload or payload.get("role") != "admin":
#             return fail("Admins only", 403)
#         status = (request.get_json(silent=True) or {}).get("status")
#         if status not in ("verified", "rejected"):
#             return fail("Invalid status")

#         def run(cur, conn):
#             cur.execute("UPDATE ngos SET status=%s WHERE id=%s", (status, ngo_id))
#             conn.commit()
#             return jsonify({"success": True, "message": f"NGO {status}"})
#         return db_call(run)
