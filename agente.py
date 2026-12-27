#!/usr/bin/env python3
"""TD LoFi Mobile Radio - agente do Galaxy A71 (só biblioteca padrão + ffmpeg)."""
import hashlib, json, math, os, random, subprocess, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
CFG = {}
for linha in (BASE / "config.env").read_text(encoding="utf-8").splitlines():
    if "=" in linha and not linha.lstrip().startswith("#"):
        k, v = linha.split("=", 1)
        CFG[k.strip()] = v.strip()

URL, CHAVE = CFG["SUPABASE_URL"].rstrip("/"), CFG["SUPABASE_KEY"]
SITE_URL = CFG.get("SITE_URL", "https://tdfoco.github.io/td-radio").strip().rstrip("/")
RTMP_PADRAO = CFG.get("RTMP_URL", "rtmps://a.rtmps.youtube.com/live2").strip().rstrip("/")
YT_KEY_PADRAO = CFG.get("YT_KEY", "").strip()
if YT_KEY_PADRAO == "chave-de-transmissao-do-youtube":
    YT_KEY_PADRAO = ""
FPS, SEG = int(CFG.get("FPS", 30)), int(CFG.get("LOOP_SEG", 20))
KBPS = int(CFG.get("VIDEO_KBPS", 2500))
T_MAX, T_OK = float(CFG.get("TEMP_MAX", 43)), float(CFG.get("TEMP_VOLTA", 38))
FONTE = CFG.get("FONTE", "/system/fonts/Roboto-Regular.ttf")
POLL = int(CFG.get("POLL_SEG", 10))
MIDIA, CENAS, MUS = BASE / "midia", BASE / "cenas", BASE / "musicas"
for p in (MIDIA, CENAS, MUS):
    p.mkdir(exist_ok=True)
token = None


def log(*a):
    texto = f"{datetime.now():%d/%m %H:%M:%S} " + " ".join(map(str, a))
    print(texto, flush=True)
    arq = BASE / "radio.log"
    if arq.exists() and arq.stat().st_size > 2_000_000:
        arq.replace(BASE / "radio.log.1")
    with arq.open("a", encoding="utf-8") as f:
        f.write(texto + "\n")


# ---------- Supabase ----------
def http(metodo, caminho, corpo=None, auth=True):
    h = {"apikey": CHAVE, "Content-Type": "application/json", "Prefer": "return=minimal"}
    if auth:
        h["Authorization"] = "Bearer " + (token or entrar())
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(URL + caminho, data=dados, headers=h, method=metodo)
    return urllib.request.urlopen(req, timeout=20)


def entrar():
    global token
    with http("POST", "/auth/v1/token?grant_type=password",
              {"email": CFG["AGENTE_EMAIL"], "password": CFG["AGENTE_SENHA"]}, auth=False) as r:
        token = json.load(r)["access_token"]
    return token


def api(metodo, caminho, corpo=None):
    global token
    for tentativa in (1, 2):
        try:
            with http(metodo, caminho, corpo) as r:
                b = r.read()
                return json.loads(b) if b else None
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) and tentativa == 1:
                token = None      # sessão venceu: entra de novo
                continue
            raise


def baixar(caminho):
    """Baixa um arquivo do bucket (ou URL pública/capa inicial) uma única vez e guarda no aparelho."""
    ext = Path(urllib.parse.urlparse(caminho).path).suffix.lower() or ".bin"
    destino = MIDIA / (hashlib.sha1(caminho.encode()).hexdigest()[:16] + ext)
    if not destino.exists():
        log("baixando", caminho)
        tmp = destino.with_suffix(".parte")
        if caminho.startswith(("http://", "https://")) or caminho.startswith("capas/"):
            url_pub = caminho if caminho.startswith(("http://", "https://")) else f"{SITE_URL}/{caminho.lstrip('/')}"
            req = urllib.request.Request(url_pub, headers={"User-Agent": "TD-LoFi-Radio/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r, tmp.open("wb") as f:
                while bloco := r.read(1 << 16):
                    f.write(bloco)
        else:
            with http("GET", "/storage/v1/object/authenticated/midia/" + urllib.parse.quote(caminho)) as r, tmp.open("wb") as f:
                while bloco := r.read(1 << 16):
                    f.write(bloco)
        tmp.replace(destino)
    return destino


# ---------- Animações geradas no aparelho ----------
def particulas(tipo, w=640, h=360):
    """Quadros em tons de cinza que fecham o ciclo certinho em SEG segundos."""
    rnd, total = random.Random(7), FPS * SEG
    qtd = {"chuva": 130, "neve": 90, "vagalumes": 28, "poeira": 45}[tipo]
    ps = [(rnd.randrange(w), rnd.randrange(h), rnd.random(), rnd.random()) for _ in range(qtd)]
    for n in range(total):
        q, t = bytearray(w * h), n / total
        for x0, y0, a, b in ps:
            if tipo == "chuva":
                voltas, brilho, r = SEG + int(a * SEG), 60 + int(b * 90), 0
                y = int(y0 + t * voltas * h) % h
                for i in range(9 + int(a * 10)):
                    q[((y - i) % h) * w + int(x0 + i * 0.15) % w] = brilho
                continue
            if tipo == "neve":
                x, y = x0 + 14 * math.sin(2 * math.pi * (3 * t + a)), y0 + t * (1 + int(a * 3)) * h
                brilho, r = 110 + int(b * 110), 1
            else:
                k = 1 + int(b * 3)
                x = x0 + 26 * math.sin(2 * math.pi * (k * t + a))
                y = y0 + 18 * math.cos(2 * math.pi * (k * t + b))
                pulso = 0.5 + 0.5 * math.sin(2 * math.pi * ((k + 3) * t + a))
                brilho, r = (int(230 * pulso), 1) if tipo == "vagalumes" else (30 + int(60 * pulso), 1)
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    q[((int(y) + dy) % h) * w + (int(x) + dx) % w] = brilho if not (dx and dy) else brilho // 2
        yield bytes(q)


def renderizar(cena):
    """Transforma capa/animação/efeito/título em um MP4 curto em loop. Só refaz se algo mudou."""
    campos = {k: cena.get(k) for k in ("fundo_path", "efeito", "movimento", "titulo", "escurecer")}
    chave = hashlib.sha1(json.dumps([campos, FPS, SEG, KBPS], sort_keys=True).encode()).hexdigest()[:16]
    saida = CENAS / f"{chave}.mp4"
    if saida.exists():
        return saida
    log("montando cena", cena["nome"])
    fundo, cmd = cena.get("fundo_path"), ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    total = FPS * SEG
    if not fundo:
        cmd += ["-f", "lavfi", "-i", f"color=c=0x1b3a40:s=1280x720:r={FPS}"]
    else:
        arq = baixar(fundo)
        if arq.suffix in (".mp4", ".webm", ".mov", ".gif"):
            cmd += ["-stream_loop", "-1", "-i", str(arq)]
        else:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-i", str(arq)]
    efeito = cena.get("efeito") or "nenhum"
    if efeito != "nenhum":
        cmd += ["-f", "rawvideo", "-pix_fmt", "gray", "-s", "640x360", "-r", str(FPS), "-i", "pipe:0"]
    f = f"[0:v]fps={FPS},scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1"
    mov = cena.get("movimento") or "parado"
    if mov == "respirar":
        f += (f",scale=1920:1080,zoompan=z='1.05+0.04*sin(2*PI*on/{total})':x='iw/2-iw/zoom/2'"
              f":y='ih/2-ih/zoom/2':d=1:s=1280x720:fps={FPS}")
    elif mov == "flutuar":
        f += (f",scale=1920:1080,zoompan=z='1.08+0.03*sin(2*PI*on/{total})'"
              f":x='iw/2-iw/zoom/2+iw*0.022*sin(2*PI*on/{total})'"
              f":y='ih/2-ih/zoom/2+ih*0.014*cos(2*PI*on/{total})':d=1:s=1280x720:fps={FPS}")
    esc = max(0, min(80, int(cena.get("escurecer") or 0)))
    if esc:
        f += f",drawbox=c=black@{esc / 100}:t=fill"
    if efeito == "nenhum":
        f += ",format=yuv420p"
    else:
        f += ",format=gbrp[b];[1:v]scale=1280:720,format=gbrp[e];[b][e]blend=all_mode=screen:shortest=1,format=yuv420p"
    if cena.get("titulo") and Path(FONTE).exists():
        txt = CENAS / f"{chave}.txt"
        txt.write_text(cena["titulo"], encoding="utf-8")
        f += f",drawtext=fontfile={FONTE}:textfile={txt}:expansion=none:fontsize=38:fontcolor=white:x=56:y=h-92:shadowx=2:shadowy=2"
    f += "[v]"
    tmp = CENAS / f"{chave}.tmp.mp4"
    cmd += ["-filter_complex", f, "-map", "[v]", "-frames:v", str(total), "-an", "-c:v", "libx264",
            "-preset", "veryfast", "-bf", "0", "-g", str(FPS * 2), "-keyint_min", str(FPS * 2),
            "-sc_threshold", "0", "-b:v", f"{KBPS}k", "-minrate", f"{KBPS}k", "-maxrate", f"{KBPS}k",
            "-bufsize", f"{KBPS * 2}k", "-x264-params", "nal-hrd=cbr", "-movflags", "+faststart", str(tmp)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        if efeito != "nenhum":
            for q in particulas(efeito):
                p.stdin.write(q)
        p.stdin.close()
    except BrokenPipeError:
        pass
    if p.wait() != 0:
        raise RuntimeError("ffmpeg falhou ao montar a cena " + cena["nome"])
    tmp.replace(saida)
    return saida


# ---------- Músicas ----------
def preparar_musicas(estilo):
    """Padroniza o volume e o formato. Uma música com defeito é pulada, não derruba a rádio."""
    linhas = api("GET", "/rest/v1/musicas?ativa=eq.true&select=id,titulo,path,estilo&estilo=eq."
                 + urllib.parse.quote(estilo or ""))
    prontas = []
    for m in linhas or []:
        alvo = MUS / f"{m['id']}.m4a"
        try:
            if not alvo.exists():
                tmp = MUS / f"{m['id']}.tmp.m4a"
                subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(baixar(m["path"])),
                                "-vn", "-map_metadata", "-1", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                                "-ar", "44100", "-ac", "2", "-c:a", "aac", "-b:a", "160k", str(tmp)],
                               check=True, stdin=subprocess.DEVNULL)
                tmp.replace(alvo)
            prontas.append(alvo)
        except Exception as e:
            log("música pulada:", m["titulo"], e)
    if not prontas:
        try:
            import gerar_forro
            log("sem faixas enviadas para o estilo; usando Forró Pé de Serra autoral automático")
            prontas = gerar_forro.garantir_faixas_forro(MUS)
        except Exception as e:
            log("aviso ao gerar forró automático:", e)
    return prontas


def lista_de_musicas(arqs):
    """Lista longa e embaralhada; quando acaba, o ffmpeg termina e o agente cria outra."""
    linhas, ultimo = [], None
    while len(linhas) < 400:
        rodada = arqs[:]
        random.shuffle(rodada)
        if len(rodada) > 1 and rodada[0] == ultimo:
            rodada.append(rodada.pop(0))
        linhas += [f"file '{a}'" for a in rodada]
        ultimo = rodada[-1]
    lista = BASE / "lista.txt"
    lista.write_text("ffconcat version 1.0\n" + "\n".join(linhas) + "\n", encoding="utf-8")
    return lista


# ---------- Transmissão ----------
class Live:
    def __init__(self):
        self.p, self.prog, self.avanco, self.visto = None, BASE / "progresso.txt", -1, 0

    def iniciar(self, video, musicas, destino):
        self.parar()
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-stats_period", "2", "-progress", str(self.prog),
               "-re", "-stream_loop", "-1", "-i", str(video)]
        if musicas:
            cmd += ["-re", "-f", "concat", "-safe", "0", "-i", str(lista_de_musicas(musicas))]
        else:
            cmd += ["-re", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        cmd += ["-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
                "-shortest", "-f", "flv", "-flvflags", "no_duration_filesize", destino]
        self.prog.unlink(missing_ok=True)
        self.erros = open(BASE / "ffmpeg.log", "w", encoding="utf-8")
        self.p = subprocess.Popen(cmd, stderr=self.erros)
        self.avanco, self.visto = -1, time.time()

    def viva(self):
        """Processo aberto não basta: o tempo transmitido precisa avançar."""
        if not self.p or self.p.poll() is not None:
            return False
        try:
            with self.prog.open("rb") as f:
                f.seek(max(0, self.prog.stat().st_size - 2000))
                us = [l for l in f.read().decode(errors="ignore").splitlines() if l.startswith("out_time_us=")]
            atual = int(us[-1].split("=")[1])
        except (OSError, IndexError, ValueError):
            atual = -1
        if atual > self.avanco:
            self.avanco, self.visto = atual, time.time()
        return time.time() - self.visto < 40

    def parar(self):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(8)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        if self.p:
            self.erros.close()
        self.p = None


def bateria():
    try:
        r = subprocess.run(["termux-battery-status"], capture_output=True, timeout=8, text=True)
        d = json.loads(r.stdout)
        return d.get("temperature"), d.get("percentage"), d.get("plugged") != "UNPLUGGED"
    except Exception:
        return None, None, None


def cena_da_vez(ctl, cenas, agenda, agora=None):
    """Decide a cena: manual, agenda por horário ou rodízio a cada X minutos."""
    agora, por_id = agora or datetime.now(), {c["id"]: c for c in cenas}
    if ctl["modo"] == "agenda" and agenda:
        hoje = agora.strftime("%H:%M")
        ordem = sorted((a for a in agenda if a["cena_id"] in por_id), key=lambda a: a["hora"])
        if ordem:
            antes = [a for a in ordem if a["hora"][:5] <= hoje]
            return por_id[(antes or ordem)[-1]["cena_id"]]
    if ctl["modo"] == "rodizio":
        fila = sorted((c for c in cenas if c.get("no_rodizio")), key=lambda c: c["nome"])
        if fila:
            return fila[int(agora.timestamp() // 60 // max(5, ctl["rodizio_min"])) % len(fila)]
    return por_id.get(ctl["cena_id"]) or (cenas[0] if cenas else None)


def destino_da_live(ctl):
    """Lê URL RTMPS e chave do YouTube salvas no painel (ou cai no config.env)."""
    url = ((ctl or {}).get("rtmp_url") or RTMP_PADRAO).strip().rstrip("/")
    chave = ((ctl or {}).get("yt_key") or YT_KEY_PADRAO).strip()
    if not url or not chave:
        return None
    return f"{url}/{chave}"


def principal():
    live, no_ar, espera, tentar_em, reinicios, quente = Live(), None, 5, 0, 0, False
    ultimo_status, avisado, inicio, estado_salvo = 0, None, 0, BASE / "ultimo_estado.json"
    log("agente iniciado")
    while True:
        erro = ""
        try:
            estado = {n: api("GET", f"/rest/v1/{n}?select=*") for n in ("controle", "cenas", "agenda")}
            estado_salvo.write_text(json.dumps(estado), encoding="utf-8")
        except Exception as e:
            erro = f"painel fora do ar: {e}"
            estado = json.loads(estado_salvo.read_text(encoding="utf-8")) if estado_salvo.exists() else None
        try:
            temp, carga, tomada = bateria()
            if temp is not None:
                quente = temp >= T_MAX or (quente and temp > T_OK)
            ctl = estado["controle"][0] if estado and estado["controle"] else None
            cena = cena_da_vez(ctl, estado["cenas"], estado["agenda"]) if ctl else None
            destino = destino_da_live(ctl)
            if not ctl or not ctl["ligado"] or quente or not cena:
                if live.p:
                    log("parando:", "aquecimento" if quente else "desligado no painel")
                live.parar()
                no_ar, situacao = None, "pausa por calor" if quente else "desligada"
            elif not destino:
                if live.p:
                    log("parando: chave do YouTube vazia")
                live.parar()
                no_ar, situacao = None, "aguardando chave do YouTube"
                erro = "Cole e salve a chave de transmissão do YouTube no painel."
            else:
                chave_hash = hashlib.sha1(destino.encode()).hexdigest()[:12]
                alvo = json.dumps([cena, ctl["comando"], chave_hash], sort_keys=True)
                mudou, viva = alvo != no_ar, live.viva()
                if viva and time.time() - inicio > 300:
                    espera = 5
                if mudou or (not viva and time.time() >= tentar_em):
                    try:
                        video = renderizar(cena)          # a live atual continua enquanto monta
                        try:
                            musicas = preparar_musicas(cena["estilo"])
                        except Exception:                 # sem internet para listar: usa o que já tem
                            musicas = sorted(a for a in MUS.glob("*.m4a") if ".tmp" not in a.name)
                        if not mudou:
                            reinicios += 1
                            log("live caiu, religando; próxima espera", espera, "s")
                            tentar_em, espera = time.time() + espera, min(espera * 2, 120)
                        live.iniciar(video, musicas, destino)
                        no_ar, inicio = alvo, time.time()
                        log("no ar:", cena["nome"], f"({len(musicas)} músicas)")
                    except Exception as e:
                        erro = str(e)
                        no_ar = alvo                      # não insiste na cena quebrada a cada ciclo
                        tentar_em = time.time() + 60
                        log("erro:", erro)
                situacao = "no ar" if live.p and live.p.poll() is None else "religando"
            retrato = (situacao, cena["nome"] if cena else None, erro)
            if retrato != avisado or time.time() - ultimo_status >= 30:
                api("PATCH", "/rest/v1/status?id=eq.1", {
                    "visto_em": datetime.now().astimezone().isoformat(), "situacao": situacao,
                    "cena": cena["nome"] if cena else None, "temperatura": temp, "bateria": carga,
                    "na_tomada": tomada, "reinicios": reinicios, "erro": erro[:300] or None,
                    "no_ar_desde": datetime.fromtimestamp(inicio).astimezone().isoformat() if no_ar and inicio else None})
                ultimo_status, avisado = time.time(), retrato
        except Exception as e:
            log("erro no ciclo:", e)
        time.sleep(POLL)


if __name__ == "__main__":
    principal()
