#!/data/data/com.termux/files/usr/bin/bash
# Faz tudo sozinho: prepara o Termux, cria o aplicativo e baixa o APK.
cd "$(dirname "$0")" || exit 1
RAIZ="$(pwd)"
echo "== 1/2 Preparando o Termux (pode demorar) =="
termux-setup-storage; sleep 6
bash termux/instalar.sh || { echo "❌ Falhou ao preparar o Termux."; exit 1; }
echo "== 2/2 Criando o aplicativo =="
python termux/construir_apk.py "$RAIZ"
