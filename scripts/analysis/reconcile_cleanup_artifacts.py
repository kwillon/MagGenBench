"""Verify protected inputs and review publication artifacts from the saved inventory."""

import argparse
from collections import defaultdict
import csv
import hashlib
import os
from pathlib import Path
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor


ROOT = Path(__file__).resolve().parents[2]
BASE = "reproduced/physical_evaluation/"
RELEASE = BASE + "publication_release/"
AUDIT = ROOT / "reproduced/validation/publication_promotion"
OUT = ROOT / "reproduced/validation/repository_cleanup"
MANIFEST = OUT / "protected_artifacts_manifest.csv"
SCOPE = (
    "publication_redesign", "publication_polish", "publication_integration_review",
    "publication_typography", "typography_final", "layout_final",
    "publication_release", "candidate_characterization", "generator_benchmark",
)
SCIENCE = {".cif", ".mcif", ".csv", ".tsv", ".json", ".jsonl", ".npz", ".npy",
           ".sqlite", ".sqlite3", ".db", ".parquet", ".gz", ".zip", ".pt", ".pth", ".tar",
           ".yaml", ".yml", ".md", ".txt"}


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8")


def path_set(*args):
    return set(filter(None, git("ls-files", "-z", *args).split("\0")))


def environment(path):
    return any(part.startswith((".venv", ".uv-cache", ".python-runtime")) or
               "runtime" in part or part in {"site-packages", "mvpipeline_env", "__pycache__", ".pytest_cache"}
               for part in path.split("/"))


def protected(row, pinned):
    path = row["path"]
    suffix = Path(path).suffix.lower()
    if path in pinned or path.startswith("paper/figures/"):
        return "approved figures and pinned sources"
    if environment(path) and "pretrained" not in path:
        return None
    if suffix in SCIENCE and path.startswith(("datasets/", "adaptation_data/", "archive/", "tables/", "samples/")):
        return "structural inputs, adaptation data or scientific tables"
    if suffix in {".cif", ".mcif"} and path.startswith(("filter/", "reproduced/")):
        return "CIF inputs and archived structures"
    if path.startswith(BASE) and suffix in SCIENCE:
        return "predictions, references, checkpoints, tables or scientific audits"
    if path.startswith(("filter/paper/", "reproduced/fig04_mp_only", "docs/")) and suffix in SCIENCE:
        return "protocols, archived scores and reproduction records"
    return None


def fingerprint(name):
    path = ROOT / name
    try:
        with path.open("rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            return size, hashlib.file_digest(stream, "sha256").hexdigest()
    except FileNotFoundError:
        return None, "missing"


def manifest_before(inventory):
    layout = ROOT / RELEASE / "generator_benchmark/layout_final"
    pinned = {r["path"].replace("\\", "/") for r in records(layout / "input_integrity.csv")}
    pinned.update(path_set("--cached", "--", "paper/figures", "tables", "datasets", "adaptation_data", "samples", "archive"))
    paths = {r["path"]: label for r in inventory if (label := protected(r, pinned))}
    for path in pinned:
        paths.setdefault(path, "pinned source")
    for path in (ROOT / "paper/figures").rglob("*.pdf"):
        paths.setdefault(path.relative_to(ROOT).as_posix(), "canonical or historical PDF")
    names = sorted(paths)
    with ThreadPoolExecutor(max_workers=8) as pool:
        table = [
            dict(path=name, category=paths[name], size_bytes=size, before_sha256=sha, after_sha256="", status="")
            for name, (size, sha) in zip(names, pool.map(fingerprint, names), strict=True)
        ]
    assert all(r["before_sha256"] != "missing" for r in table), [
        r["path"] for r in table if r["before_sha256"] == "missing"
    ]
    write_rows(MANIFEST, table)
    print(f"Protected input baseline: {len(table):,} files.", flush=True)


def manifest_after():
    table = list(records(MANIFEST))
    with ThreadPoolExecutor(max_workers=8) as pool:
        for row, (size, sha) in zip(table, pool.map(fingerprint, (r["path"] for r in table)), strict=True):
            row["after_sha256"] = sha
            row["status"] = "unchanged" if (int(row["size_bytes"]), row["before_sha256"]) == (size, sha) else "changed"
    write_rows(MANIFEST, table)
    assert all(r["status"] == "unchanged" for r in table)
    print(f"Verified {len(table):,} protected files after cleanup.", flush=True)


def dependency_index():
    refs = defaultdict(lambda: defaultdict(set))
    tokens = re.compile(r"[\w./\\-]+\.(?:py|pdf|png|svg|csv|tsv|npz|json|md)\b", re.I)
    paths = path_set("--cached") | path_set("--others", "--exclude-standard")
    for path in sorted(paths):
        if not path.endswith((".py", ".md", ".yml", ".yaml", ".ps1", ".toml")):
            continue
        text = (ROOT / path).read_text(encoding="utf-8", errors="replace")
        kind = "tests" if path.startswith("tests/") else "docs" if path.endswith(".md") else "code"
        for token in tokens.findall(text):
            refs[Path(token.replace("\\", "/")).name.lower()][kind].add(path)
    return refs


def review(inventory):
    index = dependency_index()
    tracked = path_set("--cached")
    historical = {part.strip() for part in git("log", "--all", "--format=", "--name-only", "-z").split("\0")
                  if part.strip()}
    aliases = {}
    approved = set()
    for row in records(ROOT / "paper/figures/promotion_history.csv"):
        pdf = row["canonical_path"]
        approved.add(pdf)
        if row["approved_preview"]:
            aliases[row["figure"]] = pdf
            aliases[Path(pdf).stem] = pdf
            approved.add(row["approved_preview"])
    key_map = {
        "figure5_final": "figure5", "manuscript_figure3_magnetic_domain_v2_preview": "figure3",
        "fig06_diversity_adaptation_release": "figure6",
        "hull_evaluator_polished": "supp_evaluator_near_hull",
        "hull_evaluator_polished_full_range": "supp_evaluator_full_range",
        "magnetization_supplement": "supp_magnetization",
        "signed_full_range_100meV": "supp_figure5_full_range",
        "strict_screening_full_range": "supp_strict_screening",
        "strict_screening_zoom": "supp_strict_screening_zoom",
    }
    for alias, key in key_map.items():
        aliases[alias] = aliases[key]
    same = defaultdict(list)
    relevant = []
    for row in inventory:
        path = row["path"]
        if row["duplicate_group_sha256"] and (path.startswith(BASE) or path in approved):
            same[row["duplicate_group_sha256"]].append(path)
        if path.startswith(BASE) and any(part in SCOPE for part in path.split("/")) and not environment(path):
            relevant.append(row)
    decisions, candidates = [], []
    for row in relevant:
        name = row["path"]
        p = Path(name)
        ext = p.suffix.lower()
        if ext not in SCIENCE | {".pdf", ".png", ".svg", ".xml", ".log"}:
            continue
        refs = index[p.name.lower()]
        refs_raw = {kind: sorted(paths) for kind, paths in refs.items()}
        if {"typography_final", "layout_final"} & set(p.parts):
            refs_raw.setdefault("code", []).append("scripts/analysis/build_final_figure_layout.py (directory inputs)")
        if "publication_typography" in p.parts:
            refs_raw.setdefault("code", []).append("scripts/analysis/build_generator_publication_typography.py (directory inputs)")
        if "source_tables" in p.parts:
            refs_raw.setdefault("code", []).append("Frozen release or reproduction tables")
        exact = [path for path in same[row["duplicate_group_sha256"]] if path != name]
        final = aliases.get(p.stem, "")
        current = ("layout_final" in p.parts or "source_tables" in p.parts or name in approved or
                   name.startswith(RELEASE) and ext in SCIENCE and
                   any(part in p.parts for part in ("publication_release", "generator_benchmark")))
        visual = ext in {".pdf", ".png", ".svg"}
        can_regenerate = "from frozen inputs or PDF rasterization" if visual and final else "verify case by case"
        action = "KEEP"
        risk = "high"
        if visual and not current and not any(refs_raw.values()):
            if exact:
                action, risk = "consider_archive_exact_copy", "medium"
            elif final or "contact_sheet" in p.stem:
                action, risk = "consider_archive_historical_preview", "medium"
        record = dict(path=name, size_bytes=row["size_bytes"], git_status=row["git_status"],
                      approved_final=final, exact_duplicate=" | ".join(sorted(exact)[:3]),
                      script_references=" | ".join(refs_raw.get("code", [])),
                      test_references=" | ".join(refs_raw.get("tests", [])),
                      documentation_references=" | ".join(refs_raw.get("docs", [])),
                      unique_science="retain or confirm lineage" if not visual else "presentation or visual evidence",
                      reproducibility=can_regenerate, in_git_history=name in tracked or name in historical,
                      recommended_action=action, deletion_risk=risk)
        decisions.append(record)
        if action != "KEEP" and (ROOT / name).is_file() and (ROOT / name).stat().st_size == int(row["size_bytes"]):
            peer = final if final in exact else next((path for path in exact if
                path in approved or "layout_final" in path or path in tracked), "")
            if not peer and action == "consider_archive_exact_copy":
                continue
            _, sha = fingerprint(name)
            if sha == "missing" or (peer and sha != fingerprint(peer)[1]):
                continue
            candidates.append(dict(record, verification=(
                "current SHA-256 matches retained copy" if peer else "historical presentation only, author review"
            ), current_sha256=sha))
    write_rows(OUT / "publication_artifact_review.csv", decisions)
    candidates.sort(key=lambda r: (r["recommended_action"], -int(r["size_bytes"]), r["path"]))
    write_rows(OUT / "remaining_cleanup_candidates.csv", candidates[:30])
    scripts = [r for r in inventory if r["path"].startswith("scripts/") and r["path"].endswith(".py")
               and r["classification"] == "REVIEW_REQUIRED"]
    script_rows = []
    for row in scripts:
        path = row["path"]
        stem = Path(path).stem
        refs = index[Path(path).name.lower()]
        history = git("log", "-4", "--format=%h %s", "--", path).strip().replace("\n", " | ")
        imports = git("grep", "-l", "-E", rf"(from|import) .*\b{re.escape(stem)}\b", "--",
                      "*.py") if subprocess.run(["git", "grep", "-q", "-E",
                         rf"(from|import) .*\b{re.escape(stem)}\b", "--", "*.py"], cwd=ROOT).returncode == 0 else ""
        script_rows.append(dict(path=path, code_cli=" | ".join(sorted(refs["code"] - {path})),
                                imports=imports.strip().replace("\n", " | "),
                                tests=" | ".join(sorted(refs["tests"])),
                                docs=" | ".join(sorted(refs["docs"])),
                                history=history, decision="KEEP pending proof of replacement or no historical role"))
    write_rows(OUT / "duplicate_script_review.csv", script_rows)
    environments = defaultdict(lambda: [0, 0])
    for row in inventory:
        parts = row["path"].split("/")
        for i, part in enumerate(parts[:-1]):
            if part.startswith((".venv", ".uv-cache", ".python-runtime")) or part in {
                "mvpipeline_env", "chgnet_runtime", "chgnet_runtime312", "bulk_runtime",
            }:
                aggregate = environments["/".join(parts[:i + 1])]
                aggregate[0] += 1
                aggregate[1] += int(row["size_bytes"])
                break
    write_rows(OUT / "environment_review.csv", [
        dict(path=path, inventory_files=count, inventory_bytes=size,
             purpose="Figure 4 archive or SMACT comparison" if "fig04" in path else
             "package cache" if path.endswith(".uv-cache") else "local execution or offline reproduction",
             offline_restore_verified=False, action="KEEP")
        for path, (count, size) in sorted(environments.items())
    ])
    print(f"Reviewed {len(decisions)} publication outputs, chose {min(len(candidates), 30)} review candidates, checked {len(scripts)} scripts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("before", "after", "review"))
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if args.step == "after":
        manifest_after()
    else:
        inventory = list(records(AUDIT / "repository_cleanup_inventory.csv"))
        if args.step == "before":
            manifest_before(inventory)
        else:
            review(inventory)
