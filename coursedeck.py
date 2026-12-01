# Standard library
from datetime import UTC, datetime
from urllib.parse import urlparse

# Third-party
from flask import (
    Flask,
    Response,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf import CSRFProtect
from pymongo.errors import DuplicateKeyError
from waitress import serve

# Local
from modules import pages, reelhost, users
from sources import config, seo
from sources.auth import User, init_login
from sources.config import APP_ENV, DEBUG, IS_PRODUCTION, PORT, SECRET_KEY, SITE_URL, db
from sources.errors import init_errors

app = Flask(__name__)
app.secret_key = SECRET_KEY
init_errors(app)   # themed error pages for every HTTP status

# CSRF protection for every POST form and rate limits on the auth endpoints.
csrf = CSRFProtect(app)
limiter = Limiter(key_func=get_remote_address, app=app)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_PRODUCTION,
    REMEMBER_COOKIE_HTTPONLY=True,
    REMEMBER_COOKIE_SECURE=IS_PRODUCTION,
)
init_login(app)

MIN_PASSWORD_LEN = 8


def _safe_next(target):
    # Only same-host relative paths; browsers treat backslashes as slashes.
    if not target or not target.startswith("/") or "\\" in target:
        return None
    parsed = urlparse(target)
    return target if not parsed.netloc and not parsed.scheme else None


@app.context_processor
def inject_globals():
    # Available in every template (footer year + baseline SEO meta).
    ctx = {
        "current_year": datetime.now(UTC).year,
        "registration_open": config.REGISTRATION_OPEN,
    }
    ctx.update(seo.default_meta())
    return ctx


@app.route("/")
def index():
    courses = pages.open_courses(db)
    return render_template("index.html", courses=courses)


@app.route("/courses")
def courses():
    return render_template("courses.html", terms=pages.term_cards(db))


@app.route("/courses/<course_slug>")
def course(course_slug):
    page = pages.course_page(db, course_slug)
    if page is None:
        abort(404)
    course_doc, term, lessons = page
    done = (
        pages.done_slugs(db, current_user.doc["_id"])
        if current_user.is_authenticated else set()
    )
    return render_template(
        "course.html", course=course_doc, term=term, lessons=lessons, done=done,
    )


@app.route("/lessons/<slug>")
def lesson(slug):
    lesson_doc = pages.published_lesson(db, slug)
    if lesson_doc is None:
        abort(404)
    page = pages.course_page(db, lesson_doc["course_slug"])
    if page is None:
        abort(404)
    course_doc, term, lessons = page
    previous, following = pages.lesson_neighbors(db, lesson_doc)
    done = (
        pages.done_slugs(db, current_user.doc["_id"])
        if current_user.is_authenticated else set()
    )
    video = reelhost.embed_url(db, lesson_doc.get("reelhost_video_id"))
    return render_template(
        "lesson.html", lesson=lesson_doc, course=course_doc, term=term,
        lessons=lessons, done=done, previous=previous, following=following,
        video_url=video, colab_url=pages.colab_url(lesson_doc),
        meta_description=lesson_doc["title"],
    )


@app.route("/lessons/<slug>/notebook.ipynb")
def download_notebook(slug):
    lesson_doc = pages.published_lesson(db, slug)
    if lesson_doc is None:
        abort(404)
    path = pages.notebook_file(pages.content_root(), lesson_doc)
    if path is None:
        abort(404)
    return send_file(path, mimetype="application/x-ipynb+json", as_attachment=True,
                     download_name=f"{slug}.ipynb")


@app.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def register():
    if not config.REGISTRATION_OPEN:
        abort(404)
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if not email or not password:
            flash("Email and password are required.", "danger")
            return render_template("register.html")
        if len(password) < MIN_PASSWORD_LEN:
            flash(f"Password must be at least {MIN_PASSWORD_LEN} characters.", "danger")
            return render_template("register.html")
        try:
            users.create_user(db, email, password)
        except DuplicateKeyError:
            flash("That email is already registered.", "danger")
            return render_template("register.html")
        login_user(User(users.get_by_email(db, email)))
        return redirect(url_for("index"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        doc = users.get_by_email(db, email)
        if users.verify_password(doc, password):
            login_user(User(doc))
            return redirect(_safe_next(request.args.get("next")) or url_for("index"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("index"))


@app.route("/health")
def health():
    return jsonify({"status": "ok", "env": APP_ENV})


@app.route("/robots.txt")
def robots_txt():
    body = "\n".join([
        "User-agent: *",
        "Allow: /",
        "Sitemap: " + SITE_URL + "/sitemap.xml",
    ]) + "\n"
    return Response(body, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    # Minimal static sitemap. For dynamic, DB-driven sitemaps use the add-capability skill (seo).
    urls = [SITE_URL + url_for("index")]
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{u}</loc></url>" for u in urls)
        + "</urlset>"
    )
    return Response(body, mimetype="application/xml")


if __name__ == "__main__":
    if IS_PRODUCTION:
        # Production: proper WSGI server. The native Flask server is dev-only.
        serve(app, host="0.0.0.0", port=PORT)
    else:
        # development / testing: native Flask server with the debugger.
        app.run(host="0.0.0.0", port=PORT, debug=DEBUG)
