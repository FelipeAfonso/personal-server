# Scheduled weekly storage hygiene for rlyeh.
#
# Prevents quiet disk creep from T3 worktrees, package/compiler caches, and
# stale Docker images/build cache without touching running services, stopped
# containers, active worktrees, or allowlisted base images (swift:*).
#
# Run dry-run: rlyeh-storage-hygiene --dry-run
# Run now:     sudo systemctl start rlyeh-storage-hygiene
# Logs:        journalctl -u rlyeh-storage-hygiene
{ pkgs, ... }:

let
  settings = pkgs.writeText "rlyeh-storage-hygiene.json" (builtins.toJSON {
    home = "/home/felipe";
    worktreesRoot = "/home/felipe/.t3/worktrees";
    stateDir = "/home/felipe/.local/state/rlyeh-storage-hygiene";
    worktreeRemoveDays = 14;
    artifactStripDays = 7;
    bunCacheMaxAgeDays = 14;
    bunCacheMaxBytes = 5 * 1024 * 1024 * 1024;
    npmMaxBytes = 3 * 1024 * 1024 * 1024;
    npxMaxAgeDays = 14;
    goBuildMaxBytes = 3 * 1024 * 1024 * 1024;
    gradleMaxAgeDays = 30;
    gradleTrimAgeDays = 7;
    gradleMaxBytes = 5 * 1024 * 1024 * 1024;
    dockerBuildCacheUntil = "168h";
    dockerImageMaxAgeDays = 30;
    dockerKeepImages = [ "swift:*" ];
    diskHighWaterPercent = 75.0;
  });
  hygieneTool = pkgs.writeShellApplication {
    name = "rlyeh-storage-hygiene";
    runtimeInputs = with pkgs; [ python3 git docker go coreutils ];
    text = ''
      exec python3 ${./storage-hygiene/hygiene.py} --config ${settings} "$@"
    '';
  };
in
{
  environment.systemPackages = [ hygieneTool ];

  systemd.services.rlyeh-storage-hygiene = {
    description = "Weekly storage hygiene for worktrees, caches, and Docker";
    after = [ "docker.service" ];
    wants = [ "docker.service" ];
    serviceConfig = {
      Type = "oneshot";
      User = "felipe";
      Group = "users";
      SupplementaryGroups = [ "docker" ];
      ExecStart = "${hygieneTool}/bin/rlyeh-storage-hygiene";
      TimeoutStartSec = "30min";
      Nice = 10;
      IOSchedulingClass = "idle";
    };
  };

  systemd.timers.rlyeh-storage-hygiene = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      # Sunday 04:30 local time, after Turso daily backup (03:00) and nix-optimise (04:05).
      OnCalendar = "Sun *-*-* 04:30:00 America/Sao_Paulo";
      Persistent = true;
      RandomizedDelaySec = "15min";
    };
  };
}
