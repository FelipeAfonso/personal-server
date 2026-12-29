# Fleet operations

Read this for remote-machine work or network administration. Tailnet hosts
resolve through MagicDNS. Prefer names over hardcoded addresses.

| Host | Purpose | Tailscale IP | OS | SSH user |
| --- | --- | --- | --- | --- |
| rlyeh | Always-on agent server | 100.91.212.25 | NixOS | `felipe` |
| miskatonic | Felipe's desktop | 100.91.60.55 | CachyOS | `felipe` |
| yuggoth | Intermittently online laptop | 100.120.128.70 | macOS | `felipeafonso` |
| ulthar | Gaming desktop of Felipe's wife; Felipe maintains it over Tailscale and T3 | 100.103.226.64 | CachyOS | `jacque` |
| necronomicon | iPhone | 100.114.0.102 | iOS | none |

Each full name is `<host>.bass-pirarucu.ts.net`. SSH as the user in the
table, using the loaded keys. Yuggoth's account differs from the others, so
name the user whenever yuggoth is either end: `ssh felipeafonso@yuggoth` from
rlyeh or miskatonic, `ssh felipe@miskatonic` from yuggoth. A bare `ssh <host>`
sends the local username, and the other end denies it.

Ulthar's user is `jacque`, never `felipe`: `ssh jacque@ulthar`. It uses
Tailscale SSH, so the tailnet policy decides who gets in, not SSH keys.
`jacque` logs in without a prompt. `root` prints a
`https://login.tailscale.com/a/...` link and waits for Felipe to approve it in a
browser, which looks like a hang. Use `jacque` with sudo instead. On rlyeh the
password is in `/run/secrets/ulthar-sudo-password`. Pipe it in and never print
it:

```sh
ssh jacque@ulthar "sudo -S -p '' <command>" < /run/secrets/ulthar-sudo-password
```

It is his wife's machine and she may be gaming on it, so ask before a restart or
heavy work.

Read-only inspection is allowed. Editing, installation, and restarts on another
machine must be included in the user's task. Report what you changed there. Do
not make rlyeh depend on another machine being online.

Keep long-running or scheduled work on rlyeh. Read `previews.md` in this
directory before starting processes. When a file needs to reach Felipe's
desktop, copy it to an appropriate location on miskatonic and report the path.

Rlyeh's source is `~/code/personal/personal-server` on rlyeh. Read that repo's
instructions before changing it. After an authorized merge and deployment:

```sh
ssh felipe@rlyeh 'sudo nixos-rebuild switch --flake ~/code/personal/personal-server#rlyeh'
```

The desktop's source is `~/code/personal/personal-desktop` on miskatonic.
Use `./export_current --agents-only` for agent files, and a full export only
when the task includes the other desktop configurations. Laptop configuration
lives in personal-laptop; verify its current checkout before using it.

On rlyeh, `modules/network.nix` trusts `tailscale0`. Dev previews do not need
new firewall holes. SSH is key-only, with root login disabled. Docker ports
bind on `0.0.0.0`; inspect the current firewall if exposure matters to the task
rather than assuming every interface or future configuration is identical.

`tailscale serve` can provide HTTPS within the tailnet. Inspect existing
routes before changing them. Miskatonic serves `x86sim` on tailnet HTTPS port
8443 (`https://miskatonic.bass-pirarucu.ts.net:8443`, MCP at `/mcp`; see
`ios-sim.md`) alongside port 443. Never enable `tailscale funnel`, run
`tailscale up/down/logout`, or change ACLs without an explicit request.
Never modify T3 Code's service, relay, port 3773, or `~/.t3` on either host.
