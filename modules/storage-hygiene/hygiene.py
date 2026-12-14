"""Weekly storage hygiene for rlyeh: stale worktrees, dev caches, and Docker."""

import argparse
import datetime as dt
import fnmatch
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


DEFAULT_CONFIG = {
    "home": "/home/felipe",
    "worktreesRoot": "/home/felipe/.t3/worktrees",
    "stateDir": "/home/felipe/.local/state/rlyeh-storage-hygiene",
    "worktreeRemoveDays": 14,
    "artifactStripDays": 7,
    "bunCacheMaxBytes": 5 * 1024**3,
    "npmMaxBytes": 3 * 1024**3,
    "goBuildMaxBytes": 3 * 1024**3,
    "gradleMaxAgeDays": 30,
    "gradleTrimAgeDays": 7,
    "gradleMaxBytes": 5 * 1024**3,
    "dockerBuildCacheUntil": "168h",
    "dockerImageMaxAgeDays": 30,
    "dockerKeepImages": ["swift:*"],
    "diskHighWaterPercent": 75.0,
}

TOP_LEVEL_ARTIFACTS = (".svelte-kit", ".next", "target")
DISPOSABLE_ANY_DEPTH = frozenset({
    "node_modules",
    ".svelte-kit",
    ".next",
    ".turbo",
})
DISPOSABLE_IGNORED_TOP = frozenset({
    "target",
    "build",
    "dist",
    ".cache",
    "coverage",
})


def run_cmd(cmd, cwd=None, timeout=300):
    args = [str(part) for part in cmd]
    try:
        return subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return subprocess.CompletedProcess(args, returncode=124, stdout="", stderr=str(exc))


def dir_size(path):
    total = 0
    seen_inodes = set()
    root = Path(path)
    if not root.exists():
        return 0
    if root.is_file() or root.is_symlink():
        try:
            st = root.lstat()
            return st.st_size
        except OSError:
            return 0
    for dirpath, _, filenames in os.walk(root, followlinks=False):
        for name in filenames:
            fp = os.path.join(dirpath, name)
            try:
                st = os.lstat(fp)
            except OSError:
                continue
            key = (st.st_dev, st.st_ino)
            if key in seen_inodes:
                continue
            seen_inodes.add(key)
            total += st.st_size
    return total


def remove_path(path, dry_run=False):
    """Remove path and return True only if it would be removed (dry_run) or is actually gone."""
    p = Path(path)
    if not (p.exists() or p.is_symlink()):
        return False
    if dry_run:
        return True
    try:
        if p.is_symlink() or p.is_file():
            p.unlink(missing_ok=True)
        else:
            shutil.rmtree(p, ignore_errors=True)
    except OSError:
        return False
    return not (p.exists() or p.is_symlink())


def list_processes():
    """Return list of (pid, argv_list, cwd_str) from /proc."""
    procs = []
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return procs
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == os.getpid():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        argv = [arg.decode("utf-8", errors="replace") for arg in raw.split(b"\x00") if arg]
        try:
            cwd = os.readlink(entry / "cwd")
        except OSError:
            cwd = ""
        procs.append((pid, argv, cwd))
    return procs


def _resolve_procs(procs_or_provider):
    return procs_or_provider() if callable(procs_or_provider) else procs_or_provider


def path_in_use(target_path, procs):
    target = os.path.realpath(str(target_path))
    prefix = target.rstrip("/") + "/"
    for _, argv, cwd in procs:
        if cwd == target or cwd.startswith(prefix):
            return True
        for arg in argv:
            if target in arg:
                return True
    return False


def tool_running(tool, procs, home=None):
    npm_paths = ()
    if home:
        real_home = os.path.realpath(str(home))
        npm_paths = (
            os.path.join(real_home, ".npm", "_npx"),
            os.path.join(real_home, ".npm", "_cacache"),
        )
    for _, argv, cwd in procs:
        if not argv:
            continue
        exe = os.path.basename(argv[0])
        joined = " ".join(argv)
        if tool == "bun-install":
            if exe == "bun" and any(a in ("install", "i", "add", "update", "ci") for a in argv[1:4]):
                return True
        elif tool == "npm":
            if exe in ("npm", "npx") or argv[0].startswith(("npm ", "npx ")):
                return True
            if exe == "node" and any(
                os.path.basename(a) in ("npm", "npx", "npm-cli.js", "npx-cli.js")
                for a in argv[1:4]
            ):
                return True
            for npm_path in npm_paths:
                prefix = npm_path + "/"
                if cwd == npm_path or cwd.startswith(prefix) or any(npm_path in a for a in argv):
                    return True
        elif tool == "go":
            if exe == "go":
                return True
        elif tool == "gradle":
            if exe in ("gradle", "gradlew") or "GradleDaemon" in joined or "KotlinCompileDaemon" in joined:
                return True
    return False


def worktree_last_activity(wt_path):
    wt = Path(wt_path)
    latest = wt.stat().st_mtime
    candidates = [
        wt / ".git",
        wt / "apps" / "ios" / ".build-linux",
        wt / "apps" / "android",
        wt / "node_modules",
    ]
    idx = run_cmd(["git", "--no-optional-locks", "-C", wt, "rev-parse", "--path-format=absolute", "--git-path", "index"])
    if idx.returncode == 0 and idx.stdout.strip():
        candidates.append(Path(idx.stdout.strip()))
    for candidate in candidates:
        try:
            if candidate.exists():
                latest = max(latest, candidate.stat().st_mtime)
        except OSError:
            pass
    return latest


def resolve_linked_worktree(wt_path):
    """Return main repo path if wt_path is a linked git worktree, else None."""
    res = run_cmd(
        ["git", "--no-optional-locks", "-C", wt_path, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir"]
    )
    if res.returncode != 0:
        return None
    lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    if len(lines) != 2:
        return None
    git_dir, common_dir = Path(lines[0]).resolve(), Path(lines[1]).resolve()
    if git_dir == common_dir:
        return None
    if common_dir.name == ".git":
        return common_dir.parent
    return common_dir


def default_branch_ref(repo_path):
    for ref in ("origin/HEAD", "origin/main", "origin/master"):
        res = run_cmd(["git", "--no-optional-locks", "-C", repo_path, "rev-parse", "--verify", "--quiet", ref])
        if res.returncode == 0:
            return ref
    return None


def is_gitignored(wt_path, rel_path):
    res = run_cmd(["git", "--no-optional-locks", "-C", wt_path, "check-ignore", "-q", str(rel_path)])
    return res.returncode == 0


def is_disposable_ignored_path(rel_path):
    """Return True only for well-known regenerable dependency/build paths."""
    cleaned = rel_path.strip().strip('"').rstrip("/")
    parts = Path(cleaned).parts
    if not parts:
        return True
    if any(p in DISPOSABLE_ANY_DEPTH for p in parts):
        return True
    if parts[0] in DISPOSABLE_IGNORED_TOP:
        return True
    if len(parts) >= 3 and parts[0] == "apps" and parts[1] == "ios" and parts[2] == ".build-linux":
        return True
    if len(parts) >= 3 and parts[0] == "apps" and parts[1] == "android" and any(
        p in ("build", ".gradle") for p in parts[2:]
    ):
        return True
    return False


def has_precious_ignored_files(wt_path):
    """Return True if gitignored entries exist outside known-disposable build/dep dirs."""
    res = run_cmd(["git", "--no-optional-locks", "-C", wt_path, "status", "--porcelain", "--ignored=matching"])
    if res.returncode != 0:
        return True
    for line in res.stdout.splitlines():
        if line.startswith("!! "):
            if not is_disposable_ignored_path(line[3:]):
                return True
    return False


def strip_worktree_artifacts(wt_path, dry_run=False):
    wt = Path(wt_path)
    stripped = []
    errors = []
    candidates = []

    ios_build = wt / "apps" / "ios" / ".build-linux"
    if ios_build.is_dir():
        candidates.append(ios_build)

    android_root = wt / "apps" / "android"
    if android_root.is_dir():
        for root, dirs, _ in os.walk(android_root):
            for name in ("build", ".gradle"):
                if name in dirs:
                    candidates.append(Path(root) / name)
                    dirs.remove(name)

    for name in TOP_LEVEL_ARTIFACTS:
        p = wt / name
        if p.is_dir():
            candidates.append(p)

    for cand in candidates:
        rel = cand.relative_to(wt)
        if not is_gitignored(wt, rel):
            continue
        if remove_path(cand, dry_run=dry_run):
            stripped.append(str(rel))
        elif cand.exists() or cand.is_symlink():
            errors.append(f"failed to remove {cand}")
    return stripped, errors


def clean_worktrees(config, procs_or_provider=list_processes, now=None, dry_run=False):
    now = time.time() if now is None else now
    root = Path(config["worktreesRoot"])
    summary = {
        "removedWorktrees": [],
        "strippedArtifacts": [],
        "skippedActive": [],
        "preservedIgnored": [],
        "errors": [],
    }
    if not root.is_dir():
        return summary

    remove_age_s = config["worktreeRemoveDays"] * 86400
    strip_age_s = config["artifactStripDays"] * 86400
    repos_to_prune = set()

    for project_dir in sorted(root.iterdir()):
        if not project_dir.is_dir():
            continue
        for wt in sorted(project_dir.iterdir()):
            if not wt.is_dir():
                continue
            if path_in_use(wt, _resolve_procs(procs_or_provider)):
                summary["skippedActive"].append(str(wt))
                continue
            main_repo = resolve_linked_worktree(wt)
            if main_repo is None:
                continue
            try:
                age_s = now - worktree_last_activity(wt)
            except OSError:
                continue
            if age_s < strip_age_s:
                continue

            status = run_cmd(["git", "--no-optional-locks", "-C", wt, "status", "--porcelain"])
            if status.returncode != 0:
                continue
            dirty = bool(status.stdout.strip())
            default_ref = default_branch_ref(main_repo)
            merged = False
            if default_ref is not None:
                m = run_cmd(["git", "--no-optional-locks", "-C", wt, "merge-base", "--is-ancestor", "HEAD", default_ref])
                merged = m.returncode == 0

            # Re-check active processes immediately before mutating this worktree.
            if path_in_use(wt, _resolve_procs(procs_or_provider)):
                summary["skippedActive"].append(str(wt))
                continue

            can_remove = age_s >= remove_age_s and not dirty and merged
            if can_remove and has_precious_ignored_files(wt):
                can_remove = False
                summary["preservedIgnored"].append(str(wt))

            if can_remove:
                if dry_run:
                    summary["removedWorktrees"].append(str(wt))
                    repos_to_prune.add(main_repo)
                else:
                    res = run_cmd(["git", "-C", main_repo, "worktree", "remove", wt])
                    if res.returncode == 0:
                        summary["removedWorktrees"].append(str(wt))
                        repos_to_prune.add(main_repo)
                    else:
                        summary["errors"].append(f"worktree remove {wt}: {res.stderr.strip()}")
            else:
                stripped, strip_errors = strip_worktree_artifacts(wt, dry_run=dry_run)
                for rel in stripped:
                    summary["strippedArtifacts"].append(f"{wt}/{rel}")
                summary["errors"].extend(strip_errors)

    if not dry_run:
        for repo in sorted(repos_to_prune):
            run_cmd(["git", "-C", repo, "worktree", "prune"])
    return summary


def prune_dir_entries(directory, max_age_s, max_bytes, now, dry_run=False, include_names=None, exclude_paths=None):
    """Delete entries older than max_age_s (if set); if still over max_bytes, delete oldest entries."""
    root = Path(directory)
    removed = []
    errors = []
    if not root.is_dir():
        return removed, errors

    skip_set = set(exclude_paths or ())
    entries = []
    for entry in root.iterdir():
        if str(entry) in skip_set:
            continue
        if include_names is not None and not any(fnmatch.fnmatch(entry.name, pat) for pat in include_names):
            continue
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            continue
        entries.append((mtime, entry))

    entries.sort(key=lambda item: item[0])
    remaining = []
    for mtime, entry in entries:
        if max_age_s is not None and now - mtime >= max_age_s:
            if remove_path(entry, dry_run=dry_run):
                removed.append(str(entry))
            elif entry.exists() or entry.is_symlink():
                errors.append(f"failed to remove {entry}")
        else:
            remaining.append((mtime, entry))

    if max_bytes is not None and remaining:
        sized = [(mtime, entry, dir_size(entry)) for mtime, entry in remaining]
        total = sum(size for _, _, size in sized)
        for _, entry, size in sized:
            if total <= max_bytes:
                break
            if remove_path(entry, dry_run=dry_run):
                removed.append(str(entry))
                total -= size
            elif entry.exists() or entry.is_symlink():
                errors.append(f"failed to remove {entry}")

    return removed, errors


def clean_caches(config, procs_or_provider=list_processes, now=None, dry_run=False):
    now = time.time() if now is None else now
    home = Path(config["home"])
    summary = {"actions": [], "skipped": [], "errors": []}

    # Bun hardlinks cache entries into node_modules, so use size-cap pruning
    # only instead of age-evicting active packages every week.
    bun_cache = home / ".bun" / "install" / "cache"
    if bun_cache.is_dir():
        if tool_running("bun-install", _resolve_procs(procs_or_provider), home=home):
            summary["skipped"].append("bun-cache: bun install active")
        else:
            removed, errs = prune_dir_entries(
                bun_cache,
                max_age_s=None,
                max_bytes=config["bunCacheMaxBytes"],
                now=now,
                dry_run=dry_run,
            )
            if removed:
                summary["actions"].append(f"bun-cache: trimmed {len(removed)} entries over cap")
            summary["errors"].extend(errs)

    # Cap combined ~/.npm (_cacache + _npx) so hot npx tools are not evicted by install date.
    npm_dir = home / ".npm"
    if npm_dir.is_dir():
        if tool_running("npm", _resolve_procs(procs_or_provider), home=home):
            summary["skipped"].append("npm-cache: npm/npx active")
        else:
            cacache = npm_dir / "_cacache"
            npx_dir = npm_dir / "_npx"
            cacache_bytes = dir_size(cacache) if cacache.is_dir() else 0
            npx_bytes = dir_size(npx_dir) if npx_dir.is_dir() else 0
            if cacache_bytes + npx_bytes > config["npmMaxBytes"]:
                if cacache.is_dir():
                    if remove_path(cacache, dry_run=dry_run):
                        summary["actions"].append("npm-_cacache: cleared (exceeded threshold)")
                        cacache_bytes = 0
                    elif cacache.exists():
                        summary["errors"].append(f"failed to remove {cacache}")
                if npx_dir.is_dir() and cacache_bytes + npx_bytes > config["npmMaxBytes"]:
                    npx_budget = max(0, config["npmMaxBytes"] - cacache_bytes)
                    removed_npx, errs = prune_dir_entries(
                        npx_dir,
                        max_age_s=None,
                        max_bytes=npx_budget,
                        now=now,
                        dry_run=dry_run,
                    )
                    if removed_npx:
                        summary["actions"].append(f"npm-_npx: trimmed {len(removed_npx)} entries over cap")
                    summary["errors"].extend(errs)

    go_build = home / ".cache" / "go-build"
    if go_build.is_dir():
        if tool_running("go", _resolve_procs(procs_or_provider), home=home):
            summary["skipped"].append("go-build: go process active")
        elif dir_size(go_build) > config["goBuildMaxBytes"]:
            if dry_run:
                summary["actions"].append("go-build: would run go clean -cache")
            else:
                go_bin = shutil.which("go")
                if go_bin:
                    res = run_cmd([go_bin, "clean", "-cache"])
                    if res.returncode == 0:
                        summary["actions"].append("go-build: ran go clean -cache")
                    else:
                        summary["errors"].append(f"go clean -cache failed: {res.stderr.strip()}")
                else:
                    if remove_path(go_build, dry_run=False):
                        summary["actions"].append("go-build: cleared cache dir")
                    elif go_build.exists():
                        summary["errors"].append(f"failed to remove {go_build}")

    gradle_caches = home / ".gradle" / "caches"
    if gradle_caches.is_dir():
        if tool_running("gradle", _resolve_procs(procs_or_provider), home=home):
            summary["skipped"].append("gradle-caches: GradleDaemon active")
        else:
            patterns = ("build-cache-*", "transforms-*")
            removed_old, errs_old = prune_dir_entries(
                gradle_caches,
                max_age_s=config["gradleMaxAgeDays"] * 86400,
                max_bytes=None,
                now=now,
                dry_run=dry_run,
                include_names=patterns,
            )
            if removed_old:
                summary["actions"].append(f"gradle-caches: pruned {len(removed_old)} old entries")
            summary["errors"].extend(errs_old)

            removed_old_set = set(removed_old)
            non_prunable_bytes = 0
            remaining_prunable_bytes = 0
            for entry in gradle_caches.iterdir():
                if str(entry) in removed_old_set:
                    continue
                sz = dir_size(entry)
                if any(fnmatch.fnmatch(entry.name, pat) for pat in patterns):
                    remaining_prunable_bytes += sz
                else:
                    non_prunable_bytes += sz
            if non_prunable_bytes + remaining_prunable_bytes > config["gradleMaxBytes"]:
                prunable_budget = max(0, config["gradleMaxBytes"] - non_prunable_bytes)
                removed_trim, errs_trim = prune_dir_entries(
                    gradle_caches,
                    max_age_s=config["gradleTrimAgeDays"] * 86400,
                    max_bytes=prunable_budget,
                    now=now,
                    dry_run=dry_run,
                    include_names=patterns,
                    exclude_paths=removed_old_set,
                )
                if removed_trim:
                    summary["actions"].append(
                        f"gradle-caches: trimmed {len(removed_trim)} prunable build/transform entries"
                    )
                summary["errors"].extend(errs_trim)

    return summary


def parse_iso_timestamp(raw):
    """Parse RFC3339 timestamps from {{json .Metadata.LastTagTime}}, ignoring Go zero time."""
    text = (raw or "").strip()
    if not text:
        return None
    if text.startswith('"') and text.endswith('"'):
        try:
            text = json.loads(text)
        except ValueError:
            text = text.strip('"')
    if not isinstance(text, str) or not text or text.startswith("0001-01-01"):
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.year < 2000:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.timestamp()


def select_prunable_docker_images(images, used_ids, seen_timestamps, keep_patterns, max_age_days, now):
    """Return (prunable_refs, updated_seen) for images unused across weekly runs for max_age_days.

    Age is measured from the latest time an image was referenced by a container during a run,
    or its local LastTagTime / first-observed timestamp if never seen attached to a container.
    Images used exclusively by short-lived --rm runs belong in dockerKeepImages.
    """
    protected_ids = set(used_ids)
    present_ids = set()
    for iid, ref, _ in images:
        present_ids.add(iid)
        if any(fnmatch.fnmatch(ref, pat) for pat in keep_patterns):
            protected_ids.add(iid)

    updated_seen = {iid: ts for iid, ts in seen_timestamps.items() if iid in present_ids}
    for iid in used_ids:
        if iid in present_ids:
            updated_seen[iid] = now
    for iid, _, last_tag_ts in images:
        if iid not in updated_seen:
            updated_seen[iid] = last_tag_ts if last_tag_ts is not None else now

    cutoff = now - max_age_days * 86400
    prunable = []
    seen_targets = set()
    for iid, ref, _ in images:
        if iid in protected_ids:
            continue
        if updated_seen.get(iid, now) > cutoff:
            continue
        target = iid if "<none>" in ref else ref
        if target in seen_targets:
            continue
        seen_targets.add(target)
        prunable.append(target)
    return prunable, updated_seen


def clean_docker(config, now=None, dry_run=False):
    now = time.time() if now is None else now
    summary = {"builderPruned": False, "danglingPruned": False, "removedImages": [], "errors": []}
    docker = shutil.which("docker")
    if not docker:
        summary["errors"].append("docker binary not found")
        return summary

    if not dry_run:
        res = run_cmd(
            [docker, "builder", "prune", "-f", "--filter", f"until={config['dockerBuildCacheUntil']}"],
            timeout=900,
        )
        summary["builderPruned"] = res.returncode == 0
        if res.returncode != 0:
            summary["errors"].append(f"builder prune: {res.stderr.strip()}")
        res_img = run_cmd([docker, "image", "prune", "-f"], timeout=600)
        summary["danglingPruned"] = res_img.returncode == 0
        if res_img.returncode != 0:
            summary["errors"].append(f"image prune: {res_img.stderr.strip()}")

    ps = run_cmd([docker, "ps", "-a", "--format", "{{.Image}}"])
    if ps.returncode != 0:
        summary["errors"].append(f"docker ps: {ps.stderr.strip()}")
        return summary

    used_ids = set()
    for img_ref in {line.strip() for line in ps.stdout.splitlines() if line.strip()}:
        insp = run_cmd([docker, "image", "inspect", "-f", "{{.Id}}", img_ref])
        if insp.returncode == 0 and insp.stdout.strip():
            used_ids.add(insp.stdout.strip())

    ls_res = run_cmd([docker, "images", "--no-trunc", "--format", "{{.ID}}\t{{.Repository}}:{{.Tag}}"])
    if ls_res.returncode != 0:
        summary["errors"].append(f"docker images: {ls_res.stderr.strip()}")
        return summary

    state_dir = Path(config["stateDir"])
    seen_file = state_dir / "docker-seen.json"
    seen_timestamps = {}
    if seen_file.is_file():
        try:
            loaded = json.loads(seen_file.read_text())
            if isinstance(loaded, dict):
                seen_timestamps = {k: float(v) for k, v in loaded.items()}
        except (OSError, ValueError, TypeError):
            seen_timestamps = {}

    images = []
    last_tag_cache = {}
    for line in ls_res.stdout.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        iid, ref = parts[0].strip(), parts[1].strip()
        if iid not in last_tag_cache:
            lt_res = run_cmd([docker, "image", "inspect", "-f", "{{json .Metadata.LastTagTime}}", iid])
            last_tag_cache[iid] = parse_iso_timestamp(lt_res.stdout) if lt_res.returncode == 0 else None
        images.append((iid, ref, last_tag_cache[iid]))

    targets, updated_seen = select_prunable_docker_images(
        images,
        used_ids=used_ids,
        seen_timestamps=seen_timestamps,
        keep_patterns=config["dockerKeepImages"],
        max_age_days=config["dockerImageMaxAgeDays"],
        now=now,
    )
    removed_ids = set()
    for target in targets:
        if dry_run:
            summary["removedImages"].append(target)
        else:
            rmi = run_cmd([docker, "rmi", target], timeout=600)
            if rmi.returncode == 0:
                summary["removedImages"].append(target)
                for iid, ref, _ in images:
                    if ref == target or iid == target:
                        removed_ids.add(iid)
            else:
                summary["errors"].append(f"docker rmi {target}: {rmi.stderr.strip()}")

    if not dry_run:
        for iid in removed_ids:
            updated_seen.pop(iid, None)
        state_dir.mkdir(parents=True, exist_ok=True)
        seen_file.write_text(json.dumps(updated_seen, indent=2, sort_keys=True) + "\n")

    return summary


def check_disk_high_water(config, root_path="/", dry_run=False):
    usage = shutil.disk_usage(root_path)
    used_pct = (usage.used / usage.total * 100.0) if usage.total else 0.0
    threshold = float(config["diskHighWaterPercent"])
    high = used_pct >= threshold
    state_dir = Path(config["stateDir"])
    marker = state_dir / "HIGH-DISK-USAGE"
    result = {
        "totalBytes": usage.total,
        "usedBytes": usage.used,
        "freeBytes": usage.free,
        "usedPercent": round(used_pct, 1),
        "thresholdPercent": threshold,
        "highWaterExceeded": high,
    }
    if not dry_run:
        state_dir.mkdir(parents=True, exist_ok=True)
        if high:
            stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            marker.write_text(
                f"Disk usage on {root_path} is {result['usedPercent']}% "
                f"(threshold {threshold}%) at {stamp}\n"
            )
        else:
            marker.unlink(missing_ok=True)
    return result


def report_errors(report):
    errors = []
    for key in ("worktrees", "caches", "docker"):
        section = report.get(key)
        if isinstance(section, dict):
            errors.extend(section.get("errors") or [])
    return errors


def run_hygiene(config, dry_run=False):
    report = {
        "timestamp": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dryRun": dry_run,
    }
    for key, fn in (
        ("worktrees", lambda: clean_worktrees(config, list_processes, dry_run=dry_run)),
        ("caches", lambda: clean_caches(config, list_processes, dry_run=dry_run)),
        ("docker", lambda: clean_docker(config, dry_run=dry_run)),
    ):
        try:
            report[key] = fn()
        except Exception as exc:
            report[key] = {"errors": [f"unhandled {type(exc).__name__}: {exc}"]}

    report["disk"] = check_disk_high_water(config, dry_run=dry_run)
    if not dry_run:
        state_dir = Path(config["stateDir"])
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "last-run.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="Path to JSON configuration file")
    parser.add_argument("--dry-run", action="store_true", help="Report actions without modifying files")
    args = parser.parse_args()

    config = dict(DEFAULT_CONFIG)
    if args.config:
        config.update(json.loads(Path(args.config).read_text()))

    report = run_hygiene(config, dry_run=args.dry_run)
    print(json.dumps(report, indent=2))
    if report["disk"]["highWaterExceeded"]:
        print(
            f"WARNING: root disk usage is {report['disk']['usedPercent']}% "
            f"(>= {report['disk']['thresholdPercent']}%)",
            file=sys.stderr,
        )
    if report_errors(report):
        sys.exit(1)


if __name__ == "__main__":
    main()
