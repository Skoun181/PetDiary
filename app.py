import os
import hmac
from ipaddress import ip_address
import secrets
import hashlib
import time
import threading
from tempfile import SpooledTemporaryFile
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit
from flask import Request, Flask, abort, request, render_template, redirect, url_for, jsonify, flash, session
from io import BytesIO
from flask import send_file
from backups import BackupError, MAX_ARCHIVE_BYTES, create_portable_backup, restore_portable_backup
from finance import COST_SCHEMA, COST_CATEGORIES, parse_cents, euro, input_euro
from health_report import health_pdf
from medications import calendar_rows, effective_start
from migrations import migrate, SCHEMA_VERSION
from catalog import BREEDS, COLORS, SEX, CHIP_LOCATIONS, TATTOO_LOCATIONS, PRODUCTS, product_suggestions

CATEGORIES = {"visit":"Termin", "vaccine":"Impfung", "exam":"Untersuchung", "lab":"Labor/Befund", "med":"Medikament", "worm":"Entwurmung", "weight":"Gewicht", "food":"Ernährung", "note":"Notiz", "reminder":"Erinnerung", "titer":"Tollwut-Antikörpertest", "parasite":"Parasitenbehandlung"}
PET_FIELDS = ["name","species","breed","birth","sex","color","chip","chip_date","chip_location","tattoo","owner","owner_contact","passport","issuer","issued","features","tattoo_location"]
RECORD_FIELDS = ["kind","title","day","vet","notes","product","batch","valid_from","valid_until","due","weight","dose","dose_unit","duration","dose_times"]
REMINDER_DAYS = 365
MAX_FILE = 10 * 1024 * 1024
SCHEMA = """
CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS admin_account (id INTEGER PRIMARY KEY CHECK(id=1), username TEXT NOT NULL, password_hash TEXT NOT NULL, session_version TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS pets (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, species TEXT NOT NULL, breed TEXT, birth TEXT, sex TEXT, color TEXT,
 chip TEXT, chip_date TEXT, chip_location TEXT, tattoo TEXT, owner TEXT, owner_contact TEXT, passport TEXT, issuer TEXT, issued TEXT
);
CREATE TABLE IF NOT EXISTS records (
 id INTEGER PRIMARY KEY, pet_id INTEGER NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, title TEXT NOT NULL, day TEXT NOT NULL, vet TEXT, notes TEXT, product TEXT, batch TEXT,
 valid_from TEXT, valid_until TEXT, due TEXT, weight TEXT, done INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS records_pet_day ON records(pet_id, day DESC, id DESC);
CREATE INDEX IF NOT EXISTS records_due ON records(done, due);
CREATE TABLE IF NOT EXISTS attachments (
 id INTEGER PRIMARY KEY, record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
 name TEXT NOT NULL, mime TEXT NOT NULL, data BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS attachments_record ON attachments(record_id);
CREATE TABLE IF NOT EXISTS pet_photos (pet_id INTEGER PRIMARY KEY REFERENCES pets(id) ON DELETE CASCADE, mime TEXT NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS products (name TEXT PRIMARY KEY COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS dose_checks (record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE, day TEXT NOT NULL, clock TEXT NOT NULL, PRIMARY KEY(record_id,day,clock));
"""

def create_app(config=None):
    app = Flask(__name__)
    app.config.update(DATA_DIR=os.getenv("DATA_DIR", "/data"),
        TZ=os.getenv("TZ","Europe/Berlin"), MAX_CONTENT_LENGTH=55*1024*1024,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE","0")=="1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8), SESSION_REFRESH_EACH_REQUEST=False)
    if config:
        app.config.update(config)
    # Keep local login operational even when optional OIDC settings are incomplete.
    def minutes(key, default, minimum, maximum):
        try:
            value = int(app.config.get(key, os.getenv(key, str(default))))
            if not minimum <= value <= maximum:
                raise ValueError()
            return value
        except (TypeError, ValueError):
            app.logger.warning("Invalid %s; using default %s", key, default)
            return default

    idle_seconds = minutes("PETDIARY_SESSION_IDLE_MINUTES", 30, 1, 1440) * 60
    absolute_seconds = minutes("PETDIARY_SESSION_MAX_MINUTES", 480, 1, 10080) * 60
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(seconds=absolute_seconds)
    def setting(key, default=""):
        return str(app.config.get(key, os.getenv(key, default))).strip()

    issuer = setting("PETDIARY_OIDC_ISSUER")
    client_id = setting("PETDIARY_OIDC_CLIENT_ID")
    client_secret = setting("PETDIARY_OIDC_CLIENT_SECRET")
    redirect_uri = setting("PETDIARY_OIDC_REDIRECT_URI")
    required_group = setting("PETDIARY_OIDC_GROUP", "petdiary-admins")
    oidc_client = None
    oidc_context = ""
    oidc_origin = ""
    if any((issuer, client_id, client_secret, redirect_uri)):
        try:
            i, r = urlsplit(issuer), urlsplit(redirect_uri)
            if (not all((issuer, client_id, client_secret, redirect_uri, required_group))
                    or not app.config["SESSION_COOKIE_SECURE"]
                    or any(u.scheme != "https" or not u.hostname or u.username or u.password
                           or u.query or u.fragment for u in (i, r))
                    or r.path != "/auth/oidc/callback"):
                raise ValueError("OIDC requires complete HTTPS configuration")
            from authlib.integrations.flask_client import OAuth
            oauth = OAuth(app)
            oidc_client = oauth.register(
                name="authentik", client_id=client_id, client_secret=client_secret,
                server_metadata_url=issuer.rstrip("/") + "/.well-known/openid-configuration",
                client_kwargs={"scope": "openid profile", "code_challenge_method": "S256",
                               "default_timeout": 10},
            )
            # Lax permits the top-level GET callback; all state-changing forms retain CSRF checks.
            app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
            oidc_origin = "https://" + i.netloc
            oidc_context = hashlib.sha256(
                "\0".join((issuer, client_id, required_group)).encode()).hexdigest()
        except Exception:
            oidc_client = None
            app.logger.warning("Optional OIDC configuration invalid; local login remains available")

    tz = ZoneInfo(app.config["TZ"])
    app.config.setdefault("SETUP_TOKEN", os.getenv("PETDIARY_SETUP_TOKEN", ""))
    app.config.setdefault("TRUSTED_PROXY_IPS", os.getenv("PETDIARY_TRUSTED_PROXY_IPS", ""))
    proxies = {ip_address(value.strip()) for value in app.config["TRUSTED_PROXY_IPS"].split(",") if value.strip()}
    folder = Path(app.config["DATA_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "petdiary.sqlite3"
    uploads = folder / ".uploads"
    uploads.mkdir(mode=0o700, exist_ok=True)

    class UploadRequest(Request):
        def _get_file_stream(self, total_content_length, content_type, filename=None, content_length=None):
            return SpooledTemporaryFile(max_size=500 * 1024, mode="w+b", dir=uploads)

    app.request_class = UploadRequest

    @contextmanager
    def db():
        con = sqlite3.connect(path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=10000")
        try:
            with con:
                yield con
        finally:
            con.close()

    with db() as con:
        if con.execute("PRAGMA user_version").fetchone()[0] > SCHEMA_VERSION:
            raise RuntimeError("Die Datenbank gehört zu einer neueren PetDiary-Version.")
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA+COST_SCHEMA)
        con.execute("BEGIN IMMEDIATE")
        migrate(con)
        con.executemany("INSERT OR IGNORE INTO products(name) VALUES (?)",[(p,) for p in PRODUCTS])
        con.execute("INSERT OR IGNORE INTO app_settings VALUES ('session_secret',?)",(secrets.token_hex(32),))
        app.secret_key=con.execute("SELECT value FROM app_settings WHERE key='session_secret'").fetchone()[0]
        # Import old credentials once, when upgrading from the initial ENV version.
        old_password=os.getenv("ADMIN_PASSWORD","")
        if old_password and not con.execute("SELECT 1 FROM admin_account").fetchone():
            con.execute("INSERT OR IGNORE INTO admin_account VALUES (1,?,?,?)",
                        (os.getenv("ADMIN_USER","admin"),generate_password_hash(old_password),secrets.token_hex(16)))
            old_token=os.getenv("API_TOKEN","")
            if old_token:
                con.execute("INSERT OR IGNORE INTO app_settings VALUES ('api_token_hash',?)",
                            (hashlib.sha256(old_token.encode()).hexdigest(),))
        existing=con.execute("SELECT 1 FROM pets LIMIT 1").fetchone()
        admin_exists = con.execute("SELECT 1 FROM admin_account").fetchone()
        if existing and not admin_exists:
            raise RuntimeError("Bestehende Tierdaten ohne Admin-Konto. Beim ersten Upgrade alte ADMIN_USER/ADMIN_PASSWORD einmalig bereitstellen.")
        if not admin_exists and not app.config["SETUP_TOKEN"]:
            token_file = folder / "setup-token"
            try:
                with os.fdopen(os.open(token_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
                    stream.write(secrets.token_urlsafe(24) + "\n")
            except FileExistsError:
                pass
            app.config["SETUP_TOKEN"] = token_file.read_text().strip()
            if not app.config["SETUP_TOKEN"]:
                raise RuntimeError("Die Setup-Token-Datei ist leer.")
    login_lock=threading.Lock()
    failures={}
    password_slots=threading.BoundedSemaphore(2)

    def today():
        return datetime.now(tz).date()

    def equal(a,b):
        return hmac.compare_digest(str(a).encode(),str(b).encode())

    def csrf():
        if "csrf" not in session:
            session["csrf"] = os.urandom(32).hex()
        return session["csrf"]

    def account():
        with db() as con:
            return con.execute("SELECT * FROM admin_account WHERE id=1").fetchone()

    def session_remaining():
        now = int(time.time())
        started = session.get("started_at")
        activity = session.get("last_activity")
        if type(started) is not int or type(activity) is not int or not started <= activity <= now:
            return 0
        return max(0, min(started + absolute_seconds, activity + idle_seconds) - now)

    def signed_in(a):
        return (a is not None and equal(session.get("version",""),a["session_version"])
                and session_remaining() > 0
                and ("oidc_context" not in session or
                     (oidc_client is not None and equal(session["oidc_context"], oidc_context))))

    def start_session(a, federated=False):
        session.clear()
        session["version"]=a["session_version"]
        session["started_at"]=session["last_activity"]=int(time.time())
        if federated:
            session["oidc_context"]=oidc_context
        session.permanent=True

    def new_credentials():
        username=request.form.get("username","").strip()
        password=request.form.get("password","")
        if not 1<=len(username)<=80 or not 12<=len(password)<=256:
            raise ValueError("Benutzername (1–80 Zeichen) und Passwort (12–256 Zeichen) angeben.")
        if password!=request.form.get("confirm_password",""):
            raise ValueError("Die Passwörter stimmen nicht überein.")
        return username,password

    @app.before_request
    def auth():
        # Override the ordinary 55 MiB upload cap for a validated ZIP restore only.
        if request.endpoint=="backup_import":
            request.max_content_length=MAX_ARCHIVE_BYTES+2*1024*1024
        if request.endpoint in ("health","static"):
            return
        if request.path.startswith("/api/"):
            with db() as con:
                token=con.execute("SELECT value FROM app_settings WHERE key='api_token_hash'").fetchone()
            supplied=request.headers.get("Authorization","")
            if not token or not supplied.startswith("Bearer ") or not equal(hashlib.sha256(supplied[7:].encode()).hexdigest(),token[0]):
                return jsonify(error="Unauthorized"),401
            return
        a=account()
        was_signed = "version" in session
        expired = (was_signed and a is not None
                   and equal(session.get("version",""),a["session_version"])
                   and session_remaining() == 0)
        valid = signed_in(a)
        if was_signed and not valid:
            session.clear()
        public = ("login", "oidc_start", "oidc_callback")
        session_endpoints = ("session_status", "session_activity")
        if request.endpoint in session_endpoints and not valid:
            return jsonify(error="Session expired"),401
        if a is not None and was_signed and not valid and request.endpoint not in public:
            return redirect(url_for("login", **({"expired": 1} if expired else {})),303)
        if request.method=="POST" and (not session.get("csrf") or not equal(request.form.get("csrf",""),session["csrf"])):
            abort(403)
        if a is None:
            if request.endpoint!="setup":
                return redirect(url_for("setup"),303)
        elif request.endpoint=="setup":
            return redirect(url_for("home" if valid else "login"),303)
        elif request.endpoint not in public and not valid:
            return redirect(url_for("login"),303)
        if valid and request.endpoint != "session_status":
            session["last_activity"] = int(time.time())

    @app.route("/setup",methods=["GET","POST"])
    def setup():
        if request.method=="POST":
            try:
                token=app.config["SETUP_TOKEN"]
                if token and not equal(request.form.get("setup_token",""),token):
                    abort(403)
                username,password=new_credentials()
                with db() as con:
                    result=con.execute("INSERT OR IGNORE INTO admin_account VALUES (1,?,?,?)",
                        (username,generate_password_hash(password),secrets.token_hex(16)))
                    created=result.rowcount==1
                if not created:
                    return redirect(url_for("login"),303)
                start_session(account())
                return redirect(url_for("home"),303)
            except ValueError as e:
                flash(str(e))
        return page("setup", setup_token_required=bool(app.config["SETUP_TOKEN"]))

    @app.route("/login",methods=["GET","POST"])
    def login():
        a=account()
        if signed_in(a):
            return redirect(url_for("home"),303)
        if request.method=="POST":
            address = request.remote_addr or "unknown"
            if proxies:
                try:
                    if ip_address(address) in proxies:
                        address = str(ip_address(request.headers.get("X-Forwarded-For", "").strip()))
                except ValueError:
                    pass
            with login_lock:
                now = time.monotonic()
                for key, (_, expires) in list(failures.items()):
                    if expires <= now:
                        del failures[key]
                attempts, expires = failures.get(address, (0, now + 60))
                if attempts >= 5 or (address not in failures and len(failures) >= 4096):
                    return page("login", login_error="Zu viele Anmeldeversuche. Bitte in einer Minute erneut versuchen."),429
                failures[address] = (attempts + 1, expires)
            if not password_slots.acquire(blocking=False):
                return page("login", login_error="Anmeldung ausgelastet. Bitte erneut versuchen."),429
            try:
                password = request.form.get("password","")
                username = request.form.get("username","").strip()
                valid = bool(a and len(password)<=256 and check_password_hash(a["password_hash"],password) and equal(username,a["username"]))
            finally:
                password_slots.release()
            if not valid:
                return page("login", login_error="Benutzername oder Passwort ist falsch."),401
            with login_lock:
                failures.pop(address, None)
            start_session(a)
            return redirect(url_for("home"),303)
        return page("login", login_error="Du wurdest automatisch abgemeldet. Bitte melde dich erneut an." if request.args.get("expired") == "1" else None)

    @app.post("/auth/oidc/login")
    def oidc_start():
        if oidc_client is None:
            abort(404)
        if signed_in(account()):
            return redirect(url_for("home"),303)
        session.clear()
        session["oidc_started"] = int(time.time())
        try:
            return oidc_client.authorize_redirect(redirect_uri)
        except Exception:
            session.clear()
            app.logger.warning("OIDC authorization could not be started")
            return page("login", login_error="authentik ist momentan nicht erreichbar. Die lokale Anmeldung bleibt möglich."),503

    @app.get("/auth/oidc/callback")
    def oidc_callback():
        if oidc_client is None:
            abort(404)
        if signed_in(account()):
            return redirect(url_for("home"),303)
        started = session.pop("oidc_started", None)
        phase = "callback_session"
        try:
            if type(started) is not int or not 0 <= int(time.time()) - started <= 600:
                raise ValueError("Missing or expired OIDC transaction")
            # Authlib validates state, PKCE exchange, ID token signature, audience and nonce.
            # Only the validated ID token claims are used for authorization, not user input.
            phase = "token_exchange_and_validation"
            token = oidc_client.authorize_access_token()
            claims = token.get("userinfo")
            phase = "verified_identity"
            if claims and claims.get("iss") != issuer:
                phase = "issuer_mismatch"
            if (not token.get("id_token") or not claims or claims.get("iss") != issuer
                    or not isinstance(claims.get("sub"), str) or not claims["sub"]):
                raise ValueError("Missing verified OIDC identity")
            phase = "group_authorization"
            groups = claims.get("groups")
            if not isinstance(groups, list) or required_group not in groups:
                session.clear()
                app.logger.warning("OIDC login rejected: phase=group_authorization groups_present=%s", isinstance(groups, list))
                return page("login", login_error="Dein authentik-Konto ist nicht für PetDiary freigegeben."),403
            a = account()
            if a is None:
                raise ValueError("Local account not initialized")
            start_session(a, federated=True)
            return redirect(url_for("home"),303)
        except Exception as exc:
            session.clear()
            # Never log exception messages, callback URLs, authorization codes or tokens.
            error = getattr(exc, "error", None)
            if not isinstance(error, str) or error not in ("invalid_client", "invalid_grant", "invalid_request", "unauthorized_client", "access_denied", "invalid_scope", "mismatching_state", "server_error", "temporarily_unavailable"):
                error = "unspecified"
            app.logger.warning("OIDC login rejected: phase=%s type=%s code=%s", phase, type(exc).__name__, error)
            return page("login", login_error="Anmeldung mit authentik fehlgeschlagen. Du kannst dich weiterhin lokal anmelden."),401

    @app.get("/session/status")
    def session_status():
        return jsonify(remaining=session_remaining())

    @app.post("/session/activity")
    def session_activity():
        return jsonify(remaining=session_remaining())

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"),303)

    @app.route("/settings",methods=["GET","POST"])
    def settings():
        a=account()
        new_token=None
        if request.method=="POST":
            action=request.form.get("action")
            if action in ("generate","revoke","password"):
                password=request.form.get("current_password","")
                if len(password)>256 or not check_password_hash(a["password_hash"],password):
                    flash("Aktuelles Passwort ist falsch.")
                elif action=="password":
                    try:
                        username,password=new_credentials()
                        with db() as con:
                            con.execute("UPDATE admin_account SET username=?,password_hash=?,session_version=? WHERE id=1",
                                        (username,generate_password_hash(password),secrets.token_hex(16)))
                        start_session(account())
                        flash("Kontodaten aktualisiert. Andere Sitzungen wurden abgemeldet.")
                    except ValueError as e:
                        flash(str(e))
                else:
                    with db() as con:
                        if action=="generate":
                            new_token=secrets.token_urlsafe(32)
                            con.execute("INSERT OR REPLACE INTO app_settings VALUES ('api_token_hash',?)",
                                        (hashlib.sha256(new_token.encode()).hexdigest(),))
                        else:
                            con.execute("DELETE FROM app_settings WHERE key='api_token_hash'")
                            flash("API-Token widerrufen.")
            else:
                abort(400)
        with db() as con:
            token_active=con.execute("SELECT 1 FROM app_settings WHERE key='api_token_hash'").fetchone() is not None
        return page("settings",username=account()["username"],token_active=token_active,new_token=new_token,
                    sso=sso_details())

    def sso_details():
        # Never pass the client secret to a template. Also hide URLs with embedded credentials.
        def visible_url(value):
            if not value:
                return ""
            try:
                parsed = urlsplit(value)
                if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                        or parsed.query or parsed.fragment):
                    return "Ungültige HTTPS-URL – Konfiguration prüfen"
            except ValueError:
                return "Ungültige HTTPS-URL – Konfiguration prüfen"
            return value

        return {
            "enabled": oidc_client is not None,
            "configured": any((issuer, client_id, client_secret, redirect_uri)),
            "issuer": visible_url(issuer),
            "client_id": client_id,
            "redirect_uri": visible_url(redirect_uri),
            "group": required_group,
            "secret_set": bool(client_secret),
            "secure_cookie": app.config["SESSION_COOKIE_SECURE"],
            "idle_minutes": idle_seconds // 60,
            "max_minutes": absolute_seconds // 60,
            "login_method": "authentik (OIDC)" if "oidc_context" in session else "Lokal",
        }

    @app.get("/help/sso")
    def help_sso():
        return page("help_sso", sso=sso_details())

    @app.get("/help/home-assistant")
    def help_home_assistant():
        return page("help_home_assistant")

    def backup_error(message, status=400):
        if "application/json" in request.headers.get("Accept", ""):
            return jsonify(error=message),status
        flash(message,"error")
        return redirect(url_for("settings")+"#backups",303)

    def authorized_backup():
        password=request.form.get("current_password","")
        user=account()
        return bool(user and len(password)<=256 and check_password_hash(user["password_hash"],password))

    @app.post("/settings/backups/export")
    def backup_export():
        if not authorized_backup():
            return backup_error("Aktuelles Passwort ist falsch.",403)
        try:
            temporary, archive, counts=create_portable_backup(path,folder,Path(__file__).with_name("VERSION").read_text().strip())
            # Stream from disk so large ZIPs do not need to be buffered by Flask.
            # The finally clause also removes the temporary files on client disconnect.
            def chunks():
                try:
                    with archive.open("rb") as stream:
                        for block in iter(lambda: stream.read(1024*1024), b""):
                            yield block
                finally:
                    temporary.cleanup()
            response=app.response_class(chunks(),mimetype="application/zip")
            response.headers["Content-Disposition"]='attachment; filename="'+archive.name+'"'
            response.headers["Content-Length"]=str(archive.stat().st_size)
            response.call_on_close(temporary.cleanup)
            return response
        except BackupError as error:
            app.logger.warning("Portable backup rejected: %s",str(error))
            return backup_error(str(error),400)
        except Exception:
            app.logger.exception("Portable backup export failed")
            return backup_error("Das Backup konnte nicht erstellt werden. Bitte die Serverlogs prüfen.",500)

    @app.post("/settings/backups/import")
    def backup_import():
        if not authorized_backup():
            return backup_error("Aktuelles Passwort ist falsch.",403)
        if request.form.get("confirm_text","")!="ERSETZEN" or request.form.get("confirm_overwrite")!="yes":
            return backup_error("Bitte den Datenersatz mit ERSETZEN bestätigen.",400)
        try:
            counts,safety=restore_portable_backup(request.files.get("backup"),path,folder,PRODUCTS)
            summary={"pets":counts["pets"],"records":counts["records"],
                     "attachments":counts["attachments"],"pet_photos":counts["pet_photos"],
                     "dose_checks":counts["dose_checks"],"costs":counts["costs"]}
            if "application/json" in request.headers.get("Accept",""):
                return jsonify(ok=True,imported=summary,safety_backup=safety),200
            flash(f"Import erfolgreich: {summary['pets']} Tiere, {summary['records']} Akteneinträge und {summary['attachments']} Anhänge. Sicherheitskopie: {safety}")
            return redirect(url_for("settings")+"#backups",303)
        except BackupError as error:
            app.logger.warning("Portable backup import rejected: %s",str(error))
            return backup_error(str(error),400)
        except Exception:
            app.logger.exception("Portable backup import failed")
            return backup_error("Import fehlgeschlagen. Die Daten wurden nicht ersetzt; bitte die Serverlogs prüfen.",500)

    @app.after_request
    def headers(r):
        r.headers["X-Content-Type-Options"]="nosniff"
        r.headers["Referrer-Policy"]="no-referrer"
        r.headers["X-Frame-Options"]="SAMEORIGIN"
        # Some browsers apply form-action to redirects after a form submission.
        form_action = "'self'"
        if oidc_client is not None and request.endpoint in ("login", "oidc_start", "oidc_callback"):
            form_action += " " + oidc_origin
        r.headers.setdefault("Content-Security-Policy","default-src 'self'; style-src 'self'; img-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'none'; form-action "+form_action+"; frame-ancestors 'self'")
        if request.endpoint != "static":
            r.headers["Cache-Control"]="no-store"
        return r

    def page(screen, **kwargs):
        return render_template("index.html",screen=screen,categories=CATEGORIES,csrf=csrf(),today=today().isoformat(),cost_categories=COST_CATEGORIES,euro=euro,input_euro=input_euro,breeds=BREEDS,colors=COLORS,sex_options=SEX,chip_locations=CHIP_LOCATIONS,tattoo_locations=TATTOO_LOCATIONS,oidc_enabled=oidc_client is not None,session_remaining=session_remaining(),**kwargs)

    def item(con,table,pk):
        # table is chosen solely by server code
        row = con.execute("SELECT * FROM "+table+" WHERE id=?",(pk,)).fetchone()
        if row is None: abort(404)
        return dict(row)

    def values(fields, dates=(), prefix=""):
        result = {}
        for field in fields:
            v = request.form.get(prefix+field,"").strip()
            if len(v) > (10000 if field=="notes" else 300):
                raise ValueError("Eingabe zu lang: "+field)
            if field in dates and v:
                v = date.fromisoformat(v).isoformat()
            result[field] = v
        return result

    def reminder_rows(con, days=None):
        sql = """SELECT r.id,r.pet_id,p.name AS pet,r.kind,r.title,r.due
                 FROM records r JOIN pets p ON p.id=r.pet_id
                 WHERE r.done=0 AND r.due!='' """
        args = ()
        if days is not None:
            sql += "AND r.due<=? "
            args = ((today()+timedelta(days=days)).isoformat(),)
        rows = [dict(r) for r in con.execute(sql+"ORDER BY r.due,r.id",args)]
        for r in rows:
            r["days_left"]=(date.fromisoformat(r["due"])-today()).days
        return rows

    @app.get("/healthz")
    def health():
        with db() as con:
            con.execute("SELECT 1 FROM pets LIMIT 1").fetchone()
        return {"status":"ok"}

    def medication_rows(con, start, end, pid=None):
        return calendar_rows(con, start, end, tz, pid)

    @app.get("/api/v1/medications")
    def api_medications():
        try:
            days=int(request.args.get("days","7"))
            start=date.fromisoformat(request.args.get("start",today().isoformat()))
            if not 1<=days<=31: raise ValueError()
            end=start+timedelta(days=days-1)
        except (ValueError,OverflowError):
            return jsonify(error="days must be 1..31 and start YYYY-MM-DD"),400
        with db() as con:
            rows=medication_rows(con,start,end)
        now=datetime.now(tz)
        pending=[r for r in rows if not r["done"]]
        future=[r for r in pending if (datetime.fromisoformat(r["scheduled_at"]).timestamp()>=now.timestamp() if r["scheduled_at"] else r["day"]>now.date().isoformat())]
        due=[r for r in pending if (datetime.fromisoformat(r["scheduled_at"]).timestamp()<=now.timestamp() if r["scheduled_at"] else r["day"]<=now.date().isoformat())]
        return jsonify(count=len(pending),due_count=len(due),next=future[0] if future else None,medications=rows,timezone=app.config["TZ"])

    @app.post("/medications/<int:rid>/check")
    def medication_check(rid):
        try:
            day=date.fromisoformat(request.form.get("day",""))
            clock=request.form.get("clock","")
        except ValueError:
            abort(400)
        with db() as con:
            r=item(con,"records",rid)
            if request.form.get("action")=="undo":
                con.execute("DELETE FROM dose_checks WHERE record_id=? AND day=? AND clock=?",(rid,day.isoformat(),clock))
            elif request.form.get("action")=="mark":
                if r["kind"]!="med" or not r["duration"] or clock not in r["dose_times"].split(","):
                    abort(400)
                first = date.fromisoformat(r["day"])
                effective = date.fromisoformat(r["schedule_from"] or r["day"])
                if not max(first, effective) <= day <= first + timedelta(days=int(r["duration"])-1):
                    abort(400)
                con.execute("""INSERT OR IGNORE INTO dose_checks(record_id,day,clock,product,dose,dose_unit)
                               VALUES (?,?,?,?,?,?)""",(rid,day.isoformat(),clock,r["product"],r["dose"],r["dose_unit"]))
            else: abort(400)
        return redirect(url_for("home",week=request.form.get("week",day.isoformat()),pet=request.form.get("pet",""))+"#med-calendar",303)

    @app.get("/")
    def home():
        with db() as con:
            pets = [dict(r) for r in con.execute("SELECT p.*, EXISTS(SELECT 1 FROM pet_photos WHERE pet_id=p.id) AS has_photo FROM pets p ORDER BY name,id")]
            reminders = reminder_rows(con,REMINDER_DAYS)
            try:
                selected=date.fromisoformat(request.args.get("week",today().isoformat()))
                monday=selected-timedelta(days=selected.weekday())
                sunday=monday+timedelta(days=6)
                previous=(monday-timedelta(days=7)).isoformat()
                following=(monday+timedelta(days=7)).isoformat()
                selected_pet=int(request.args["pet"]) if request.args.get("pet") else None
            except (ValueError,OverflowError):
                abort(400)
            rows=medication_rows(con,monday,sunday,selected_pet)
            calendar=[dict(day=(monday+timedelta(days=i)).isoformat(),label=["Mo","Di","Mi","Do","Fr","Sa","So"][i],items=[]) for i in range(7)]
            for row in rows:
                calendar[(date.fromisoformat(row["day"])-monday).days]["items"].append(row)
        return page("home",pets=pets,reminders=reminders,calendar=calendar,week=monday.isoformat(),previous=previous,following=following,selected_pet=selected_pet)

    @app.get("/reminders")
    def reminders():
        with db() as con:
            return page("reminders",reminders=reminder_rows(con))

    @app.route("/pets/new",methods=["GET","POST"])
    @app.route("/pets/<int:pid>/edit",methods=["GET","POST"])
    def pet_edit(pid=None):
        with db() as con:
            pet=item(con,"pets",pid) if pid is not None else {}
            if request.method=="POST":
                try:
                    d=values(PET_FIELDS,("birth","chip_date","issued"))
                    if not d["name"] or not d["species"]: raise ValueError("Name und Tierart sind Pflicht.")
                    photo=request.files.get("photo")
                    photo_data=None
                    if photo and photo.filename:
                        data=photo.stream.read(5*1024*1024+1)
                        if len(data)>5*1024*1024: raise ValueError("Profilbild maximal 5 MB.")
                        if data.startswith(bytes.fromhex("ffd8ff")): mime="image/jpeg"
                        elif data.startswith(bytes.fromhex("89504e470d0a1a0a")): mime="image/png"
                        elif data[:4]==b"RIFF" and data[8:12]==b"WEBP": mime="image/webp"
                        else: raise ValueError("Nur JPEG, PNG und WebP als Profilbild.")
                        photo_data=(mime,data)
                    if pid is None:
                        pid=con.execute("INSERT INTO pets ("+",".join(PET_FIELDS)+") VALUES ("+",".join("?" for _ in PET_FIELDS)+")",list(d.values())).lastrowid
                    else:
                        con.execute("UPDATE pets SET "+",".join(k+"=?" for k in PET_FIELDS)+" WHERE id=?",[*d.values(),pid])
                    if photo_data:
                        con.execute("INSERT OR REPLACE INTO pet_photos VALUES (?,?,?)",(pid,*photo_data))
                    elif request.form.get("remove_photo")=="yes":
                        con.execute("DELETE FROM pet_photos WHERE pet_id=?",(pid,))
                    return redirect(url_for("pet_detail",pid=pid),303)
                except ValueError as e:
                    flash(str(e),"error")
                    pet={**pet,**request.form.to_dict()}
            return page("pet_edit",pet=pet,pid=pid,has_photo=bool(con.execute("SELECT 1 FROM pet_photos WHERE pet_id=?",(pid,)).fetchone()))

    @app.get("/pets/<int:pid>/photo")
    def pet_photo(pid):
        with db() as con:
            row=con.execute("SELECT mime,data FROM pet_photos WHERE pet_id=?",(pid,)).fetchone()
        if row is None: abort(404)
        return send_file(BytesIO(row["data"]),mimetype=row["mime"],conditional=True)

    @app.post("/pets/<int:pid>/delete")
    def pet_delete(pid):
        with db() as con:
            p=item(con,"pets",pid)
            if request.form.get("confirm")!=p["name"]: abort(400)
            con.execute("DELETE FROM pets WHERE id=?",(pid,))
        return redirect(url_for("home"),303)

    @app.get("/pets/<int:pid>")
    def pet_detail(pid):
        tab=request.args.get("tab","timeline")
        category=request.args.get("kind","")
        with db() as con:
            pet=item(con,"pets",pid)
            pet["has_photo"]=bool(con.execute("SELECT 1 FROM pet_photos WHERE pet_id=?",(pid,)).fetchone())
            rows=con.execute("SELECT * FROM records WHERE pet_id=? ORDER BY day DESC,id DESC",(pid,))
            all_records=[dict(r) for r in rows]
            records=[r for r in all_records if r["parent_id"] is None]
            children={}
            for r in all_records:
                if r["parent_id"] is not None: children.setdefault(r["parent_id"],[]).append(r)
            for r in records: r["medicines"]=sorted(children.get(r["id"],[]),key=lambda m:m["id"])
            files=con.execute("SELECT a.id,a.record_id,a.name,a.mime FROM attachments a JOIN records r ON r.id=a.record_id WHERE r.pet_id=? ORDER BY a.id",(pid,))
            groups={}
            for f in files: groups.setdefault(f["record_id"],[]).append(dict(f))
            for r in records: r["files"]=groups.get(r["id"],[])
        by_id={r["id"]:r for r in records}
        for r in records:
            r["entries"]=[]
            r["visit"]=by_id.get(r["visit_id"])
        for r in records:
            if r["visit"]:
                r["visit"]["entries"].append(r)
        if tab=="passport":
            records=[r for r in records if r["kind"] in ("vaccine","titer","parasite","worm")]
        elif category in CATEGORIES:
            records=[r for r in records if r["kind"]==category or (category=="med" and r["medicines"])]
        else:
            records=[r for r in records if not r["visit"]]
        return page("pet",pet=pet,records=records,tab=tab,category=category)

    @app.get("/costs")
    def costs():
        year=request.args.get("year",str(today().year))
        if year!="all" and (not year.isascii() or not year.isdecimal() or len(year)!=4 or not 1<=int(year)<=9999):
            abort(400)
        pid=request.args.get("pet","")
        with db() as con:
            pets=[dict(p) for p in con.execute("SELECT id,name FROM pets ORDER BY name,id")]
            if pid and pid not in {str(p["id"]) for p in pets}: abort(404)
            query="SELECT c.*,p.name AS pet_name FROM costs c JOIN pets p ON p.id=c.pet_id WHERE 1=1"
            args=[]
            if year!="all": query+=" AND substr(c.day,1,4)=?";args.append(year)
            if pid: query+=" AND c.pet_id=?";args.append(int(pid))
            entries=[dict(r) for r in con.execute(query+" ORDER BY c.day DESC,c.id DESC",args)]
            links={}
            for link in con.execute("SELECT cr.cost_id,r.id,r.title,r.day,r.kind FROM cost_records cr JOIN records r ON r.id=cr.record_id ORDER BY r.day DESC,r.id DESC"):
                links.setdefault(link["cost_id"],[]).append(dict(link))
            for entry in entries:
                entry["records"]=links.get(entry["id"],[])
            years=sorted({str(today().year),*(r[0] for r in con.execute("SELECT DISTINCT substr(day,1,4) FROM costs")), *({year} if year!="all" else set())},reverse=True)
        total=sum(r["cents"] for r in entries)
        reimbursed=sum(r["reimbursed"] for r in entries)
        breakdown=[dict(label=label,cents=sum(r["cents"] for r in entries if r["category"]==key)) for key,label in COST_CATEGORIES.items()]
        return page("costs",entries=entries,pets=pets,year=year,years=years,pid=pid,total=total,reimbursed=reimbursed,breakdown=breakdown)

    @app.route("/costs/new",methods=["GET","POST"])
    @app.route("/costs/<int:cid>/edit",methods=["GET","POST"])
    def cost_edit(cid=None):
        with db() as con:
            pets=[dict(p) for p in con.execute("SELECT id,name FROM pets ORDER BY name,id")]
            records=[dict(r) for r in con.execute("SELECT r.id,r.pet_id,r.day,r.title,r.kind,p.name AS pet_name FROM records r JOIN pets p ON p.id=r.pet_id WHERE r.parent_id IS NULL ORDER BY r.day DESC,r.id DESC")]
            if cid is not None:
                entry=item(con,"costs",cid)
                entry["record_ids"]=[str(r[0]) for r in con.execute("SELECT record_id FROM cost_records WHERE cost_id=?",(cid,))]
                entry["amount"]=input_euro(entry["cents"])
                entry["refund"]=input_euro(entry["reimbursed"])
            else:
                entry=dict(pet_id=request.args.get("pet") or (str(pets[0]["id"]) if pets else ""),record_ids=request.args.getlist("record"),day=today().isoformat(),category="vet",title="",amount="",refund="",notes="")
            if request.method=="POST":
                entry={k:request.form.get(k,"").strip() for k in ("pet_id","day","category","title","amount","refund","notes")}
                entry["record_ids"]=list(dict.fromkeys(v for v in request.form.getlist("record_id") if v))
                try:
                    if entry["pet_id"] not in {str(p["id"]) for p in pets}: raise ValueError("Bitte ein Tier auswählen.")
                    allowed={str(r["id"]) for r in records if str(r["pet_id"])==entry["pet_id"]}
                    if not set(entry["record_ids"]).issubset(allowed):
                        raise ValueError("Alle verknüpften Akteneinträge müssen zum ausgewählten Tier gehören.")
                    if entry["category"] not in COST_CATEGORIES: raise ValueError("Ungültige Kostenkategorie.")
                    if not 1<=len(entry["title"])<=300 or len(entry["notes"])>10000: raise ValueError("Titel (1–300 Zeichen) und Notizen (max. 10000 Zeichen) prüfen.")
                    day=date.fromisoformat(entry["day"]).isoformat()
                    amount=parse_cents(entry["amount"])
                    refund=parse_cents(entry["refund"],optional=True)
                    if amount<=0 or refund>amount: raise ValueError("Kosten müssen positiv sein; Erstattung darf die Kosten nicht überschreiten.")
                    args=(int(entry["pet_id"]),None,day,entry["category"],entry["title"],amount,refund,entry["notes"])
                    if cid is None:
                        cid=con.execute("INSERT INTO costs(pet_id,record_id,day,category,title,cents,reimbursed,notes) VALUES (?,?,?,?,?,?,?,?)",args).lastrowid
                    else:
                        con.execute("UPDATE costs SET pet_id=?,record_id=?,day=?,category=?,title=?,cents=?,reimbursed=?,notes=? WHERE id=?",(*args,cid))
                    con.execute("DELETE FROM cost_records WHERE cost_id=?",(cid,))
                    con.executemany("INSERT INTO cost_records(cost_id,record_id) VALUES (?,?)",((cid,int(rid)) for rid in entry["record_ids"]))
                    flash("Kosten gespeichert.")
                    return redirect(url_for("costs",year=day[:4],pet=entry["pet_id"]),303)
                except ValueError as error:
                    flash(str(error))
        return page("cost_edit",entry=entry,cid=cid,pets=pets,records=records)

    @app.post("/costs/<int:cid>/delete")
    def cost_delete(cid):
        if request.form.get("confirm")!="yes": abort(400)
        with db() as con:
            item(con,"costs",cid)
            con.execute("DELETE FROM costs WHERE id=?",(cid,))
        flash("Kosteneintrag gelöscht.")
        return redirect(url_for("costs"),303)

    @app.get("/pets/<int:pid>/health-record.pdf")
    def pet_pdf(pid):
        with db() as con:
            con.execute("BEGIN")
            pet=item(con,"pets",pid)
            records=[dict(r) for r in con.execute("SELECT * FROM records WHERE pet_id=? ORDER BY day DESC,id DESC",(pid,))]
            attachments={}
            for a in con.execute("SELECT a.record_id,a.name FROM attachments a JOIN records r ON r.id=a.record_id WHERE r.pet_id=? ORDER BY a.id",(pid,)):
                attachments.setdefault(a["record_id"],[]).append(a["name"])
            checks={r[0]:r[1] for r in con.execute("SELECT d.record_id,count(*) FROM dose_checks d JOIN records r ON r.id=d.record_id WHERE r.pet_id=? GROUP BY d.record_id",(pid,))}
        return send_file(health_pdf(pet,records,attachments,checks,CATEGORIES,today().isoformat()),mimetype="application/pdf",as_attachment=True,download_name=f"PetDiary-Gesundheitsakte-{pid}-{today().isoformat()}.pdf")

    def read_files():
        uploads=[]
        incoming=[f for f in request.files.getlist("files") if f.filename]
        if len(incoming)>5: raise ValueError("Maximal fünf Dateien je Speichervorgang.")
        for f in incoming:
            b=f.stream.read(MAX_FILE+1)
            if len(b)>MAX_FILE: raise ValueError("Maximal 10 MB je Datei.")
            if b.startswith(b"%PDF-"): mime="application/pdf"
            elif b.startswith(bytes.fromhex("ffd8ff")): mime="image/jpeg"
            elif b.startswith(bytes.fromhex("89504e470d0a1a0a")): mime="image/png"
            elif b[:4]==b"RIFF" and b[8:12]==b"WEBP": mime="image/webp"
            else: raise ValueError("Nur PDF, JPEG, PNG und WebP erlaubt.")
            name=f.filename.replace(chr(92),"/").split("/")[-1][:180]
            name="".join(c for c in name if ord(c)>=32 and ord(c)!=127) or "Datei"
            uploads.append((name,mime,b))
        return uploads

    def validate_med(d, clocks, mode=None):
        if mode is None:
            mode="plan" if d.get("duration") or clocks else "given"
        if mode not in ("given","plan"): raise ValueError("Ungültige Medikamentenart.")
        if (d.get("dose") or d.get("dose_unit") or mode=="plan") and not d.get("product"):
            raise ValueError("Bitte ein Präparat eintragen.")
        if d.get("dose"):
            dose=float(d["dose"].replace(",","."))
            if not 0<dose<1000000: raise ValueError("Ungültige Menge.")
            d["dose"]=d["dose"].replace(",",".")
        if mode=="given":
            d["duration"]=d["dose_times"]=""
            return
        if not all(d.get(k) for k in ("product","dose","dose_unit","duration")):
            raise ValueError("Für einen Medikamentenplan Präparat, Menge, Einheit und Tage eintragen. Uhrzeiten sind optional.")
        duration=int(d["duration"])
        if not 1<=duration<=3660: raise ValueError("Kurdauer muss 1–3660 Tage betragen.")
        if len(clocks)>12: raise ValueError("Maximal 12 Uhrzeiten pro Tag.")
        normalized=sorted({datetime.strptime(c,"%H:%M").strftime("%H:%M") for c in clocks})
        date.fromisoformat(d["day"])+timedelta(days=duration-1)
        d["duration"]=str(duration)
        d["dose_times"]=",".join(normalized)

    def validate_details(d):
        if d["valid_from"] and d["valid_until"] and d["valid_from"]>d["valid_until"]: raise ValueError("Gültigkeitszeitraum prüfen.")
        if d["weight"]:
            try:
                w=float(d["weight"].replace(",","."))
            except ValueError:
                raise ValueError("Bitte das Gewicht in kg als Zahl eingeben, z. B. 4,5.") from None
            if not 0<w<10000: raise ValueError("Ungültiges Gewicht.")
            d["weight"]=str(w)
        if d["kind"]=="vaccine" and not d["due"]:
            d["due"]=d["valid_until"]

    def visit_entry(m, visit):
        d=values(RECORD_FIELDS,("day","valid_from","valid_until","due"),m["prefix"])
        if visit["kind"]!="visit" or d["kind"] not in CATEGORIES or d["kind"]=="visit" or m["id"]:
            raise ValueError("Ungültiger Untereintrag.")
        d["day"]=d["day"] or visit["day"]
        d["vet"]=visit["vet"]
        if len(m["product_custom"])>300:
            raise ValueError("Präparatbezeichnung maximal 300 Zeichen.")
        d["product"]=m["product_custom"] or d["product"]
        validate_details(d)
        if d["kind"]=="med":
            if not d["product"]:
                raise ValueError("Bitte ein Präparat eintragen.")
            validate_med(d,m["clocks"],m["mode"])
        else:
            for k in ("dose","dose_unit","duration","dose_times"): d[k]=""
        d["title"]=d["title"] or d["product"] or CATEGORIES[d["kind"]]
        return d

    def insert_record(con,pid,d,visit_id=None):
        columns=",".join(RECORD_FIELDS)
        marks=",".join("?" for _ in RECORD_FIELDS)
        return con.execute(f"INSERT INTO records (pet_id,visit_id,{columns}) VALUES (?,?,{marks})",
                           [pid,visit_id,*(d[k] for k in RECORD_FIELDS)]).lastrowid

    def extra_med_forms():
        keys=request.form.getlist("extra_key")
        if len(keys)>12 or len(set(keys))!=len(keys) or any(not k.isdecimal() or len(k)>3 for k in keys):
            raise ValueError("Maximal zwölf Untereinträge pro Speichervorgang.")
        result=[]
        for key in keys:
            prefix="extra_"+key+"_"
            d={k:request.form.get(prefix+k,"").strip() for k in (*RECORD_FIELDS,"id","product_custom","mode")}
            d["prefix"]=prefix
            d["clocks"]=[v.strip() for v in request.form.getlist(prefix+"clock") if v.strip()]
            d["dose_times"]=",".join(d["clocks"])
            result.append(d)
        return result

    def validate_extras(raw, parent, existing):
        valid=[]
        seen=set()
        for m in raw:
            if any(len(str(m.get(k,"")))>300 for k in ("product","product_custom","batch","day","dose","dose_unit","duration","id")):
                raise ValueError("Medikamenteneingabe zu lang.")
            mid=int(m["id"]) if m["id"] else None
            if mid is not None and (mid not in existing or mid in seen): raise ValueError("Ungültiges zugeordnetes Medikament.")
            if mid is not None: seen.add(mid)
            product=m["product_custom"] or m["product"]
            if not product: raise ValueError("Bitte für jedes hinzugefügte Medikament ein Präparat eingeben oder den Block entfernen.")
            day=date.fromisoformat(m["day"] or parent["day"]).isoformat()
            d={k:"" for k in RECORD_FIELDS}
            d.update(kind="med",title=product,day=day,vet=parent["vet"],product=product,batch=m["batch"],dose=m["dose"],dose_unit=m["dose_unit"],duration=m["duration"])
            validate_med(d,m["clocks"],m["mode"] or "given")
            valid.append((mid,d))
        return valid

    @app.route("/pets/<int:pid>/records/new",methods=["GET","POST"])
    @app.route("/pets/<int:pid>/records/<int:rid>/edit",methods=["GET","POST"])
    def record_edit(pid,rid=None):
        with db() as con:
            if request.method=="POST":
                con.execute("BEGIN IMMEDIATE")
            pet=item(con,"pets",pid)
            record=item(con,"records",rid) if rid is not None else {"day":today().isoformat(),"kind":request.args.get("kind","visit")}
            if rid is not None and record["pet_id"]!=pid: abort(404)
            if record.get("parent_id") is not None:
                return redirect(url_for("record_edit",pid=pid,rid=record["parent_id"]),303)
            existing={r["id"]:dict(r) for r in con.execute("SELECT * FROM records WHERE parent_id=? ORDER BY id",(rid,))}
            visits=[dict(v) for v in con.execute("""
                SELECT r.id,r.pet_id,r.title,r.day,p.name AS pet_name
                FROM records r JOIN pets p ON p.id=r.pet_id
                WHERE r.pet_id=? AND r.kind='visit' AND r.parent_id IS NULL
                ORDER BY r.day DESC,r.id DESC""",(pet["id"],))]
            linked=[dict(v) for v in con.execute(
                "SELECT id,kind,title,day FROM records WHERE visit_id=? AND pet_id=? ORDER BY day DESC,id",
                (rid,pet["id"]))]
            extras=list(existing.values())
            files=[dict(f) for f in con.execute("SELECT id,name,mime FROM attachments WHERE record_id=?",(rid,))]
            if request.method=="POST":
                try:
                    raw=extra_med_forms() if "extra_present" in request.form else None
                    if raw is not None: extras=raw
                    d=values(RECORD_FIELDS,("day","valid_from","valid_until","due"))
                    custom=request.form.get("product_custom","").strip()
                    if len(custom)>300: raise ValueError("Präparatbezeichnung maximal 300 Zeichen.")
                    if custom: d["product"]=custom
                    if d["kind"] not in CATEGORIES or not d["title"] or not d["day"]: raise ValueError("Kategorie, Titel und Datum sind Pflicht.")
                    if rid is None and d["kind"]=="visit" and not d["weight"]:
                        raise ValueError("Bitte das Gewicht in kg eintragen.")
                    validate_details(d)
                    if d["kind"]=="visit" and not d["due"] and d["day"]>=today().isoformat():
                        d["due"]=d["day"]
                    if d["kind"]=="med":
                        clocks=[v.strip() for v in request.form.getlist("dose_clock") if v.strip()]
                        if not clocks and d["dose_times"]:
                            clocks=[v.strip() for v in d["dose_times"].split(",") if v.strip()]
                        validate_med(d,clocks,request.form.get("med_mode"))
                    else:
                        for k in ("dose","dose_unit","duration","dose_times"): d[k]=""
                    visit_id=request.form.get("visit_id",record.get("visit_id")) or None
                    if visit_id is not None:
                        visit_id=int(visit_id)
                        if d["kind"]=="visit" or visit_id==rid or not any(v["id"]==visit_id and v["pet_id"]==pid for v in visits):
                            raise ValueError("Bitte einen Termin dieses Tieres auswählen.")
                    if linked and d["kind"]!="visit":
                        raise ValueError("Dieser Termin hat noch Untereinträge.")
                    entries=[visit_entry(m,d) for m in raw or [] if m["kind"]]
                    planned=validate_extras([m for m in raw if not m["kind"]],d,existing) if raw is not None else None
                    if planned and d["kind"] not in ("visit","exam","med"):
                        raise ValueError("Zusätzliche Medikamente sind bei Terminen, Untersuchungen und Medikamenteneinträgen möglich.")
                    uploads=read_files()
                    if rid is None:
                        rid=insert_record(con,pid,d,visit_id)
                    else:
                        done=record["done"] if record["due"]==d["due"] else 0
                        schedule_from=effective_start(con,record,d,today())
                        con.execute("UPDATE records SET "+",".join(k+"=?" for k in RECORD_FIELDS)+",done=?,schedule_from=?,visit_id=? WHERE id=?",[*d.values(),done,schedule_from,visit_id,rid])
                    for entry in entries:
                        insert_record(con,pid,entry,rid)
                        if entry["product"]:
                            con.execute("INSERT OR IGNORE INTO products(name) VALUES (?)",(entry["product"],))
                    if d["product"]:
                        con.execute("INSERT OR IGNORE INTO products(name) VALUES (?)",(d["product"],))
                    if planned is not None:
                        retained={mid for mid,_ in planned if mid is not None}
                        for mid in existing.keys()-retained:
                            if con.execute("SELECT 1 FROM dose_checks WHERE record_id=? LIMIT 1",(mid,)).fetchone():
                                con.execute("UPDATE records SET duration='',dose_times='' WHERE id=? AND parent_id=?",(mid,rid))
                            else:
                                con.execute("DELETE FROM records WHERE id=? AND parent_id=?",(mid,rid))
                        for mid,med in planned:
                            if mid is None:
                                con.execute("INSERT INTO records (pet_id,parent_id,"+",".join(RECORD_FIELDS)+") VALUES ("+",".join("?" for _ in range(len(RECORD_FIELDS)+2))+")",[pid,rid,*med.values()])
                            else:
                                schedule_from=effective_start(con,existing[mid],med,today())
                                con.execute("UPDATE records SET "+",".join(k+"=?" for k in RECORD_FIELDS)+",schedule_from=? WHERE id=? AND parent_id=?",[*med.values(),schedule_from,mid,rid])
                            con.execute("INSERT OR IGNORE INTO products(name) VALUES (?)",(med["product"],))
                    con.executemany("INSERT INTO attachments(record_id,name,mime,data) VALUES (?,?,?,?)",[(rid,*f) for f in uploads])
                    return redirect(url_for("pet_detail",pid=pid),303)
                except (ValueError,OverflowError) as e:
                    flash(str(e),"error")
                    record={**record,**request.form.to_dict(),"dose_times":",".join(request.form.getlist("dose_clock")) or request.form.get("dose_times","")}
            products,product_hints=product_suggestions([r[0] for r in con.execute("SELECT name FROM products ORDER BY name COLLATE NOCASE")],pet["species"])
            return page("record_edit",pet=pet,record=record,rid=rid,files=files,products=products,product_hints=product_hints,extras=extras,visits=visits,linked=linked)

    @app.post("/records/<int:rid>/delete")
    def record_delete(rid):
        with db() as con:
            r=item(con,"records",rid)
            con.execute("DELETE FROM records WHERE id=?",(rid,))
        return redirect(url_for("pet_detail",pid=r["pet_id"]),303)

    @app.post("/records/<int:rid>/toggle")
    def toggle(rid):
        with db() as con:
            r=item(con,"records",rid)
            con.execute("UPDATE records SET done=1-done WHERE id=?",(rid,))
        return redirect(url_for("reminders"),303)

    @app.get("/attachments/<int:aid>")
    def attachment(aid):
        with db() as con:
            f=con.execute("SELECT id,name,mime FROM attachments WHERE id=?",(aid,)).fetchone()
            if f is None: abort(404)
        return page("preview",file=dict(f))

    @app.get("/attachments/<int:aid>/content")
    def attachment_content(aid):
        with db() as con:
            f=item(con,"attachments",aid)
        response=send_file(BytesIO(f["data"]), mimetype=f["mime"],
                           as_attachment=request.args.get("download")=="1",
                           download_name=f["name"], conditional=True)
        response.headers["Content-Security-Policy"]="default-src 'none'; frame-ancestors 'self'"
        return response

    @app.post("/attachments/<int:aid>/delete")
    def attachment_delete(aid):
        with db() as con:
            f=con.execute("SELECT a.record_id,r.pet_id FROM attachments a JOIN records r ON r.id=a.record_id WHERE a.id=?",(aid,)).fetchone()
            if f is None: abort(404)
            con.execute("DELETE FROM attachments WHERE id=?",(aid,))
        return redirect(url_for("record_edit",pid=f["pet_id"],rid=f["record_id"]),303)

    @app.get("/api/v1/reminders")
    def api_reminders():
        try:
            days=int(request.args.get("days",str(REMINDER_DAYS)))
            if not 0<=days<=3650: raise ValueError()
        except ValueError:
            return jsonify(error="days must be 0..3650"),400
        with db() as con:
            rows=reminder_rows(con,days)
            all_rows=reminder_rows(con)
        return jsonify(count=len(rows),overdue=sum(r["days_left"]<0 for r in rows),
                       due_today=sum(r["days_left"]==0 for r in rows),
                       next=all_rows[0] if all_rows else None,reminders=rows,as_of=today().isoformat())

    @app.errorhandler(413)
    def too_large(e):
        return "Backup-ZIP zu groß (max. 256 MiB)." if request.endpoint=="backup_import" else "Upload zu groß (max. 55 MiB pro Anfrage).",413

    return app

if __name__ == "__main__":
    create_app().run(host="127.0.0.1",port=8080)
