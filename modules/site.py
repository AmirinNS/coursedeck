"""Load site identity from the content root without touching MongoDB."""

import re
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from modules.catalog import CatalogError
from modules.content import read_json, resolve_inside
from sources import config

HEX_ACCENT = re.compile(r"#[0-9a-fA-F]{6}")
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
DEFAULT_SITE = {
    "name": "coursedeck",
    "tagline": "",
    "logo": None,
    "accent": "#0f7b5f",
    "colab_repo": None,
    "timezone": "UTC",
}


def load_site(content_root):
    """Read optional site.json, validate it, and apply environment overrides."""
    root = Path(content_root).resolve()
    site = dict(DEFAULT_SITE)
    path = root / "site.json"
    if path.exists() or path.is_symlink():
        data, path = read_json(path, root)
        if not isinstance(data, dict):
            raise CatalogError(f"{path}: site manifest must be an object.")
        for key in ("name", "tagline", "accent", "logo", "colab_repo", "timezone"):
            if key in data:
                site[key] = data[key]
        for key in ("name", "tagline", "accent"):
            if not isinstance(site[key], str) or not site[key].strip():
                raise CatalogError(f"{path}: {key} must be a non-empty string.")
        if not HEX_ACCENT.fullmatch(site["accent"]):
            raise CatalogError(f"{path}: accent must be a six-digit hex colour.")
        if not isinstance(site["timezone"], str) or not site["timezone"].strip():
            raise CatalogError(f"{path}: timezone must be an IANA name.")
        try:
            ZoneInfo(site["timezone"])
        except ZoneInfoNotFoundError as exc:
            raise CatalogError(f"{path}: unknown timezone {site['timezone']!r}.") from exc
        if site["logo"] is not None:
            try:
                logo = resolve_inside(root, site["logo"], "Site logo")
            except CatalogError as exc:
                raise CatalogError(f"{path}: {exc}") from exc
            if not logo.is_file():
                raise CatalogError(f"{logo}: site logo is missing.")
            site["logo"] = logo.relative_to(root).as_posix()
        if site["colab_repo"] is not None and (
            not isinstance(site["colab_repo"], str)
            or not REPOSITORY.fullmatch(site["colab_repo"])
        ):
            raise CatalogError(f"{path}: colab_repo must be owner/repo/branch.")
    if config.SITE_NAME:
        site["name"] = config.SITE_NAME
    return site
