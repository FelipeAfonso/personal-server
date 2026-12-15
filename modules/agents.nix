{ ... }:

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

  # Start Docker after tailscaled on normal boots (paired with ip_nonlocal_bind
  # in modules/network.nix for slow-uplink / power-outage boots where tailscale0
  # gets its IPv4 address after dockerd starts).
  systemd.services.docker = {
    after = [ "tailscaled.service" ];
    wants = [ "tailscaled.service" ];
  };

  # T3 Code server: `bunx t3 connect` (run once, credential in ~felipe/.t3)
  # provisions its OWN self-updating systemd user service (t3code.service,
  # ~/.t3/runtime/service-launcher.mjs) wired to the T3 Connect relay. Don't
  # add a competing system-level server — two instances fight over ~/.t3 and
  # steal the relay tunnel from each other. All the flake needs to provide is
  # lingering, so the user service runs from boot without an SSH session.
  users.users.felipe.linger = true;
}
