{ pkgs, inputs, ... }:

{
  imports = [
    ./hardware-configuration.nix
    ./disko.nix
    ../../modules/core.nix
    ../../modules/network.nix
    ../../modules/agents.nix
    ../../modules/dev.nix
    ../../modules/headless-gfx.nix
    ../../modules/secrets.nix
    ../../modules/backups.nix
    ../../modules/maintenance.nix
    ../../modules/storage-hygiene.nix
    ../../modules/home-automation.nix
    ../../modules/thermal-telemetry.nix
  ];

  networking.hostName = "rlyeh";

  boot.loader.systemd-boot.enable = true;
  boot.loader.efi.canTouchEfiVariables = true;

  # Reboot after a hang instead of staying down until someone presses the
  # button. PID 1 feeds the SP5100 hardware watchdog; if it stops for 30 s, the
  # board resets. A kernel panic reboots after 10 s. Neither helps after a power
  # cut: that needs "restore on AC power loss" in the firmware setup.
  systemd.settings.Manager.RuntimeWatchdogSec = "30s";
  boot.kernel.sysctl."kernel.panic" = 10;

  users.users.felipe = {
    isNormalUser = true;
    extraGroups = [ "wheel" "docker" ];
    shell = pkgs.zsh;
    # TTY/KVM login only (SSH is key-only). Change with `passwd` after first boot.
    initialPassword = "cthulhu-fhtagn";
    openssh.authorizedKeys.keys = [
      "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAICE5I6PLbSND+zuRx8RqdCTBBZ3B9Va7SMxIeIviVoWh fmunhozafonso@gmail.com"
      "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHFk0g5eLoar/PykpWXhgJh3suOwLqlCGuQ5OqCFodAR termius-iphone"
      "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIG9R66qFE6vCvA7QuOuF6/JqXQFgZCYTOFk1b846dvN7 yuggoth"
    ];
  };

  # Single-human tailnet-only box; passwordless sudo keeps unattended agent
  # runs from stalling on a prompt. Accepted trade — see README.
  security.sudo.wheelNeedsPassword = false;

  programs.zsh.enable = true;

  home-manager = {
    useGlobalPkgs = true;
    useUserPackages = true;
    # Move aside unmanaged files that collide with managed paths instead of
    # failing activation (e.g. hook scripts installed by hand before the
    # flake started managing ~/.claude/hooks/).
    backupFileExtension = "hm-bak";
    extraSpecialArgs = { inherit inputs; };
    users.felipe = import ../../home/felipe;
  };

  system.stateVersion = "25.11";
}
