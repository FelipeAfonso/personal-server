# iOS simulator and build server on miskatonic

Read this when testing web apps in Mobile Safari or building and testing native
iOS apps without a Mac.

Miskatonic runs `x86sim` natively on Linux using no-root Darling user
namespaces and zero-copy AMD Vulkan via `/dev/udmabuf`. Its browser hub and
Streamable HTTP MCP server are exposed on the tailnet through
`x86sim-serve.service`:

- Browser hub: `https://miskatonic.bass-pirarucu.ts.net:8443`
- MCP endpoint: `https://miskatonic.bass-pirarucu.ts.net:8443/mcp` (configured
  in T3 Code as the `x86sim` MCP server)

Port 8443 runs alongside port 443, where T3 Code proxies port 3773. Never touch
port 443 or port 3773 when restarting or debugging `x86sim`.

Miskatonic is Felipe's desktop and may be offline. Check `phones_list` first;
if miskatonic is unreachable, fall back to Linux Swift checks or yuggoth.

## Available devices

| Name | Model | OS | Runtime |
| --- | --- | --- | --- |
| `iphone18` | iPhone 18 Pro | iOS 27.2 | `24B8117` |
| `ipad` | iPad Pro 13-inch (M5) | iOS 27.2 | `24B8117` |
| `iphone-duo` | iPhone Duo | iOS 27.2 | `24B91016s` |

Each booted simulator uses roughly 2 to 4 GB of RAM. Boot a device on demand
with `sim_start` and stop it with `sim_stop` when finished. Avoid keeping more
than two simulators running at once.

## Driving Mobile Safari for web apps

1. Call `phones_list` to check state; call `sim_start` if the target device is
   off.
2. Call `open_url` with a tailnet preview URL such as
   `http://rlyeh.bass-pirarucu.ts.net:5186`.
3. Use `snapshot` to read the accessibility tree and DOM with stable `@eN`
   refs. Prefer `snapshot` over `screenshot` while navigating.
4. Drive the page with `tap`, `type`, `fill`, `scroll`, `wait_for`, and
   `expect`. Use `web_targets`, `web_eval`, `web_console`, and `web_network`
   for Web Inspector checks.
5. Call `screenshot` when you need to verify pixels or share a capture. Call
   `sim_stop` when done.

## Building and testing native iOS apps

MCP `dev_build`, `dev_run`, and `xctest_run` operate on paths on **miskatonic**,
not rlyeh.

1. Keep `~/code/personal/<repo>` on miskatonic on `main` and create a per-task
   worktree under `~/code/personal/<repo>-wt/<slug>` for your branch so
   parallel sessions never overwrite each other's checkout. If syncing
   uncommitted local edits from rlyeh into that worktree with `rsync`, always
   pass `--no-group` so NixOS's `users` group is not carried over; an unmapped
   group makes `actool` fail with `EINVAL` inside `bwrap`. Remove the worktree
   when your run finishes.
2. For quick build-and-launch loops, call MCP `dev_run` with the miskatonic
   worktree project directory and `phone` (for example `iphone18`, `ipad`, or
   `iphone-duo`). Use `sim_fold` for iPhone Duo hinge poses.
3. For full `xcodebuild` test suites over SSH on miskatonic, raise the open
   file descriptor limit first, use per-task derived-data and output paths, and
   call `x86sim`'s real `xcodebuild` stand-in:

   ```sh
   SLUG="<slug>"
   ssh felipe@miskatonic "
     ulimit -n 65536
     eval \"\$(~/.local/bin/x86sim dev env)\"
     cd ~/code/personal/<repo>-wt/${SLUG}/apps/ios
     ~/.local/bin/xcodegen generate
     ~/.local/share/x86sim-dev/bin/xcodebuild build-for-testing \
       -project <App>.xcodeproj -scheme <Scheme> -configuration Debug \
       -destination 'generic/platform=iOS Simulator' \
       -derivedDataPath /home/felipe/Library/Developer/Xcode/DerivedData/<App>-${SLUG} \
       CODE_SIGN_IDENTITY=- CODE_SIGN_STYLE=Manual DEVELOPMENT_TEAM=
   "
   ```

   Do not call `~/.local/share/x86sim-dev/shims/flutter/xcodebuild`.
4. Run the generated `.xctestrun` bundle either through MCP `xctest_run`
   (`phone` plus `xctestrun`, for short suites under 3 minutes) or over SSH for
   large multi-target suites:

   ```sh
   SLUG="<slug>"
   ssh felipe@miskatonic "
     ~/.local/bin/x86sim test iphone18 \
       --xctestrun /home/felipe/Library/Developer/Xcode/DerivedData/<App>-${SLUG}/Build/Products/<Scheme>_iphonesimulator27.2-arm64.xctestrun \
       --out /tmp/test-${SLUG}-out \
       --json /tmp/test-${SLUG}.json
   "
   ```

   Always pass the device name positionally to `x86sim test`; it ignores
   `A64_DEVICE` and defaults to an unbooted `device-a64`.

## What to expect

- Warm simulator boot takes about 20 to 40 seconds. The very first boot of a
  newly created device takes 1 to 2 minutes.
- Cold Swift Build of a large multi-target app plus test targets takes around
  1 minute; incremental rebuilds take about 15 to 20 seconds.
- A full 13-target XCTest suite of ~740 tests takes roughly 4 to 5 minutes.
  MCP tool calls can time out at 3 minutes, so run large suites over SSH via
  `x86sim test` instead of a single `xctest_run` call.
- `x86sim` supports Swift 6.4, XCFrameworks, asset catalogs, String Catalogs,
  CoreText PDF rendering, Keychain with ad-hoc signing, `XCTest`, `XCUITest`,
  and `.xcresult` bundles.

## Boundaries

Use `x86sim` strictly for local, unsigned simulator testing. Never sign in to
an Apple ID inside `x86sim` (`x86sim account login` or `x86sim dev auth`), and
never sign, provision, or upload TestFlight or App Store builds from Linux.
Keep signing, real-device deployment, and release validation on yuggoth.
