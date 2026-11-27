#!/usr/bin/env python3
# Agente Analisador - APP v0.2 (tela fácil). Usa agente.py e extras.py da mesma pasta.
import contextlib, glob, hashlib, io, json, os, re, secrets, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import agente as A
import extras as X
import modelo3d as M

SESSAO = {"t": secrets.token_hex(8)}

def executar(texto):
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            if re.search(r"(youtube\.com|youtu\.be)", texto):
                A.youtube(re.search(r"https?://\S+", texto).group(0))
            elif "github.com" in texto:
                A.github(re.search(r"https?://\S+", texto).group(0))
            elif re.match(r"\s*(pesquis|busc|procur)", texto, re.I):
                print(X.pesquisar(texto))
            else:
                print(A.llm(texto + "\n\nO que já aprendi:\n" + A.contexto_memoria(8), X.SIS))
    except SystemExit as e:
        buf.write(str(e.code or ""))
    except Exception as e:
        A.lembrar("erro", "app", str(e)); buf.write(f"Ops, deu um errinho: {e}")
    return buf.getvalue().strip() or "Pronto!"

def chaves():
    cfg = A.load(A.CFG, {"keys": []})
    return [{"prov": k["prov"], "fim": k["key"][-4:]} for k in cfg["keys"]]

def salvar_chave(prov, key):
    cfg = A.load(A.CFG, {"keys": []})
    if prov not in A.PROV or len(cfg["keys"]) >= 10:
        return {"ok": False, "msg": "Limite de 10 chaves ou provedor inválido."}
    if not A.validar(prov, key.strip()):
        return {"ok": False, "msg": "❌ Chave inválida."}
    cfg["keys"].append({"prov": prov, "key": key.strip(), "morta_ate": 0})
    A.save(A.CFG, cfg)
    return {"ok": True, "msg": "OK ✅ Chave válida e salva!"}

def salvar_github(tok):
    user = X.gh_validar(tok.strip())
    if not user:
        return {"ok": False, "msg": "❌ Token inválido."}
    cfg = A.load(A.CFG, {"keys": []}); cfg["github_token"] = tok.strip(); A.save(A.CFG, cfg)
    return {"ok": True, "msg": f"OK ✅ GitHub conectado como {user}"}

def apks():
    out = []
    for p in sorted(glob.glob(f"{X.APKS}/*.json")):
        d = A.load(p, {})
        if d.get("status") == "ok":
            out.append({"pkg": d["pkg"], "label": d["label"]})
    return out

def recriar(pkg):
    p = f"{X.APKS}/{pkg}.json"; rel = A.load(p, {})
    try:
        rel["plano"] = X.plano_recriacao(rel); A.save(p, rel)
        A.lembrar("acerto", f"plano:{pkg}", rel["plano"][:1500])
        return rel["plano"]
    except SystemExit as e:
        return str(e.code)

def criar(pkg):
    try:
        return X.criar_app(pkg)
    except SystemExit as e:
        return str(e.code)
    except Exception as e:
        A.lembrar("erro", f"criar:{pkg}", str(e)); return f"Ops, deu um errinho: {e}"

def pin(v):
    if not re.fullmatch(r"\d{4}", v):
        return {"ok": False, "msg": "Use 4 números."}
    cfg = A.load(A.CFG, {"keys": []}); h = hashlib.sha256(v.encode()).hexdigest()
    if "pin_hash" not in cfg:
        cfg["pin_hash"] = h; A.save(A.CFG, cfg); return {"ok": True, "msg": "Código criado ✅", "token": SESSAO["t"]}
    if cfg["pin_hash"] == h:
        return {"ok": True, "msg": "OK ✅", "token": SESSAO["t"]}
    return {"ok": False, "msg": "❌ Código errado."}

PAGINA = r"""<!doctype html><html lang="pt"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Agente Analisador</title>
<style>
body{font-family:sans-serif;margin:0;background:#eef6ff;color:#123}
header{background:#3b82f6;color:#fff;padding:16px;font-size:22px;text-align:center}
main{padding:14px;max-width:700px;margin:auto}
textarea,input,select{width:100%;box-sizing:border-box;font-size:18px;padding:12px;border-radius:12px;border:2px solid #93c5fd;margin:6px 0}
button{width:100%;font-size:20px;padding:16px;border:0;border-radius:14px;background:#22c55e;color:#fff;margin:6px 0}
button.b{background:#3b82f6}
.box{white-space:pre-wrap;background:#fff;border-radius:12px;padding:14px;margin-top:10px;font-size:16px}
a{font-size:18px}
</style></head><body><header>🤖 Agente Analisador</header><main>
<h3>🧍 Meu personagem 3D</h3>
<input type="file" id="arq" accept=".glb,.gltf,.obj,.fbx,.zip,.stl,.ply" hidden>
<button style="font-size:22px;padding:22px" onclick="document.getElementById('arq').click()">⚡ FAZER TUDO AUTOMATICAMENTE</button>
<div id="pr" class="box" hidden></div>
<div id="vw"></div>
<button class="b" id="bd" hidden onclick="document.getElementById('dt').hidden=!document.getElementById('dt').hidden">🔧 Ver detalhes técnicos</button>
<pre id="dt" class="box" hidden></pre>
<h3>📚 Minha biblioteca</h3><div id="bib"></div>
<h3>O que você quer fazer?</h3>
<textarea id="t" rows="3" placeholder="Escreva, pesquise algo ou cole um link do YouTube ou do GitHub..."></textarea>
<button onclick="pedir()">✨ Fazer agora</button>
<div id="res" class="box"></div>

<button class="b" onclick="document.getElementById('pinbox').hidden=false">🔒 Modo avançado (responsável)</button>
<div id="pinbox" hidden><input id="pin" type="password" inputmode="numeric" maxlength="4" placeholder="Código de 4 números (na 1ª vez, crie um)">
<button class="b" onclick="entrar()">Entrar</button><div id="pm"></div></div>
<div id="adv" hidden>
<div class="box">🔌 Conectores 3D (Mixamo, Meshy, Tripo, Blender): nenhum ligado ainda. Sem eles, o rigging automático e a biblioteca de movimentos ficam indisponíveis.</div>
<h3>📱 Analisar um app do celular</h3>
<input id="nome" list="dl" placeholder="Nome do app (ex.: Calculadora)"><datalist id="dl"></datalist>
<button class="b" onclick="detectar()">🎯 Detectar app que estava aberto</button>
<button onclick="analisar()">🔍 Analisar este app</button>
<div id="ap" class="box"></div>
<h3>📂 Meus apps analisados</h3><div id="ls"></div>

<h3>🔑 Chaves de IA (<span id="n">0</span>/10)</h3>
<select id="p"><option>gemini</option><option>groq</option><option>openrouter</option></select>
<a id="lk" target="_blank">👉 Toque aqui para pegar a chave</a>
<input id="k" placeholder="Cole a chave aqui">
<button class="b" onclick="salvar()">Salvar e testar</button>
<div id="m"></div>

<h3>🐙 GitHub</h3>
<a target="_blank" href="https://github.com/settings/tokens/new?scopes=repo,workflow&description=Agente">👉 Toque aqui para criar o token</a>
<input id="gt" placeholder="Cole o token do GitHub">
<button class="b" onclick="github()">Conectar GitHub</button>
<div id="gm"></div></div></main>
<script>
const L={gemini:"https://aistudio.google.com/apikey",groq:"https://console.groq.com/keys",openrouter:"https://openrouter.ai/keys"};
const $=i=>document.getElementById(i), A=window.Android;
let mapa={};
function link(){$("lk").href=L[$("p").value]} $("p").onchange=link; link();
let ADM="";async function post(u,d){return (await fetch(u,{method:"POST",headers:{"X-Adm":ADM},body:JSON.stringify(d)})).json()}
async function pedir(){$("res").textContent="⏳ Pensando e trabalhando...";
 const r=await post("/api/pedir",{texto:$("t").value});$("res").textContent=r.msg}
async function salvar(){const r=await post("/api/chave",{prov:$("p").value,key:$("k").value});
 $("m").textContent=r.msg;if(r.ok)$("k").value="";cont()}
async function github(){const r=await post("/api/github",{token:$("gt").value});$("gm").textContent=r.msg;if(r.ok)$("gt").value=""}
async function cont(){const r=await (await fetch("/api/chaves")).json();$("n").textContent=r.length}
function carregarApps(){
 if(!A){$("ap").textContent="Abra pelo aplicativo Agente Analisador para usar esta parte.";return}
 JSON.parse(A.listarApps()).forEach(a=>{mapa[a.label]=a.pkg;const o=document.createElement("option");o.value=a.label;$("dl").appendChild(o)})}
function detectar(){if(!A)return;const r=JSON.parse(A.appAberto());
 if(r.erro==="permissao"){$("ap").textContent="Vou abrir a tela de permissão. Ative o Agente Analisador e volte.";A.abrirPermissaoUso();return}
 if(r.erro){$("ap").textContent="Não achei. Abra o app que quer analisar, depois volte aqui.";return}
 $("nome").value=r.label;mapa[r.label]=r.pkg;$("ap").textContent="Detectei: "+r.label}
function analisar(){if(!A)return;const p=mapa[$("nome").value];
 if(!p){$("ap").textContent="Escolha ou detecte um app primeiro.";return}
 $("ap").textContent="⏳ Lendo o aplicativo...";A.enviarApk(p)}
window.onApk=async function(s){const r=JSON.parse(s);
 if(r.status!=="ok"){$("ap").textContent="❌ "+(r.msg||"Não consegui analisar.");return}
 $("ap").textContent="✅ OK — "+r.label+" salvo ("+r.pkg+".apk)\nMotor: "+r.motor.join(", ")+"\n⏳ Criando o plano de um app novo e original...";
 lista();const x=await post("/api/recriar",{pkg:r.pkg});$("ap").textContent+="\n\n"+x.msg}
async function lista(){const l=await (await fetch("/api/apks")).json();const c=$("ls");c.innerHTML="";
 l.forEach(a=>{const b=document.createElement("button");b.className="b";b.textContent="✅ "+a.label+" — abrir";
  b.onclick=()=>A&&A.abrirApp(a.pkg);c.appendChild(b);
  const g=document.createElement("button");g.textContent="🛠️ Criar app novo e publicar no GitHub";
  g.onclick=async()=>{$("ap").textContent="⏳ Criando o app novo... (pode levar alguns minutos)";
   const x=await post("/api/criar",{pkg:a.pkg});$("ap").textContent=x.msg};c.appendChild(g)})}

const ICO={ok:"✅",aviso:"⚠️",erro:"❌",indisponivel:"🚧"};
function mvLib(){return new Promise(ok=>{if(customElements.get("model-viewer"))return ok(1);
 const s=document.createElement("script");s.type="module";s.src="https://ajax.googleapis.com/ajax/libs/model-viewer/3.5.0/model-viewer.min.js";
 s.onload=()=>ok(1);s.onerror=()=>ok(0);document.head.appendChild(s)})}
function lista3d(r,teste){let t="";(r.passos||[]).forEach(p=>t+=ICO[p.status]+" "+p.titulo+": "+p.msg+"\n");
 if(teste)t+="\n🎬 Teste dos movimentos:\n"+teste;return t}
document.getElementById("arq").onchange=async e=>{const f=e.target.files[0];if(!f)return;
 $("pr").hidden=false;$("vw").innerHTML="";$("pr").textContent="⏳ Trabalhando no seu personagem...";
 let r;try{r=await (await fetch("/api/personagem?nome="+encodeURIComponent(f.name),{method:"POST",body:f})).json()}catch(x){$("pr").textContent="❌ Não consegui enviar o arquivo.";return}
 $("pr").textContent=lista3d(r);$("dt").textContent=(r.passos||[]).map(p=>p.titulo+": "+(p.tecnico||"-")).join("\n");$("bd").hidden=false;
 if(r.glb)await testar(r);bib();e.target.value=""};
async function testar(r){
 if(!(await mvLib())){$("pr").textContent=lista3d(r,"Sem internet para carregar o visualizador 3D.");return}
 $("vw").innerHTML='<model-viewer id="mv" src="'+r.glb+'" camera-controls style="width:100%;height:320px;background:var(--card);border-radius:12px"></model-viewer>';
 const mv=$("mv");const ok=await Promise.race([new Promise(k=>mv.addEventListener("load",()=>k(1),{once:true})),new Promise(k=>{mv.addEventListener("error",()=>k(0),{once:true});setTimeout(()=>k(0),20000)})]);
 if(!ok){$("pr").textContent=lista3d(r,"❌ O visualizador não conseguiu abrir o personagem.");return}
 const av=mv.availableAnimations||[];const res={};let t="";
 for(const [cat,c] of Object.entries(r.categorias||{})){
  if(!c){res[cat]="nao_tem";t+="➖ "+cat+": o personagem não tem esse movimento\n";continue}
  const nome=av.includes(c.nome)?c.nome:av[c.i];
  if(!nome){res[cat]="falhou";t+="❌ "+cat+": não consegui executar\n";continue}
  mv.animationName=nome;mv.currentTime=0;mv.play();await new Promise(k=>setTimeout(k,800));
  const v=mv.currentTime>0.05?"ok":"falhou";res[cat]=v;t+=(v==="ok"?"✅ ":"❌ ")+cat+(v==="ok"?": funcionou\n":": não executou\n");mv.pause()}
 $("pr").textContent=lista3d(r,t);post("/api/teste",{id:r.id,resultados:res})}
async function bib(){const l=await (await fetch("/api/personagens")).json();const c=$("bib");c.innerHTML="";
 if(!l.length)c.textContent="Ainda vazia.";
 l.forEach(x=>{const b=document.createElement("button");b.className="b";b.textContent="🧍 "+x.nome;
  b.onclick=async()=>{await mvLib();$("vw").innerHTML='<model-viewer src="/modelos/'+x.id+'.glb" camera-controls autoplay style="width:100%;height:320px;background:var(--card);border-radius:12px"></model-viewer>'};c.appendChild(b)})}
async function entrar(){const r=await post("/api/pin",{pin:$("pin").value});$("pm").textContent=r.msg;
 if(r.ok){ADM=r.token;$("adv").hidden=false;$("pinbox").hidden=true}}
bib();
cont();carregarApps();lista();
</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def _send(self, body, tipo="application/json"):
        b = body.encode(); self.send_response(200)
        self.send_header("Content-Type", tipo + "; charset=utf-8"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def _bin(self, p):
        b = open(p, "rb").read(); self.send_response(200)
        self.send_header("Content-Type", "model/gltf-binary"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        m = re.fullmatch(r"/modelos/([0-9a-f]+)\.glb", self.path)
        if m:
            p = M.caminho_glb(m.group(1))
            if p: self._bin(p)
            else: self.send_error(404)
        elif self.path == "/api/personagens": self._send(json.dumps(M.listar()))
        elif self.path == "/api/chaves": self._send(json.dumps(chaves()))
        elif self.path == "/api/apks": self._send(json.dumps(apks()))
        else: self._send(PAGINA, "text/html")

    def do_POST(self):
        u = urlparse(self.path); q = parse_qs(u.query); n = int(self.headers.get("Content-Length", 0))
        if u.path == "/api/apk":
            pkg = re.sub(r"[^\w.]", "", q.get("pkg", [""])[0]); label = q.get("label", [pkg])[0]
            p = f"{X.APKS}/{pkg}.apk"
            with open(p, "wb") as f:
                while n > 0:
                    b = self.rfile.read(min(65536, n))
                    if not b: break
                    f.write(b); n -= len(b)
            try:
                rel = X.analisar_apk(p); rel.update(pkg=pkg, label=label, status="ok")
                rea = X.rea_javascript(p)
                if rea: rel["rea"] = rea
                rel["rea_android"] = X.rea_android(p)
                A.save(f"{X.APKS}/{pkg}.json", rel)
                A.lembrar("acerto", f"apk:{pkg}", json.dumps(rel, ensure_ascii=False)[:1200])
                self._send(json.dumps(rel))
            except Exception as e:
                A.lembrar("erro", f"apk:{pkg}", str(e)); self._send(json.dumps({"status": "erro", "msg": str(e)}))
            return
        if u.path == "/api/personagem":
            nome = os.path.basename(q.get("nome", ["personagem"])[0]) or "personagem"
            tmp = tempfile.mkdtemp(); p = os.path.join(tmp, re.sub(r"[^\w.\-]", "_", nome))
            with open(p, "wb") as f:
                while n > 0:
                    b = self.rfile.read(min(65536, n))
                    if not b: break
                    f.write(b); n -= len(b)
            try:
                self._send(json.dumps(M.processar(p, nome)))
            except Exception as e:
                A.lembrar("erro", f"personagem:{nome}", str(e))
                self._send(json.dumps({"erro": True, "passos": [{"titulo": "Processando", "status": "erro", "msg": "Algo deu errado com esse arquivo.", "tecnico": str(e)}]}))
            return
        d = json.loads(self.rfile.read(n) or b"{}")
        if u.path in ("/api/chave", "/api/github", "/api/criar") and self.headers.get("X-Adm", "") != SESSAO["t"]:
            self._send(json.dumps({"ok": False, "msg": "🔒 Peça ao responsável (modo avançado)."})); return
        if u.path == "/api/pedir": self._send(json.dumps({"msg": executar(d.get("texto", ""))}))
        elif u.path == "/api/teste": M.salvar_teste(re.sub(r"[^0-9a-f]", "", d.get("id", "")), d.get("resultados", {})); self._send("{}")
        elif u.path == "/api/pin": self._send(json.dumps(pin(d.get("pin", ""))))
        elif u.path == "/api/chave": self._send(json.dumps(salvar_chave(d.get("prov", ""), d.get("key", ""))))
        elif u.path == "/api/github": self._send(json.dumps(salvar_github(d.get("token", ""))))
        elif u.path == "/api/criar": self._send(json.dumps({"msg": criar(re.sub(r"[^\w.]", "", d.get("pkg", "")))}))
        elif u.path == "/api/recriar": self._send(json.dumps({"msg": recriar(re.sub(r"[^\w.]", "", d.get("pkg", "")))}))

    def log_message(self, *a): pass

if __name__ == "__main__":
    print("Agente rodando em http://127.0.0.1:8080")
    ThreadingHTTPServer(("127.0.0.1", 8080), H).serve_forever()
