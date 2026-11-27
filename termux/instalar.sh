#!/data/data/com.termux/files/usr/bin/bash
# Rode UMA vez dentro do Termux, na pasta onde estão estes arquivos.
set -e
pkg update -y
pkg install python ffmpeg termux-api nodejs openjdk-21 procps python-numpy -y
pip install requests yt-dlp trimesh
mkdir -p ~/.termux ~/agente
sed -i '/allow-external-apps/d' ~/.termux/termux.properties 2>/dev/null || true
echo "allow-external-apps=true" >> ~/.termux/termux.properties
# JAR do JADX usado pelo REA (SHA-256 oficial fixado pelo REA)
mkdir -p ~/.local/share/rea/android && cd ~/.local/share/rea/android
curl -fL -o jadx-headless-mcp-0.7.1-all.jar https://github.com/1013503897/jadx-headless-mcp/releases/download/v0.7.1/jadx-headless-mcp-0.7.1-all.jar
echo '6e5eacf500b64292bfb73c49797c1958f6ee44646e43e868039ae7feb573ff75  jadx-headless-mcp-0.7.1-all.jar' | sha256sum -c -
cd - >/dev/null
D="$(cd "$(dirname "$0")" && pwd)"
cp "$D"/*.py ~/agente/
cp -r "$D/modelo" ~/agente/
termux-reload-settings || true
echo "✅ Pronto! Agora instale o APK e abra o app."
