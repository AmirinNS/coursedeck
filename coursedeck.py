# Standard library
import mimetypes
from datetime import UTC, datetime
from urllib.parse import urlparse

# Third-party
from flask import (
    Flask,
    Response,
    abort,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    url_for,
)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf import CSRFProtect
from pymongo.errors import DuplicateKeyError
from waitress import serve
from werkzeug.exceptions import RequestedRangeNotSatisfiable

# Local
from modules import (
    certificate,
    completion,
    final,
    pages,
    progress,
    quiz,
    reelhost,
    site,
    users,
)
from modules.catalog import CatalogError
from modules.content import resolve_inside
from sources import config, seo
from sources.auth import User, init_login
from sources.config import APP_ENV, DEBUG, IS_PRODUCTION, PORT, SECRET_KEY, SITE_URL, db
from sources.errors import init_errors
from sources.functions import local_date

app = Flask(__name__)
app.secret_key = SECRET_KEY
init_errors(app)  # themed error pages for every HTTP status


@app.before_request
def serve_lite_host():
    if not config.LITE_HOST or request.host != config.LITE_HOST:
        return None
    if request.path == "/":
        response = redirect("/notebooks/index.html")
    elif request.path == "/api/service-worker-heartbeat":
        response = Response("ok", mimetype="text/plain")
    else:
        path = pages.lite_file(config.LITE_DIR, request.path[1:])
        if path is None:
            response = Response("Not found", status=404, mimetype="text/plain")
        else:
            try:
                response = send_file(path)
            except FileNotFoundError:
                response = Response("Not found", status=404, mimetype="text/plain")
            except RequestedRangeNotSatisfiable as error:
                response = error.get_response()
    response.headers["X-Robots-Tag"] = "noindex"
    return response


# CSRF protection for every POST form and rate limits on auth and final starts.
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
db.progress.create_index([("user_id", 1), ("lesson_slug", 1)], unique=True)
db.quiz_results.create_index([("user_id", 1), ("lesson_slug", 1)], unique=True)
db.final_attempts.create_index([("user_id", 1), ("final_slug", 1), ("started_at", 1)])
db.certificates.create_index("id", unique=True)
db.certificates.create_index([("user_id", 1), ("course_slug", 1)], unique=True)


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
        "site": site.load_site(pages.content_root()),
        "local_date": local_date,
    }
    ctx.update(seo.default_meta())
    ctx["site_name"] = ctx["site"]["name"]
    return ctx


@app.route("/")
def index():
    user_id = current_user.doc["_id"] if current_user.is_authenticated else None
    course_list = pages.course_cards(db, user_id)
    resume = (
        progress.resume_lesson(db, user_id) if user_id is not None else None
    )
    return render_template(
        "index.html",
        courses=course_list,
        resume=resume,
    )


@app.route("/courses")
def courses():
    user_id = current_user.doc["_id"] if current_user.is_authenticated else None
    course_list = pages.course_cards(db, user_id)
    resume = progress.resume_lesson(db, user_id) if user_id is not None else None
    return render_template(
        "courses.html",
        courses=course_list,
        resume=resume,
    )


@app.route("/courses/<course_slug>")
def course(course_slug):
    page = pages.course_page(db, course_slug)
    if page is None:
        abort(404)
    course_doc, lessons = page
    done = (
        pages.done_slugs(db, current_user.doc["_id"])
        if current_user.is_authenticated
        else set()
    )
    user_id = current_user.doc["_id"] if current_user.is_authenticated else None
    return render_template(
        "course.html",
        course=course_doc,
        recommended_next=pages.recommended_next(db, course_doc),
        lessons=lessons,
        done=done,
        progress=pages.progress_context(db, user_id, course_slug),
        quiz_scores=pages.quiz_scores(db, user_id, course_slug),
        final_quiz=final.summary(db, course_slug),
        can_claim=completion.course_complete(db, user_id, course_slug),
        certificate=certificate.for_course(db, user_id, course_slug),
    )


@app.route("/courses/<course_slug>/final")
def final_intro(course_slug):
    course_doc = final.published_course(db, course_slug)
    final_quiz = final.summary(db, course_slug) if course_doc else None
    if final_quiz is None:
        abort(404)
    user_id = current_user.doc["_id"] if current_user.is_authenticated else None
    return render_template(
        "final.html",
        course=course_doc,
        final_quiz=final_quiz,
        required_correct=final.required_correct(
            final_quiz["pass_percent"], final_quiz["questions_per_attempt"]
        ),
        best=final.best_result(db, user_id, course_slug),
        can_claim=completion.course_complete(db, user_id, course_slug),
        certificate=certificate.for_course(db, user_id, course_slug),
    )


@app.route("/courses/<course_slug>/final/start", methods=["POST"])
@limiter.limit("10 per minute")
@login_required
def final_start(course_slug):
    attempt_id = final.start_attempt(db, current_user.doc["_id"], course_slug)
    if attempt_id is None:
        abort(404)
    return redirect(
        url_for("final_attempt", course_slug=course_slug, attempt_id=attempt_id), 303
    )


@app.route("/courses/<course_slug>/final/<attempt_id>", methods=["GET", "POST"])
@login_required
def final_attempt(course_slug, attempt_id):
    user_id = current_user.doc["_id"]
    course_doc = final.published_course(db, course_slug)
    if course_doc is None:
        abort(404)
    attempt = final.get_attempt(db, user_id, course_slug, attempt_id)
    if attempt is None:
        abort(404)
    result = attempt.get("result")
    answers = [None] * len(attempt["questions"])
    submitting = request.method == "POST"
    if submitting:
        if result is not None:
            abort(409)
        answers = final.valid_choices(
            attempt["questions"],
            [
                request.form.get(f"answer_{index}", type=int)
                for index in range(len(answers))
            ],
        )
        if None not in answers:
            if (
                final.submit_attempt(db, user_id, course_slug, attempt_id, answers)
                is None
            ):
                abort(409)
            certificate.issue(db, user_id, course_slug)
            return redirect(
                url_for(
                    "final_attempt", course_slug=course_slug, attempt_id=attempt_id
                ),
                303,
            )

    remaining = 0
    if result and result["passed"]:
        counts = progress.course_progress(db, user_id, course_slug)
        remaining = counts["total"] - counts["done"]
    response = app.make_response(
        (
            render_template(
                "final.html",
                course=course_doc,
                attempt=attempt,
                result=result,
                answers=answers,
                incomplete=submitting,
                remaining=remaining,
                can_retry=result is not None
                and final.summary(db, course_slug) is not None,
                can_claim=result is not None and result["passed"] and remaining == 0,
                certificate=certificate.for_course(db, user_id, course_slug),
            ),
            400 if submitting else 200,
        )
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/lessons/<slug>")
def lesson(slug):
    return _render_lesson(slug)


def _render_lesson(slug, quiz_result=None):
    lesson_doc = pages.published_lesson(db, slug)
    if lesson_doc is None:
        abort(404)
    page = pages.course_page(db, lesson_doc["course_slug"])
    if page is None:
        abort(404)
    course_doc, lessons = page
    previous, following = pages.lesson_neighbors(db, lesson_doc)
    user_id = current_user.doc["_id"] if current_user.is_authenticated else None
    if user_id is not None:
        progress.record_visit(db, user_id, slug)
    done = pages.done_slugs(db, user_id)
    video = reelhost.embed_url(db, lesson_doc.get("reelhost_video_id"))
    try:
        quiz_doc = quiz.load_quiz(
            slug, lesson_doc["notebook_path"], pages.content_root()
        )
    except quiz.QuizError:
        app.logger.exception("Invalid quiz for lesson %s", slug)
        abort(503)
    best = None
    if user_id is not None:
        saved = db.quiz_results.find_one({"user_id": user_id, "lesson_slug": slug})
        best = saved["best"] if saved else None
    return render_template(
        "lesson.html",
        lesson=lesson_doc,
        course=course_doc,
        lessons=lessons,
        done=done,
        previous=previous,
        following=following,
        video_url=video,
        colab_url=pages.colab_url(lesson_doc, site.load_site(pages.content_root())),
        lite_url=pages.lite_url(lesson_doc, config.LITE_DIR, config.LITE_HOST),
        meta_description=lesson_doc["title"],
        quiz=quiz_doc,
        best=best,
        result=quiz_result,
        progress=pages.progress_context(db, user_id, course_doc["slug"]),
    )


def _lesson_progress(slug):
    lesson_doc = pages.published_lesson(db, slug)
    if lesson_doc is None:
        abort(404)
    return lesson_doc


@app.route("/lessons/<slug>/done", methods=["POST"])
@login_required
def mark_done(slug):
    lesson_doc = _lesson_progress(slug)
    progress.mark_done(db, current_user.doc["_id"], slug)
    certificate.issue(db, current_user.doc["_id"], lesson_doc["course_slug"])
    counts = progress.course_progress(
        db, current_user.doc["_id"], lesson_doc["course_slug"]
    )
    return jsonify(
        {"done": True, "done_count": counts["done"], "total": counts["total"]}
    )


@app.route("/lessons/<slug>/undone", methods=["POST"])
@login_required
def unmark_done(slug):
    lesson_doc = _lesson_progress(slug)
    progress.unmark(db, current_user.doc["_id"], slug)
    counts = progress.course_progress(
        db, current_user.doc["_id"], lesson_doc["course_slug"]
    )
    return jsonify(
        {"done": False, "done_count": counts["done"], "total": counts["total"]}
    )


@app.route("/lessons/<slug>/quiz", methods=["POST"])
def submit_quiz(slug):
    lesson_doc = _lesson_progress(slug)
    try:
        quiz_doc = quiz.load_quiz(
            slug, lesson_doc["notebook_path"], pages.content_root()
        )
    except quiz.QuizError:
        app.logger.exception("Invalid quiz for lesson %s", slug)
        abort(503)
    if quiz_doc is None:
        abort(404)
    answers = [
        request.form.get(f"answer_{index}", type=int)
        for index in range(len(quiz_doc["questions"]))
    ]
    result = quiz.grade(quiz_doc, answers)
    if current_user.is_authenticated:
        quiz.save_result(
            db, current_user.doc["_id"], slug, result["score"], result["total"]
        )
    response = app.make_response(_render_lesson(slug, result))
    response.headers["X-Quiz-Score"] = str(result["score"])
    return response


@app.route("/lessons/<slug>/notebook.ipynb")
def download_notebook(slug):
    lesson_doc = pages.published_lesson(db, slug)
    if lesson_doc is None:
        abort(404)
    path = pages.notebook_file(pages.content_root(), lesson_doc)
    if path is None:
        abort(404)
    return send_file(
        path,
        mimetype="application/x-ipynb+json",
        as_attachment=True,
        download_name=f"{slug}.ipynb",
    )


def _serve_course_file(course_slug, bucket, relative):
    course_doc = db.courses.find_one({"slug": course_slug, "published": True})
    if course_doc is None:
        abort(404)
    path = pages.course_file(pages.content_root(), course_slug, bucket, relative)
    if path is None:
        abort(404)
    image = bucket == "assets" and path.suffix.lower() in {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
    }
    response = send_file(
        path,
        mimetype=mimetypes.guess_type(path.name)[0],
        as_attachment=not image,
        download_name=None if image else path.name,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    if path.suffix.lower() == ".svg":
        response.headers["Content-Security-Policy"] = (
            "sandbox; default-src 'none'; style-src 'unsafe-inline'"
        )
    return response


@app.route("/courses/<course_slug>/assets/<path:relative>", methods=["GET"])
def course_asset(course_slug, relative):
    return _serve_course_file(course_slug, "assets", relative)


@app.route("/courses/<course_slug>/data/<path:relative>", methods=["GET"])
def course_data(course_slug, relative):
    return _serve_course_file(course_slug, "data", relative)


@app.route("/site-assets/<path:relative>", methods=["GET"])
def site_logo(relative):
    try:
        configured = site.load_site(pages.content_root()).get("logo")
        path = resolve_inside(pages.content_root(), relative, "Site logo")
    except (CatalogError, OSError, RuntimeError, ValueError):
        abort(404)
    if (
        relative != configured
        or not path.is_file()
        or path.suffix.lower()
        not in {
            ".png",
            ".jpg",
            ".jpeg",
            ".gif",
            ".webp",
            ".svg",
        }
    ):
        abort(404)
    response = send_file(path, mimetype=mimetypes.guess_type(path.name)[0])
    response.headers["Content-Security-Policy"] = (
        "sandbox; default-src 'none'; style-src 'unsafe-inline'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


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
        if len(password) < users.MIN_PASSWORD_LEN:
            flash(f"Password must be at least {users.MIN_PASSWORD_LEN} characters.", "danger")
            return render_template("register.html")
        if request.form.get("password_confirm", "") != password:
            flash("Passwords do not match.", "danger")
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


@app.route("/account", methods=["GET", "POST"])
@login_required
def account():
    user_id = current_user.doc["_id"]
    if request.method == "POST":
        error = users.set_display_name(
            db, user_id, request.form.get("display_name", "")
        )
        if error:
            flash(error, "danger")
        else:
            # Saving the name from the claim prompt finishes that claim in this POST.
            claim_slug = request.form.get("claim")
            if claim_slug and final.published_course(db, claim_slug) is not None:
                issued = certificate.for_course(
                    db, user_id, claim_slug
                ) or certificate.issue(db, user_id, claim_slug)
                if issued is not None:
                    return redirect(
                        url_for("public_certificate", certificate_id=issued["id"])
                    )
            return redirect(_safe_next(request.form.get("next")) or url_for("account"))
    claim_slug = request.args.get("claim")
    return render_template(
        "account.html",
        display_name=current_user.doc.get("display_name", ""),
        next=_safe_next(request.args.get("next")),
        claim=claim_slug
        if claim_slug and final.published_course(db, claim_slug) is not None
        else None,
    )


@app.route("/account/certificates")
@login_required
def account_certificates():
    return render_template(
        "certificates.html",
        certificates=certificate.for_user(db, current_user.doc["_id"]),
    )


@app.route("/courses/<course_slug>/certificate", methods=["POST"])
@login_required
def claim_certificate(course_slug):
    if final.published_course(db, course_slug) is None:
        abort(404)
    user_id = current_user.doc["_id"]
    existing = certificate.for_course(db, user_id, course_slug)
    if existing is not None:
        return redirect(url_for("public_certificate", certificate_id=existing["id"]))
    if not current_user.doc.get("display_name", "").strip():
        return redirect(
            url_for(
                "account",
                # Saving the name issues the certificate; next is the fallback.
                next=url_for("course", course_slug=course_slug),
                claim=course_slug,
            )
        )
    issued = certificate.issue(db, user_id, course_slug)
    if issued is None:
        abort(404)
    return redirect(url_for("public_certificate", certificate_id=issued["id"]))


@app.route("/certificates/<certificate_id>")
def public_certificate(certificate_id):
    issued = certificate.find(db, certificate_id)
    if issued is None:
        abort(404)
    response = make_response(render_template("certificate.html", certificate=issued))
    response.headers["X-Robots-Tag"] = "noindex"
    return response


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("index"))


@app.route("/health")
def health():
    return jsonify({"status": "ok", "env": APP_ENV})


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        app.static_folder, "favicon.ico", mimetype="image/vnd.microsoft.icon"
    )


@app.route("/robots.txt")
def robots_txt():
    body = (
        "\n".join(
            [
                "User-agent: *",
                "Allow: /",
                "Sitemap: " + SITE_URL + "/sitemap.xml",
            ]
        )
        + "\n"
    )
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
