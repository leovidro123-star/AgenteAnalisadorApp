# Módulo de personagens 3D: leitura real de GLB, conversão (trimesh), biblioteca (SQLite)
import json, os, re, shutil, sqlite3, struct, time, uuid, zipfile
import agente as A

BASE = f"{A.HOME}/personagens"
DB = f"{A.HOME}/biblioteca.db"
os.makedirs(BASE, exist_ok=True)
SUP = (".glb", ".gltf", ".obj", ".stl", ".ply", ".fbx")
CATS = {"Parado": r"idle|stand|breath|parado|rest", "Andar": r"walk|andar|stroll", "Correr": r"run|sprint|jog|correr",
        "Pular": r"jump|pular|hop", "Cair": r"fall|cair|drop", "Levantar": r"get.?up|stand.?up|levantar|wake|rise",
        "Dançar": r"danc|samba|hiphop"}

def _db():
    c = sqlite3.connect(DB)
    c.execute("create table if not exists personagens(id text primary key, nome text, criado text, relatorio text)")
    return c

def categorias(anims):
    out = {}
    for cat, rx in CATS.items():
        out[cat] = next(({"nome": a["nome"], "i": i} for i, a in enumerate(anims) if re.search(rx, a["nome"], re.I)), None)
    return out

def ler_glb(path):
    b = open(path, "rb").read()
    if b[:4] != b"glTF":
        raise ValueError("não é um GLB válido")
    ln = struct.unpack_from("<I", b, 12)[0]
    return json.loads(b[20:20 + ln])

def inspecionar(js):
    acc = js.get("accessors", [])
    verts = tris = 0
    for m in js.get("meshes", []):
        for p in m.get("primitives", []):
            pos = p.get("attributes", {}).get("POSITION")
            nv = acc[pos]["count"] if pos is not None else 0
            verts += nv
            tris += (acc[p["indices"]]["count"] if "indices" in p else nv) // 3
    anims = []
    for i, a in enumerate(js.get("animations", [])):
        dur = 0
        for s in a.get("samplers", []):
            mx = acc[s["input"]].get("max")
            if mx:
                dur = max(dur, mx[0])
        anims.append({"nome": a.get("name") or f"anim{i}", "duracao": round(dur, 2)})
    sk = js.get("skins", [])
    return {"malhas": len(js.get("meshes", [])), "vertices": verts, "triangulos": tris, "esqueletos": len(sk),
            "ossos": sum(len(s.get("joints", [])) for s in sk), "animacoes": anims,
            "texturas": len(js.get("textures", [])), "materiais": len(js.get("materials", []))}

def processar(path, nome):
    passos = []
    def p(t, st, msg, tec=""):
        passos.append({"titulo": t, "status": st, "msg": msg, "tecnico": tec})
    tmp = os.path.dirname(path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".zip":
        try:
            ex = os.path.join(tmp, "zip"); zipfile.ZipFile(path).extractall(ex)
            ach = [os.path.join(r, f) for r, _, fs in os.walk(ex) for f in fs if f.lower().endswith(SUP)]
            ach.sort(key=lambda f: SUP.index(os.path.splitext(f)[1].lower()))
            path = ach[0]; ext = os.path.splitext(path)[1].lower()
        except Exception as e:
            p("Identificando o arquivo", "erro", "Não achei um personagem dentro desse arquivo.", str(e))
            return {"passos": passos, "erro": True}
    if ext not in SUP:
        p("Identificando o arquivo", "erro", "Esse tipo de arquivo ainda não é aceito. Use GLB, GLTF, OBJ ou ZIP.", ext)
        return {"passos": passos, "erro": True}
    glb = os.path.join(tmp, "modelo.glb"); ferramenta = ""
    if ext == ".glb":
        shutil.copy(path, glb); ferramenta = "leitor nativo (GLB)"
    elif ext == ".fbx":
        p("Convertendo para GLB", "indisponivel",
          "Esse formato (FBX) precisa de uma ferramenta que não roda no celular. Converta para GLB no computador ou use um conector 3D quando estiver ligado.",
          "FBX exige Blender ou FBX2glTF")
        return {"passos": passos, "erro": True}
    else:
        try:
            import trimesh
        except ImportError:
            p("Convertendo para GLB", "erro", "Falta uma ferramenta no celular. O responsável precisa rodar o instalar de novo.", "pip install trimesh")
            return {"passos": passos, "erro": True}
        try:
            trimesh.load(path, force="scene").export(glb); ferramenta = "trimesh"
        except Exception as e:
            p("Convertendo para GLB", "erro", "Não consegui converter. Se o personagem tem texturas em arquivos separados, envie tudo em um ZIP ou em GLB.", str(e))
            return {"passos": passos, "erro": True}
    try:
        info = inspecionar(ler_glb(glb))
    except Exception as e:
        p("Lendo personagem", "erro", "O arquivo parece estar danificado.", str(e))
        return {"passos": passos, "erro": True}
    anims = info["animacoes"]
    prob = []
    if not info["esqueletos"]: prob.append("sem esqueleto")
    if not anims: prob.append("sem animações")
    if not info["texturas"]: prob.append("sem texturas")
    if info["triangulos"] > 200000: prob.append("muito pesado para o celular")
    p("Identificando o arquivo", "ok", f"Arquivo {ext[1:].upper()} reconhecido.")
    p("Lendo o modelo", "ok", f"{info['malhas']} peça(s) 3D encontrada(s).")
    p("Analisando a forma", "ok", f"{info['triangulos']} triângulos.", f"vértices={info['vertices']}")
    p("Analisando o esqueleto", "ok" if info["esqueletos"] else "aviso",
      "Tem esqueleto." if info["esqueletos"] else "Não tem esqueleto.", f"skins={info['esqueletos']} ossos={info['ossos']}")
    p("Verificando os movimentos", "ok" if anims else "aviso",
      f"{len(anims)} movimento(s) no arquivo." if anims else "Não tem movimentos.", ", ".join(a["nome"] for a in anims))
    p("Verificando as texturas", "ok" if info["texturas"] else "aviso",
      "Tem texturas." if info["texturas"] else "Sem texturas (só cores).", f"texturas={info['texturas']} materiais={info['materiais']}")
    p("Procurando problemas", "ok" if not prob else "aviso", "Nenhum problema." if not prob else "Achei: " + ", ".join(prob) + ".")
    p("Escolhendo a ferramenta", "ok", "Ferramenta escolhida.", ferramenta)
    p("Convertendo para GLB", "ok", "Pronto em GLB.")
    if info["esqueletos"]:
        p("Preparando o esqueleto", "ok", "Não precisou de rigging.")
    else:
        p("Preparando o esqueleto", "indisponivel",
          "Ainda não consigo criar o esqueleto sozinho: falta ligar um serviço externo (feito pelo responsável).")
    if anims:
        p("Preparando os movimentos", "ok", "Usando os movimentos do próprio arquivo.")
    else:
        p("Preparando os movimentos", "indisponivel",
          "Ainda não tenho uma biblioteca de movimentos ligada. O personagem fica parado por enquanto.")
    cats = categorias(anims)
    pid = uuid.uuid4().hex[:8]
    d = f"{BASE}/{pid}"; os.makedirs(d)
    shutil.copy(glb, f"{d}/modelo.glb")
    rel = {"id": pid, "nome": nome, "info": info, "problemas": prob, "passos": passos}
    c = _db(); c.execute("insert into personagens values(?,?,?,?)", (pid, nome, time.strftime("%Y-%m-%d %H:%M"), json.dumps(rel)))
    c.commit(); c.close()
    A.lembrar("acerto", f"personagem:{nome}", json.dumps(info, ensure_ascii=False)[:600])
    return {"id": pid, "nome": nome, "glb": f"/modelos/{pid}.glb", "passos": passos, "categorias": cats,
            "problemas": prob, "info": info}

def salvar_teste(pid, res):
    c = _db(); r = c.execute("select relatorio from personagens where id=?", (pid,)).fetchone()
    if r:
        rel = json.loads(r[0]); rel["teste"] = res
        c.execute("update personagens set relatorio=? where id=?", (json.dumps(rel), pid)); c.commit()
    c.close()

def listar():
    c = _db(); rows = c.execute("select id,nome from personagens order by criado desc").fetchall(); c.close()
    return [{"id": i, "nome": n} for i, n in rows]

def caminho_glb(pid):
    pid = re.sub(r"[^0-9a-f]", "", pid)
    p = f"{BASE}/{pid}/modelo.glb"
    return p if os.path.isfile(p) else None
