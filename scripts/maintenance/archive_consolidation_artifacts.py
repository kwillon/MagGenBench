"""Archive explicit pytest outputs and prior preview candidates without deleting originals."""

import argparse
import csv
import io
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile

from mvpipeline.enrichment.standardized import sha256_file


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reproduced/validation/architectural_consolidation"
PREVIOUS = ROOT / "reproduced/validation/repository_cleanup"
TEMP_ROOTS = {
    "figure2_final_commit_test_tmp", "figure2_refinement_final_test_tmp",
    "figure2_refinement_test_tmp", "figure2_test_tmp", "figure2_test_tmp_final",
    "figure3_ft_final_test_tmp", "figure3_ft_full_test_tmp", "figure3_ft_test_tmp",
    "figure3_test_tmp", "figure3_test_tmp_final", "figures35_pytest_2",
    "figures35_pytest_3", "figures35_pytest_4", "figures35_pytest_5",
    "figures35_pytest_6", "figures35_pytest_7", "figures35_restore_tests",
    "figures35_restore_tests_final",
}
TEST_TYPES = {".csv", ".json", ".txt", ".pdf", ".png", ".svg", ".md"}


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def is_link(path):
    status = path.lstat()
    return path.is_symlink() or bool(getattr(status, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def ignored(paths):
    request = b"".join(name.encode("utf-8") + b"\0" for name in paths)
    result = subprocess.run(["git", "check-ignore", "--stdin", "-z"], input=request, capture_output=True, cwd=ROOT)
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.decode(errors="replace"))
    return {match.decode("utf-8") for match in result.stdout.split(b"\0") if match}


def candidates():
    protected = {row["path"] for row in records(PREVIOUS / "protected_artifacts_manifest.csv")}
    cases = {name[:30] for path in (ROOT / "tests").glob("test_*.py")
             for name in re.findall(r"^\s*def (test_\w+)\(", path.read_text(encoding="utf-8"), flags=re.M)}
    selected = {}
    for dirname in sorted(TEMP_ROOTS):
        temp = ROOT / "reproduced" / dirname
        if not temp.is_dir() or is_link(temp):
            continue
        for case in temp.iterdir():
            if not case.is_dir() or is_link(case) or re.sub(r"\d+$", "", case.name) not in cases:
                continue
            for path in case.iterdir():
                if path.is_file() and not is_link(path) and path.suffix in TEST_TYPES:
                    name = path.relative_to(ROOT).as_posix()
                    if name not in protected:
                        selected[name] = ("verified pytest fixture or renderer output", "remove_temp_after_verification")
    for row in records(PREVIOUS / "remaining_cleanup_candidates.csv"):
        path = ROOT / row["path"]
        if path.is_file() and not is_link(path) and path.suffix in {".png", ".svg"}:
            if sha256_file(path) != row["current_sha256"]:
                raise RuntimeError(f"Historical preview changed: {path}")
            selected[row["path"]] = ("earlier presentation version", "keep_original_pending_author")
    approved_ignore = ignored(selected)
    return [
        dict(path=name, purpose=purpose, action=action, size_bytes=(ROOT / name).stat().st_size,
             sha256=sha256_file(ROOT / name))
        for name, (purpose, action) in sorted(selected.items()) if name in approved_ignore
    ]


def archive(path):
    if path.resolve().is_relative_to(ROOT) or path.exists():
        raise ValueError("Use a new archive outside the checkout")
    rows = candidates()
    if not rows or not any(row["action"] == "remove_temp_after_verification" for row in rows):
        raise ValueError("No matching synthetic test outputs")
    manifest = io.StringIO(newline="")
    writer = csv.DictWriter(manifest, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
        for row in rows:
            bundle.write(ROOT / row["path"], row["path"])
        bundle.writestr("ARCHIVE_MANIFEST.csv", manifest.getvalue())
    with zipfile.ZipFile(path) as bundle, tempfile.TemporaryDirectory(prefix="maggenbench-restore-check-") as directory:
        assert bundle.testzip() is None
        assert set(bundle.namelist()) == {"ARCHIVE_MANIFEST.csv", *(row["path"] for row in rows)}
        for row in rows:
            restored = Path(directory) / row["path"]
            restored.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(row["path"]) as source, restored.open("wb") as target:
                shutil.copyfileobj(source, target)
            assert sha256_file(restored) == row["sha256"]
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "external_archive_manifest.csv").write_text(manifest.getvalue(), encoding="utf-8", newline="")
    checksum = sha256_file(path)
    (OUT / "external_archive_location.txt").write_text(f"{checksum}  {path.resolve()}\n", encoding="utf-8")
    print(f"Restored and verified {len(rows)} files from {path}. Archive SHA-256 {checksum}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    archive(parser.parse_args().archive)
