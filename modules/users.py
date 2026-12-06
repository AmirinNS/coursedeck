# User business logic. Pure functions, direct PyMongo. No classes here.
from werkzeug.security import check_password_hash, generate_password_hash

from sources.functions import utcnow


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
