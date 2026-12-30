{ lib
, stdenv
, writeShellApplication
, mkManifest
, skills-manager-cli
, pi-coding-agent
, git
, gh
, glab
, nodejs
, bun
, ripgrep
, fd
, jq
, yq-go
, uv
, python3
, rtk
, graphify
, markitdown
, pandoc
, poppler-utils
, yt-dlp
, wl-clipboard
, profileName ? "pi-p-dev"
}:

let
  profile = lib.removePrefix "pi-" profileName;
  entries = dir: map (name: "${dir}/${name}") (builtins.attrNames (builtins.readDir (./. + "/${dir}")));
  manifest = mkManifest {
    inherit profile;
    settings = {
      defaultThinkingLevel = "xhigh";
      defaultProjectTrust = "ask";
      enableSkillCommands = true;
      theme = "dark";
      extensions = [ "-builtin:mcp" ]; # The pinned MCP adapter owns /mcp.
    };
    files = lib.genAttrs ([ "AGENTS.md" "mcp.json" ]
      ++ lib.concatMap entries [ "rules" "extensions" "prompts" ]) (name: ./. + "/${name}");
  };
in
writeShellApplication {
  name = profileName;
  passthru = { inherit manifest; };

  runtimeInputs = [
    pi-coding-agent
    skills-manager-cli
    git
    gh
    glab
    nodejs
    bun
    ripgrep
    fd
    jq
    yq-go
    uv
    python3
    rtk
    graphify
    markitdown
    pandoc
    poppler-utils
    yt-dlp
  ] ++ lib.optionals stdenv.hostPlatform.isLinux [ wl-clipboard ];

  text = ''
    for arg in "$@"; do
      case "$arg" in
        --) break ;;
        --agent-dir|--agent-dir=*) echo 'Profile owns --agent-dir' >&2; exit 2 ;;
      esac
    done
    export PI_CODING_AGENT_DIR="$HOME/.agents-${profile}"
    unset PI_CODING_AGENT_SESSION_DIR
    # Imported helpers must not add bytecode to verified shared skill trees.
    export PYTHONDONTWRITEBYTECODE=1
    python3 ${./profile.py} ${manifest}
    exec pi "$@"
  '';

  meta = {
    description = "pi coding agent running the ${profileName} profile";
    homepage = "https://github.com/M4jor-Tom/${profileName}.app";
    mainProgram = profileName;
    platforms = lib.platforms.unix;
  };
}
