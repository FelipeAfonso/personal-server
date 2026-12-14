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
    bunCacheMaxBytes = 5 * 1024 * 1024 * 1024;
    npmMaxBytes = 3 * 1024 * 1024 * 1024;
    goBuildMaxBytes = 3 * 1024 * 1024 * 1024;
    gradleMaxAgeDays = 30;
    gradleTrimAgeDays = 7;
    gradleMaxBytes = 5 * 1024 * 1024 * 1024;
    dockerBuildCacheUntil = "168h";
    # Prune images not attached to any container across weekly runs for 30 days.
    # Add long-lived images used only via short-lived `docker run --rm` here.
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
    restartIfChanged = false;
    stopIfChanged = false;
    serviceConfig = {
      Type = "oneshot";
      User = "felipe";
      Group = "users";
      SupplementaryGroups = [ "docker" ];
      ExecStart = "${hygieneTool}/bin/rlyeh-storage-hygiene";
      TimeoutStartSec = "1h";
      Nice = 10;
      IOSchedulingClass = "idle";
    };
  };

  systemd.timers.rlyeh-storage-hygiene = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      # Sunday 06:30 local time, after the 02:00-06:00 weekend maintenance window.
      OnCalendar = "Sun *-*-* 06:30:00 America/Sao_Paulo";
      Persistent = true;
      RandomizedDelaySec = "15min";
    };
  };
}
