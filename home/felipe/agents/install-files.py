#!/usr/bin/env python3
"""Copy agent files out of the Nix store into the home directory.

Antigravity resolves symlinks and refuses to read anything under /nix/store,
so Home Manager's usual links do not work for files its agents open. This runs
during Home Manager activation and keeps a manifest of what it installed, so
files dropped from the config are removed and everything else is left alone.
"""

import argparse
import filecmp
import json
import os
from pathlib import Path
import shutil
import tempfile


def expand(sources):
    """Map every file below the configured sources to its path under home."""
    files = {}
    for target, source in sources.items():
        source = Path(source)
        if source.is_dir():
            for path in sorted(source.rglob("*")):
                if path.is_file():
                    files[str(Path(target) / path.relative_to(source))] = path
        else:
            files[target] = source
    return files


def check_parents(home, name):
    """Refuse to write through a symlink into somebody else's directory."""
    for parent in list(Path(name).parents)[:-1]:
        if (home / parent).is_symlink():
            raise SystemExit(f"{home / parent} is a symlink; remove it so {name} can be installed")


def write_atomic(dest, fill, mode):
    fd, temporary = tempfile.mkstemp(prefix=f".{dest.name}.", dir=dest.parent)
    os.close(fd)
    try:
        fill(temporary)
        os.chmod(temporary, mode)
        os.replace(temporary, dest)
    except BaseException:
        os.unlink(temporary)
        raise


def move_aside(dest):
    backup = dest.with_name(dest.name + ".hm-bak")
    number = 1
    while os.path.lexists(backup):
        number += 1
        backup = dest.with_name(f"{dest.name}.hm-bak{number}")
    dest.rename(backup)
    print(f"Moved unmanaged {dest} to {backup}")


def install(home, source, name, managed):
    dest = home / name
    # Read-only, like the store: edits belong in the repository.
    mode = 0o555 if source.stat().st_mode & 0o111 else 0o444
    if dest.is_file() and not dest.is_symlink():
        if filecmp.cmp(source, dest, shallow=False):
            if dest.stat().st_mode & 0o777 != mode:
                dest.chmod(mode)
            return
        if not managed:
            move_aside(dest)
    elif os.path.lexists(dest):
        move_aside(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(dest, lambda path: shutil.copyfile(source, path), mode)


def remove(home, name):
    dest = home / name
    # A directory or link here means someone replaced the installed file.
    if dest.is_file() and not dest.is_symlink():
        dest.unlink()
    # Running an installed script can leave bytecode beside it.
    if dest.suffix == ".py":
        shutil.rmtree(dest.parent / "__pycache__", ignore_errors=True)
    for parent in list(Path(name).parents)[:-1]:
        try:
            (home / parent).rmdir()
        except OSError:
            break


def sync(sources, home, manifest):
    files = expand(sources)
    previous = set(json.loads(manifest.read_text())) if manifest.exists() else set()
    for name in sorted(previous | set(files)):
        check_parents(home, name)

    manifest.parent.mkdir(parents=True, exist_ok=True)
    for name in sorted(previous - set(files)):
        remove(home, name)
    for name, source in files.items():
        install(home, source, name, name in previous)
    # Written last: an interrupted run finds its own copies identical next time.
    content = json.dumps(sorted(files), indent=2) + "\n"
    write_atomic(manifest, lambda path: Path(path).write_text(content), 0o644)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path, help="JSON object of home-relative target to source path")
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    sync(json.loads(args.sources.read_text()), args.home, args.manifest)


if __name__ == "__main__":
    main()
