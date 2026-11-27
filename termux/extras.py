# Extras v0.2: pesquisa web, análise estrutural de APK, plano de recriação original, ponte GitHub
import base64, hashlib, io, json, os, re, shutil, subprocess, tempfile, time, zipfile
from urllib.parse import unquote, parse_qs, urlparse
import requests
import agente as A

APKS = f"{A.HOME}/apks"
os.makedirs(APKS, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}
SIS = ("Você é um assistente amigável. Use frases curtas e simples, em português, passo a passo. "
       "Não ensine nada perigoso nem impróprio para crianças.")

def _limpa(t):
    return re.sub(r"<[^>]+>", "", t).replace("&amp;", "&").replace("&quot;", '"').replace("&#x27;", "'").strip()

def pesquisar(q):
    r = requests.get("https://html.duckduckgo.com/html/", params={"q": q}, headers=UA, timeout=25)
    out = []
    for href, tit, snip in re.findall(
            r'class="result__a" href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>', r.text, re.S)[:6]:
        if "uddg=" in href:
            href = unquote(parse_qs(urlparse(href).query).get("uddg", [href])[0])
        out.append(f"- {_limpa(tit)}\n  {href}\n  {_limpa(snip)}")
    if not out:
        return "Não achei resultados agora. Tente de outro jeito."
    resp = A.llm(f"Pergunta: {q}\n\nResultados da web:\n" + "\n".join(out) +
                 "\n\nResponda de forma simples e cite os links úteis.", SIS)
    A.lembrar("acerto", f"pesquisa:{q[:40]}", resp[:1500])
    return resp

MOTORES = {
    "Unity (IL2CPP)": ["libil2cpp.so", "global-metadata.dat"],
    "Unity (Mono)": ["Assembly-CSharp.dll"],
    "Flutter": ["libflutter.so"],
    "React Native": ["index.android.bundle", "libreactnativejni"],
    "Godot": ["libgodot"],
    "Cocos2d": ["libcocos"],
    "Unreal": ["libUE4.so", "libUnreal"],
    "Xamarin/.NET": ["libmonodroid", "libmonosgen"],
}

def analisar_apk(path):
    z = zipfile.ZipFile(path)
    nomes = z.namelist()
    motor = [m for m, ks in MOTORES.items() if any(k in n for n in nomes for k in ks)] or ["Android nativo (Java/Kotlin)"]
    perms = set()
    try:
        data = z.read("AndroidManifest.xml")
        pre = "android.permission.".encode("utf-16le")
        for m in re.findall(re.escape(pre) + rb"(?:[A-Z_]\x00)+", data):
            perms.add(m.decode("utf-16le"))
    except KeyError:
        pass
    libs = sorted({n.split("/")[1] for n in nomes if n.startswith("lib/") and n.count("/") >= 2})
    sos = sorted({os.path.basename(n) for n in nomes if n.endswith(".so")})[:40]
    topo = {}
    for n in nomes:
        if n.startswith("assets/"):
            k = "/".join(n.split("/")[:2]); topo[k] = topo.get(k, 0) + 1
    return {
        "tamanho_mb": round(os.path.getsize(path) / 1e6, 1), "motor": motor, "abis": libs, "bibliotecas": sos,
        "dex": len([n for n in nomes if re.match(r"classes\d*\.dex", n)]),
        "permissoes": sorted(perms), "assets": dict(sorted(topo.items(), key=lambda x: -x[1])[:15]),
        "arquivos": len(nomes), "obs": "Somente o APK base foi analisado (splits não incluídos).",
    }

def rea_javascript(apk):
    """REA (github.com/morluto/rea): análise estática de JS dentro do APK (RN, Cordova, Capacitor...)."""
    z = zipfile.ZipFile(apk)
    alvos = [n for n in z.namelist() if re.search(r"^assets/.*\.(js|mjs|jsbundle|bundle)$", n)]
    if not alvos:
        return None
    if not shutil.which("node"):
        return {"erro": "Node.js não instalado (pkg install nodejs)."}
    d = tempfile.mkdtemp()
    for n in alvos[:300]:
        z.extract(n, d)
    try:
        r = subprocess.run(["npx", "-y", "rea-agents@latest", "analyze-javascript-application", d, "--json"],
                           capture_output=True, text=True, timeout=240)
        return {"ok": r.returncode == 0, "saida": (r.stdout or r.stderr)[:4000]}
    except Exception as ex:
        return {"erro": str(ex)}
    finally:
        shutil.rmtree(d, ignore_errors=True)

JAR = os.path.expanduser("~/.local/share/rea/android/jadx-headless-mcp-0.7.1-all.jar")

def rea_android(apk):
    """REA (github.com/morluto/rea): inspeção estática do APK via JADX (manifesto, componentes, classes)."""
    if not shutil.which("node"):
        return {"erro": "Node.js não instalado (pkg install nodejs)."}
    if not shutil.which("java"):
        return {"erro": "Java não instalado (pkg install openjdk-21)."}
    if not os.path.isfile(JAR):
        return {"erro": "JAR do JADX ausente: rode o instalar.sh de novo."}
    env = dict(os.environ, REA_JADX_MCP_JAR=JAR, REA_JADX_HEAP_MIB="1024", REA_JADX_OPERATION_TIMEOUT_MS="600000")
    try:
        r = subprocess.run(["npx", "-y", "rea-agents@latest", "inspect-android-package", apk],
                           capture_output=True, text=True, timeout=700, env=env)
        return {"ok": r.returncode == 0, "saida": (r.stdout or r.stderr)[:6000]}
    except Exception as ex:
        return {"erro": str(ex)}

def plano_recriacao(rel):
    resumo = json.dumps({k: rel[k] for k in ("label", "pkg", "tamanho_mb", "motor", "abis", "bibliotecas",
                                              "dex", "permissoes", "assets", "rea", "rea_android") if k in rel}, ensure_ascii=False)
    r = A.llm(
        "Com base APENAS neste resumo estrutural de um app instalado, escreva a especificação de um app NOVO, "
        "ORIGINAL e melhorado, com nome, arte e código próprios (nada copiado do original): 1) tecnologia "
        "recomendada, 2) arquitetura e módulos, 3) telas e fluxos prováveis, 4) melhorias sugeridas, "
        "5) etapas de desenvolvimento e como compilar no Android. Seja objetivo.\n\n" + resumo)
    return r

# ---------- Ponte GitHub ----------
def _h(tok):
    return {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}

def gh_validar(tok):
    try:
        r = requests.get("https://api.github.com/user", headers=_h(tok), timeout=20)
        return r.json().get("login") if r.status_code == 200 else None
    except Exception:
        return None

def _arquivos(pasta):
    """Lista os arquivos; a pasta .github vai por último para o GitHub compilar só UMA vez, com tudo pronto."""
    fs = []
    for root, _, nomes in os.walk(pasta):
        for f in nomes:
            fs.append(os.path.relpath(os.path.join(root, f), pasta).replace(os.sep, "/"))
    return sorted(fs, key=lambda r: (r.startswith(".github/"), r))

def gh_publicar(pasta, repo):
    cfg = A.load(A.CFG, {"keys": []})
    tok = cfg.get("github_token")
    if not tok:
        raise SystemExit("Conecte o GitHub primeiro (cole o token).")
    user = gh_validar(tok)
    requests.post("https://api.github.com/user/repos", headers=_h(tok), json={"name": repo, "private": True}, timeout=30)
    for rel in _arquivos(pasta):
        body = {"message": f"add {rel}", "content": base64.b64encode(open(os.path.join(pasta, rel), "rb").read()).decode()}
        u = f"https://api.github.com/repos/{user}/{repo}/contents/{rel}"
        old = requests.get(u, headers=_h(tok), timeout=30)
        if old.status_code == 200:
            body["sha"] = old.json()["sha"]
        requests.put(u, headers=_h(tok), json=body, timeout=60)
    A.lembrar("acerto", f"github:{repo}", "projeto publicado")
    return f"https://github.com/{user}/{repo}/actions"


# ---------- Criar app novo (original) e publicar ----------
def criar_app(pkg):
    rel = A.load(f"{APKS}/{pkg}.json", {})
    if not rel.get("plano"):
        raise SystemExit("Faça a análise do app primeiro.")
    modelo = f"{A.HOME}/modelo"
    if not os.path.isdir(modelo):
        raise SystemExit("Pasta 'modelo' ausente: rode o instalar.sh de novo.")
    slug = re.sub(r"[^a-z0-9]+", "-", rel.get("label", pkg).lower()).strip("-")[:30] or "app"
    repo = f"novo-{slug}"
    pasta = f"{A.HOME}/projetos/{repo}"
    shutil.copytree(modelo, pasta, dirs_exist_ok=True)
    appid = "com.agente.n" + hashlib.md5(pkg.encode()).hexdigest()[:8]
    nome = f"Novo {rel.get('label', 'App')}"[:40]
    for f, a, b in (("app/build.gradle", "__ID__", appid), ("app/src/main/AndroidManifest.xml", "__NOME__", nome)):
        p = os.path.join(pasta, f)
        open(p, "w").write(open(p).read().replace(a, b))
    r = A.llm(
        "Escreva UM único arquivo HTML completo (CSS e JavaScript inline, sem bibliotecas externas, responsivo para celular, "
        "salvando dados em localStorage) que implemente um app NOVO e ORIGINAL, com nome, visual e código próprios "
        "(nada copiado de outro app), seguindo este plano. Implemente de verdade as funções principais.\n\nPLANO:\n"
        + rel["plano"][:6000] + "\n\nResponda somente com o HTML dentro de um bloco ```html.")
    m = re.search(r"```(?:html)?\s*(<!doctype.*?)```", r, re.S | re.I) or re.search(r"(<!doctype html.*</html>)", r, re.S | re.I)
    if not m:
        raise SystemExit("A IA não devolveu um HTML válido. Toque em criar de novo.")
    open(os.path.join(pasta, "app/src/main/assets/index.html"), "w").write(m.group(1))
    url = gh_publicar(pasta, repo)
    A.lembrar("acerto", f"novo-app:{repo}", f"publicado em {url}")
    return (f"✅ Projeto '{repo}' criado e publicado (privado)!\n1) Abra: {url}\n2) Toque em 'Build APK' > Run workflow\n"
            f"3) Quando terminar, baixe o app-debug.apk e instale.\nPasta local: {pasta}")


def construir_e_baixar(pasta, repo, destino, esperar=1200):
    """Publica o projeto, espera o GitHub compilar o APK e baixa para 'destino'."""
    tok = A.load(A.CFG, {}).get("github_token")
    user = gh_validar(tok) if tok else None
    if not user:
        raise SystemExit("GitHub não conectado.")
    h = _h(tok); api = f"https://api.github.com/repos/{user}/{repo}"
    def runs():
        r = requests.get(f"{api}/actions/runs", headers=h, timeout=30)
        return r.json().get("workflow_runs", []) if r.status_code == 200 else []
    antes = {x["id"] for x in runs()}
    print("Enviando o projeto para o GitHub...")
    gh_publicar(pasta, repo)
    t0 = time.time(); run = None; disparou = False
    print("Compilando o aplicativo (pode levar 3 a 8 minutos)...")
    while time.time() - t0 < esperar:
        novos = [x for x in runs() if x["id"] not in antes]
        if novos:
            run = novos[0]
            if run["status"] == "completed":
                break
        elif not disparou and time.time() - t0 > 60:
            ref = requests.get(api, headers=h, timeout=30).json().get("default_branch", "main")
            requests.post(f"{api}/actions/workflows/build.yml/dispatches", headers=h, json={"ref": ref}, timeout=30)
            disparou = True
        time.sleep(15)
    if not run or run["status"] != "completed":
        raise SystemExit("A compilação demorou demais. Veja em: " + f"https://github.com/{user}/{repo}/actions")
    if run["conclusion"] != "success":
        raise SystemExit("A compilação falhou. Detalhes: " + run["html_url"])
    arts = requests.get(run["artifacts_url"], headers=h, timeout=30).json().get("artifacts", [])
    if not arts:
        raise SystemExit("Compilou, mas não achei o APK. Veja: " + run["html_url"])
    z = requests.get(arts[0]["archive_download_url"], headers=h, timeout=600)
    zf = zipfile.ZipFile(io.BytesIO(z.content))
    apk = next(n for n in zf.namelist() if n.endswith(".apk"))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    open(destino, "wb").write(zf.read(apk))
    A.lembrar("acerto", f"apk:{repo}", f"baixado em {destino}")
    return destino
