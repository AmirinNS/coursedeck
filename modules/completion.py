"""Course completion rules shared by certificate issuing and page actions."""

from modules import final, progress


def course_complete(db, user_id, course_slug):
    """Require at least one published lesson, every lesson done and a passed final."""
    if user_id is None:
        return False
    counts = progress.course_progress(db, user_id, course_slug)
    if not counts["total"] or counts["done"] != counts["total"]:
        return False
    if final.summary(db, course_slug) is None:
        return True
    best = final.best_result(db, user_id, course_slug)
    return best is not None and best["passed"]
