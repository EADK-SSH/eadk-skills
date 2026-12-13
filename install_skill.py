#!/usr/bin/env python3
"""Install EADK Agent Skills without npx or Node.js.

The installer is stdlib-only. It can copy from a local checkout or download
the GitHub archive, then place the selected skill(s) into an Agent skills
directory (default: ~/.agents/skills).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

REPO = "EADK-SSH/eadk-skills"
DEFAULT_REF = "main"
DEFAULT_DEST = Path.home() / ".agents" / "skills"
ARCHIVE_TMPL = "https://github.com/{repo}/archive/refs/heads/{ref}.zip"


def fail(message: str) -> RuntimeError:
    return RuntimeError(message)


def mirror_url(url: str) -> str:
    base = os.environ.get("EADK_SKILLS_MIRROR", "").strip().rstrip("/")
    return f"{base}/{url}" if base else url


def download(url: str, dest: Path) -> str:
    """Download with official URL first, optional explicit mirror fallback."""
    candidates = [url]
    mirror = mirror_url(url)
    if mirror != url:
        candidates.append(mirror)
    last_error = None
    for candidate in candidates:
        try:
            req = urllib.request.Request(
                candidate,
                headers={"User-Agent": "eadk-skills-installer/1.0"},
            )
            with urllib.request.urlopen(req, timeout=60) as response, dest.open("wb") as out:
                shutil.copyfileobj(response, out)
            return candidate
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise fail(f"download failed: {url}: {last_error}")


def source_archive(source: str, ref: str, work: Path) -> Path:
    url = source.strip()
    if url.endswith(".git"):
        url = url[:-4]
    if url.startswith(("http://", "https://")):
        if not url.lower().endswith(".zip"):
            url = url.rstrip("/") + f"/archive/refs/heads/{ref}.zip"
        archive = work / "eadk-skills.zip"
        used = download(url, archive)
        print(f"[source] {used}", file=sys.stderr)
        return archive
    path = Path(url).expanduser()
    if not path.exists():
        raise fail(f"source does not exist: {path}")
    return path


def safe_zip_member(name: str) -> bool:
    path = PurePosixPath(name.replace("\\", "/"))
    return bool(path.parts) and not path.is_absolute() and ".." not in path.parts


def extract_zip(archive: Path, work: Path) -> Path:
    extract_root = work / "archive"
    extract_root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        for info in bundle.infolist():
            if not safe_zip_member(info.filename):
                raise fail(f"unsafe archive member: {info.filename}")
        bundle.extractall(extract_root)
    return find_repo_root(extract_root)


def find_repo_root(path: Path) -> Path:
    path = path.expanduser().resolve()
    if (path / "skills").is_dir():
        return path
    candidates = [child for child in path.iterdir() if child.is_dir() and (child / "skills").is_dir()]
    if len(candidates) == 1:
        return candidates[0]
    raise fail(f"cannot find a skills/ directory under: {path}")


def resolve_root(source: str | None, ref: str, work: Path) -> tuple[Path, str]:
    if source:
        raw = source_archive(source, ref, work)
        if raw.is_dir():
            return find_repo_root(raw), str(raw)
        if raw.suffix.lower() == ".zip":
            return extract_zip(raw, work), str(raw)
        raise fail(f"unsupported source (need a directory or .zip): {raw}")

    local_root = Path(__file__).resolve().parent
    if (local_root / "skills").is_dir():
        return local_root, "local checkout"

    url = ARCHIVE_TMPL.format(repo=REPO, ref=ref)
    archive = work / "eadk-skills.zip"
    used = download(url, archive)
    print(f"[source] {used}", file=sys.stderr)
    return extract_zip(archive, work), used


def skill_names(root: Path) -> list[str]:
    skills_dir = root / "skills"
    return sorted(
        child.name
        for child in skills_dir.iterdir()
        if child.is_dir() and (child / "SKILL.md").is_file()
    )


def description_for(skill_dir: Path) -> str:
    try:
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        end = next((index for index in range(1, len(lines)) if lines[index].strip() == "---"), None)
        if end is not None:
            for line in lines[1:end]:
                if line.strip().lower().startswith("description:"):
                    return line.split(":", 1)[1].strip()[:300]
            start = end + 1
    for line in lines[start:]:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and not stripped.startswith("---"):
            return stripped[:300]
    return ""


def install_one(source: Path, name: str, dest_root: Path, force: bool) -> tuple[str, Path | None, str | None]:
    source_dir = source / "skills" / name
    if not source_dir.is_dir() or not (source_dir / "SKILL.md").is_file():
        return "error", None, f"skill not found: {name}"
    target = dest_root / name
    if target.exists() and not force:
        return "skipped", target, "target already exists; use --force to replace"
    dest_root.mkdir(parents=True, exist_ok=True)
    temp = dest_root / f".{name}.tmp-{os.getpid()}"
    if temp.exists():
        shutil.rmtree(temp, ignore_errors=True)
    try:
        shutil.copytree(source_dir, temp)
        if target.exists():
            if target.is_symlink():
                target.unlink()
            else:
                shutil.rmtree(target)
        temp.replace(target)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return "installed", target, None


def parse_skills(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        for item in value.split(","):
            item = item.strip()
            if item and item not in result:
                result.append(item)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install EADK Agent Skills without npx")
    parser.add_argument("--skill", action="append", default=[], help="skill name; repeat or comma-separate")
    parser.add_argument("--all", action="store_true", help="install every skill in the repository")
    parser.add_argument("--list", action="store_true", help="list available skills and exit")
    parser.add_argument("--dest", help="Agent skills directory (default: ~/.agents/skills)")
    parser.add_argument("--scope", choices=("user", "project"), default="user")
    parser.add_argument("--project-dir", help="project root for --scope project")
    parser.add_argument("--source", help="local repo directory, .zip archive, or GitHub URL")
    parser.add_argument("--ref", default=DEFAULT_REF, help="GitHub branch/tag archive ref (default: main)")
    parser.add_argument("--force", action="store_true", help="replace an existing skill directory")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args(argv)

    work = Path(tempfile.mkdtemp(prefix="eadk-skills-"))
    try:
        root, source_label = resolve_root(args.source, args.ref, work)
        names = skill_names(root)
        if args.list:
            payload = {
                "ok": True,
                "source": source_label,
                "skills": [{"name": name, "description": description_for(root / "skills" / name)} for name in names],
            }
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"Source: {source_label}")
                for item in payload["skills"]:
                    print(f"- {item['name']}: {item['description']}")
            return 0

        requested = names if args.all else parse_skills(args.skill)
        if not requested:
            raise fail("select at least one skill with --skill or use --all")
        unknown = [name for name in requested if name not in names]
        if unknown:
            raise fail("unknown skill(s): " + ", ".join(unknown) + "; available: " + ", ".join(names))

        if args.dest:
            dest_root = Path(args.dest).expanduser()
        elif args.scope == "project":
            project = Path(args.project_dir).expanduser() if args.project_dir else Path.cwd()
            dest_root = project / ".agents" / "skills"
        else:
            dest_root = DEFAULT_DEST

        installed: list[dict[str, str]] = []
        skipped: list[dict[str, str]] = []
        errors: list[str] = []
        for name in requested:
            status, path, message = install_one(root, name, dest_root, args.force)
            if status == "installed" and path is not None:
                installed.append({"name": name, "path": str(path)})
            elif status == "skipped" and path is not None:
                skipped.append({"name": name, "path": str(path), "reason": message or "exists"})
            else:
                errors.append(message or f"failed to install {name}")

        payload = {
            "ok": not errors,
            "source": source_label,
            "dest": str(dest_root),
            "installed": installed,
            "skipped": skipped,
            "errors": errors,
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"Source: {source_label}")
            print(f"Destination: {dest_root}")
            for item in installed:
                print(f"installed: {item['name']} -> {item['path']}")
            for item in skipped:
                print(f"skipped: {item['name']} ({item['reason']})")
            for error in errors:
                print(f"error: {error}", file=sys.stderr)
        return 0 if not errors else 1
    except Exception as exc:  # noqa: BLE001
        payload = {"ok": False, "error": str(exc)}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
