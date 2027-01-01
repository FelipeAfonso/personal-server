{ config, lib, pkgs, ... }:

let
  tstackSkills = builtins.filter
    (name: builtins.pathExists (./agents/skills/tstack + "/${name}/SKILL.md"))
    (builtins.attrNames (builtins.readDir ./agents/skills/tstack));

  # Skills vendored into the repo so a fresh install has them. Claude Code
  # reads ~/.claude/skills, opencode reads ~/.agents/skills, and antigravity
  # reads ~/.gemini/config/skills (T3 Code links its Antigravity config there).
  # Other entries in those dirs (installed with `npx skills add ...`) are
  # left alone.
  sharedSkills = {
    unslop = ./agents/skills/unslop;
    nyarlathotep = ./agents/skills/nyarlathotep;
    # The PR review step: reviewer script, usage reader, and their tests.
    pr-review = ./agents/skills/pr-review;
  } // lib.genAttrs tstackSkills (name: ./agents/skills/tstack + "/${name}");

  # Files Antigravity agents open. Its file tools resolve symlinks and refuse
  # every path under /nix/store, so these are copied by agents/install-files.py
  # on activation instead of linked through home.file.
  copiedAgentFiles = {
    ".gemini/config/AGENTS.md" = pkgs.writeText "antigravity-AGENTS.md" (
      builtins.readFile ./agents/antigravity-global.md
      + "\n"
      + builtins.readFile ./agents/models.md
      + "\n"
      + builtins.readFile ./agents/workflow.md
      + "\n"
      + builtins.readFile ./agents/rlyeh-agents.md
    );
    ".agents/references" = ./agents/references;
    ".claude/skills/plan-html-workflow" = ./agents/skills/plan-html-workflow;
  } // lib.concatMapAttrs (name: source: {
    ".claude/skills/${name}" = source;
    ".agents/skills/${name}" = source;
    ".gemini/config/skills/${name}" = source;
  }) sharedSkills;
in
{
  home.username = "felipe";
  home.homeDirectory = "/home/felipe";
  home.stateVersion = "25.11";

  home.packages = with pkgs; [
    neovim # config below manages its own plugins via vim.pack (needs >= 0.12)
    eza
    fzf
    zoxide
    yazi
    starship
  ];

  home.sessionVariables = {
    EDITOR = "nvim";
    PAGER = "less";
    BUN_INSTALL = "$HOME/.bun";
    # Keep the Go module cache out of ~ (default GOPATH is ~/go).
    GOPATH = "$HOME/.local/share/go";
  };

  home.sessionPath = [
    "$HOME/.local/bin"
    "$HOME/.local/share/go/bin"
    "$HOME/.cargo/bin"
    "$HOME/.bun/bin"
  ];

  programs.zsh = {
    enable = true;
    autosuggestion.enable = true;
    syntaxHighlighting.enable = true;
    historySubstringSearch.enable = true;
    history = {
      size = 10000;
      save = 10000;
      share = true;
      ignoreDups = true;
      ignoreSpace = true;
    };
    initContent = builtins.readFile ./zsh/init.zsh;
  };

  # Felipe's shell is zsh. This gives Claude Code's bash (modules/agents.nix)
  # the session variables, such as GOPATH, when its parent process lacks them.
  # PATH still comes from the parent. bashrcExtra runs before the generated
  # .bashrc returns for non-interactive shells, which is how Claude reads it.
  programs.bash = {
    enable = true;
    bashrcExtra = ''
      . "${config.home.sessionVariablesPackage}/etc/profile.d/hm-session-vars.sh"
    '';
  };

  programs.tmux = {
    enable = true;
    extraConfig = builtins.readFile ./tmux/tmux.conf + ''

      run-shell ${pkgs.vimPlugins.tmux-nvim}/tmux.nvim.tmux
    '';
  };

  programs.git = {
    enable = true;
    settings = {
      user.name = "Felipe Afonso";
      user.email = "fmunhozafonso@gmail.com";
      init.defaultBranch = "main";
      # Config is read-only under home-manager, so `gh auth setup-git`
      # can't write this itself; needed for https pushes on headless rlyeh.
      credential."https://github.com".helper = "!gh auth git-credential";
    };
  };

  programs.direnv = {
    enable = true;
    nix-direnv.enable = true;
  };

  services.ssh-agent.enable = true;

  xdg.configFile = {
    "nvim" = {
      source = ./nvim;
      recursive = true;
    };
    "zsh/functions" = {
      source = ./zsh/functions;
      recursive = true;
    };
    "zsh/zsh-colors.sh".source = ./zsh/zsh-colors.sh;
    "starship.toml".source = ./starship/starship.toml;
    "lazygit/config.yml".source = ./lazygit/config.yml;
    "tmux/tmux-colors.conf".source = ./tmux/tmux-colors.conf;
    "opencode/opencode.json".source = ./opencode/opencode.json;
    "opencode/tui.json".source = ./opencode/tui.json;
    "opencode/themes" = {
      source = ./opencode/themes;
      recursive = true;
    };
  };

  home.file = {
    ".local/bin/review" = {
      source = ./bin/review;
      executable = true;
    };
    ".local/bin/unreview" = {
      source = ./bin/unreview;
      executable = true;
    };
    # Per-client instructions, shared models and workflow, then machine notes.
    # This repo owns the shared sources. scripts/sync-agent-prompts.py checks
    # or updates the copies in personal-desktop and personal-laptop.
    ".claude/CLAUDE.md".text =
      builtins.readFile ./agents/claude-global.md
      + "\n"
      + builtins.readFile ./agents/models.md
      + "\n"
      + builtins.readFile ./agents/workflow.md
      + "\n"
      + builtins.readFile ./agents/rlyeh-agents.md;
    ".config/opencode/AGENTS.md".text =
      builtins.readFile ./agents/opencode-global.md
      + "\n"
      + builtins.readFile ./agents/models.md
      + "\n"
      + builtins.readFile ./agents/workflow.md
      + "\n"
      + builtins.readFile ./agents/rlyeh-agents.md;
    # Hook scripts referenced by ~/.claude/settings.json. That file stays
    # mutable (Claude Code writes to it at runtime, e.g. /config), so the
    # hooks block in it is set by hand; only the scripts are flake-managed.
    ".claude/hooks/unslop-reminder.sh" = {
      source = ./agents/hooks/unslop-reminder.sh;
      executable = true;
    };
    ".claude/hooks/unslop-stop-gate.py" = {
      source = ./agents/hooks/unslop-stop-gate.py;
      executable = true;
    };
  };

  # After linkGeneration, which removes the links older generations made here.
  home.activation.copyAgentFiles = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    run ${pkgs.python3}/bin/python3 ${./agents/install-files.py} \
      ${pkgs.writeText "agent-files.json" (builtins.toJSON copiedAgentFiles)} \
      --home ${lib.escapeShellArg config.home.homeDirectory} \
      --manifest ${lib.escapeShellArg "${config.xdg.stateHome}/agent-files/manifest.json"}
  '';
}
