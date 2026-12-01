"""Resolve historical provenance paths after the publication-directory cleanup."""
import json
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def resolve_artifact_path(path: str | Path) -> Path:
    value = str(path).replace('\\', '/')
    mapping_path = REPOSITORY_ROOT / 'tables/figure_sources/path_relocations.json'
    mapping = json.loads(mapping_path.read_text(encoding='utf-8'))
    return resolve_reproduced_path(mapping.get(value, value))


def resolve_reproduced_path(path: str | Path) -> Path:
    """Translate legacy local result locations without changing frozen manifests."""
    relative = Path(str(path).replace("\\", "/"))
    if relative.is_absolute():
        try:
            relative = relative.relative_to(REPOSITORY_ROOT)
        except ValueError:
            return relative
    parts = relative.parts
    if len(parts) >= 2 and parts[0] == "reproduced":
        aliases = json.loads((REPOSITORY_ROOT / "config/reproduced_locations.json").read_text(encoding="utf-8"))
        if parts[1] in aliases:
            relative = Path("reproduced", aliases[parts[1]], *parts[2:])
    return REPOSITORY_ROOT / relative
