# Home automation: Zigbee2MQTT on the Sonoff dongle, Mosquitto between the
# services, Home Assistant for the apps and automations.
#
# This repo is public. Rooms, device names and automations live in the private
# FelipeAfonso/shoggoth repo and in the services' own state, not here.
#
#   https://casa.felipeafonso.com  Home Assistant
#   https://shog.felipeafonso.com  Zigbee2MQTT panel (no login of its own)
#
# Both names resolve to the tailnet address, so only tailnet devices reach
# them. Nothing is opened to the internet. On the LAN, only the Matter bridge
# and Tuya local discovery ports are open.
#
# Restore: stop the service, untar ~/backups/home-automation/<latest> into /,
# start it. The Zigbee network key is also in the secrets repo.
{ config, inputs, lib, pkgs, ... }:

let
  tailnetAddress = "100.91.212.25";
  homeDomain = "casa.felipeafonso.com";
  zigbeeDomain = "shog.felipeafonso.com";
  zigbeePort = 8098;
  lanInterface = "enp2s0";
  dongle = "/dev/serial/by-id/usb-Itead_Sonoff_Zigbee_3.0_USB_Dongle_Plus_V2_76082f47d7a0f011aac32881bb936ffa-if00-port0";
  backupDir = "/home/felipe/backups/home-automation";
  haPkgs = inputs.nixpkgs-home-assistant.legacyPackages.${pkgs.stdenv.hostPlatform.system};

  # Replacements for the icons Home Assistant ships, under the same names, so
  # "Add to Home Screen" on the iPhone gets the shoggoth.
  manifest = pkgs.writeText "manifest.json" (builtins.toJSON {
    name = "Casa";
    short_name = "Casa";
    id = "/?homescreen=1";
    start_url = "/?homescreen=1";
    display = "standalone";
    lang = "pt-BR";
    background_color = "#16201e";
    theme_color = "#16201e";
    icons = map (size: {
      src = "/static/icons/favicon-${size}.png";
      sizes = size;
      type = "image/png";
      purpose = "any";
    }) [ "192x192" "384x384" "512x512" "1024x1024" ];
  });
  icons = pkgs.runCommand "shoggoth-icons" { nativeBuildInputs = [ pkgs.librsvg pkgs.imagemagick ]; } ''
    mkdir $out
    for size in 16 32 192 384 512 1024; do
      rsvg-convert -w $size -h $size ${./home-automation/icon.svg} -o $out/favicon-''${size}x''${size}.png
    done
    rsvg-convert -w 180 -h 180 ${./home-automation/icon.svg} -o $out/favicon-apple-180x180.png
    cp $out/favicon-apple-180x180.png $out/apple-touch-icon.png
    magick $out/favicon-16x16.png $out/favicon-32x32.png $out/favicon.ico
    cp ${manifest} $out/manifest.json
  '';

  # Home Assistant ignores `http:` in YAML after its first start and takes it
  # only as a trial: unless someone confirms it in the UI within five minutes,
  # it goes back to the defaults and answers Caddy with 400. Its own storage
  # file, with these values as "stable", skips the trial.
  httpSettings = pkgs.writeText "home-assistant-http.json" (builtins.toJSON {
    version = 3;
    minor_version = 2;
    key = "http";
    data = {
      stable = {
        server_host = [ "127.0.0.1" ];
        server_port = 8123;
        use_x_forwarded_for = true;
        trusted_proxies = [ "127.0.0.1/32" ];
        cors_allowed_origins = [ "https://cast.home-assistant.io" ];
        login_attempts_threshold = -1;
        ip_ban_enabled = true;
        ssl_profile = "intermediate_v6";
        ssl_peer_certificate_remote = false;
        use_x_frame_options = true;
        created_at = "2026-12-17T00:00:00+00:00";
        error = null;
        error_message = null;
      };
      pending = null;
      yaml_migration_done = true;
    };
  });
in
{
  sops.secrets = {
    # `network_key: [..16 bytes..]`, read through Zigbee2MQTT's !secret syntax.
    zigbee2mqtt-secret = {
      sopsFile = "${inputs.secrets}/home-rlyeh.yaml";
      owner = "zigbee2mqtt";
      path = "/var/lib/zigbee2mqtt/secret.yaml";
      restartUnits = [ "zigbee2mqtt.service" ];
    };
    # VERCEL_API_TOKEN and VERCEL_TEAM_ID, for the DNS-01 challenge. The
    # token must be a classic one from the dashboard: the CLI cannot mint it.
    acme-vercel-env.sopsFile = "${inputs.secrets}/home-rlyeh.yaml";
    # Long-lived Home Assistant token, for the Matter bridge.
    matter-hub-token = {
      sopsFile = "${inputs.secrets}/matter-rlyeh.yaml";
      restartUnits = [ "home-assistant-matter-hub.service" ];
    };
  };

  services.mosquitto = {
    enable = true;
    # Loopback only, and both clients run on this host, so no accounts.
    listeners = [{
      address = "127.0.0.1";
      port = 1883;
      omitPasswordAuth = true;
      settings.allow_anonymous = true;
      acl = [ "topic readwrite #" ];
    }];
  };

  services.zigbee2mqtt = {
    enable = true;
    settings = {
      version = 5;
      mqtt.server = "mqtt://127.0.0.1:1883";
      serial = {
        port = dongle;
        adapter = "ember";
        baudrate = 115200;
        rtscts = false;
      };
      # Changing channel, pan_id, ext_pan_id or the key forms a new network,
      # and every wall switch has to be paired again by hand.
      advanced = {
        channel = 11;
        pan_id = 47448;
        ext_pan_id = [ 247 241 134 227 24 25 208 158 ];
        network_key = "!secret.yaml network_key";
        log_output = [ "console" ];
      };
      frontend = {
        enabled = true;
        host = "127.0.0.1";
        port = zigbeePort;
        url = "https://${zigbeeDomain}";
      };
    };
  };
  systemd.services.zigbee2mqtt = {
    after = [ "mosquitto.service" ];
    wants = [ "mosquitto.service" ];
    # It exits when the dongle is unplugged. Keep retrying until it is back.
    startLimitIntervalSec = 0;
    serviceConfig.Restart = lib.mkForce "always";
  };

  services.home-assistant = {
    enable = true;
    # Same override as the module's default package.
    package = haPkgs.home-assistant.overrideAttrs {
      doInstallCheck = false;
    };
    customComponents = [
      haPkgs.home-assistant-custom-components.tuya_local
    ];
    extraComponents = [
      "google_translate"
      "isal"
      "met"
      "mqtt"
      "radio_browser"
    ];
    config = {
      default_config = { };
      # Any core setting here, time zone included, locks the location, language
      # and units in the UI. They are private, so onboarding sets them.
      homeassistant.time_zone = null;
      # Editable from the UI, stored next to the rest of its state.
      "automation ui" = "!include automations.yaml";
      "scene ui" = "!include scenes.yaml";
      "script ui" = "!include scripts.yaml";
      # Tells yog what stopped answering, or that it is fine again.
      # `yog_home_authorization` ("Bearer <YOG_HOME_TOKEN>") lives in
      # /var/lib/hass/secrets.yaml, with the rest of the state and its backup.
      rest_command.yog_casa = {
        url = "https://yog.felipeafonso.com/api/home";
        method = "post";
        timeout = 15;
        headers.authorization = "!secret yog_home_authorization";
        content_type = "application/json";
        payload = "{{ {'id': id, 'problem': problem} | to_json }}";
      };
    };
  };
  # The first step is for the first start only. After that the file belongs to
  # Home Assistant.
  systemd.services.home-assistant.preStart = ''
    if [ ! -e /var/lib/hass/.storage/http ]; then
      mkdir -p /var/lib/hass/.storage
      install -m 0600 ${httpSettings} /var/lib/hass/.storage/http
    fi
    # Home Assistant does not start when a `!secret` is missing. With this
    # placeholder it does, and yog refuses the reports until the real one is in.
    if ! grep -qs '^yog_home_authorization:' /var/lib/hass/secrets.yaml; then
      [ -e /var/lib/hass/secrets.yaml ] || install -m 0600 /dev/null /var/lib/hass/secrets.yaml
      echo 'yog_home_authorization: "Bearer unset"' >> /var/lib/hass/secrets.yaml
    fi
  '';
  systemd.tmpfiles.rules = [
    "f /var/lib/hass/automations.yaml 0600 hass hass - []"
    "f /var/lib/hass/scenes.yaml 0600 hass hass - []"
    "f /var/lib/hass/scripts.yaml 0600 hass hass - {}"
    "d ${backupDir} 0700 root root -"
  ];

  # Publishes chosen Home Assistant entities to Alexa as Matter devices. Which
  # ones, and the pairing, live in /var/lib/private/home-assistant-matter-hub.
  # The web interface shows the pairing code, so it answers on loopback only.
  services.home-assistant-matter-hub = {
    enable = true;
    accessTokenFile = config.sops.secrets.matter-hub-token.path;
    settings = {
      homeAssistantUrl = "http://127.0.0.1:8123";
      httpIpWhitelist = [ "127.0.0.1" "::1" "::ffff:127.0.0.1" ];
      mdnsNetworkInterface = lanInterface;
    };
  };
  systemd.services.home-assistant-matter-hub = {
    after = [ "home-assistant.service" ];
    serviceConfig = {
      Restart = "always";
      RestartSec = 10;
    };
  };
  # Matter and mDNS (Alexa only finishes pairing on 5540), plus Tuya local
  # discovery broadcasts (6666, 6667, and 7000 for protocol 3.5).
  networking.firewall.interfaces.${lanInterface}.allowedUDPPorts = [ 5353 5540 6666 6667 7000 ];

  # The names point at a private address, so Let's Encrypt can only validate
  # them through DNS, which Vercel hosts.
  security.acme = {
    acceptTerms = true;
    certs.${homeDomain} = {
      extraDomainNames = [ zigbeeDomain ];
      dnsProvider = "vercel";
      environmentFile = config.sops.secrets.acme-vercel-env.path;
      group = "caddy";
      reloadServices = [ "caddy.service" ];
    };
  };

  services.caddy = {
    enable = true;
    virtualHosts.${homeDomain} = {
      useACMEHost = homeDomain;
      listenAddresses = [ tailnetAddress ];
      extraConfig = ''
        @icons path /static/icons/favicon.ico /static/icons/favicon-*.png
        handle @icons {
          uri strip_prefix /static/icons
          root * ${icons}
          file_server
        }
        handle /manifest.json {
          root * ${icons}
          header Content-Type application/manifest+json
          file_server
        }
        handle {
          reverse_proxy 127.0.0.1:8123
        }
      '';
    };
    virtualHosts.${zigbeeDomain} = {
      useACMEHost = homeDomain;
      listenAddresses = [ tailnetAddress ];
      extraConfig = ''
        @icons path /assets/apple-touch-icon-*.png /assets/favicon-96x96-*.png
        handle @icons {
          rewrite * /apple-touch-icon.png
          root * ${icons}
          file_server
        }
        handle {
          reverse_proxy 127.0.0.1:${toString zigbeePort}
        }
      '';
    };
  };

  # Pairings, accounts and automations. The recorder database is only history
  # and can be large, so it stays out. Archives hold keys: root only.
  systemd.services.home-automation-backup = {
    description = "Back up Zigbee2MQTT and Home Assistant state";
    path = [ pkgs.gnutar pkgs.gzip pkgs.coreutils pkgs.findutils ];
    serviceConfig = {
      Type = "oneshot";
      UMask = "0077";
      Nice = 10;
    };
    script = ''
      out=${backupDir}/home-automation-$(date -u +%Y%m%dT%H%MZ).tar.gz
      trap 'rm -f "$out.partial"' EXIT
      # Exit status 1 means a file changed while it was read, which is fine
      # for live JSON state. Anything above is a real failure.
      tar -C / -czf "$out.partial" \
        --exclude='home-assistant_v2.db*' --exclude='*.log*' \
        var/lib/zigbee2mqtt var/lib/hass \
        var/lib/private/home-assistant-matter-hub || [ $? -eq 1 ]
      mv "$out.partial" "$out"
      find ${backupDir} -name 'home-automation-*.tar.gz' -mtime +14 -delete
    '';
  };
  systemd.timers.home-automation-backup = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "03:30";
      Persistent = true;
    };
  };
}
