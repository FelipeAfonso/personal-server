{ config, ... }:

{
  services.openssh = {
    enable = true;
    openFirewall = false;
    settings = {
      PasswordAuthentication = false;
      KbdInteractiveAuthentication = false;
      PermitRootLogin = "no";
    };
  };

  services.tailscale = {
    enable = true;
    # Accept app connector routes (niterra-egress gives a fixed IP for
    # IP-allowlisted production endpoints). "client" loosens rp_filter so
    # replies on routed prefixes aren't dropped.
    useRoutingFeatures = "client";
    extraSetFlags = [ "--accept-routes" ];
  };

  # Static fallback resolvers. tailscaled (resolvconf mode) snapshots the
  # system resolvers as its MagicDNS upstreams. If it rereads while the uplink
  # flaps and dhcpcd has just dropped its entry, it ends up with none and every
  # public lookup SERVFAILs until tailscaled restarts (2026-12-11). These sit
  # in openresolv's "static" source, so DHCP churn never removes them.
  networking.nameservers = [ "1.1.1.1" "9.9.9.9" ];

  # Allow binding the tailnet IP before tailscaled assigns it on tailscale0.
  # After a power outage or slow DHCP, dockerd can start containers publishing
  # ports on 100.91.212.25 before the uplink is up; without ip_nonlocal_bind
  # the bind fails with EADDRNOTAVAIL and Docker detaches the container from
  # its network across future restarts (2026-12-11, openclaw-gateway).
  boot.kernel.sysctl = {
    "net.ipv4.ip_nonlocal_bind" = 1;
    "net.ipv6.ip_nonlocal_bind" = 1;
  };

  networking.firewall = {
    enable = true;
    trustedInterfaces = [ "tailscale0" ];
    allowedUDPPorts = [ config.services.tailscale.port ];
  };

  # mosh for flaky on-the-go links (UDP range only trusted via tailnet).
  programs.mosh.enable = true;

  # The private secrets repo is fetched during rebuilds via this alias,
  # authenticating with the machine's own host key (a read-only deploy key
  # on GitHub). Plain github.com is untouched so user identities still win.
  programs.ssh.extraConfig = ''
    Host github.com-secrets
      HostName github.com
      User git
      IdentityFile /etc/ssh/ssh_host_ed25519_key
      IdentitiesOnly yes
      HostKeyAlias github.com
  '';
  programs.ssh.knownHosts."github.com".publicKey =
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl";
}
