import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from bson import ObjectId

from modules import certificate, completion, final, pages, progress, site, users
from scripts.import_content import import_content
from sources.functions import local_date

FIXTURES = "tests/fixtures"
KEYS = "tests/fixtures_final_keys"
COURSE = "term1"
COURSE_URL = f"/courses/{COURSE}"


@pytest.fixture
def catalog(db):
    import_content(db, FIXTURES, KEYS)
    db.certificates.create_index("id", unique=True)
    db.certificates.create_index([("user_id", 1), ("course_slug", 1)], unique=True)
    user_id = users.create_user(db, "learner@example.com", "password123")
    users.set_display_name(db, user_id, "  Alex Lim  ")
    return db, user_id


@pytest.fixture
def complete_catalog(catalog):
    db, user_id = catalog
    for slug in ("first", "second"):
        progress.mark_done(db, user_id, slug)
    return db, user_id


def test_issue_requires_name_completion_and_published_course(complete_catalog):
    db, user_id = complete_catalog
    assert not completion.course_complete(db, user_id, COURSE)
    db.users.update_one({"_id": user_id}, {"$unset": {"display_name": ""}})
    assert certificate.issue(db, user_id, COURSE) is None
    users.set_display_name(db, user_id, "Alex Lim")
    assert certificate.issue(db, user_id, COURSE) is None
    assert certificate.issue(db, user_id, "missing") is None


def pass_final(db, user_id):
    attempt_id = final.start_attempt(db, user_id, COURSE)
    attempt = db.final_attempts.find_one({"_id": attempt_id})
    answers = [
        order.index(attempt["keys"][item["id"]]["answer"])
        for item, order in zip(
            attempt["questions"], attempt["choice_orders"], strict=True
        )
    ]
    result = final.submit_attempt(db, user_id, COURSE, attempt_id, answers)
    assert result["passed"]


def test_issue_snapshots_name_course_date_count_and_final_score(complete_catalog):
    db, user_id = complete_catalog
    pass_final(db, user_id)
    issued = certificate.issue(db, user_id, COURSE)
    assert len(issued["id"]) == 22
    assert issued["display_name"] == "Alex Lim"
    assert issued["course_title"] == "Math for Data Science"
    assert issued["lesson_count"] == 2
    assert issued["final_result"]["score"] == 3
    assert issued["final_result"]["total"] == 3
    assert isinstance(issued["issued_at"], datetime)
    assert certificate.find(db, issued["id"]) == issued


def test_higher_failing_score_does_not_block_a_certificate(complete_catalog):
    db, user_id = complete_catalog
    passing = {"score": 2, "total": 3, "passed": True}
    failing = {"score": 3, "total": 4, "passed": False}
    db.final_attempts.insert_many(
        [
            {
                "user_id": user_id,
                "final_slug": COURSE,
                "submitted_at": datetime.fromisoformat("2026-12-11T00:00:00+00:00"),
                "result": result,
                "score_fraction": result["score"] / result["total"],
            }
            for result in (passing, failing)
        ]
    )

    assert final.best_result(db, user_id, COURSE) == failing
    assert completion.course_complete(db, user_id, COURSE)
    issued = certificate.issue(db, user_id, COURSE)
    assert issued["final_result"] == passing
    assert certificate.issue(db, user_id, COURSE) == issued
    assert db.certificates.count_documents({"user_id": user_id, "course_slug": COURSE}) == 1


def test_issue_is_idempotent_survives_unmark_and_insert_race(complete_catalog):
    db, user_id = complete_catalog
    pass_final(db, user_id)
    issued = certificate.issue(db, user_id, COURSE)
    progress.unmark(db, user_id, "first")
    users.set_display_name(db, user_id, "New Name")
    db.courses.update_one({"slug": COURSE}, {"$set": {"published": False}})
    assert certificate.issue(db, user_id, COURSE) == issued
    assert certificate.for_user(db, user_id) == [issued]
    db.certificates.delete_one({"_id": issued["_id"]})
    db.courses.update_one({"slug": "analytics"}, {"$set": {"published": True}})
    db.lessons.update_one({"slug": "later"}, {"$set": {"published": True}})
    progress.mark_done(db, user_id, "later")
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(
            executor.map(
                lambda _: certificate.issue(db, user_id, "analytics"), range(4)
            )
        )
    assert (
        db.certificates.count_documents(
            {"user_id": user_id, "course_slug": "analytics"}
        )
        == 1
    )
    assert len({item["id"] for item in results}) == 1


def test_account_name_validation_and_claim_without_final(protected_client, catalog):
    db, _ = catalog
    token = csrf_token(protected_client.get("/login"))
    assert (
        protected_client.post(
            "/login",
            data={
                "email": "learner@example.com",
                "password": "password123",
                "csrf_token": token,
            },
        ).status_code
        == 302
    )
    account = protected_client.get("/account")
    assert b"Anyone with a public certificate URL" in account.data
    token = csrf_token(account)
    for name in ("   ", "x" * 81):
        response = protected_client.post(
            "/account", data={"display_name": name, "csrf_token": token}
        )
        assert b"between 1 and 80 characters" in response.data
    assert protected_client.post("/account").status_code == 400
    saved = protected_client.post(
        "/account", data={"display_name": "Alex Lim", "csrf_token": token}
    )
    assert saved.status_code == 302
    db.courses.update_one({"slug": "analytics"}, {"$set": {"published": True}})
    db.lessons.update_one({"slug": "later"}, {"$set": {"published": True}})
    response = protected_client.post("/lessons/later/done", data={"csrf_token": token})
    assert response.is_json
    assert set(response.get_json()) == {"done", "done_count", "total"}
    assert db.certificates.count_documents({"course_slug": "analytics"}) == 1
    assert db.certificates.count_documents({"course_slug": COURSE}) == 0
    claim = protected_client.post(
        "/courses/analytics/certificate",
        data={"display_name": "Alex Lim", "csrf_token": token},
    )
    assert claim.status_code == 302
    public_url = claim.location
    public = protected_client.get(public_url)
    assert public.status_code == 200
    assert public.headers["X-Robots-Tag"] == "noindex"
    assert b'<meta name="robots" content="noindex">' in public.data
    assert b"Alex Lim" in public.data
    assert b"Final quiz passed" not in public.data
    assert public_url.encode() in public.data
    assert b"Print or save PDF" in public.data
    assert b"Copy link" in public.data
    assert protected_client.get("/account/certificates").status_code == 200
    assert public_url.encode() not in protected_client.get("/sitemap.xml").data


def csrf_token(response):
    return re.search(rb'name="csrf_token" value="([^"]+)"', response.data)[1].decode()


def test_missing_name_asks_on_account_then_finishes_the_claim(
    protected_client, catalog
):
    db, _ = catalog
    token = csrf_token(protected_client.get("/register"))
    protected_client.post(
        "/register",
        data={
            "email": "new@example.com",
            "password": "password123",
            "password_confirm": "password123",
            "csrf_token": token,
        },
    )
    db.courses.update_one({"slug": "analytics"}, {"$set": {"published": True}})
    db.lessons.update_one({"slug": "later"}, {"$set": {"published": True}})
    page = protected_client.get("/lessons/later")
    assert (
        protected_client.post(
            "/lessons/later/done", data={"csrf_token": csrf_token(page)}
        ).status_code
        == 200
    )
    assert b"Claim certificate" in protected_client.get("/courses/analytics").data
    page = protected_client.get("/courses/analytics")
    assert protected_client.post("/courses/analytics/certificate").status_code == 400
    asked = protected_client.post(
        "/courses/analytics/certificate", data={"csrf_token": csrf_token(page)}
    )
    assert asked.status_code == 302
    assert asked.location.startswith("/account?next=")
    account = protected_client.get(asked.location)
    assert b"Display name" in account.data
    assert b'name="next" value="/courses/analytics"' in account.data
    assert b'name="claim" value="analytics"' in account.data
    assert b"Save name and claim certificate" in account.data

    # A claim for a course the learner has not finished only saves the name.
    not_done = protected_client.post(
        "/account",
        data={
            "display_name": "New Learner",
            "csrf_token": csrf_token(account),
            "next": "/courses/term1",
            "claim": "term1",
        },
    )
    assert not_done.status_code == 302
    assert not_done.location == "/courses/term1"
    assert db.certificates.count_documents({}) == 0

    # Saving the name from the claim prompt finishes the claim in one step.
    saved = protected_client.post(
        "/account",
        data={
            "display_name": "New Learner",
            "csrf_token": csrf_token(account),
            "next": "/courses/analytics",
            "claim": "analytics",
        },
    )
    assert saved.status_code == 302
    assert saved.location.startswith("/certificates/")
    issued = db.certificates.find_one()
    assert issued["display_name"] == "New Learner"
    assert b"New Learner" in protected_client.get(saved.location).data
    assert db.certificates.count_documents({}) == 1

    # The course page now links to the certificate, and a repeat claim reuses it.
    assert saved.location.encode() in protected_client.get("/courses/analytics").data
    again = protected_client.post(
        "/courses/analytics/certificate",
        data={"csrf_token": csrf_token(account)},
    )
    assert again.location == saved.location
    assert db.certificates.count_documents({}) == 1


def test_claim_csrf_and_sign_in(protected_client, catalog):
    assert protected_client.get("/account").status_code == 302
    assert protected_client.get("/account/certificates").status_code == 302
    assert protected_client.post(f"{COURSE_URL}/certificate").status_code == 400


def test_unknown_certificate_uses_themed_404(client):
    response = client.get("/certificates/not-a-certificate")
    assert response.status_code == 404
    assert b"cd-nav" in response.data


def test_public_certificate_escapes_the_issued_name(protected_client, catalog):
    db, user_id = catalog
    db.courses.update_one({"slug": "analytics"}, {"$set": {"published": True}})
    db.lessons.update_one({"slug": "later"}, {"$set": {"published": True}})
    progress.mark_done(db, user_id, "later")
    users.set_display_name(db, user_id, '<script>alert("name")</script>')
    issued = certificate.issue(db, user_id, "analytics")
    response = protected_client.get(f"/certificates/{issued['id']}")
    assert b"&lt;script&gt;" in response.data
    assert b'<script>alert("name")</script>' not in response.data


def test_mark_done_and_final_pass_issue_once_without_changing_json(
    protected_client, complete_catalog
):
    db, _ = complete_catalog
    token = csrf_token(protected_client.get("/login"))
    protected_client.post(
        "/login",
        data={
            "email": "learner@example.com",
            "password": "password123",
            "csrf_token": token,
        },
    )
    # The fixture was completed before sign-in, so the final pass issues the certificate.
    start = protected_client.post(
        f"{COURSE_URL}/final/start",
        data={"csrf_token": csrf_token(protected_client.get(f"{COURSE_URL}/final"))},
    )
    attempt_id = start.location.rsplit("/", 1)[-1]
    attempt = db.final_attempts.find_one({"_id": ObjectId(attempt_id)})
    answers = [
        order.index(attempt["keys"][item["id"]]["answer"])
        for item, order in zip(
            attempt["questions"], attempt["choice_orders"], strict=True
        )
    ]
    submit = protected_client.post(
        start.location,
        data={
            "csrf_token": csrf_token(protected_client.get(start.location)),
            **{f"answer_{i}": a for i, a in enumerate(answers)},
        },
    )
    assert submit.status_code == 303
    assert db.certificates.count_documents({"course_slug": COURSE}) == 1
    result = protected_client.get(submit.location)
    assert b"View certificate" in result.data
    done = protected_client.post(
        "/lessons/first/done",
        data={"csrf_token": csrf_token(result)},
    )
    assert done.get_json() == {"done": True, "done_count": 2, "total": 2}
    assert db.certificates.count_documents({"course_slug": COURSE}) == 1
    protected_client.post(f"{COURSE_URL}/certificate")
    assert db.certificates.count_documents({"course_slug": COURSE}) == 1


@pytest.mark.parametrize(
    ("timezone", "expected_date", "expected_iso"),
    [
        (None, "6 December 2026", "2026-12-06"),
        ("Asia/Kuala_Lumpur", "7 December 2026", "2026-12-07"),
    ],
)
def test_certificate_issue_date_uses_site_timezone(
    client,
    complete_catalog,
    tmp_path,
    monkeypatch,
    timezone,
    expected_date,
    expected_iso,
):
    db, user_id = complete_catalog
    client.post(
        "/login",
        data={"email": "learner@example.com", "password": "password123"},
    )
    db.courses.update_one({"slug": "analytics"}, {"$set": {"published": True}})
    db.lessons.update_one({"slug": "later"}, {"$set": {"published": True}})
    progress.mark_done(db, user_id, "later")
    issued = certificate.issue(db, user_id, "analytics")
    db.certificates.update_one(
        {"_id": issued["_id"]},
        {"$set": {"issued_at": datetime(2026, 12, 6, 23, 30)}},
    )
    data = {"name": "Test Site", "tagline": "Learn by doing"}
    if timezone is not None:
        data["timezone"] = timezone
    (tmp_path / "site.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr("coursedeck.config.CONTENT_ROOT", str(tmp_path))

    public = client.get(f"/certificates/{issued['id']}").get_data(as_text=True)
    account = client.get("/account/certificates").get_data(as_text=True)
    for page in (public, account):
        assert f">{expected_date}</time>" in page
        assert f'<time datetime="{expected_iso}">' in page
    assert db.certificates.find_one({"_id": issued["_id"]})["issued_at"] == datetime(
        2026, 12, 6, 23, 30
    )


def test_public_certificate_renders_framed_markup_and_optional_final(
    protected_client, complete_catalog
):
    db, user_id = complete_catalog
    pass_final(db, user_id)
    with_final = certificate.issue(db, user_id, COURSE)
    response = protected_client.get(f"/certificates/{with_final['id']}")
    html = response.data.decode("utf-8")
    assert response.status_code == 200
    assert "family=EB+Garamond:ital,wght@0,500;0,600;1,400;1,500" in html
    assert '<h2 id="certificate-heading" class="cert-title">Certificate of completion</h2>' in html
    assert f'>{with_final["id"][:8]}</p>' in html
    assert "Issued by " in html
    assert "<span>2 lessons</span>" in html
    assert "<span>Final quiz passed, 3 of 3 correct</span>" in html
    assert html.count('class="cert-meta-sep"') == 2
    issued_local = local_date(
        with_final["issued_at"], site.load_site(pages.content_root())["timezone"]
    )
    assert f'<time datetime="{issued_local.date().isoformat()}">' in html
    assert "certificates/</span><wbr>" in html
    cert_section = html.split('<div class="certificate-page-inner">', 1)[1].split(
        "</main>", 1
    )[0]
    svgs = re.findall(r"<svg\b[^>]*>", cert_section)
    assert len(svgs) >= 8
    for tag in svgs:
        assert 'aria-hidden="true"' in tag
        assert 'focusable="false"' in tag

    db.courses.update_one({"slug": "analytics"}, {"$set": {"published": True}})
    db.lessons.update_one({"slug": "later"}, {"$set": {"published": True}})
    progress.mark_done(db, user_id, "later")
    without_final = certificate.issue(db, user_id, "analytics")
    plain = protected_client.get(f"/certificates/{without_final['id']}").data.decode(
        "utf-8"
    )
    assert "<span>1 lesson</span>" in plain
    assert "Final quiz passed" not in plain
    assert plain.count('class="cert-meta-sep"') == 1
