"""Audit and enlarge publication lettering without changing the scientific graphics."""

import argparse
from collections import Counter, defaultdict
import csv
from io import BytesIO
import math
from pathlib import Path
import re
import tempfile

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageOps
import pymupdf as fitz

from mvpipeline.analysis.typography import (
    PUBLICATION_FINAL_INCREASE_PT, PUBLICATION_REVIEW_INCREASE_PT, _drawing_signature, _image_signature,
    ebrima_font_path, fix_ebrima_to_unicode,
)
from mvpipeline.enrichment.standardized import sha256_file as sha

RELEASE = Path("reproduced/physical_evaluation/publication_release")
PAPER = Path("paper/figures")
SUPPORTING = PAPER.parent / "supporting_information"
OUTPUT = RELEASE.parent / "publication_typography"
FIGURES = {
    "figure2": RELEASE / "manuscript_figure2_structural_overview_v2_preview.pdf",
    "figure3": RELEASE / "manuscript_figure3_magnetic_domain_v2_preview.pdf",
    "figure4": RELEASE / "figure4_unified_archive/fig04_magnetic_reference_dft.pdf",
    "figure5": RELEASE / "figure5_final.pdf",
    "figure6": RELEASE / "fig06_diversity_adaptation_release.pdf",
    "figure7": RELEASE / "fig07_multiobjective.pdf",
    "supp01": RELEASE / "supplementary_1_preview/supp01_descriptor_space_ten_sets_preview.pdf",
    "supp02": SUPPORTING / "supp02_descriptor_space.pdf",
    "supp03": SUPPORTING / "supp03_reference_space_validation.pdf",
    "supp04": SUPPORTING / "supp04_magnetic_branch_agreement.pdf",
    "supp_figure5_full_range": RELEASE / "figure5_full_range.pdf",
    "supp_evaluator_near_hull": RELEASE / "hull_evaluator_polished.pdf",
    "supp_evaluator_full_range": RELEASE / "hull_evaluator_polished_full_range.pdf",
    "supp_magnetization": RELEASE / "magnetization_supplement/magnetization_supplement.pdf",
}


def extract_lines(page):
    return [line for block in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
            for line in block.get("lines", []) if any(s["text"].strip() for s in line["spans"])]


MODEL = re.compile(r"^(MatterGen|Con-CDVAE|CrystalFormer|CrystaLLM|Crys-JEPA)", re.I)
PANEL = re.compile(r"^([A-F])(\s{2,})(\S.*)$")
TICK = re.compile(r"^[−+\-]?\d[\d.,%]*$")
COLORBAR = {
    "Share of rejected structures (%)", "Share within cohort (%)", "Fine-tuned/Refined minus Base (pp)",
    "Min–max normalized score", "Weight combinations (%)", "Fraction per bin",
}
AXIS = re.compile(r"^(Predicted |Signed hull |Structural QC|Prevalence|Atomic fraction|\(nonzero only\)|"
                  r"Magnetic neighbor fraction|Magnetic-reference contrast|Fraction (closer|among|with|passing)|"
                  r"Unique entries|QC retention|Unique-formula yield|Top-5 frequency|Rank$|PC[12]( |$)|"
                  r"Assigned reference|Materials Project annotation|Agreement with|Mode [AB] \(|Mean of A|"
                  r"B − A \(|Strict threshold|Complete fraction|DXMag|Volume per formula)")
LEGEND = {"Generator", "Version", "Base", "Median B − A", "FT / Refined", "Fine-tuned / Refined",
          "Base median", "FT / Refined median", "A only", "B only", "Both pass", "Mode A", "Mode B",
          "3d atomic-content yield", "S1 Pareto-efficient"}


def text_runs(page):
    """Keep mathematical spans together, separate unrelated neighboring artists."""
    for line in extract_lines(page):
        direction = fitz.Point(line["dir"])
        normal = fitz.Point(-direction.y, direction.x)
        runs = []
        for span in line["spans"]:
            if not span["text"].strip():
                continue
            if runs:
                prev = runs[-1][-1]
                delta = fitz.Point(span["origin"]) - fitz.Point(prev["origin"])
                length = prev["size"] * .52 * len(prev["text"].rstrip())
                projected = dot(delta, direction)
                nearby = projected <= length + 7 and abs(dot(delta, normal)) <= prev["size"] * .45
                if nearby:
                    runs[-1].append(span)
                    continue
            runs.append([span])
        for spans in runs:
            yield direction, spans


def dot(left, right):
    return left.x * right.x + left.y * right.y


def role_for(key, page, text, span, direction, *, final=False):
    x, y = span["origin"]
    width, height = page.rect.width, page.rect.height
    size = span["size"]
    if final:
        if text in ("I", "II", "III", "IV"):
            return "legend" if key == "supp_generator_physical_benchmark" else "quadrant label"
        if key == "figure3" and y < 62 and MODEL.fullmatch(text):
            return "legend"
        if key == "figure3" and MODEL.match(text) and abs(direction.y) > .9:
            return "cohort label"
        if key in ("figure6", "figure7") and text in ("Base", "FT", "Refined", "Fine-tuned"):
            return "cohort label"
        if key == "supp_generator_physical_benchmark":
            if text.startswith(("Complete Mode B candidates", "Qualified /", "Energy above hull limit")):
                return "axis label"
            if MODEL.fullmatch(text) or text in ("Primary", "Strict", "FT / Refined"):
                return "legend"
            if TICK.fullmatch(text) and x > width * .58 and height * .53 < y < height * .92 and size >= 12.5:
                return "heatmap cell"
    if PANEL.match(text) or re.fullmatch(r"[A-F]", text):
        return "panel letter"
    if text in COLORBAR:
        return "colorbar label"
    if AXIS.match(text):
        return "axis label"
    if text in LEGEND and not (key == "figure2" and text == "Base"):
        return "legend"
    if text in ("AFM", "FM", "FiM", "NM"):
        return "legend" if key == "figure4" else "tick"
    if size >= 13 and not TICK.fullmatch(text):
        return "panel title"
    if key == "supp02" and "PCA" in text or key == "supp02" and size >= 9.9 and MODEL.match(text):
        return "panel title"
    if MODEL.match(text):
        if key in ("figure5", "supp_strict_screening", "supp_figure5_full_range") or key == "figure3" and y < 50:
            return "legend"
        if key == "supp01" and y < 120 or key == "supp02" and 350 < y < 390:
            return "legend"
        return "cohort label"
    if key == "supp03" and x > width * .45 and not TICK.fullmatch(text) and "%" not in text:
        return "tick"
    if re.match(r"^(?:n[+=]|\(n\s*=)", text) or text in ("I", "II", "III", "IV"):
        return "annotation"
    if TICK.fullmatch(text) or re.fullmatch(r"[−+]?10[0-9]", text):
        if key == "figure2" and x > width * .95 and y > height * .53 or key == "figure6" and x > width * .93 or key.startswith("supp_evaluator") and x > width * .93:
            return "colorbar tick"
        if key == "figure7" and x < width * .5 and (359 < y < 390 or 803 < y < 830):
            return "colorbar tick"
        if key == "figure2" and x > width * .55 and .54 < y / height < .93:
            return "heatmap cell"
        if key == "figure6" and 120 < x < 1110 and (y < 339 or 382 < y < 535):
            return "heatmap cell"
        if key == "figure7" and 95 < x < 633 and 23 < y < 315:
            return "heatmap cell"
        if key == "supp03" and 64 < x < 373 and y < 375 or key == "supp04" and 70 < x < 378 and y < 375:
            return "heatmap cell"
        if (key == "figure2" and "(" in text) or (key == "figure3" and text.count(".") == 1 and x > 52 and 75 < y < 155):
            return "annotation"
        if key == "figure7" and x > 805 and 475 < y < 748 and text.endswith("%"):
            return "annotation"
        return "tick"
    if re.match(r"^[−+]?\d+[\d,.]*\s*\(", text) or "%" in text or re.fullmatch(r"[A-Z]{2}-[A-Z]+", text):
        return "annotation"
    if key == "figure7" and ("%" in text or text == "S1 Pareto-efficient"):
        return "legend"
    return "tick"


def ink_box(font, texts, origins, sizes, direction):
    normal = fitz.Point(-direction.y, direction.x)
    points = []
    for text, origin, size in zip(texts, origins, sizes, strict=True):
        # Ebrima ink typically occupies 0.74 em above and 0.22 em below the baseline.
        width = font.text_length(text.rstrip(), fontsize=size)
        points.extend(origin + direction * t + normal * v for t in (0, width) for v in (-.74 * size, .22 * size))
    return fitz.Rect(min(p.x for p in points), min(p.y for p in points),
                     max(p.x for p in points), max(p.y for p in points))


def placement(font, key, page, direction, spans, role, reduction=0, *, final=False):
    texts = [s["text"] for s in spans]
    original = [float(s["size"]) for s in spans]
    anchors = [fitz.Point(s["origin"]) for s in spans]
    increments = PUBLICATION_FINAL_INCREASE_PT if final else PUBLICATION_REVIEW_INCREASE_PT
    sizes = [size + max(.65, increments[role] - reduction) for size in original]
    # Keep sub/superscript glyphs proportional to their main label.
    for i, size in enumerate(original):
        if size < max(original) * .85:
            sizes[i] = size * max(sizes) / max(original)
    old_box = ink_box(font, texts, anchors, original, direction)
    origin = anchors[0]
    normal = fitz.Point(-direction.y, direction.x)
    if not final and key == "figure3" and role == "cohort label" and abs(direction.y) > .99:
        sizes = [size + 1 for size in original]
    if not final and key == "figure3" and texts == ["Fine-tuned / Refined"]:
        sizes = [original[0] + 1]
    if final:
        if key == "figure3" and role == "cohort label" and abs(direction.y) > .9:
            sizes = [min(s, o + 1.15) for s, o in zip(sizes, original, strict=True)]
        if key.startswith("supp_evaluator") and role == "cohort label":
            sizes = [min(s, o + 1.1) for s, o in zip(sizes, original, strict=True)]
        if key == "supp_magnetization" and role == "axis label" and abs(direction.x) > .9:
            sizes = [min(s, o + 1.15) for s, o in zip(sizes, original, strict=True)]
        if key == "supp_generator_physical_benchmark" and origin.y > page.rect.height * .90 and role == "tick":
            sizes = [min(s, o + 1.0) for s, o in zip(sizes, original, strict=True)]
    step = 0
    placed = [origin]
    for i in range(1, len(spans)):
        step += font.text_length(texts[i-1], fontsize=sizes[i-1]) - font.text_length(texts[i-1], fontsize=original[i-1])
        placed.append(anchors[i] + direction * step)
    panel = PANEL.fullmatch(texts[0]) if len(texts) == 1 else None
    roles = [role] * len(texts)
    if panel:
        letter, space, title = panel.groups()
        texts = [letter, title]
        original *= 2
        sizes = [sizes[0], original[0] + max(.65, increments["panel title"] - reduction)]
        offset = font.text_length(letter, fontsize=sizes[0]) + font.text_length(space, fontsize=original[0])
        placed.append(origin + direction * offset)
        roles = ["panel letter", "panel title"]
    elif final and len(texts) > 1 and re.fullmatch(r"[A-F]", texts[0].strip()) and role == "panel letter":
        roles = ["panel letter", *(["panel title"] * (len(texts)-1))]
        separation = dot(placed[1] - placed[0], direction) - font.text_length(texts[0].strip(), fontsize=sizes[0])
        placed = [placed[0], *(p + direction * max(0, 4.5 - separation) for p in placed[1:])]
    old_width = abs(direction.x) * old_box.width + abs(direction.y) * old_box.height
    new_width = max(dot(p - origin, direction) + font.text_length(t, fontsize=s) for p, t, s in zip(placed, texts, sizes))
    left_aligned_annotation = key in {"figure6", "figure7"} and role == "annotation" and "%" in texts[0]
    align = 0 if role in {"panel letter", "legend"} or left_aligned_annotation else .5
    if role == "cohort label" or (key == "supp03" and role == "tick" and
                                  origin.x > page.rect.width * .45 and not TICK.fullmatch(texts[0])):
        align = 1
    if final and key == "figure3" and role == "legend" and MODEL.fullmatch(texts[0]):
        align = .5
    shift = direction * ((old_width - new_width) * align)
    # Drop vertical tick annotations away from the axis and center enlarged
    # horizontal labels on their original ink midline.
    if role not in {"panel letter", "panel title"}:
        shift += normal * ((max(sizes) - max(original)) * .25)
    placed = [p + shift for p in placed]
    if not final and key == "figure3" and role == "legend" and MODEL.match(texts[0]):
        width = font.text_length(texts[0], fontsize=sizes[0])
        placed = [fitz.Point(origin.x - 15 - width / 2, origin.y + 13)]
    if not final and len(spans) == 1 and role == "cohort label" and abs(direction.x) > .99:
        split = None
        if key == "supp_magnetization":
            split = re.fullmatch(r"(.+?)\s+(\(n=.*\))", texts[0])
        elif key == "figure7" and origin.x < 60:
            split = re.fullmatch(r"(.+?)\s+(Base|FT|Refined)", texts[0])
        elif key == "figure6" and origin.y < 335:
            split = re.fullmatch(r"(.+?)\s+(Fine-tuned)", texts[0])
        if split:
            texts = list(split.groups())
            original *= 2
            sizes = [sizes[0], original[0] + 1]
            roles = ["cohort label", "annotation" if key == "supp_magnetization" else "cohort label"]
            placed = [fitz.Point(old_box.x1 - font.text_length(text, fontsize=size), origin.y + off)
                      for text, size, off in zip(texts, sizes, (-2.5, 7.5), strict=True)]
    if final and (key == "figure4" and origin.x < 52 or key.startswith("supp_evaluator")) and abs(direction.x) > .99 and role == "cohort label":
        split = re.fullmatch(r"(.+?)\s+(base|ft|tuned|refined)", texts[0], re.I)
        if split:
            texts = list(split.groups())
            original *= 2
            sizes *= 2
            roles *= 2
            placed = [fitz.Point(old_box.x1 - 2 - font.text_length(text, fontsize=size), origin.y + off)
                      for text, size, off in zip(texts, sizes, (-3.5, 6.5), strict=True)]
    box = ink_box(font, texts, placed, sizes, direction)
    margin = 1.5
    move = fitz.Point(max(0, margin - box.x0) - max(0, box.x1 - page.rect.width + margin),
                      max(0, margin - box.y0) - max(0, box.y1 - page.rect.height + margin))
    return texts, original, sizes, [p + move for p in placed], roles, box + (move.x, move.y, move.x, move.y), old_box, move


def overlap(a, b):
    rect = a & b
    return rect.get_area() if rect.width > .6 and rect.height > .6 else 0


def move_layout(layout, delta):
    texts, old, sizes, positions, roles, box, old_box, move = layout
    return (texts, old, sizes, [p + delta for p in positions], roles,
            box + (delta.x, delta.y, delta.x, delta.y), old_box, move + delta)


def layout_page(key, page, font, *, final=False):
    rows = []
    for direction, spans in text_runs(page):
        text = "".join(s["text"] for s in spans).strip()
        role = role_for(key, page, text, spans[0], direction, final=final)
        if final and len(spans) > 1 and re.fullmatch(r"[A-F]", spans[0]["text"].strip()):
            role = "panel letter"
        rows.append((direction, spans, role, placement(font, key, page, direction, spans, role, final=final)))
    # Process anchors with the smallest placement freedom first.
    priority = {"panel letter": 0, "panel title": 1, "heatmap cell": 2, "cohort label": 3}
    fixed = {}
    for i in sorted(range(len(rows)), key=lambda index: priority.get(rows[index][2], 4)):
        direction, spans, role, initial = rows[i]
        def cost(candidate):
            box, baseline = candidate[5:7]
            return sum(max(0, overlap(box, other[5]) - overlap(baseline, other[6]) - .6)
                       for other in fixed.values() if box.intersects(other[5]))

        chosen = initial
        if cost(initial):
            reductions = (.5, 1, 1.5, 2, 2.5) if final else (.5, 1)
            candidates = [initial, *(placement(font, key, page, direction, spans, role, reduction, final=final)
                                     for reduction in reductions)]
            normal = fitz.Point(-direction.y, direction.x)
            for step in (2, -2, 4, -4, 6, -6):
                proposed = move_layout(initial, normal * step)
                if page.rect.contains(proposed[5]):
                    candidates.append(proposed)
            chosen = min(candidates, key=lambda x: (cost(x) > 0, cost(x), max(initial[2]) - max(x[2]),
                                                    math.hypot(x[7].x, x[7].y)))
        fixed[i] = chosen
    if final:
        # Some source PDFs export the panel letter and title as separate
        # reading-order runs. Preserve an ink gap after increasing their sizes.
        for i, (_, _, role, initial) in enumerate(rows):
            if role != "panel letter" or len(initial[0]) != 1:
                continue
            letter = fixed[i][5]
            old_letter = initial[6]
            for j, (_, _, other_role, other) in enumerate(rows):
                old_title = other[6]
                dx = old_title.x0 - old_letter.x1
                if other_role != "panel title" or not -1 <= dx <= 28 or abs(old_title.y1 - old_letter.y1) > 3:
                    continue
                move = max(0, letter.x1 + 4.5 - fixed[j][5].x0)
                proposed = move_layout(fixed[j], fitz.Point(move, 0))
                if page.rect.contains(proposed[5]):
                    fixed[j] = proposed
    return [(direction, spans, fixed[i]) for i, (direction, spans, _, _) in enumerate(rows)]


def strip_text(document):
    streams = {xref for page in document for xref in page.get_contents()}
    streams.update(x for x in range(1, document.xref_length())
                   if document.xref_get_key(x, "Subtype") == ("name", "/Form"))
    for xref in streams:
        content = document.xref_stream(xref)
        document.update_stream(xref, re.sub(rb"(?<!\S)BT\b.*?\bET(?=\s|$)", b"", content, flags=re.S))
    for xref in streams | {page.xref for page in document}:
        kind, value = document.xref_get_key(xref, "Resources")
        if kind == "xref":
            document.xref_set_key(int(value.split()[0]), "Font", "null")
        elif kind == "dict":
            document.xref_set_key(xref, "Resources/Font", "null")


def characters(text):
    return Counter(c for c in text if not c.isspace())


def verify_font_sizes(page, records):
    observed = sorted(s["size"] for line in extract_lines(page) for s in line["spans"]
                      for c in s["text"] if not c.isspace())
    expected = sorted(r["Updated font size"] for r in records for c in r["Text"] if not c.isspace())
    assert len(observed) == len(expected)
    assert all(abs(a - b) < .02 for a, b in zip(observed, expected, strict=True))


def render(key, source, output, *, final=False):
    path = ebrima_font_path()
    font = fitz.Font(fontfile=str(path))
    records = []
    with fitz.open(source) as document:
        page, = document
        layout = layout_page(key, page, font, final=final)
        original_text = page.get_text()
        signature = _drawing_signature(page), _image_signature(page), page.rect
        strip_text(document)
        assert not page.get_text().strip(), key
        page.insert_font(fontname="PublicationEbrima", fontfile=str(path))
        for direction, spans, (texts, old, sizes, positions, roles, box, _, move) in layout:
            assert page.rect.contains(box), (key, texts, box)
            rotate = fitz.Matrix(math.degrees(math.atan2(-direction.y, direction.x)))
            for i, (text, before, size, pos, role) in enumerate(zip(texts, old, sizes, positions, roles, strict=True)):
                assert all(font.has_glyph(ord(c)) for c in text if not c.isspace()), (key, text)
                color = fitz.sRGB_to_pdf(spans[min(i, len(spans)-1)]["color"])
                assert page.insert_text(pos, text, fontsize=size, fontname="PublicationEbrima",
                                        color=color, morph=(pos, rotate)) >= 0, (key, text)
                notes = "Original anchor; font metrics adjusted"
                if math.hypot(move.x, move.y) > .1:
                    notes = f"Position adjusted ({move.x:+.1f}, {move.y:+.1f} pt)"
                if len(texts) > len(spans):
                    notes += "; split title and letter" if role.startswith("panel") else "; label wrapped"
                if not final and key == "figure3" and role == "legend" and MODEL.match(text):
                    notes += "; legend label below swatch"
                records.append({"Figure": key, "Text element": role, "Text": text,
                                "Previous font size": round(before, 2), "Updated font size": round(size, 2),
                                "Layout changes": notes, "Verification status": "PDF geometry checked"})
        document.subset_fonts()
        fix_ebrima_to_unicode(document)
        target = output / f"{key}.pdf"
        document.save(target, garbage=4, deflate=True)
    with fitz.open(target) as document:
        page, = document
        assert (_drawing_signature(page), _image_signature(page), page.rect) == signature, key
        new_chars, old_chars = characters(page.get_text()), characters(original_text)
        assert new_chars == old_chars, (key, new_chars - old_chars, old_chars - new_chars)
        verify_font_sizes(page, records)
        for item in page.get_fonts():
            assert "Ebrima" in item[3], (key, item)
            with TTFont(BytesIO(document.extract_font(item[0])[3])) as embedded:
                assert embedded["OS/2"].usWeightClass == 400
        page.get_pixmap(dpi=450, alpha=False).save(output / f"{key}.png")
        scale = (178 / 25.4 * 300) / page.rect.width
        preview = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        preview.set_dpi(300, 300)
        preview.save(output / "preview_178mm" / f"{key}.png")
    return records


def input_fingerprints(sources):
    paths = sorted(set(sources.values()) | set(PAPER.glob("*.pdf")) | set(SUPPORTING.glob("*.pdf")) | set(RELEASE.rglob("*.csv"))
                   | set(Path("tables").rglob("*.csv")))
    return {path: sha(path) for path in paths}


def write_table(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def contact_sheet(output, sources):
    sheet = Image.new("RGB", (1480, len(sources) * 405), "#e8ebed")
    draw = ImageDraw.Draw(sheet)
    for i, (key, path) in enumerate(sources.items()):
        with fitz.open(path) as document:
            pix = document[0].get_pixmap(matrix=fitz.Matrix(.65, .65), alpha=False)
            before = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        with Image.open(output / "preview_178mm" / f"{key}.png") as after:
            for col, image in enumerate((before, after)):
                thumb = ImageOps.contain(image, (722, 375))
                x, y = col * 740, i * 405
                side = "178 mm proof"
                if col == 0:
                    side = "initial renderer" if key == "supp_strict_screening" else "previous preview"
                draw.text((x+10, y+7), f"{key} | {side}", fill="#202830")
                sheet.paste(thumb, (x + (740-thumb.width)//2, y + 23))
    sheet.save(output / "contact_sheet.png")


def build(output, selection):
    sources = {key: FIGURES[key] for key in selection if key in FIGURES}
    comparison_sources = sources.copy()
    fingerprints = input_fingerprints(sources)
    output.mkdir(parents=True, exist_ok=True)
    (output / "preview_178mm").mkdir(exist_ok=True)
    records = []
    with tempfile.TemporaryDirectory(dir=output) as temp:
        temp = Path(temp)
        if {"figure5", "supp_strict_screening"} & set(selection):
            from build_quadrant_screening import build_screening
            build_screening(RELEASE, temp)
            sources.update({key: temp / f"{key}.pdf" for key in selection if (temp / f"{key}.pdf").exists()})
            for table in sorted(temp.glob("*.csv")):
                (output / table.name).write_bytes(table.read_bytes())
        sources = {key: sources[key] for key in selection}
        for key, path in sources.items():
            records.extend(render(key, path, output))
            print(f"{key}: verified and exported", flush=True)
        contact_sheet(output, {key: comparison_sources.get(key, path) for key, path in sources.items()})
    write_table(output / "font_sizes_by_label.csv", records)
    subsets = defaultdict(list)
    for row in records:
        subsets[(row["Figure"], row["Text element"])].append(row)
    def sizes(rows, column):
        used = sorted({r[column] for r in rows})
        return " / ".join(f"{size:g}" for size in used)
    overview = []
    for (key, role), rows in subsets.items():
        overview.append({"Figure": key, "Text element": role,
                         "Previous font size": sizes(rows, "Previous font size"),
                         "Updated font size": sizes(rows, "Updated font size"),
                         "Layout changes": "; ".join(sorted({r["Layout changes"] for r in rows
                                                            if r["Layout changes"] != "Original anchor; font metrics adjusted"}))
                         or "Original anchors",
                         "Verification status": "Ebrima Regular, measured font sizes, vectors, raster layers and text verified"})
    write_table(output / "typography_report.csv", overview)
    integrity = []
    for path, before in fingerprints.items():
        after = sha(path)
        assert before == after, path
        integrity.append({"Input": path.as_posix(), "Before SHA-256": before, "After SHA-256": after})
    write_table(output / "input_integrity.csv", integrity)
    deliverables = sorted(path for path in output.rglob("*")
                          if path.is_file() and path.suffix in {".pdf", ".png", ".csv"})
    (output / "SHA256SUMS.txt").write_text(
        "".join(f"{sha(path)}  {path.relative_to(output).as_posix()}\n" for path in deliverables), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("figures", nargs="*")
    args = parser.parse_args()
    if args.inventory:
        for key in args.figures or FIGURES:
            with fitz.open(FIGURES[key]) as document:
                page, = document
                print(key, page.rect, page.get_fonts())
                for line in extract_lines(page):
                    spans = line["spans"]
                    xy = tuple(round(v, 1) for v in spans[0]["origin"])
                    print(xy, round(spans[0]["size"], 1), ascii("".join(s["text"] for s in spans)))
    else:
        allowed = set(FIGURES) | {"supp_strict_screening"}
        if not set(args.figures) <= allowed:
            parser.error("Unknown figure")
        if args.output.resolve().is_relative_to(PAPER.parent.resolve()) or args.output.resolve().is_relative_to(RELEASE.resolve()):
            parser.error("Use a preview directory separate from the canonical and approved artwork")
        build(args.output, args.figures or [*FIGURES, "supp_strict_screening"])
