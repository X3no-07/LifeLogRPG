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
# Pages 单文件上限 25MB，wasm 38MB 须 gzip；不能用 Content-Encoding 头（Cloudflare 会再压一层），
# 改为 .wasm.gz 资产 + 页面内 fetch 拦截用 DecompressionStream 解压。
gzip -9 -c web-export/index.wasm > web-export/index.wasm.gz
rm web-export/index.wasm
printf '/*\n  Cross-Origin-Opener-Policy: same-origin\n  Cross-Origin-Embedder-Policy: require-corp\n' > web-export/_headers
python3 - <<'PY'
s = open('web-export/index.html').read()
inject = """<script>
(function(){const origFetch=window.fetch.bind(window);window.fetch=async function(input,init){const url=typeof input==='string'?input:input.url;if(url.endsWith('index.wasm')){const r=await origFetch(url+'.gz',init);const ds=new DecompressionStream('gzip');return new Response(r.body.pipeThrough(ds),{headers:{'Content-Type':'application/wasm'}});}return origFetch(input,init);};})();
</script>
"""
s = s.replace('</head>', inject + '</head>', 1)
open('web-export/index.html', 'w').write(s)
PY
ls -lh web-export
