{ pkgs, library, catalog, ids }:
let
  resolve = id:
    let
      s = catalog.${id} or (throw "Unknown skill: ${id}");
      path = s.local or s.path;
      root = if s ? local then library else
        assert builtins.match "[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9._-]*" s.repo != null
          && builtins.match "[0-9a-f]{40}" s.rev != null || throw "Invalid GitHub pin: ${id}";
        pkgs.fetchzip {
          url = "https://github.com/${s.repo}/archive/${s.rev}.tar.gz";
          inherit (s) hash;
        };
    in
    assert builtins.match "[.]?[A-Za-z0-9_][A-Za-z0-9._-]*(/[.]?[A-Za-z0-9_][A-Za-z0-9._-]*)*" path != null
      || throw "Unsafe skill path for ${id}: ${path}";
    "${root}/${path}";
in
assert builtins.length ids == builtins.length (pkgs.lib.unique ids) || throw "Duplicate skill selection";
pkgs.lib.genAttrs ids resolve
