"""Inventory cleanup candidates without moving or deleting repository files."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reproduced/validation/publication_promotion"
TABLE = OUT / "repository_cleanup_inventory.csv"
REPORT = OUT / "repository_cleanup_plan.md"
CHUNK = 65536
LARGE = 100 * 1024**2
ENVIRONMENTS = {".venv", ".python-runtime", ".uv-cache", "mvpipeline_env"}
QA_TYPES = {".csv", ".json", ".txt", ".xml", ".md", ".log", ".npz"}
REFERENCE_TYPES = {".md", ".py", ".yml", ".yaml", ".toml", ".ps1", ".sh"}
CANONICAL = "paper/"
RELEASE = "reproduced/physical_evaluation/publication_release/"
LATEST = RELEASE + "generator_benchmark/layout_final/"


def git_paths(*args):
    output = subprocess.check_output(["git", "ls-files", "-z", *args], cwd=ROOT)
    return {entry.decode("utf-8", errors="replace") for entry in output.split(b"\0") if entry}


def walk(errors):
    entries = {}
    def on_error(error):
        errors.append((os.path.relpath(error.filename, ROOT), str(error)))
    for folder, dirs, names in os.walk(ROOT, onerror=on_error):
        base = Path(folder)
        if base == ROOT and ".git" in dirs:
            dirs.remove(".git")
        for directory in dirs[:]:
            path = base / directory
            try:
                status = path.lstat()
            except OSError as error:
                on_error(error)
                dirs.remove(directory)
                continue
            if getattr(status, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                dirs.remove(directory)
                errors.append((path.relative_to(ROOT).as_posix(), "directory reparse point skipped"))
        for name in names:
            path = base / name
            if base == OUT:
                continue
            try:
                status = path.lstat()
                if stat.S_ISREG(status.st_mode) and not path.is_symlink():
                    entries[path.relative_to(ROOT).as_posix()] = status.st_size
            except OSError as error:
                on_error(error)
    return entries


def git_case(path, tracked, untracked):
    if path.lower() in tracked:
        return "tracked"
    return "untracked" if path.lower() in untracked else "ignored"


def duplicate_groups(entries, errors):
    sizes = defaultdict(list)
    for path, size in entries.items():
        sizes[size].append(path)
    duplicates = {}
    for size, names in sizes.items():
        if len(names) < 2:
            continue
        samples = defaultdict(list)
        for name in names:
            try:
                with (ROOT / name).open("rb") as stream:
                    first = stream.read(CHUNK)
                    if size > 2 * CHUNK:
                        stream.seek(-CHUNK, os.SEEK_END)
                        first += stream.read(CHUNK)
                    else:
                        first += stream.read(CHUNK)
                samples[hashlib.sha256(first).digest()].append(name)
            except OSError as error:
                errors.append((name, str(error)))
        for sample, matches in samples.items():
            if len(matches) < 2:
                continue
            if size <= 2 * CHUNK:
                duplicates[sample.hex()] = matches
                continue
            hashes = defaultdict(list)
            for name in matches:
                try:
                    with (ROOT / name).open("rb") as stream:
                        hashes[hashlib.file_digest(stream, "sha256").hexdigest()].append(name)
                except OSError as error:
                    errors.append((name, str(error)))
            duplicates.update((sha, group) for sha, group in hashes.items() if len(group) > 1)
    return duplicates


def references(entries, tracked):
    references = defaultdict(set)
    tokens = re.compile(r"[\w.\-/\\]+\.(?:py|pdf|png|csv|tsv|npz|json|yaml|yml|md)\b", re.I)
    for name in sorted(entries):
        if (name.lower() not in tracked or Path(name).suffix not in REFERENCE_TYPES
                or entries[name] > 4 * 1024**2):
            continue
        try:
            for token in tokens.findall((ROOT / name).read_text(encoding="utf-8", errors="replace")):
                references[Path(token.replace("\\", "/")).name.lower()].add(name)
        except OSError:
            continue
    return references


def classify(path, status, size, duplicate, refs):
    p = Path(path)
    parts = p.parts
    lower = path.lower()
    name = p.name.lower()
    suffix = p.suffix.lower()
    importance = "Operational"
    if (path.startswith((CANONICAL, LATEST, "tables/", "datasets/", "adaptation_data/", "archive/"))
            or suffix in {".cif", ".mcif", ".res", ".vasp"}
            or (path.startswith("reproduced/physical_evaluation/") and
                (suffix in {".parquet", ".sqlite", ".sqlite3", ".db"} or "hull" in name))
            or any(word in lower for word in ("snapshot", "checkpoint", "chgnet", "dxmag", "/source_tables/",
                                              "master", "manifest", "audit", "provenance"))):
        return "KEEP", "Scientific or publication record", "Preserve with its provenance", "High"
    if status == "ignored" and (parts[0] == ".pytest_cache" or
            ("__pycache__" in parts and parts[0] not in ENVIRONMENTS)):
        return "SAFE_TO_REMOVE", "None", "Regenerable Python or pytest cache", "Low"
    if parts[0] in ENVIRONMENTS:
        if parts[0] == ".uv-cache" or size >= LARGE:
            return "REVIEW_REQUIRED", importance, "Verify reinstall and offline requirements first", "Medium"
        return "KEEP", importance, "Installed runtime or dependency", "Medium"
    if parts[0] == "scripts" and suffix == ".py" and not refs:
        return "REVIEW_REQUIRED", "Possible historical entry point", "Confirm CLI and dynamic dependencies", "High"
    if status == "tracked" or refs:
        return "KEEP", "Repository or reproduction dependency", "Keep referenced or tracked artifact", "High"
    if suffix in {".pdf", ".png", ".svg"} and ("preview" in lower or "contact_sheet" in lower):
        return "ARCHIVE", "Visual history", "Retain latest and provenance before considering consolidation", "Medium"
    if duplicate:
        return "REVIEW_REQUIRED", "Depends on readers of this path", "Review byte-identical copies and path dependencies", "Medium"
    if suffix == ".py":
        return "REVIEW_REQUIRED", "Possible historical entry point", "Confirm dynamic imports, CLI and human workflows", "High"
    if suffix in QA_TYPES and lower.startswith(("reproduced/", "runs/")):
        return "ARCHIVE", "Diagnostic or reproduction evidence", "Archive only after dependency review", "Medium"
    if any(part.lower().startswith(("tmp", "pytest")) for part in parts) or suffix in {".tmp", ".bak"}:
        return "REVIEW_REQUIRED", importance, "Confirm process ownership and completed runs", "Medium"
    return "REVIEW_REQUIRED", importance, "Review purpose and dependencies", "Medium"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-scan", action="store_true", help="Reclassify the saved inventory without rehashing")
    args = parser.parse_args()
    errors = []
    tracked = {p.lower() for p in git_paths("--cached")}
    untracked = {p.lower() for p in git_paths("--others", "--exclude-standard")}
    if args.reuse_scan:
        entries = {}
        groups = defaultdict(list)
        with TABLE.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                path = row["path"]
                entries[path] = int(row["size_bytes"])
                if row["duplicate_group_sha256"]:
                    groups[row["duplicate_group_sha256"]].append(path)
        with (OUT / "repository_cleanup_scan_exclusions.csv").open(encoding="utf-8", newline="") as stream:
            errors.extend((r["path"], r["reason"]) for r in csv.DictReader(stream) if r["path"] != ".git")
    else:
        entries = walk(errors)
        print(f"Found {len(entries):,} paths. Comparing exact duplicates.", flush=True)
        groups = duplicate_groups(entries, errors)
    group_for = {path: sha for sha, names in groups.items() for path in names}
    print(f"Confirmed {len(groups):,} exact groups. Indexing repository references.", flush=True)
    refs = references(entries, tracked | untracked)
    counts, totals, categories = Counter(), Counter(), Counter()
    duplicate_upper_bound = 0
    duplicate_formats = Counter()
    large_files = []
    review_scripts = []
    for names in groups.values():
        duplicate_upper_bound += entries[names[0]] * (len(names) - 1)
        duplicate_formats.update(Path(name).suffix.lower() for name in names)
    OUT.mkdir(exist_ok=True, parents=True)
    with TABLE.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("path", "size_bytes", "git_status", "duplicate_group_sha256", "dependencies",
                         "scientific_importance", "classification", "recommended_action", "deletion_risk"))
        for path, size in sorted(entries.items()):
            status = git_case(path, tracked, untracked)
            dependencies = refs.get(Path(path).name.lower(), set()) - {path}
            classification, relevance, action, risk = classify(path, status, size, group_for.get(path), dependencies)
            counts[classification] += 1
            totals[classification] += size
            categories[path.split("/", 1)[0]] += size
            if size >= LARGE:
                large_files.append((size, path, classification))
            if classification == "REVIEW_REQUIRED" and path.startswith("scripts/") and path.endswith(".py"):
                review_scripts.append(path)
            detail = " | ".join(sorted(dependencies)[:12])
            if len(dependencies) > 12:
                detail += f" | +{len(dependencies) - 12} basename references"
            if not detail:
                detail = ("Python/pytest regeneration" if classification == "SAFE_TO_REMOVE"
                          else "No basename reference found. Runtime and historical readers may exist.")
            writer.writerow((path, size, status, group_for.get(path, ""), detail, relevance,
                             classification, action, risk))
    with (OUT / "repository_cleanup_scan_exclusions.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("path", "reason"))
        writer.writerow((".git", "Git object store and version history excluded from cleanup inventory"))
        writer.writerows(errors)
    def gib(size):
        return f"{size / 1024**3:,.3f} GiB"
    summary = "\n".join(f"| {key} | {counts[key]:,} | {totals[key]:,} | {gib(totals[key])} |"
                          for key in ("KEEP", "ARCHIVE", "SAFE_TO_REMOVE", "REVIEW_REQUIRED"))
    largest = "\n".join(f"| `{path}` | {gib(size)} |"
                          for path, size in categories.most_common(10))
    large = "\n".join(f"| `{path}` | {gib(size)} | {category} |"
                        for size, path, category in sorted(large_files, reverse=True)[:12])
    formats = ", ".join(f"{duplicate_formats[ext]:,} {ext[1:].upper()}"
                        for ext in (".pdf", ".png", ".csv", ".cif"))
    REPORT.write_text(f"""# Read-only repository cleanup inventory

The scan inventoried {len(entries):,} files. It found {len(groups):,} exact SHA-256 groups
with {len(group_for):,} members. Group IDs are full digests. Files with the same size
are compared using sampled bytes first and full SHA-256 for matching candidates.
The inventory includes publication PDF and PNG copies, old previews and contact sheets,
diagnostics, source tables, scripts, large files and caches.
Duplicate member formats include {formats}.

| Classification | Files | Bytes | Size |
|---|---:|---:|---:|
{summary}

**Potential low-risk recovery is {totals["SAFE_TO_REMOVE"]:,} bytes ({gib(totals["SAFE_TO_REMOVE"])}).**
This is the logical size of ignored regenerable Python bytecode and pytest cache files.
The theoretical duplicate excess is {duplicate_upper_bound:,} bytes
({gib(duplicate_upper_bound)}). It includes canonical PDFs, source data, environment files,
and paths used for reproduction. It is an upper bound and overlaps the category totals.
Hard links, NTFS compression and disk allocation can change actual space recovery.

| Largest top-level areas | Logical size |
|---|---:|
{largest}

| Largest individual files, over 100 MiB | Logical size | Classification |
|---|---:|---|
{large}

There are {len(review_scripts):,} standalone scripts under `scripts/` flagged for
review based on local references. Filter the inventory by path and REVIEW_REQUIRED.

1. Retain canonical figures, the approved layout package, source CIFs, physical master
   tables, reference snapshots, CHGNet and DXMag artifacts, hull checkpoints,
   reproduction protocols and scientific audits.
2. With separate approval, remove only regenerable cache rows classified SAFE_TO_REMOVE
   after confirming no tasks are running.
3. Before archiving previews, contact sheets or diagnostics, retain the final approval
   inputs and all artifacts required to trace published numbers and figures.
4. For duplicate CSV/PDF/PNG and possible unused scripts, verify every consuming path,
   import, CLI, external manuscript reference and recreation procedure before consolidation.
   Static basename references in the CSV are dependency leads. A missing static match
   does not establish that a path is unused.
5. Review environments and package caches separately, with an offline restoration check.

The audit performed no deletions or moves. The Git object store, the live audit
folder, and directory reparse points are excluded. There were
{len(errors):,} access errors or skipped reparse points. See
[scan exclusions](repository_cleanup_scan_exclusions.csv).
File rows and byte counts are in [the inventory](repository_cleanup_inventory.csv).
""", encoding="utf-8")
    print(f"Inventoried {len(entries):,} files. Exact duplicate groups: {len(groups):,}. Low-risk bytes: {totals['SAFE_TO_REMOVE']:,}.")


if __name__ == "__main__":
    main()
