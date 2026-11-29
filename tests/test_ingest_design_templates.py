import zipfile
from pathlib import Path

import scripts.ingest_design_templates as ingest_mod
from scripts.ingest_design_templates import deterministic_extract, merge_extraction


def test_safe_extract_rejects_zip_slip(tmp_path: Path):
    zip_path = tmp_path / "bad.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("../evil.txt", "x")
    try:
        ingest_mod._safe_extract(zip_path, tmp_path / "out")  # pyright: ignore[reportPrivateUsage]
        raise AssertionError("debería haber fallado")
    except ValueError:
        pass


def test_deterministic_extract_finds_colors_and_structure(tmp_path: Path):
    (tmp_path / "style.css").write_text(
        ":root{--bg:#ffffff;--fg:#111111;--primary:#2563eb;}"
        " body{font-family:Inter,sans-serif;border-radius:12px;}",
        encoding="utf-8",
    )
    (tmp_path / "index.html").write_text(
        "<nav></nav><section class='hero'></section>"
        "<section class='features'></section><footer></footer>",
        encoding="utf-8",
    )
    data = deterministic_extract(tmp_path)
    assert data["palette"]["background"].startswith("#")
    assert data["typography"]["heading"] == "Inter"
    kinds = [s["kind"] for s in data["structure"]["sections"]]
    assert "navbar" in kinds and "hero" in kinds and "footer" in kinds


def test_merge_extraction_normalizes_sections():
    det = deterministic_extract(Path("."))
    det["structure"] = {"sections": [{"kind": "hero"}], "raw_sections": []}
    det["palette"] = {
        k: "#111111"
        for k in [
            "background",
            "text",
            "primary",
            "secondary",
            "tertiary",
            "border",
            "radius",
            "shadow",
        ]
    }
    det["typography"] = {
        "heading": "A",
        "body": "B",
        "mono": "C",
        "weights": [400],
        "scale_ratio": 1.2,
        "fallback_stack": {},
    }
    llm = {
        "mood": "minimal",
        "page_type": "landing",
        "mode": "light",
        "palette": {"primary": "#ff0000"},
        "typography": {"heading": "Space Grotesk"},
        "sections": [{"kind": "navbar"}, {"kind": "unknown_x"}, "hero"],
        "raw_sections": ["legacy"],
    }
    merged = merge_extraction(det, llm)
    assert merged["mood"] == "minimal"
    assert merged["palette"]["primary"] == "#ff0000"
    kinds = [s["kind"] for s in merged["structure"]["sections"]]
    assert kinds == ["navbar", "hero"]
    assert "unknown_x" in merged["structure"]["raw_sections"]
