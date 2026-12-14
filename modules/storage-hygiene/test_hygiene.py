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
        (repo / ".gitignore").write_text(
            "apps/ios/.build-linux/\napps/android/*/build/\n**/node_modules/\n.svelte-kit/\n.env.local\n"
        )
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

    def test_worktree_cleanup_handles_merged_nested_deps_ignored_dirty_unmerged_and_active(self):
        now = time.time()
        old_ts = now - 20 * 86400
        with tempfile.TemporaryDirectory() as tmp:
            repo, wt_base, wt_root = self.make_repo_with_worktrees(tmp)

            # 1. Old, clean, merged monorepo worktree with nested node_modules -> removed
            wt_merged = wt_root / "merged-old"
            git(repo, "worktree", "add", "-b", "feat/merged", str(wt_merged), "origin/main")
            (wt_merged / "apps" / "web" / "node_modules" / "pkg").mkdir(parents=True)
            (wt_merged / "apps" / "web" / "node_modules" / "pkg" / "index.js").write_text("x")
            set_tree_mtime(wt_merged, old_ts)
            idx = git(wt_merged, "rev-parse", "--path-format=absolute", "--git-path", "index")
            os.utime(idx, (old_ts, old_ts))

            # 2. Old, merged worktree with gitignored .env.local -> preserved, only build artifacts stripped
            wt_env = wt_root / "merged-with-env"
            git(repo, "worktree", "add", "-b", "feat/merged-env", str(wt_env), "origin/main")
            (wt_env / ".env.local").write_text("SECRET=keep\n")
            (wt_env / ".svelte-kit").mkdir()
            (wt_env / ".svelte-kit" / "generated").write_text("temp")
            set_tree_mtime(wt_env, old_ts)
            idx_env = git(wt_env, "rev-parse", "--path-format=absolute", "--git-path", "index")
            os.utime(idx_env, (old_ts, old_ts))

            # 3. Old, dirty worktree -> kept, only gitignored build artifacts stripped
            wt_dirty = wt_root / "dirty-old"
            git(repo, "worktree", "add", "-b", "feat/dirty", str(wt_dirty), "origin/main")
            (wt_dirty / "README.md").write_text("uncommitted edit\n")
            (wt_dirty / "apps" / "ios" / ".build-linux").mkdir(parents=True)
            (wt_dirty / "apps" / "ios" / ".build-linux" / "obj.o").write_bytes(b"1234")
            (wt_dirty / "apps" / "android" / "app" / "build").mkdir(parents=True)
            (wt_dirty / "apps" / "android" / "app" / "build" / "out.dex").write_bytes(b"5678")
            (wt_dirty / "apps" / "android" / "build").mkdir(parents=True)
            (wt_dirty / "apps" / "android" / "build" / "tracked.kt").write_text("fun main() {}\n")
            set_tree_mtime(wt_dirty, old_ts)
            idx_dirty = git(wt_dirty, "rev-parse", "--path-format=absolute", "--git-path", "index")
            os.utime(idx_dirty, (old_ts, old_ts))

            # 4. Old, unmerged worktree -> kept, artifacts stripped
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

            # 5. Old, merged, clean worktree currently used by a live process -> skipped
            wt_in_use = wt_root / "in-use-old"
            git(repo, "worktree", "add", "-b", "feat/in-use", str(wt_in_use), "origin/main")
            set_tree_mtime(wt_in_use, old_ts)
            idx_use = git(wt_in_use, "rev-parse", "--path-format=absolute", "--git-path", "index")
            os.utime(idx_use, (old_ts, old_ts))

            # 6. Fresh worktree -> untouched
            wt_fresh = wt_root / "fresh"
            git(repo, "worktree", "add", "-b", "feat/fresh", str(wt_fresh), "origin/main")
            (wt_fresh / "apps" / "ios" / ".build-linux").mkdir(parents=True)
            (wt_fresh / "apps" / "ios" / ".build-linux" / "fresh.o").write_bytes(b"ok")

            config = dict(hygiene.DEFAULT_CONFIG, worktreesRoot=str(wt_base))
            procs = [(99999, ["vitest"], str(wt_in_use))]

            # Dry run changes nothing and does not refresh git index mtime
            dry = hygiene.clean_worktrees(config, procs, now=now, dry_run=True)
            self.assertEqual(dry["removedWorktrees"], [str(wt_merged)])
            self.assertEqual(dry["preservedIgnored"], [str(wt_env)])
            self.assertTrue(wt_merged.exists())
            self.assertTrue((wt_env / ".svelte-kit").exists())

            # Real run applies exact policy
            res = hygiene.clean_worktrees(config, procs, now=now, dry_run=False)
            self.assertEqual(res["removedWorktrees"], [str(wt_merged)])
            self.assertEqual(res["preservedIgnored"], [str(wt_env)])
            self.assertFalse(wt_merged.exists())
            self.assertTrue((wt_env / ".env.local").exists())
            self.assertFalse((wt_env / ".svelte-kit").exists())
            self.assertTrue(wt_dirty.exists())
            self.assertFalse((wt_dirty / "apps" / "ios" / ".build-linux").exists())
            self.assertFalse((wt_dirty / "apps" / "android" / "app" / "build").exists())
            self.assertTrue((wt_dirty / "apps" / "android" / "build" / "tracked.kt").exists())
            self.assertTrue(wt_unmerged.exists())
            self.assertFalse((wt_unmerged / ".svelte-kit").exists())
            self.assertTrue(wt_in_use.exists())
            self.assertIn(str(wt_in_use), res["skippedActive"])
            self.assertTrue((wt_fresh / "apps" / "ios" / ".build-linux" / "fresh.o").exists())

    def test_npm_running_guard_matches_real_node_and_process_title_argvs(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            self.assertTrue(
                hygiene.tool_running(
                    "npm",
                    [(100, ["/nix/store/x-node/bin/node", "/nix/store/x-node/bin/npx", "--yes", "vercel@latest"], "/tmp")],
                    home=home,
                )
            )
            self.assertTrue(
                hygiene.tool_running(
                    "npm",
                    [(101, ["npm exec vercel@latest deploy"], "/tmp")],
                    home=home,
                )
            )
            self.assertTrue(
                hygiene.tool_running(
                    "npm",
                    [(102, ["node", str(home / ".npm" / "_npx" / "abc123" / "bin" / "vercel")], "/tmp")],
                    home=home,
                )
            )
            self.assertFalse(
                hygiene.tool_running(
                    "npm",
                    [(103, ["node", "/home/felipe/app/server.js"], "/tmp")],
                    home=home,
                )
            )

    def test_cache_pruning_uses_size_caps_for_bun_npm_and_respects_running_tools(self):
        now = time.time()
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            bun_cache = home / ".bun" / "install" / "cache"
            bun_cache.mkdir(parents=True)
            # Even an old bun entry stays when total size is under the cap
            old_pkg = bun_cache / "old-pkg"
            old_pkg.mkdir()
            (old_pkg / "blob").write_bytes(b"x" * 100)
            os.utime(old_pkg, (now - 40 * 86400, now - 40 * 86400))

            config_under = dict(hygiene.DEFAULT_CONFIG, home=str(home), bunCacheMaxBytes=500)
            hygiene.clean_caches(config_under, [], now=now, dry_run=False)
            self.assertTrue(old_pkg.exists())

            # Once over cap, oldest entries are trimmed to fit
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
            (gradle_caches / "modules-2").mkdir(parents=True)
            (gradle_caches / "modules-2" / "jar").write_bytes(b"m" * 180)
            (gradle_caches / "transforms-4").mkdir(parents=True)
            (gradle_caches / "transforms-4" / "t").write_bytes(b"t" * 100)
            os.utime(gradle_caches / "transforms-4", (now - 10 * 86400, now - 10 * 86400))

            config = dict(
                hygiene.DEFAULT_CONFIG,
                home=str(home),
                bunCacheMaxBytes=200,
                npmMaxBytes=200,
                gradleMaxBytes=200,
            )

            # Live npx and GradleDaemon skip their respective caches
            procs = [
                (1234, ["java", "org.gradle.launcher.daemon.bootstrap.GradleDaemon"], "/tmp"),
                (1235, ["npm exec vercel@latest deploy"], "/tmp"),
            ]
            res = hygiene.clean_caches(config, procs, now=now, dry_run=False)
            self.assertFalse(old_pkg.exists())
            self.assertFalse(mid_pkg.exists())
            self.assertTrue(new_pkg.exists())
            self.assertTrue(npm_cacache.exists())
            self.assertTrue((gradle_caches / "transforms-4").exists())
            self.assertTrue(any("npm-cache" in s for s in res["skipped"]))
            self.assertTrue(any("gradle-caches" in s for s in res["skipped"]))

            # Dry-run reports Gradle over-cap trim without deleting
            dry = hygiene.clean_caches(config, [], now=now, dry_run=True)
            self.assertTrue(any("gradle-caches: trimmed" in a for a in dry["actions"]))
            self.assertTrue((gradle_caches / "transforms-4").exists())
            self.assertTrue(npm_cacache.exists())

            # Real run trims Gradle prunable entry (accounting for modules-2) and clears npm
            res2 = hygiene.clean_caches(config, [], now=now, dry_run=False)
            self.assertFalse((gradle_caches / "transforms-4").exists())
            self.assertTrue((gradle_caches / "modules-2" / "jar").exists())
            self.assertFalse(npm_cacache.exists())
            self.assertTrue(any("npm-_cacache" in a for a in res2["actions"]))

    def test_parse_iso_timestamp_handles_docker_json_last_tag_time(self):
        # Exact output format of `docker image inspect -f '{{json .Metadata.LastTagTime}}'`
        self.assertIsNone(hygiene.parse_iso_timestamp('"0001-01-01T00:00:00Z"\n'))
        ts = hygiene.parse_iso_timestamp('"2026-11-13T18:24:10.123456789-03:00"\n')
        self.assertIsNotNone(ts)
        self.assertGreater(ts, 1_790_000_000)
        ts_utc = hygiene.parse_iso_timestamp('"2026-11-13T21:24:10Z"')
        self.assertIsNotNone(ts_utc)

    def test_docker_image_selection_uses_local_seen_and_last_tag_times(self):
        now = time.time()
        old_local = now - 45 * 86400
        recent_local = now - 5 * 86400
        images = [
            ("sha256:swift", "swift:6.4.1-noble", old_local),
            ("sha256:swift", "swift:alias", old_local),
            ("sha256:running", "openclaw:current", old_local),
            ("sha256:stopped", "valkey:8-alpine", old_local),
            ("sha256:pulled-today", "node:22", None),
            ("sha256:stale-seen", "niterra-portal:old", None),
            ("sha256:stale-tag", "niterra-portal:built-old", old_local),
            ("sha256:recent-tag", "niterra-portal:new", recent_local),
        ]
        prunable, updated_seen = hygiene.select_prunable_docker_images(
            images,
            used_ids={"sha256:running", "sha256:stopped"},
            seen_timestamps={"sha256:stale-seen": old_local, "sha256:gone": old_local},
            keep_patterns=["swift:*"],
            max_age_days=30,
            now=now,
        )
        self.assertEqual(prunable, ["niterra-portal:old", "niterra-portal:built-old"])
        self.assertNotIn("sha256:gone", updated_seen)
        self.assertEqual(updated_seen["sha256:pulled-today"], now)
        self.assertEqual(updated_seen["sha256:running"], now)

    def test_run_cmd_catches_timeout_and_errors_surface_through_exit_status(self):
        res = hygiene.run_cmd(["python3", "-c", "import time; time.sleep(5)"], timeout=0.05)
        self.assertEqual(res.returncode, 124)

        with tempfile.TemporaryDirectory() as tmp:
            config = dict(
                hygiene.DEFAULT_CONFIG,
                home=tmp,
                worktreesRoot=str(pathlib.Path(tmp) / "wt"),
                stateDir=str(pathlib.Path(tmp) / "state"),
            )
            with patch.object(hygiene, "clean_docker", side_effect=RuntimeError("boom")):
                report = hygiene.run_hygiene(config, dry_run=False)
            self.assertIn("disk", report)
            self.assertTrue((pathlib.Path(tmp) / "state" / "last-run.json").is_file())
            self.assertTrue(hygiene.report_errors(report))

            # remove_path reports False when a directory cannot be removed
            stuck = pathlib.Path(tmp) / "stuck"
            stuck.mkdir()
            with patch.object(hygiene.shutil, "rmtree"):
                self.assertFalse(hygiene.remove_path(stuck, dry_run=False))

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
