# Cria o aplicativo sozinho: publica no GitHub, espera compilar e baixa o APK para a pasta Download.
import os, subprocess, sys
sys.path.insert(0, os.path.expanduser("~/agente"))
import agente as A
import extras as X

URL = "https://github.com/settings/tokens/new?scopes=repo,workflow&description=AgenteAnalisador"
raiz = sys.argv[1]
cfg = A.load(A.CFG, {"keys": []})
tok = cfg.get("github_token")
user = X.gh_validar(tok) if tok else None
while not user:
    print("\nPreciso de uma permissão do GitHub (só na primeira vez).")
    print("Vou abrir a página: toque em 'Generate token' lá embaixo, copie o código e volte aqui.")
    subprocess.run(["termux-open-url", URL])
    tok = input("Cole o código aqui e aperte Enter: ").strip()
    user = X.gh_validar(tok)
    if not user:
        print("❌ Código inválido. Vamos de novo.")
cfg["github_token"] = tok
A.save(A.CFG, cfg)
print(f"✅ GitHub conectado como {user}")
pasta_dl = os.path.expanduser("~/storage/downloads")
destino = (pasta_dl if os.path.isdir(pasta_dl) else os.path.expanduser("~")) + "/AgenteAnalisador.apk"
try:
    X.construir_e_baixar(raiz, "agente-analisador", destino)
except SystemExit as e:
    print("\n❌", e.code); sys.exit(1)
print(f"\n🎉 Pronto! O aplicativo está em: {destino}")
print("Vou abrir o instalador. Se o Android pedir, permita instalar apps do Termux.")
subprocess.run(["termux-open", destino])
