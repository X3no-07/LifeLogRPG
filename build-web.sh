#!/bin/bash
set -e
cd "$(dirname "$0")"
GODOT_VER=4.7-stable
curl -sL -o /tmp/godot.zip "https://github.com/godotengine/godot/releases/download/${GODOT_VER}/Godot_v${GODOT_VER}_linux.x86_64.zip"
unzip -o -q /tmp/godot.zip -d /tmp/godot
chmod +x /tmp/godot/Godot_v${GODOT_VER}_linux.x86_64
curl -sL -o /tmp/templates.tpz "https://github.com/godotengine/godot/releases/download/${GODOT_VER}/Godot_v${GODOT_VER}_export_templates.tpz"
mkdir -p ~/.local/share/godot/export_templates/4.7.stable
cd ~/.local/share/godot/export_templates/4.7.stable
unzip -o -q -j /tmp/templates.tpz 'templates/web_nothreads_release.zip' 'templates/web_release.zip' 'templates/version.txt'
cd -
mkdir -p web-export
/tmp/godot/Godot_v${GODOT_VER}_linux.x86_64 --headless --export-release Web web-export/index.html
gzip -9 -c web-export/index.wasm > web-export/index.wasm.gz
mv web-export/index.wasm.gz web-export/index.wasm
printf '/*\n  Cross-Origin-Opener-Policy: same-origin\n  Cross-Origin-Embedder-Policy: require-corp\n/index.wasm\n  Content-Encoding: gzip\n  Content-Type: application/wasm\n' > web-export/_headers
WASM_GZ_SIZE=$(stat -c%s web-export/index.wasm)
sed -i -E "s/\"index\.wasm\":[0-9]+/\"index.wasm\":${WASM_GZ_SIZE}/" web-export/index.html
ls -lh web-export
