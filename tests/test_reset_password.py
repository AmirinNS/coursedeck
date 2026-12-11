"""Owner CLI password reset."""

from modules import users
from scripts import reset_password as cli

EMAIL = "learner@example.com"


def _answers(*values):
    replies = iter(values)
    return lambda _prompt: next(replies)


def test_reset_sets_a_new_password(db, capsys):
    users.create_user(db, EMAIL, "old-password")
    assert cli.reset_password(db, " Learner@Example.com ", _answers("new-password", "new-password")) == 0
    doc = users.get_by_email(db, EMAIL)
    assert users.verify_password(doc, "new-password")
    assert not users.verify_password(doc, "old-password")
    assert "Password updated for learner@example.com" in capsys.readouterr().out


def test_reset_rejects_unknown_email_without_prompting(db):
    def fail(_prompt):
        raise AssertionError("prompted for an unknown account")

    assert cli.reset_password(db, "nobody@example.com", fail) == 1


def test_reset_rejects_short_or_mismatched_passwords(db):
    users.create_user(db, EMAIL, "old-password")
    assert cli.reset_password(db, EMAIL, _answers("short")) == 1
    assert cli.reset_password(db, EMAIL, _answers("new-password", "other-password")) == 1
    assert users.verify_password(users.get_by_email(db, EMAIL), "old-password")


def test_set_password_reports_missing_user(db):
    assert users.set_password(db, "nobody@example.com", "new-password") is False


def test_list_prints_emails_and_never_hashes(db, capsys):
    users.create_user(db, EMAIL, "old-password")
    users.create_user(db, "second@example.com", "old-password")
    cli.print_accounts(db)
    out = capsys.readouterr().out
    assert EMAIL in out and "second@example.com" in out
    assert "2 account(s)" in out
    assert "pbkdf2" not in out and "scrypt" not in out
