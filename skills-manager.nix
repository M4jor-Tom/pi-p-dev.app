{ lib
, stdenv
, fetchurl
, autoPatchelfHook
, xz
, zlib
, cairo
, gdk-pixbuf
, glib
, gtk3
, libsoup_3
, pango
, webkitgtk_4_1
}:

let
  assets = {
    x86_64-linux = {
      name = "Linux-x64";
      sha256 = "eec6e7b33f67a9130f08ba933ddf726a98cf1db2b792c64b95d9730949275988";
    };
    aarch64-linux = {
      name = "Linux-arm64";
      sha256 = "65a8ea7c7b58b674a4ce38106960c26e7d80809aa623e03a4676cbc20b566bc7";
    };
    x86_64-darwin = {
      name = "macOS-x64";
      sha256 = "306855b4a77f794940c1c5b015ffa39394729955c971735534a92f4669fa460c";
    };
    aarch64-darwin = {
      name = "macOS-arm64";
      sha256 = "1001d20867c0e1c154e31dd908122a013f84a497d94026515aa9b09eb913e5d9";
    };
  };
  asset = assets.${stdenv.hostPlatform.system};
in
stdenv.mkDerivation rec {
  pname = "skills-manager-cli";
  version = "1.51.0";

  src = fetchurl {
    url = "https://github.com/xingkongliang/skills-manager/releases/download/v${version}/${pname}-${asset.name}";
    inherit (asset) sha256;
  };
  dontUnpack = true;
  dontStrip = true;

  nativeBuildInputs = lib.optional stdenv.hostPlatform.isLinux autoPatchelfHook;
  buildInputs = lib.optionals stdenv.hostPlatform.isLinux [ xz zlib stdenv.cc.cc.lib ]
    # Only the Linux-arm64 CLI links GTK and WebKit directly.
    ++ lib.optionals (stdenv.hostPlatform.system == "aarch64-linux") [
      cairo gdk-pixbuf glib gtk3 libsoup_3 pango webkitgtk_4_1
    ];

  installPhase = ''
    runHook preInstall
    install -Dm755 "$src" "$out/bin/${pname}"
    runHook postInstall
  '';

  meta = {
    mainProgram = pname;
    platforms = builtins.attrNames assets;
  };
}
