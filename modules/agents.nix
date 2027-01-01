{ pkgs, ... }:

{
  # Agent CLIs (claude, agy, opencode) are deliberately NOT installed here:
  # Nix-store binaries are read-only, which breaks T3 Code's provider
  # auto-update. They live user-level instead, where T3's update commands
  # recognize them; on a fresh machine, bootstrap with:
  #   curl -fsSL https://claude.ai/install.sh | bash   # ~/.local/bin/claude
  #   bun i -g opencode-ai                             # ~/.bun/bin/opencode
  #   Antigravity's installer, see antigravity.google/docs/install  # ~/.local/bin/agy
  # Their installers ship generic dynamically-linked binaries, which need
  # nix-ld to run on NixOS.
  programs.nix-ld.enable = true;

  # Claude Code follows $SHELL, and agents write bash. In zsh a glob with no
  # match aborts the command and unquoted variables don't split. Managed
  # settings reach every Claude session, T3's included, and leave the login
  # shell alone. ~/.claude/settings.json can't hold this: Claude rewrites it.
  environment.etc."claude-code/managed-settings.json".source =
    (pkgs.formats.json { }).generate "claude-managed-settings.json" {
      env.CLAUDE_CODE_SHELL = "/run/current-system/sw/bin/bash";
    };

  # NixOS only has /bin/sh, so scripts that start with #!/bin/bash don't run.
  systemd.tmpfiles.rules = [
    "L+ /bin/bash - - - - /run/current-system/sw/bin/bash"
  ];

  # Available for agents to self-isolate risky runs. Cap BuildKit cache size
  # continuously; unused images and stale build cache are pruned weekly by
  # modules/storage-hygiene.nix without touching stopped containers or swift:*.
  virtualisation.docker = {
    enable = true;
    daemon.settings = {
      builder.gc = {
        enabled = true;
        defaultKeepStorage = "10GB";
      };
    };
  };

  # T3 Code server: `bunx t3 connect` (run once, credential in ~felipe/.t3)
  # provisions its OWN self-updating systemd user service (t3code.service,
  # ~/.t3/runtime/service-launcher.mjs) wired to the T3 Connect relay. Don't
  # add a competing system-level server — two instances fight over ~/.t3 and
  # steal the relay tunnel from each other. All the flake needs to provide is
  # lingering, so the user service runs from boot without an SSH session.
  users.users.felipe.linger = true;
}
