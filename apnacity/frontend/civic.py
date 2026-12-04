        candidates.append(parts[1:])
    for cand in candidates:
        cur, found = BASE_DIR, []
        for part in cand:
            try:
                names = os.listdir(cur)
            except OSError:
                found = None
                break
            match = part if part in names else next((n for n in names if n.lower() == part.lower()), None)
            if not match:
                found = None
                break
            found.append(match)
            cur = os.path.join(cur, match)
        if found and os.path.isfile(cur):
            return "/".join(found)
    return None


def is_private_path(path):
    norm = path.replace("\\", "/").lower()
    return norm.startswith(PRIVATE_PREFIXES) or any(p.startswith(".") for p in norm.split("/"))


@app.route("/uploads/<path:filename>", methods=["GET"])
def uploaded_files(filename):
    """Public photos (Verified Impact BEFORE/AFTER). Complaint photos are never served here."""
    norm = filename.replace("\\", "/").lower()
    if (norm.startswith("complaints/") or not norm.endswith(ALLOWED_EXT)
            or any(p.startswith(".") or p == ".." for p in norm.split("/"))):
        return jsonify({"success": False, "message": "Not found"}), 404
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/<path:filename>", methods=["GET"])
def site_files(filename):
    # only serve website files, never civic.py / requirements.txt / private photos
    if not filename.lower().endswith(ALLOWED_EXT) or is_private_path(filename):
        return jsonify({"success": False, "message": "Not found"}), 404
    real = find_site_file(filename)
    if not real or is_private_path(real):
        return jsonify({"success": False, "message": "Not found"}), 404
    return send_from_directory(BASE_DIR, real)


# ==============================
# FEATURE MODULES (notify.py, extras.py, ai_routes.py)
# ==============================

_app_ready = False


def init_app():
    """Create the tables, then register the optional modules. Safe to call twice.
    Order matters: tables first, because the modules add columns to them."""
    global _app_ready, notify
    if _app_ready:
        return True

    db_ok = init_db()

    try:
        import notify as _notify
        _notify.register_notify_routes(app, verify_token, get_db)
        notify = _notify
    except ImportError as e:
        print(f"Notifications are off ({e}). Run: pip install -r req.txt")

    try:
        import extras
        extras.register_extra_routes(app, verify_token, get_db, UPLOAD_ROOT)
    except ImportError as e:
        print(f"Photo/support routes are off ({e}).")

    try:
        import ai_routes
        ai_routes.register_ai_routes(app, verify_token, get_db, detect_category, DEPARTMENTS)
    except ImportError as e:
        print(f"AI routes are off ({e}). Run: pip install -r req.txt")

    # Mark ready only after route modules have been registered. If DB setup failed,
    # a later explicit init_app() call can retry database initialization.
    _app_ready = True
    return db_ok


# gunicorn (Render) imports this file and never runs the __main__ block below,
# so set up the tables and the extra modules here as well.
if __name__ != "__main__" and os.getenv("AUTO_INIT", "true").lower() == "true":
    init_app()


# ==============================
# RUN
# ==============================

if __name__ == "__main__":
    if SECRET_KEY == "CIVICAI_SECRET_KEY_CHANGE_THIS":
        print("WARNING: using the default JWT secret. Set JWT_SECRET before deploying.")

    if not init_app():
        print("Database not available - pages will open, but login/report will fail "
              "until MySQL is running and DB_PASSWORD is set.")

    URL = "http://127.0.0.1:5000/"
    print(f"Opening {URL} in your browser...")
    threading.Timer(1.2, lambda: webbrowser.open(URL)).start()

    # use_reloader=False so the browser opens only once
    app.run(host="127.0.0.1", port=5000, debug=DEBUG, use_reloader=False)
