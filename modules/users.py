# User business logic. Pure functions, direct PyMongo. No classes here.
from werkzeug.security import check_password_hash, generate_password_hash

from sources.functions import utcnow

MIN_PASSWORD_LEN = 8


def create_user(db, email, password):
    """Insert a user with a hashed password; returns inserted_id."""
    doc = {
        "email": email.strip().lower(),
        "password_hash": generate_password_hash(password),
        "created_at": utcnow(),
    }
    return db.users.insert_one(doc).inserted_id


def get_by_email(db, email):
    return db.users.find_one({"email": email.strip().lower()})


def list_accounts(db):
    """Return every account's email and creation time, oldest first."""
    return list(
        db.users.find({}, {"_id": 0, "email": 1, "created_at": 1}).sort("created_at", 1)
    )


def set_password(db, email, password):
    """Replace a user's password hash; returns False when no user has that email."""
    result = db.users.update_one(
        {"email": email.strip().lower()},
        {"$set": {"password_hash": generate_password_hash(password)}},
    )
    return result.matched_count == 1


def set_display_name(db, user_id, display_name):
    """Save a trimmed public name, or return an error for an invalid length."""
    name = display_name.strip()
    if not 1 <= len(name) <= 80:
        return "Display name must be between 1 and 80 characters."
    db.users.update_one({"_id": user_id}, {"$set": {"display_name": name}})
    return None


def verify_password(user_doc, password):
    if not user_doc:
        return False
    return check_password_hash(user_doc["password_hash"], password)
