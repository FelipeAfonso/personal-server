import importlib.util
import os
import pathlib
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("hygiene", pathlib.Path(__file__).with_name("hygiene.py"))
hygiene = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hygiene)


def git(repo, *args):
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def set_tree_mtime(path, ts):
    p = pathlib.Path(path)
    for root, dirs, files in os.walk(p):
        for name in files:
            os.utime(os.path.join(root, name), (ts, ts))
        for name in dirs:
            os.utime(os.path.join(root, name), (ts, ts))
    os.utime(p, (ts, ts))


class StorageHygieneTests(unittest.TestCase):
    def make_repo_with_worktrees(self, tmp):
        root = pathlib.Path(tmp)
        origin = root / "origin.git"
        git(root, "init", "--bare", str(origin))
        repo = root / "repo"
        git(root, "clone", str(origin), str(repo))
        git(repo, "config", "user.email", "test@example.com")
        git(repo, "config", "user.name", "Test")
        git(repo, "checkout", "-b", "main")
        (repo / ".gitignore").write_text("apps/ios/.build-linux/\napps/android/*/build/\n.svelte-kit/\n")
        (repo / "README.md").write_text("hello\n")
        (repo / "tracked-build").mkdir()
        (repo / "tracked-build" / "keep.txt").write_text("tracked\n")
        git(repo, "add", ".")
        git(repo, "commit", "-m", "initial")
        git(repo, "push", "-u", "origin", "main")
        git(origin, "symbolic-ref", "HEAD", "refs/heads/main")
        git(repo, "remote", "set-head", "origin", "-a")

        wt_root = root / "worktrees" / "repo"
        wt_root.mkdir(parents=True)
        return repo, root / "worktrees", wt_root

    def test_worktree_cleanup_handles_merged_dirty_unmerged_and_active(self):
        now = time.time()
        old_ts = now - 20 * 86400
        with tempfile.TemporaryDirectory() as tmp:
            repo, wt_base, wt_root = self.make_repo_with_worktrees(tmp)

            # 1. Old, clean, merged worktree -> should be removed
            wt_merged = wt_root / "merged-old"
            git(repo, "worktree", "add", "-b", "feat/merged", str(wt_merged), "origin/main")
            set_tree_mtime(wt_merged, old_ts)
            idx = git(wt_merged, "rev-parse", "--path-format=absolute", "--git-path", "index")
            os.utime(idx, (old_ts, old_ts))

            # 2. Old, dirty worktree -> kept, only gitignored build artifacts stripped
            wt_dirty = wt_root / "dirty-old"
            git(repo, "worktree", "add", "-b", "feat/dirty", str(wt_dirty), "origin/main")
            (wt_dirty / "README.md").write_text("uncommitted edit\n")
            (wt_dirty / "apps" / "ios" / ".build-linux").mkdir(parents=True)
            (wt_dirty / "apps" / "ios" / ".build-linux" / "obj.o").write_bytes(b"1234")
            (wt_dirty / "apps" / "android" / "app" / "build").mkdir(parents=True)
            (wt_dirty / "apps" / "android" / "app" / "build" / "out.dex").write_bytes(b"5678")
            # Tracked directory named build under apps/android must NOT be deleted
            (wt_dirty / "apps" / "android" / "build").mkdir(parents=True)
            (wt_dirty / "apps" / "android" / "build" / "tracked.kt").write_text("fun main() {}\n")
            set_tree_mtime(wt_dirty, old_ts)
            idx_dirty = git(wt_dirty, "rev-parse", "--path-format=absolute", "--git-path", "index")
            os.utime(idx_dirty, (old_ts, old_ts))

            # 3. Old, unmerged worktree -> kept, artifacts stripped
            wt_unmerged = wt_root / "unmerged-old"
            git(repo, "worktree", "add", "-b", "feat/unmerged", str(wt_unmerged), "origin/main")
            (wt_unmerged / "new.txt").write_text("unmerged commit\n")
            git(wt_unmerged, "add", "new.txt")
            git(wt_unmerged, "commit", "-m", "unmerged work")
            (wt_unmerged / ".svelte-kit").mkdir()
            (wt_unmerged / ".svelte-kit" / "cache").write_text("x")
            set_tree_mtime(wt_unmerged, old_ts)
            idx_unmerged = git(wt_unmerged, "rev-parse", "--path-format=absolute", "--git-path", "index")
            os.utime(idx_unmerged, (old_ts, old_ts))

            # 4. Old, merged, clean worktree currently used by a live process -> skipped
            wt_in_use = wt_root / "in-use-old"
            git(repo, "worktree", "add", "-b", "feat/in-use", str(wt_in_use), "origin/main")
            set_tree_mtime(wt_in_use, old_ts)
            idx_use = git(wt_in_use, "rev-parse", "--path-format=absolute", "--git-path", "index")
            os.utime(idx_use, (old_ts, old_ts))

            # 5. Fresh worktree -> untouched
            wt_fresh = wt_root / "fresh"
            git(repo, "worktree", "add", "-b", "feat/fresh", str(wt_fresh), "origin/main")
            (wt_fresh / "apps" / "ios" / ".build-linux").mkdir(parents=True)
            (wt_fresh / "apps" / "ios" / ".build-linux" / "fresh.o").write_bytes(b"ok")

            config = dict(hygiene.DEFAULT_CONFIG, worktreesRoot=str(wt_base))
            procs = [(99999, ["vitest"], str(wt_in_use))]

            # Dry run changes nothing
            dry = hygiene.clean_worktrees(config, procs, now=now, dry_run=True)
            self.assertEqual(dry["removedWorktrees"], [str(wt_merged)])
            self.assertTrue(wt_merged.exists())
            self.assertTrue((wt_dirty / "apps" / "ios" / ".build-linux").exists())

            # Real run applies exact policy
            res = hygiene.clean_worktrees(config, procs, now=now, dry_run=False)
            self.assertEqual(res["removedWorktrees"], [str(wt_merged)])
            self.assertFalse(wt_merged.exists())
            self.assertTrue(wt_dirty.exists())
            self.assertFalse((wt_dirty / "apps" / "ios" / ".build-linux").exists())
            self.assertFalse((wt_dirty / "apps" / "android" / "app" / "build").exists())
            self.assertTrue((wt_dirty / "apps" / "android" / "build" / "tracked.kt").exists())
            self.assertTrue(wt_unmerged.exists())
            self.assertFalse((wt_unmerged / ".svelte-kit").exists())
            self.assertTrue(wt_in_use.exists())
            self.assertIn(str(wt_in_use), res["skippedActive"])
            self.assertTrue((wt_fresh / "apps" / "ios" / ".build-linux" / "fresh.o").exists())

    def test_cache_pruning_respects_age_thresholds_and_running_tools(self):
        now = time.time()
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            bun_cache = home / ".bun" / "install" / "cache"
            bun_cache.mkdir(parents=True)
            old_pkg = bun_cache / "old-pkg"
            old_pkg.mkdir()
            (old_pkg / "blob").write_bytes(b"x" * 100)
            os.utime(old_pkg, (now - 20 * 86400, now - 20 * 86400))

            mid_pkg = bun_cache / "mid-pkg"
            mid_pkg.mkdir()
            (mid_pkg / "blob").write_bytes(b"y" * 200)
            os.utime(mid_pkg, (now - 5 * 86400, now - 5 * 86400))

            new_pkg = bun_cache / "new-pkg"
            new_pkg.mkdir()
            (new_pkg / "blob").write_bytes(b"z" * 150)
            os.utime(new_pkg, (now - 1 * 86400, now - 1 * 86400))

            npm_cacache = home / ".npm" / "_cacache"
            npm_cacache.mkdir(parents=True)
            (npm_cacache / "data").write_bytes(b"a" * 500)

            gradle_caches = home / ".gradle" / "caches"
            (gradle_caches / "transforms-4").mkdir(parents=True)
            os.utime(gradle_caches / "transforms-4", (now - 40 * 86400, now - 40 * 86400))

            config = dict(
                hygiene.DEFAULT_CONFIG,
                home=str(home),
                bunCacheMaxBytes=200,
                npmMaxBytes=200,
            )

            # When GradleDaemon is running, gradle cache is skipped
            procs = [(1234, ["java", "org.gradle.launcher.daemon.bootstrap.GradleDaemon"], "/tmp")]
            res = hygiene.clean_caches(config, procs, now=now, dry_run=False)
            self.assertFalse(old_pkg.exists())
            # mid_pkg was evicted to bring bun cache from 350B down to <= 200B
            self.assertFalse(mid_pkg.exists())
            self.assertTrue(new_pkg.exists())
            self.assertFalse(npm_cacache.exists())
            self.assertTrue((gradle_caches / "transforms-4").exists())
            self.assertTrue(any("gradle-caches" in s for s in res["skipped"]))

            # When no GradleDaemon is running, old transforms-4 gets pruned
            res2 = hygiene.clean_caches(config, [], now=now, dry_run=False)
            self.assertFalse((gradle_caches / "transforms-4").exists())
            self.assertTrue(any("gradle-caches" in a for a in res2["actions"]))

    def test_docker_image_selection_keeps_active_allowlisted_and_recent(self):
        now = time.time()
        old_ts = now - 45 * 86400
        recent_ts = now - 5 * 86400
        images = [
            ("sha256:swift", "swift:6.4.1-noble", old_ts),
            ("sha256:swift", "swift:alias", old_ts),
            ("sha256:running", "openclaw:current", old_ts),
            ("sha256:stopped", "valkey:8-alpine", old_ts),
            ("sha256:stale", "niterra-portal:old", old_ts),
            ("sha256:recent", "niterra-portal:new", recent_ts),
        ]
        prunable = hygiene.select_prunable_docker_images(
            images,
            used_ids={"sha256:running", "sha256:stopped"},
            keep_patterns=["swift:*"],
            max_age_days=30,
            now=now,
        )
        self.assertEqual(prunable, ["niterra-portal:old"])

    def test_disk_high_water_marker_toggles(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state"
            config = dict(hygiene.DEFAULT_CONFIG, stateDir=str(state), diskHighWaterPercent=75.0)
            fake_high = hygiene.shutil._ntuple_diskusage(100, 80, 20)
            fake_ok = hygiene.shutil._ntuple_diskusage(100, 40, 60)

            with patch.object(hygiene.shutil, "disk_usage", return_value=fake_high):
                r1 = hygiene.check_disk_high_water(config, dry_run=False)
            self.assertTrue(r1["highWaterExceeded"])
            self.assertTrue((state / "HIGH-DISK-USAGE").is_file())

            with patch.object(hygiene.shutil, "disk_usage", return_value=fake_ok):
                r2 = hygiene.check_disk_high_water(config, dry_run=False)
            self.assertFalse(r2["highWaterExceeded"])
            self.assertFalse((state / "HIGH-DISK-USAGE").exists())


if __name__ == "__main__":
    unittest.main()
