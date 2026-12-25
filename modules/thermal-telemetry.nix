# Lightweight thermal and power telemetry for rlyeh.
#
# Logs CPU Tctl, GPU edge, GPU utilization, NVMe composite temperature, APU PPT
# wattage, and load average to journald every 15 seconds. Normal samples log at
# info (no forced fsync on the SSD). Samples at or above critical thresholds
# log at crit, which makes systemd-journald fsync immediately so the final
# temperature ramp survives an abrupt power-off.
#
# Snapshot now: rlyeh-thermal-log --once
# Live tail:    journalctl -u rlyeh-thermal-log -f
# Hot events:   journalctl -u rlyeh-thermal-log -p warning
{ pkgs, ... }:

let
  thermalTool = pkgs.writeShellApplication {
    name = "rlyeh-thermal-log";
    runtimeInputs = with pkgs; [ coreutils ];
    text = ''
      shopt -s nullglob

      once=0
      syslog_prefix=0
      interval=15

      while (( $# > 0 )); do
        case "$1" in
          --once)
            once=1
            shift
            ;;
          --syslog-prefix)
            syslog_prefix=1
            shift
            ;;
          --interval)
            if (( $# < 2 )) || [[ ! "$2" =~ ^[1-9][0-9]*$ ]]; then
              echo "usage: rlyeh-thermal-log [--once] [--syslog-prefix] [--interval SECONDS]" >&2
              exit 2
            fi
            interval="$2"
            shift 2
            ;;
          *)
            echo "usage: rlyeh-thermal-log [--once] [--syslog-prefix] [--interval SECONDS]" >&2
            exit 2
            ;;
        esac
      done

      find_hwmon() {
        local target=$1 dir name
        for dir in /sys/class/hwmon/hwmon*; do
          if [[ -r "$dir/name" ]] && IFS= read -r name < "$dir/name" && [[ "$name" == "$target" ]]; then
            printf '%s\n' "$dir"
            return 0
          fi
        done
        return 1
      }

      find_gpu_busy() {
        local path
        for path in /sys/class/drm/card*/device/gpu_busy_percent; do
          if [[ -r "$path" ]]; then
            printf '%s\n' "$path"
            return 0
          fi
        done
        return 1
      }

      read_int() {
        local path=$1 val
        if [[ -r "$path" ]] && IFS= read -r val < "$path" && [[ "$val" =~ ^-?[0-9]+$ ]]; then
          printf '%s\n' "$val"
          return 0
        fi
        return 1
      }

      fmt_scaled() {
        local val=$1 scale=$2 sign="" abs whole tenth
        if (( val < 0 )); then
          sign="-"
          abs=$(( -val ))
        else
          abs=$val
        fi
        whole=$(( abs / scale ))
        tenth=$(( (abs % scale) / (scale / 10) ))
        printf '%s%d.%d' "$sign" "$whole" "$tenth"
      }

      k10_dir=""
      amdgpu_dir=""
      nvme_dir=""
      gpu_busy_path=""

      resolve_sensors() {
        if [[ -z "$k10_dir" || ! -r "$k10_dir/temp1_input" ]]; then
          k10_dir=$(find_hwmon "k10temp" || true)
        fi
        if [[ -z "$amdgpu_dir" || ! -r "$amdgpu_dir/temp1_input" ]]; then
          amdgpu_dir=$(find_hwmon "amdgpu" || true)
        fi
        if [[ -z "$nvme_dir" || ! -r "$nvme_dir/temp1_input" ]]; then
          nvme_dir=$(find_hwmon "nvme" || true)
        fi
        if [[ -z "$gpu_busy_path" || ! -r "$gpu_busy_path" ]]; then
          gpu_busy_path=$(find_gpu_busy || true)
        fi
      }

      sample_once() {
        resolve_sensors

        local cpu_raw="" gpu_raw="" nvme_raw="" ppt_raw="" gpu_busy_raw=""
        local cpu_str="n/a" gpu_str="n/a" nvme_str="n/a" ppt_str="n/a" gpu_busy_str="n/a"
        local load_str="n/a" l1="" l5="" l15=""
        local level=6

        if [[ -n "$k10_dir" ]] && cpu_raw=$(read_int "$k10_dir/temp1_input"); then
          cpu_str="$(fmt_scaled "$cpu_raw" 1000)C"
          if (( cpu_raw >= 90000 && level > 2 )); then
            level=2
          elif (( cpu_raw >= 80000 && level > 4 )); then
            level=4
          fi
        fi

        if [[ -n "$amdgpu_dir" ]] && gpu_raw=$(read_int "$amdgpu_dir/temp1_input"); then
          gpu_str="$(fmt_scaled "$gpu_raw" 1000)C"
          if (( gpu_raw >= 90000 && level > 2 )); then
            level=2
          elif (( gpu_raw >= 80000 && level > 4 )); then
            level=4
          fi
        fi

        if [[ -n "$gpu_busy_path" ]] && gpu_busy_raw=$(read_int "$gpu_busy_path"); then
          gpu_busy_str="''${gpu_busy_raw}%"
        fi

        if [[ -n "$nvme_dir" ]] && nvme_raw=$(read_int "$nvme_dir/temp1_input"); then
          nvme_str="$(fmt_scaled "$nvme_raw" 1000)C"
          if (( nvme_raw >= 75000 && level > 2 )); then
            level=2
          elif (( nvme_raw >= 65000 && level > 4 )); then
            level=4
          fi
        fi

        if [[ -n "$amdgpu_dir" ]] && ppt_raw=$(read_int "$amdgpu_dir/power1_input"); then
          ppt_str="$(fmt_scaled "$ppt_raw" 1000000)W"
        fi

        if [[ -r /proc/loadavg ]] && IFS=' ' read -r l1 l5 l15 _ < /proc/loadavg; then
          load_str="''${l1},''${l5},''${l15}"
        fi

        local line="cpu=''${cpu_str} gpu=''${gpu_str} gpu_busy=''${gpu_busy_str} nvme=''${nvme_str} ppt=''${ppt_str} load=''${load_str}"
        if (( syslog_prefix )); then
          printf '<%d>%s\n' "$level" "$line"
        else
          printf '%s\n' "$line"
        fi
      }

      if (( once )); then
        sample_once
        exit 0
      fi

      running=1
      sleep_pid=""
      stop_handler() {
        running=0
        if [[ -n "$sleep_pid" ]]; then
          kill "$sleep_pid" 2>/dev/null || true
        fi
      }
      trap stop_handler TERM INT

      while (( running )); do
        sample_once
        (( running )) || break
        sleep "$interval" &
        sleep_pid=$!
        wait "$sleep_pid" || true
        sleep_pid=""
      done
    '';
  };
in
{
  environment.systemPackages = [ thermalTool ];

  systemd.services.rlyeh-thermal-log = {
    description = "Log CPU, GPU, NVMe thermals, power, and load to journald";
    wantedBy = [ "multi-user.target" ];
    after = [ "local-fs.target" ];
    serviceConfig = {
      Type = "simple";
      DynamicUser = true;
      ExecStart = "${thermalTool}/bin/rlyeh-thermal-log --syslog-prefix --interval 15";
      Restart = "always";
      RestartSec = "5s";
      Nice = 10;
      SyslogIdentifier = "rlyeh-thermal-log";
      SyslogLevelPrefix = true;
      NoNewPrivileges = true;
      PrivateTmp = true;
      PrivateNetwork = true;
      ProtectSystem = "strict";
      ProtectHome = true;
      ProtectControlGroups = true;
      ProtectKernelModules = true;
      ProtectKernelLogs = true;
      RestrictNamespaces = true;
      MemoryMax = "32M";
    };
  };
}
