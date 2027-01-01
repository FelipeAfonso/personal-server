{ pkgs, ... }:

{
  nix.settings = {
    experimental-features = [ "nix-command" "flakes" ];
    trusted-users = [ "root" "felipe" ];
    # Trigger automatic GC during builds if free disk drops below 20 GiB.
    min-free = 20 * 1024 * 1024 * 1024;
    max-free = 40 * 1024 * 1024 * 1024;
  };
  nix.gc = {
    automatic = true;
    dates = "weekly";
    options = "--delete-older-than 14d";
  };
  nix.optimise.automatic = true;

  nixpkgs.config.allowUnfree = true;

  time.timeZone = "America/Sao_Paulo";
  i18n.defaultLocale = "en_US.UTF-8";

  zramSwap.enable = true;
  services.fstrim.enable = true;
  services.smartd.enable = true;
  # Read everything back once a month and verify checksums. Power cuts can
  # damage data that nothing reads for weeks. One mount covers all subvolumes.
  # 08:00 stays clear of the Sunday maintenance and hygiene runs.
  services.btrfs.autoScrub = {
    enable = true;
    fileSystems = [ "/" ];
    interval = "*-*-01 08:00:00";
  };
  services.journald.settings.Journal = {
    SystemMaxUse = "500M";
    MaxRetentionSec = "1month";
  };

  environment.systemPackages = with pkgs; [
    git
    curl
    wget
    htop
    tree
    ripgrep
  ];
}
