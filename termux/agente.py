#!/usr/bin/env python3
# Agente Analisador v0.1 - roda direto no Termux (sem permissão extra: ele JÁ é o Termux)
# Instalar: pkg install python ffmpeg -y && pip install requests yt-dlp
import json, os, re, subprocess, sys, time, glob, tempfile
import requests

HOME = os.path.expanduser("~/agente")
CFG = f"{HOME}/config.json"
MEM = f"{HOME}/memoria.json"
os.makedirs(HOME, exist_ok=True)

# Provedores: link para pegar a chave, URL de validação e modelo padrão (editável)
PROV = {
    "gemini": {"link": "https://aistudio.google.com/apikey", "model": "gemini-2.0-flash"},
    "groq": {"link": "https://console.groq.com/keys", "model": "llama-3.3-70b-versatile"},
    "openrouter": {"link": "https://openrouter.ai/keys", "model": "openrouter/auto"},
}
OPENAI_URL = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
}

def load(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d

def save(p, v):
    json.dump(v, open(p, "w"), ensure_ascii=False, indent=2)

# ---------- Chaves: validar, salvar, rodízio ----------
def validar(prov, key):
    try:
        if prov == "gemini":
            r = requests.get(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}", timeout=20)
        elif prov == "groq":
            r = requests.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=20)
        else:
            r = requests.get("https://openrouter.ai/api/v1/auth/key", headers={"Authorization": f"Bearer {key}"}, timeout=20)
        return r.status_code == 200
    except Exception:
        return False

def add_key(prov):
    if prov not in PROV:
        print("Provedores:", ", ".join(PROV)); return
    cfg = load(CFG, {"keys": []})
    if len(cfg["keys"]) >= 10:
        print("Limite de 10 chaves atingido."); return
    print(f"Pegue sua chave aqui (toque no link): {PROV[prov]['link']}")
    try:
        subprocess.run(["termux-open-url", PROV[prov]["link"]], check=False)
    except Exception:
        pass
    key = input("Cole a chave: ").strip()
    if validar(prov, key):
        cfg["keys"].append({"prov": prov, "key": key, "morta_ate": 0})
        save(CFG, cfg); print("OK ✅ chave válida e salva.")
    else:
        print("❌ Chave inválida ou sem acesso.")

def check_keys():
    cfg = load(CFG, {"keys": []})
    for i, k in enumerate(cfg["keys"]):
        ok = validar(k["prov"], k["key"])
        k["morta_ate"] = 0 if ok else time.time() + 3600
        print(i + 1, k["prov"], "OK ✅" if ok else "falhou ❌")
    save(CFG, cfg)

def llm(prompt, system="Você é um engenheiro de software sênior que analisa e ensina."):
    cfg = load(CFG, {"keys": []})
    if not cfg["keys"]:
        sys.exit("Nenhuma chave. Use: python agente.py chave gemini")
    for k in cfg["keys"]:
        if k["morta_ate"] > time.time():
            continue
        try:
            m = PROV[k["prov"]]["model"]
            if k["prov"] == "gemini":
                u = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={k['key']}"
                r = requests.post(u, json={"system_instruction": {"parts": [{"text": system}]},
                                           "contents": [{"parts": [{"text": prompt}]}]}, timeout=180)
                if r.status_code == 200:
                    return r.json()["candidates"][0]["content"]["parts"][0]["text"]
            else:
                r = requests.post(OPENAI_URL[k["prov"]], headers={"Authorization": f"Bearer {k['key']}"},
                                  json={"model": m, "messages": [{"role": "system", "content": system},
                                                                 {"role": "user", "content": prompt}]}, timeout=180)
                if r.status_code == 200:
                    return r.json()["choices"][0]["message"]["content"]
            # 401/403/429 etc.: pula para a próxima chave por 1h
            print(f"[{k['prov']}] erro {r.status_code}, trocando de chave...")
            k["morta_ate"] = time.time() + 3600
        except Exception as e:
            print(f"[{k['prov']}] falha: {e}")
            k["morta_ate"] = time.time() + 600
        save(CFG, cfg)
    sys.exit("Todas as chaves falharam/expiraram.")

# ---------- Memória (acertos e erros) ----------
def lembrar(tipo, tema, texto):
    m = load(MEM, [])
    m.append({"tipo": tipo, "tema": tema, "texto": texto, "data": time.strftime("%Y-%m-%d %H:%M")})
    save(MEM, m)

def contexto_memoria(n=15):
    m = load(MEM, [])[-n:]
    return "\n".join(f"- [{x['tipo']}] {x['tema']}: {x['texto'][:300]}" for x in m)

# ---------- Termux: executar comandos ----------
def sh(cmd, timeout=300):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    ok = r.returncode == 0
    lembrar("acerto" if ok else "erro", "comando", f"$ {cmd}\n{(r.stdout + r.stderr)[-500:]}")
    return ok, r.stdout + r.stderr

# ---------- YouTube ----------
def limpar_vtt(t):
    out, ult = [], ""
    for l in t.splitlines():
        if "-->" in l or l.startswith(("WEBVTT", "Kind:", "Language:")) or not l.strip():
            continue
        l = re.sub(r"<[^>]+>", "", l).strip()
        if l and l != ult:
            out.append(l); ult = l
    return " ".join(out)

def youtube(alvo):
    if os.path.isfile(alvo):  # vídeo baixado: usa legenda ao lado (.vtt/.srt/.txt)
        base = os.path.splitext(alvo)[0]
        subs = glob.glob(base + "*.vtt") + glob.glob(base + "*.srt") + glob.glob(base + "*.txt")
        if not subs:
            sys.exit("Vídeo local sem legenda. Coloque um .vtt/.srt/.txt com o mesmo nome (transcrição por voz = próxima etapa).")
        texto = limpar_vtt(open(subs[0], errors="ignore").read()); titulo = os.path.basename(alvo)
    else:
        d = tempfile.mkdtemp()
        ok, out = sh(f'yt-dlp --skip-download --write-auto-subs --write-subs --sub-langs "pt.*,en.*" '
                     f'--convert-subs vtt -o "{d}/v" "{alvo}"')
        subs = glob.glob(d + "/*.vtt")
        if not subs:
            sys.exit("Sem legendas disponíveis nesse vídeo.\n" + out[-300:])
        texto = limpar_vtt(open(subs[0], errors="ignore").read()); titulo = alvo
    r = llm(f"Transcrição do vídeo:\n{texto[:60000]}\n\nExplique PASSO A PASSO como o que foi mostrado é feito "
            f"(ferramentas, comandos, código, ordem de execução, erros comuns). Termine com um checklist reproduzível.\n"
            f"Aprendizados anteriores:\n{contexto_memoria()}")
    lembrar("acerto", f"video:{titulo}", r[:3000]); print(r)

# ---------- GitHub ----------
def github(url):
    m = re.search(r"github\.com/([^/]+)/([^/#?]+)", url)
    if not m:
        sys.exit("Link inválido.")
    o, rp = m.group(1), m.group(2).removesuffix(".git")
    api = f"https://api.github.com/repos/{o}/{rp}"
    tree = requests.get(f"{api}/git/trees/HEAD?recursive=1", timeout=30).json().get("tree", [])
    arqs = [t["path"] for t in tree if t["type"] == "blob"]
    chave = [p for p in arqs if re.search(r"(README|package\.json|requirements\.txt|build\.gradle|pubspec\.yaml|main\.|app\.|index\.)", p, re.I)][:8]
    conteudo = ""
    for p in chave:
        t = requests.get(f"https://raw.githubusercontent.com/{o}/{rp}/HEAD/{p}", timeout=30).text[:6000]
        conteudo += f"\n=== {p} ===\n{t}"
    r = llm(f"Repositório {o}/{rp}\nArquivos ({len(arqs)}):\n" + "\n".join(arqs[:300]) +
            f"\n\nArquivos-chave:{conteudo}\n\nExplique a arquitetura, tecnologias, como compilar/rodar e como "
            f"recriar de forma independente (sem copiar código protegido por licença). Liste o plano em etapas.")
    lembrar("acerto", f"github:{o}/{rp}", r[:3000]); print(r)

# ---------- Principal ----------
if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print("Uso:\n chave <gemini|groq|openrouter>\n verificar\n youtube <link|arquivo>\n github <link>\n"
              " perguntar \"texto\"\n sh \"comando\"\n memoria")
    elif a[0] == "chave": add_key(a[1] if len(a) > 1 else "")
    elif a[0] == "verificar": check_keys()
    elif a[0] == "youtube": youtube(a[1])
    elif a[0] == "github": github(a[1])
    elif a[0] == "perguntar": print(llm(a[1] + "\n\nMemória:\n" + contexto_memoria()))
    elif a[0] == "sh": print(sh(a[1])[1])
    elif a[0] == "memoria": print(contexto_memoria(50))
