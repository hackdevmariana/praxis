#!/usr/bin/env python3
"""Ingest design templates from zip files into the design_templates table.

Offline batch script. LLM is optional and local-only (Ollama).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.engine import create_db_engine
from app.db.models import DesignTemplateRow

SECTION_KINDS = {
    "navbar",
    "hero",
    "logo_strip",
    "features",
    "how_it_works",
    "pricing",
    "testimonials",
    "stats",
    "team",
    "gallery",
    "faq",
    "cta",
    "contact",
    "sidebar",
    "breadcrumbs",
    "footer",
}
MOODS = {
    "modern",
    "minimal",
    "brutalist",
    "editorial",
    "corporate",
    "playful",
    "luxury",
    "retro",
    "technical",
}
PAGE_TYPES = {"landing", "dashboard", "mobile", "docs"}
HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b")
FONT_RE = re.compile(r"font-family\s*:\s*([^;}{]+)", re.IGNORECASE)
RADIUS_RE = re.compile(r"border-radius\s*:\s*([^;}{]+)", re.IGNORECASE)
SHADOW_RE = re.compile(r"box-shadow\s*:\s*([^;}{]+)", re.IGNORECASE)
VAR_RE = re.compile(r"(--[a-zA-Z0-9_-]+)\s*:\s*([^;}{]+)")
SECTION_CLASS_RE = re.compile(
    r"\b(navbar|nav|hero|features?|pricing|testimonials?|faq|footer|cta|contact|gallery|team|stats?|sidebar|breadcrumb)\b",
    re.IGNORECASE,
)


class LlmTemplate(BaseModel):
    mood: str | None = None
    page_type: str | None = None
    mode: str | None = None
    palette: dict[str, Any] = Field(default_factory=dict)
    typography: dict[str, Any] = Field(default_factory=dict)
    sections: list[Any] = Field(default_factory=list)
    raw_sections: list[Any] = Field(default_factory=list)


def _safe_extract(zip_path: Path, dest: Path) -> None:
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if not str(target).startswith(str(dest.resolve())):
                raise ValueError(f"Zip-slip detectado: {member.filename}")
        zf.extractall(dest)


def _read_texts(root: Path, suffixes: set[str]) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in suffixes:
            try:
                out.append((path, path.read_text(encoding="utf-8", errors="ignore")))
            except OSError:
                continue
    return out


def _contrast_ratio(fg: str, bg: str) -> float:
    def hex_rgb(v: str) -> tuple[float, float, float] | None:
        h = v.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) != 6:
            return None
        try:
            return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]
        except ValueError:
            return None

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    a, b = hex_rgb(fg), hex_rgb(bg)
    if not a or not b:
        return 0.0
    la = 0.2126 * lin(a[0]) + 0.7152 * lin(a[1]) + 0.0722 * lin(a[2])
    lb = 0.2126 * lin(b[0]) + 0.7152 * lin(b[1]) + 0.0722 * lin(b[2])
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _pick_roles(colors: list[str]) -> dict[str, str]:
    uniq: list[str] = []
    seen: set[str] = set()
    for c in colors:
        n = c.lower()
        if n not in seen:
            seen.add(n)
            uniq.append(n)
    if not uniq:
        uniq = ["#ffffff", "#111111", "#2563eb", "#64748b", "#94a3b8", "#e5e7eb"]

    # background: lightest by luminance heuristic
    def lum(hexv: str) -> float:
        h = hexv.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) != 6:
            return 0.0
        r, g, b = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    by_lum = sorted(uniq, key=lum)
    bg = by_lum[-1] if by_lum else "#ffffff"
    text = by_lum[0] if by_lum else "#111111"
    if _contrast_ratio(text, bg) < 4.5:
        text = "#111111" if lum(bg) > 0.5 else "#ffffff"
    rest = [c for c in uniq if c not in {bg, text}]
    primary = rest[0] if rest else "#2563eb"
    secondary = rest[1] if len(rest) > 1 else "#64748b"
    tertiary = rest[2] if len(rest) > 2 else "#94a3b8"
    border = rest[3] if len(rest) > 3 else "#e5e7eb"
    return {
        "background": bg,
        "text": text,
        "primary": primary,
        "secondary": secondary,
        "tertiary": tertiary,
        "border": border,
    }


def _extract_structure(html_texts: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    mapping = {
        "nav": "navbar",
        "navbar": "navbar",
        "hero": "hero",
        "feature": "features",
        "features": "features",
        "pricing": "pricing",
        "testimonial": "testimonials",
        "testimonials": "testimonials",
        "faq": "faq",
        "footer": "footer",
        "cta": "cta",
        "contact": "contact",
        "gallery": "gallery",
        "team": "team",
        "stats": "stats",
        "stat": "stats",
        "sidebar": "sidebar",
        "breadcrumb": "breadcrumbs",
    }
    found: list[str] = []
    for html in html_texts:
        for tag in ("nav", "header", "main", "footer", "aside", "section"):
            for _ in re.finditer(rf"<{tag}\b", html, re.IGNORECASE):
                if tag == "nav":
                    found.append("navbar")
                elif tag == "footer":
                    found.append("footer")
                elif tag == "aside":
                    found.append("sidebar")
        for m in SECTION_CLASS_RE.finditer(html):
            key = m.group(1).lower()
            found.append(mapping.get(key, key))
    normalized: list[dict[str, Any]] = []
    raw: list[str] = []
    seen: set[str] = set()
    for kind in found:
        k = kind.lower()
        if k in SECTION_KINDS:
            if k not in seen:
                seen.add(k)
                normalized.append({"kind": k, "purpose": "", "elements": []})
        else:
            if k not in raw:
                raw.append(k)
    if not normalized:
        normalized = [
            {"kind": "navbar", "purpose": "", "elements": []},
            {"kind": "hero", "purpose": "", "elements": []},
            {"kind": "features", "purpose": "", "elements": []},
            {"kind": "cta", "purpose": "", "elements": []},
            {"kind": "footer", "purpose": "", "elements": []},
        ]
    return normalized, raw


def deterministic_extract(root: Path) -> dict[str, Any]:
    css_texts = [t for _, t in _read_texts(root, {".css", ".scss"})]
    html_texts = [t for _, t in _read_texts(root, {".html", ".htm"})]
    all_css = "\n".join(css_texts)
    colors = HEX_RE.findall(all_css)
    fonts = [m.group(1).strip().strip("\"'") for m in FONT_RE.finditer(all_css)]
    radii = [m.group(1).strip() for m in RADIUS_RE.finditer(all_css)]
    shadows = [m.group(1).strip() for m in SHADOW_RE.finditer(all_css)]
    vars_found = {k: v.strip() for k, v in VAR_RE.findall(all_css)}
    roles = _pick_roles(colors)
    roles["radius"] = radii[0] if radii else "8px"
    roles["shadow"] = shadows[0] if shadows else "0 1px 2px rgba(0,0,0,0.05)"
    heading = fonts[0].split(",")[0].strip().strip("\"'") if fonts else "Inter"
    body = fonts[1].split(",")[0].strip().strip("\"'") if len(fonts) > 1 else heading
    mono = "JetBrains Mono"
    sections, raw_sections = _extract_structure(html_texts)
    bg = roles["background"].lstrip("#")
    lum = 0.5
    if len(bg) == 6:
        r, g, b = [int(bg[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    mode = "dark" if lum < 0.5 else "light"
    return {
        "mood": "modern",
        "page_type": "landing",
        "mode": mode,
        "palette": roles,
        "typography": {
            "heading": heading,
            "body": body,
            "mono": mono,
            "weights": [400, 600, 700],
            "scale_ratio": 1.25,
            "fallback_stack": {
                "heading": f"{heading}, sans-serif",
                "body": f"{body}, sans-serif",
                "mono": "JetBrains Mono, monospace",
            },
        },
        "structure": {"sections": sections, "raw_sections": raw_sections},
        "css_variables": vars_found,
    }


def detect_ollama_model() -> str | None:
    if shutil.which("ollama") is None:
        return None
    try:
        result = subprocess.run(
            ["ollama", "list"], capture_output=True, text=True, check=True, timeout=10
        )
    except Exception:
        return None
    names: list[str] = []
    for line in result.stdout.splitlines()[1:]:
        parts = line.split()
        if parts:
            names.append(parts[0].strip())
    for family in ("qwen3-coder", "devstral"):
        matches = sorted([n for n in names if family in n.lower()])
        if matches:
            return matches[0]
    return None


def llm_enrich(model: str, facts: dict[str, Any]) -> dict[str, Any] | None:
    prompt = (
        "Extrae y normaliza tokens de diseño. Devuelve SOLO JSON válido con claves: "
        "mood (modern|minimal|brutalist|editorial|corporate|playful|luxury|retro|technical|null), "
        "page_type (landing|dashboard|mobile|docs|null), mode (light|dark|null), "
        "palette {background,text,primary,secondary,tertiary,border,radius,shadow}, "
        "typography {heading,body,mono,weights,scale_ratio,fallback_stack}, "
        "sections [{kind,purpose,elements}], raw_sections [string]. "
        "kind en: navbar,hero,logo_strip,features,how_it_works,pricing,testimonials,stats,"
        "team,gallery,faq,cta,contact,sidebar,breadcrumbs,footer. "
        f"Hechos: {json.dumps(facts, ensure_ascii=False)[:12000]}"
    )
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            resp.raise_for_status()
            content = resp.json().get("message", {}).get("content", "{}")
        data = json.loads(content)
        validated = LlmTemplate.model_validate(data)
        return validated.model_dump()
    except Exception:
        return None


def merge_extraction(det: dict[str, Any], llm: dict[str, Any] | None) -> dict[str, Any]:
    if not llm:
        det["extracted_by"] = "deterministic"
        return det
    out = dict(det)
    allowed = {"mood": MOODS, "page_type": PAGE_TYPES, "mode": {"light", "dark"}}
    for k, valid in allowed.items():
        v = llm.get(k)
        if isinstance(v, str) and v in valid:
            out[k] = v
    pal = llm.get("palette")
    if isinstance(pal, dict):
        pal_dict = cast(dict[str, Any], pal)
        for k in (
            "background",
            "text",
            "primary",
            "secondary",
            "tertiary",
            "border",
            "radius",
            "shadow",
        ):
            pv = pal_dict.get(k)
            if isinstance(pv, str) and pv.strip():
                out["palette"][k] = pv.strip()
    typ = llm.get("typography")
    if isinstance(typ, dict):
        typ_dict = cast(dict[str, Any], typ)
        for k in ("heading", "body", "mono"):
            tv = typ_dict.get(k)
            if isinstance(tv, str) and tv.strip():
                out["typography"][k] = tv.strip()
        weights_obj = typ_dict.get("weights")
        if isinstance(weights_obj, list):
            out["typography"]["weights"] = [
                int(w) for w in cast(list[Any], weights_obj) if isinstance(w, (int, float))
            ]
        scale_obj = typ_dict.get("scale_ratio")
        if isinstance(scale_obj, (int, float)):
            out["typography"]["scale_ratio"] = float(scale_obj)
        fs_obj = typ_dict.get("fallback_stack")
        if isinstance(fs_obj, dict):
            fs_dict = cast(dict[str, Any], fs_obj)
            out["typography"]["fallback_stack"] = {str(k): str(v) for k, v in fs_dict.items()}
    sections_obj = llm.get("sections")
    raw_sections_obj = llm.get("raw_sections", [])
    if isinstance(sections_obj, list) and sections_obj:
        norm: list[dict[str, Any]] = []
        raw: list[str] = (
            [str(x) for x in cast(list[Any], raw_sections_obj) if isinstance(x, str)]
            if isinstance(raw_sections_obj, list)
            else []
        )
        for s in cast(list[Any], sections_obj):
            payload: dict[str, Any]
            if isinstance(s, str):
                kind = s.lower()
                payload = {"kind": kind, "purpose": "", "elements": []}
            elif isinstance(s, dict):
                sd = cast(dict[str, Any], s)
                kind = str(sd.get("kind", "")).lower()
                els_obj = sd.get("elements", [])
                els_list: list[Any] = (
                    list(cast(list[Any], els_obj)) if isinstance(els_obj, list) else []
                )
                payload = {
                    "kind": kind,
                    "purpose": str(sd.get("purpose", "")),
                    "elements": [str(e) for e in els_list if isinstance(e, (str, int, float))],
                }
            else:
                continue
            if kind in SECTION_KINDS:
                norm.append(payload)
            elif kind:
                raw.append(kind)
        if norm:
            out["structure"] = {"sections": norm, "raw_sections": list(dict.fromkeys(raw))}
    out["extracted_by"] = "hybrid"
    return out


async def upsert_template(session: AsyncSession, record: dict[str, Any]) -> bool:
    existing = (
        await session.scalars(
            select(DesignTemplateRow).where(
                DesignTemplateRow.content_hash == record["content_hash"]
            )
        )
    ).first()
    if existing is not None:
        return False
    row = DesignTemplateRow(
        id=uuid4(),
        source_name=record["source_name"],
        content_hash=record["content_hash"],
        mood=record.get("mood"),
        page_type=record.get("page_type"),
        mode=record.get("mode"),
        palette=record["palette"],
        typography=record["typography"],
        structure=record["structure"],
        extracted_by=record.get("extracted_by", "deterministic"),
    )
    session.add(row)
    await session.commit()
    return True


async def ingest(args: argparse.Namespace) -> int:
    engine = create_db_engine(args.database_url)
    if engine is None:
        raise SystemExit("DATABASE_URL o --database-url es obligatoria")

    input_dir = Path(args.input_dir).resolve()
    if not input_dir.is_dir():
        raise SystemExit(f"Directorio no encontrado: {input_dir}")

    zips = sorted(input_dir.rglob("*.zip"))
    if args.limit:
        zips = zips[: args.limit]

    model = None if args.no_llm else detect_ollama_model()
    if model:
        print(f"LLM detectado: {model} (modo híbrido)")
    else:
        print("Sin LLM disponible o --no-llm: modo regex")

    processed = created = skipped = failed = 0
    try:
        for zip_path in zips:
            processed += 1
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_dir = Path(tmp)
                    _safe_extract(zip_path, tmp_dir)
                    det = deterministic_extract(tmp_dir)
                    llm_data = llm_enrich(model, det) if model else None
                    merged = merge_extraction(det, llm_data)
                    content_hash = hashlib.sha256(
                        json.dumps(
                            {
                                "palette": merged["palette"],
                                "typography": merged["typography"],
                                "structure": merged["structure"],
                            },
                            sort_keys=True,
                            ensure_ascii=False,
                        ).encode()
                    ).hexdigest()
                    merged["source_name"] = zip_path.name
                    merged["content_hash"] = content_hash
                    if args.dry_run:
                        created += 1
                        print(f"[dry-run] {zip_path.name} -> {content_hash[:12]}")
                        continue
                    async with AsyncSession(engine) as session:
                        inserted = await upsert_template(session, merged)
                    if inserted:
                        created += 1
                        print(f"[ok] {zip_path.name}")
                        if args.delete_zip:
                            zip_path.unlink(missing_ok=True)
                            print(f"[deleted] {zip_path.name}")
                    else:
                        skipped += 1
                        print(f"[skip] {zip_path.name} (duplicado)")
            except Exception as exc:
                failed += 1
                print(f"[error] {zip_path.name}: {exc}")
    finally:
        await engine.dispose()

    print(f"Resumen: processed={processed} created={created} skipped={skipped} failed={failed}")
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest design templates into PRAXIS DB")
    parser.add_argument("--input-dir", required=True, help="Directorio con archivos .zip")
    parser.add_argument("--database-url", default=None, help="Override DATABASE_URL")
    parser.add_argument(
        "--delete-zip",
        action="store_true",
        help="Borra el zip solo si la BD se escribió OK",
    )
    parser.add_argument("--no-llm", action="store_true", help="Fuerza extracción regex")
    parser.add_argument("--dry-run", action="store_true", help="No escribe en BD")
    parser.add_argument("--limit", type=int, default=None, help="Máximo de zips a procesar")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(ingest(args)))


if __name__ == "__main__":
    main()
