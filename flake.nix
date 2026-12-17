{
  description = "rlyeh — headless agent-focused personal server";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

    # Only Home Assistant comes from here: 2026.12.2 replaces the vulnerable
    # orjson, and the main nixpkgs pin is older. Remove this input, and the
    # package line in modules/home-automation.nix, once that pin has it.
    nixpkgs-home-assistant.url = "github:NixOS/nixpkgs/0e38b80e89954d74990f056730ca713b6d95cdd6";

    disko = {
      url = "github:nix-community/disko";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    home-manager = {
      url = "github:nix-community/home-manager";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    sops-nix = {
      url = "github:Mic92/sops-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    # Private sops-encrypted secrets, shared across machines. The
    # github.com-secrets host alias (modules/network.nix) makes rlyeh
    # authenticate with its host key, registered as a read-only deploy key.
    secrets = {
      url = "git+ssh://git@github.com-secrets/FelipeAfonso/secrets.git";
      flake = false;
    };
  };

  outputs = inputs@{ nixpkgs, disko, home-manager, sops-nix, ... }: {
    nixosConfigurations.rlyeh = nixpkgs.lib.nixosSystem {
      system = "x86_64-linux";
      specialArgs = { inherit inputs; };
      modules = [
        disko.nixosModules.disko
        sops-nix.nixosModules.sops
        home-manager.nixosModules.home-manager
        ./hosts/rlyeh
      ];
    };
  };
}
