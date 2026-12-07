import json

import pytest

from modules.catalog import CatalogError
from modules.site import load_site
from sources import config


def write_site(root, **changes):
    data = {
        "name": "Another Site",
        "tagline": "Learn by doing",
        "logo": "logo.svg",
        "accent": "#123abc",
        "colab_repo": "owner/repo/main",
    }
    data.update(changes)
    (root / "logo.svg").write_text(
        "<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8"
    )
    (root / "site.json").write_text(json.dumps(data), encoding="utf-8")


def test_load_site_reads_manifest_and_environment_wins(tmp_path, monkeypatch):
    write_site(tmp_path)
    monkeypatch.setattr(config, "SITE_NAME", None)
    assert load_site(tmp_path) == {
        "name": "Another Site",
        "tagline": "Learn by doing",
        "logo": "logo.svg",
        "accent": "#123abc",
        "colab_repo": "owner/repo/main",
        "timezone": "UTC",
    }
    monkeypatch.setattr(config, "SITE_NAME", "Environment Site")
    assert load_site(tmp_path)["name"] == "Environment Site"


def test_load_site_reads_iana_timezone(tmp_path, monkeypatch):
    write_site(tmp_path, timezone="Asia/Kuala_Lumpur")
    monkeypatch.setattr(config, "SITE_NAME", None)
    assert load_site(tmp_path)["timezone"] == "Asia/Kuala_Lumpur"


def test_missing_site_uses_brand_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SITE_NAME", None)
    site = load_site(tmp_path)
    assert site["name"] == "coursedeck"
    assert site["accent"] == "#0f7b5f"
    assert site["logo"] is None
    assert site["colab_repo"] is None
    assert site["timezone"] == "UTC"


@pytest.mark.parametrize(
    "changes",
    [
        {"accent": "red"},
        {"logo": "../outside.svg"},
        {"colab_repo": "owner/repo"},
        {"name": ""},
        {"timezone": "Not/A_Zone"},
        {"timezone": None},
        {"timezone": 123},
    ],
)
def test_invalid_site_values_name_the_manifest(tmp_path, monkeypatch, changes):
    write_site(tmp_path, **changes)
    monkeypatch.setattr(config, "SITE_NAME", None)
    with pytest.raises(CatalogError, match="site.json"):
        load_site(tmp_path)


def test_site_logo_symlink_escape_is_rejected(tmp_path):
    write_site(tmp_path)
    (tmp_path / "logo.svg").unlink()
    (tmp_path / "logo.svg").symlink_to(tmp_path.parent / "outside.svg")
    with pytest.raises(CatalogError, match="must stay inside"):
        load_site(tmp_path)
