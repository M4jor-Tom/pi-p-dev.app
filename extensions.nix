{ pkgs, sources }:
let
  ponytail = builtins.dirOf (builtins.dirOf sources.ponytail);
  native = pkgs.runCommand "pi-native-extensions" { } ''
    ${pkgs.jq}/bin/jq -e '.pi.extensions == ["./pi-extension/index.js"]' ${ponytail}/package.json
    mkdir -p "$out"
    substitute ${ponytail}/hooks/ponytail-instructions.js "$out/ponytail-instructions.js" \
      --replace-fail "__dirname, '..', 'skills', 'ponytail'" "process.env.PI_CODING_AGENT_DIR, 'skills', 'ponytail'"
  '';
in
{
  packages = [
    "npm:pi-hermes-memory@0.13.0"
    "npm:pi-mcp-adapter@7.0.1"
    "npm:pi-subagents@0.90.0"
    "npm:pi-workspace-history@0.5.3"
    "npm:pi-ultra-compact@1.3.0"
  ];
  files = {
    # Pi discovers the extension entry, not the upstream skills registration.
    "extensions/ponytail/package.json" = pkgs.writeText "ponytail.json" (builtins.toJSON {
      pi.extensions = [ "./pi-extension/index.js" ];
    });
    "extensions/ponytail/pi-extension/index.js" = "${ponytail}/pi-extension/index.js";
    "extensions/ponytail/pi-extension/package.json" = "${ponytail}/pi-extension/package.json";
    "extensions/ponytail/hooks/ponytail-config.js" = "${ponytail}/hooks/ponytail-config.js";
    "extensions/ponytail/hooks/ponytail-instructions.js" = "${native}/ponytail-instructions.js";
  };
}
