#!/usr/bin/env python3
"""Install and verify approved Agent Skills from this checkout. Python standard library."""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
MARK = ".skillhub-install.json"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
# Values are project and user discovery directories, relative to their respective roots.
AGENTS = {
    "codex": (".agents/skills", ".agents/skills"),
    "antigravity": (".agents/skills", ".gemini/config/skills"),
    "gemini-cli": (".agents/skills", ".agents/skills"),
    "claude-code": (".claude/skills", ".claude/skills"),
}


def check_name(name):
    if not NAME.fullmatch(name):
        raise ValueError(f"Invalid skill ID: {name}")


def digest(folder):
    fingerprint = hashlib.sha256()
    for file in sorted(folder.rglob("*"), key=lambda p: p.relative_to(folder).as_posix()):
        relative = file.relative_to(folder)
        if file.is_symlink():
            raise ValueError(f"Symlink in skill: {file}")
        if not file.is_file() or relative.as_posix() == MARK:
            continue
        if "__pycache__" in relative.parts and file.suffix in (".pyc", ".pyo"):
            continue
        path = relative.as_posix().encode("utf-8")
        data = file.read_bytes()
        fingerprint.update(len(path).to_bytes(8, "big") + path + len(data).to_bytes(8, "big"))
        fingerprint.update(data)
    return fingerprint.hexdigest()


def check_skill(source, name):
    check_name(name)
    entry = source / "SKILL.md"
    if source.is_symlink() or not entry.is_file():
        raise ValueError(f"Missing skill: {entry}")
    header = re.match(r"^---[ \t]*\n(.*?)\n---(?:\n|$)", entry.read_text(encoding="utf-8-sig"), re.S)
    valid_name = rf"""^name:[ \t]*["']?{re.escape(name)}["']?[ \t]*$"""
    if not header or not re.search(valid_name, header[1], re.M) or not re.search(r"^description:[ \t]*\S", header[1], re.M):
        raise ValueError(f"Invalid skill name or description: {entry}")
    return digest(source)


def current_action(target, name, item):
    if target.is_symlink():
        raise ValueError(f"Symlink target: {target}")
    if not target.exists():
        return "install"
    marker = target / MARK
    if not marker.is_file() or marker.is_symlink():
        raise ValueError(f"Unmanaged skill exists; move it aside before installing: {target}")
    old = json.loads(marker.read_text(encoding="utf-8"))
    if not isinstance(old, dict) or old.get("id") != name or digest(target) != old.get("sha256"):
        raise ValueError(f"Local changes detected: {target}")
    aliases = item.get("repository_aliases", [])
    if not isinstance(aliases, list) or any(not isinstance(alias, str) or not alias for alias in aliases):
        raise ValueError("Repository aliases must be an explicit list of nonempty names")
    if old.get("repository") != item.get("repository") and old.get("repository") not in aliases:
        raise ValueError(f"Skill is managed by a different repository: {target}")
    # A rename may change owner/name while the GitHub repository ID stays fixed.
    # Legacy receipts have no ID; they still require an explicitly named alias.
    old_id, repository_id = old.get("repository_id"), item.get("repository_id")
    if old_id is not None and repository_id is not None and str(old_id) != str(repository_id):
        raise ValueError(f"Skill is managed by a different repository ID: {target}")
    if old["sha256"] == item["sha256"] and old.get("version") == item["version"]:
        return "unchanged"
    return "update"


def install_plan(root, catalog, names, dest):
    plan = []
    for name in names:
        check_name(name)
        item = dict(catalog["skills"].get(name, {}), repository=catalog.get("repository"),
                    repository_id=catalog.get("repository_id"),
                    repository_aliases=catalog.get("repository_aliases", []))
        if item.get("status") != "approved" or not item.get("version") or not item.get("sha256"):
            raise ValueError(f"{name}: not approved or missing version/digest")
        if catalog.get("scope") != item.get("scope"):
            raise ValueError(f"Skill scope differs from repository: {name}")
        source = root / "skills" / name
        if check_skill(source, name) != item["sha256"]:
            raise ValueError(f"Source SHA-256 mismatch: {name}")
        target = dest / name
        plan.append((name, item, source, target, current_action(target, name, item)))
    return plan


@contextlib.contextmanager
def install_lock(dest):
    if dest.is_symlink() or dest.parent.is_symlink():
        raise ValueError(f"Symlink deployment directory: {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    with (dest.parent / ".skillhub.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            if lock.tell() == 0:
                lock.write(b"\0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        # Closing the file releases the OS lock, also when the process exits.
        yield


def deploy(plan, dest):
    with install_lock(dest), tempfile.TemporaryDirectory(prefix=".skillhub-stage-", dir=dest.parent) as stage:
        stage = Path(stage)
        pending = []
        for name, item, source, target, _ in plan:
            action = current_action(target, name, item)
            if action == "unchanged":
                continue
            staged = stage / name
            shutil.copytree(source, staged)
            if digest(staged) != item["sha256"]:
                raise ValueError(f"Copy verification failed: {name}")
            receipt = {key: item[key] for key in ("version", "sha256", "repository")}
            if item.get("repository_id") is not None:
                receipt["repository_id"] = item["repository_id"]
            (staged / MARK).write_text(json.dumps(dict(receipt, id=name), indent=2), encoding="utf-8")
            pending.append((name, staged, target, action))
        changed = []
        try:
            for name, staged, target, action in pending:
                backup = None
                if action == "update":
                    backup = dest.parent / ".skillhub-backups" / f"{name}-{uuid.uuid4().hex}"
                    backup.parent.mkdir(exist_ok=True)
                    target.rename(backup)
                changed.append((staged, target, backup))
                staged.rename(target)
        except BaseException:
            for staged, target, backup in reversed(changed):
                if not staged.exists() and target.exists():
                    target.rename(staged)
                if backup is not None:
                    backup.rename(target)
            raise
        for _, _, backup in changed:
            if backup is not None:
                print(f"Backup: {backup}")


def selected(catalog, args):
    names = []
    for profile in args.profile:
        if profile not in catalog["profiles"]:
            raise ValueError(f"Unknown profile {profile!r} in this repository. Run list.")
        names.extend(catalog["profiles"][profile])
    names.extend(args.skill)
    aliases = catalog.get("aliases", {})
    result = list(dict.fromkeys(aliases.get(n, n) for n in names))
    if not result:
        raise ValueError("Choose --profile or --skill (repeatable).")
    for name in result:
        if name not in catalog["skills"]:
            raise ValueError(f"Unknown skill {name!r} in this repository. Run list.")
    return result


def require_installed(plan):
    for name, item, _, target, action in plan:
        if action != "unchanged":
            raise ValueError(f"{name}: {action} required. Run install with --apply.")
        print(f"OK {name} {item['version']} {item['sha256'][:12]} {target}")


def local_office():
    for executable in ("soffice", "libreoffice"):
        found = shutil.which(executable)
        if found:
            return Path(found)
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(var):
            executable = Path(os.environ[var]) / "LibreOffice/program/soffice.exe"
            if executable.is_file():
                return executable
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    return mac if mac.is_file() else None


def runtime_checks(plan):
    failures = []
    modules = {}
    office_needed = False
    for _, item, _, _, _ in plan:
        modules.update(item.get("modules", {}))
        office_needed |= item.get("libreoffice", False)
    for module, distribution in modules.items():
        if importlib.util.find_spec(module) is None:
            failures.append(distribution)
    if failures:
        raise ValueError(f"Missing packages for this suite: {', '.join(failures)}")
    office = local_office() if office_needed else None
    if office_needed and not office:
        raise ValueError("The calculation self-test needs LibreOffice. Put its program directory on PATH.")
    return office


def selftest(plan):
    office = runtime_checks(plan)
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    if office:
        environment["PATH"] = os.pathsep.join((str(office.parent), environment.get("PATH", "")))
    targets = {name: target for name, _, _, target, _ in plan}
    for name, item, _, target, _ in plan:
        env = environment.copy()
        for variable, peer in item.get("test_peers", {}).items():
            env.pop(variable, None)
            if peer in targets:
                env[variable] = str(targets[peer])
        checks = item.get("checks", [])
        if not checks:
            raise ValueError(f"No self-test registered: {name}")
        with tempfile.TemporaryDirectory() as scratch:
            for entry, *args in checks:
                script = (target / entry).resolve()
                if target not in script.parents or not script.is_file():
                    raise ValueError(f"Invalid self-test path: {entry}")
                command = [sys.executable, "-B", str(script)] + [a.replace("{tmp}", scratch) for a in args]
                run = subprocess.run(command, cwd=scratch, env=env, capture_output=True, encoding="utf-8", errors="replace")
                if run.returncode:
                    print(run.stdout, run.stderr, file=sys.stderr)
                    raise ValueError(f"Failed: {name} {entry} (exit {run.returncode})")
                print(f"PASS {name} {entry} {' '.join(args)}", flush=True)
    require_installed([(n, i, s, t, current_action(t, n, i)) for n, i, s, t, _ in plan])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("list")
    commands.add_parser("digest").add_argument("name")
    for cmd in ("install", "verify", "selftest"):
        sub = commands.add_parser(cmd)
        sub.add_argument("--agent", required=True, choices=AGENTS)
        sub.add_argument("--profile", action="append", default=[])
        sub.add_argument("--skill", action="append", default=[])
        sub.add_argument("--project", type=Path)
        sub.add_argument("--home", type=Path, default=Path.home())
        if cmd == "install":
            sub.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        root = args.root.resolve()
        catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
        if catalog.get("schema") != 1:
            raise ValueError("Unsupported catalog schema")
        if args.cmd == "list":
            print(json.dumps(catalog, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "digest":
            name = catalog.get("aliases", {}).get(args.name, args.name)
            check_name(name)
            print(check_skill(root / "skills" / name, name))
            return 0
        names = selected(catalog, args)
        project_path, user_path = AGENTS[args.agent]
        if args.project:
            if not args.project.is_dir():
                raise ValueError(f"Project directory does not exist: {args.project}")
            dest = args.project.resolve() / project_path
        else:
            dest = args.home.expanduser().resolve() / user_path
        plan = install_plan(root, catalog, names, dest)
        if args.cmd == "install":
            for name, item, _, target, action in plan:
                print(f"{action}: {name}@{item['version']} -> {target}")
            print("Ordered workflow: " + " -> ".join(names))
            if args.apply:
                deploy(plan, dest)
                require_installed(install_plan(root, catalog, names, dest))
            else:
                print("Dry run. Add --apply to install.")
        else:
            require_installed(plan)
            if args.cmd == "selftest":
                selftest(plan)
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
