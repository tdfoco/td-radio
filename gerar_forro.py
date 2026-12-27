#!/usr/bin/env python3
"""Sintetizador autoral de Forró Pé de Serra Instrumental (Sanfona, Zabumba e Triângulo).
Usa apenas a biblioteca padrão do Python + FFmpeg. Gera faixas instrumentais 100% originais."""
import array
import math
import random
import subprocess
import wave
from pathlib import Path

SR = 22050  # 22.05 kHz gera muito rápido no A71; FFmpeg converte p/ 44.1 kHz estéreo + loudnorm

# Notas MIDI -> Hz
def midi_hz(m):
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def misturar(buf, inicio, amostras, ganho=1.0):
    n = len(buf)
    fim = min(n, inicio + len(amostras))
    for i in range(max(0, inicio), fim):
        buf[i] += amostras[i - inicio] * ganho


def zabumba_grave(dur=0.28):
    """Pele grave da zabumba (batida redonda de forró pé de serra)."""
    n = int(SR * dur)
    out = [0.0] * n
    fase = 0.0
    for i in range(n):
        t = i / SR
        freq = 56.0 + 78.0 * math.exp(-t * 28.0)
        fase += 2.0 * math.pi * freq / SR
        env = math.exp(-t * 11.0) * (1.0 - math.exp(-t * 260.0))
        out[i] = math.sin(fase) * env * 0.85
    return out


def zabumba_bacalhau(dur=0.11):
    """Tapa seco de bacalhau na pele de baixo da zabumba."""
    n = int(SR * dur)
    rnd = random.Random(101)
    out = [0.0] * n
    prev = 0.0
    for i in range(n):
        t = i / SR
        env = math.exp(-t * 36.0)
        ruido = rnd.uniform(-1.0, 1.0)
        # Filtro passa-alta simples + corpo médio
        hp = ruido - 0.65 * prev
        prev = ruido
        corpo = math.sin(2.0 * math.pi * 240.0 * t) * 0.45
        out[i] = (hp * 0.55 + corpo) * env * 0.55
    return out


def triangulo(aberto=False):
    """Triângulo metálico nordestino (série inarmônica aguda)."""
    dur = 0.24 if aberto else 0.065
    decay = 11.0 if aberto else 52.0
    n = int(SR * dur)
    freqs = (2960.0, 4180.0, 5620.0, 7490.0)
    amps = (0.35, 0.30, 0.22, 0.13)
    out = [0.0] * n
    for i in range(n):
        t = i / SR
        env = math.exp(-t * decay) * (1.0 - math.exp(-t * 500.0))
        s = 0.0
        for f, a in zip(freqs, amps):
            s += a * math.sin(2.0 * math.pi * f * t)
        out[i] = s * env * (0.28 if aberto else 0.18)
    return out


def nota_sanfona(freq, dur, vel=0.5, vibrato=4.8):
    """Timbre de fole/palheta dupla de sanfona (acordeon suave, estilo pé de serra)."""
    n = int(SR * dur)
    out = [0.0] * n
    atk = min(0.035, dur * 0.25)
    rel = min(0.08, dur * 0.30)
    for i in range(n):
        t = i / SR
        if t < atk:
            env = t / atk
        elif t > dur - rel:
            env = max(0.0, (dur - t) / rel)
        else:
            env = 0.88 + 0.12 * math.sin(2.0 * math.pi * 1.4 * t)  # respiração do fole
        vib = 1.0 + 0.0035 * math.sin(2.0 * math.pi * vibrato * t)
        f1 = freq * vib
        f2 = freq * 1.0032 * vib  # segunda palheta levemente desafinada (musette suave)
        # Harmônicos quentes (fundamental + 2ª + 3ª + 4ª atenuada)
        w1 = 2.0 * math.pi * f1 * t
        w2 = 2.0 * math.pi * f2 * t
        s = (
            0.55 * (math.sin(w1) + math.sin(w2)) * 0.5
            + 0.28 * (math.sin(2 * w1) + math.sin(2 * w2)) * 0.5
            + 0.12 * math.sin(3 * w1)
            + 0.05 * math.sin(4 * w1)
        )
        out[i] = s * env * vel
    return out


def baixo_sanfona(freq, dur, vel=0.45):
    """Baixaria quente da mão esquerda da sanfona."""
    n = int(SR * dur)
    out = [0.0] * n
    for i in range(n):
        t = i / SR
        env = (1.0 - math.exp(-t * 60.0)) * math.exp(-t * 5.2)
        w = 2.0 * math.pi * freq * t
        out[i] = (0.72 * math.sin(w) + 0.22 * math.sin(2 * w) + 0.06 * math.sin(3 * w)) * env * vel
    return out


FAIXAS = [
    {
        "arquivo": "forro_01_xote_do_sertao.m4a",
        "nome": "Xote do Sertão",
        "ritmo": "xote",
        "bpm": 86,
        "tonica": 62,  # Ré Mixolídio (D)
        "progressoes": [
            (0, [0, 4, 7, 10]),    # D7
            (5, [5, 9, 12]),       # G
            (7, [7, 10, 14]),      # Am
            (0, [0, 4, 7]),        # D
        ],
        "seed": 11,
        "compassos": 32,
    },
    {
        "arquivo": "forro_02_baiao_da_serra.m4a",
        "nome": "Baião da Serra",
        "ritmo": "baiao",
        "bpm": 98,
        "tonica": 64,  # Mi Mixolídio (E)
        "progressoes": [
            (0, [0, 4, 7, 10]),
            (0, [0, 4, 7]),
            (5, [5, 9, 12]),
            (10, [10, 14, 17]),    # bVII clássico nordestino!
        ],
        "seed": 23,
        "compassos": 36,
    },
    {
        "arquivo": "forro_03_luar_na_varanda.m4a",
        "nome": "Luar na Varanda",
        "ritmo": "xote",
        "bpm": 80,
        "tonica": 67,  # Sol Maior / Mixolídio suave (G)
        "progressoes": [
            (0, [0, 4, 7]),
            (9, [9, 12, 16]),      # Em
            (5, [5, 9, 12]),       # C
            (7, [7, 11, 14, 17]),  # D7
        ],
        "seed": 37,
        "compassos": 32,
    },
    {
        "arquivo": "forro_04_arrasta_pe_suave.m4a",
        "nome": "Arrasta-Pé da Noite",
        "ritmo": "baiao",
        "bpm": 106,
        "tonica": 60,  # Dó Mixolídio (C)
        "progressoes": [
            (0, [0, 4, 7]),
            (10, [10, 14, 17]),    # Bb
            (5, [5, 9, 12]),       # F
            (7, [7, 11, 14, 17]),  # G7
        ],
        "seed": 53,
        "compassos": 40,
    },
]

# Escala mixolídia nordestina (semitons): 0, 2, 4, 5, 7, 9, 10, 12
MIXOLIDIA = [0, 2, 4, 5, 7, 9, 10, 12, 14, 16]


def sintetizar_faixa(spec, destino_m4a):
    rnd = random.Random(spec["seed"])
    bpm = spec["bpm"]
    ritmo = spec["ritmo"]
    step_s = 60.0 / bpm / 4.0  # semicolcheia (16 passos por compasso)
    compassos = spec["compassos"]
    total_s = compassos * 16 * step_s + 2.0
    buf = [0.0] * int(SR * total_s)

    z_gr = zabumba_grave()
    z_bc = zabumba_bacalhau()
    tri_f = triangulo(False)
    tri_a = triangulo(True)

    tonica = spec["tonica"]
    progs = spec["progressoes"]
    nota_idx = 4

    for c in range(compassos):
        raiz, acorde = progs[c % len(progs)]
        base_t = c * 16 * step_s
        suave = (c < 2 or c >= compassos - 2)
        intensidade = 0.72 if suave else 1.0

        # --- Percussão: Zabumba + Triângulo ---
        for s in range(16):
            t_s = base_t + s * step_s
            pos = int(t_s * SR)
            if ritmo == "baiao":
                # Baião tradicional: tum (0), bacalhau (2), tum (3), tum (6), bacalhau (10), tum (11)
                if s in (0, 3, 6, 11):
                    misturar(buf, pos, z_gr, 0.78 * intensidade)
                if s in (2, 10, 14):
                    misturar(buf, pos, z_bc, 0.62 * intensidade)
                # Triângulo: aberto nos contratempo (2, 6, 10, 14)
                if s % 4 == 2:
                    misturar(buf, pos, tri_a, 0.82 * intensidade)
                elif s % 2 == 0:
                    misturar(buf, pos, tri_f, 0.70 * intensidade)
            else:
                # Xote pé de serra: tum (0), tum (6), bacalhau (4, 12), tum (8)
                if s in (0, 6, 8):
                    misturar(buf, pos, z_gr, 0.75 * intensidade)
                if s in (4, 12):
                    misturar(buf, pos, z_bc, 0.60 * intensidade)
                if s in (2, 6, 10, 14):
                    misturar(buf, pos, tri_a, 0.75 * intensidade)
                elif s % 2 == 0:
                    misturar(buf, pos, tri_f, 0.65 * intensidade)

        # --- Baixaria da Sanfona (tônica e quinta) ---
        for beat, semi in ((0, raiz), (8, raiz + 7)):
            pos = int((base_t + beat * step_s) * SR)
            misturar(buf, pos, baixo_sanfona(midi_hz(tonica - 24 + semi), step_s * 5.0, 0.42 * intensidade))

        # --- Harmonia (Acorde de Sanfona suave) ---
        for beat in (0, 8):
            pos = int((base_t + beat * step_s) * SR)
            for semi in acorde:
                misturar(buf, pos, nota_sanfona(midi_hz(tonica - 12 + semi), step_s * 6.5, 0.14 * intensidade))

        # --- Melodia Instrumental de Sanfona (improviso melódico nordestino) ---
        if c >= 2 and c < compassos - 1:
            s = 0
            while s < 16:
                if rnd.random() < 0.22:
                    s += 2
                    continue
                dur_steps = rnd.choice((2, 2, 4, 4, 6))
                if s + dur_steps > 16:
                    dur_steps = 16 - s
                passo = rnd.choice((-2, -1, -1, 0, 1, 1, 2))
                nota_idx = max(0, min(len(MIXOLIDIA) - 1, nota_idx + passo))
                # Aproxima de notas do acorde no tempo forte
                if s in (0, 8) and rnd.random() < 0.7:
                    alvo = rnd.choice(acorde) % 12
                    melhor = min(range(len(MIXOLIDIA)), key=lambda idx: abs((MIXOLIDIA[idx] % 12) - alvo))
                    nota_idx = melhor
                freq = midi_hz(tonica + MIXOLIDIA[nota_idx])
                pos = int((base_t + s * step_s) * SR)
                misturar(buf, pos, nota_sanfona(freq, dur_steps * step_s * 0.92, 0.30 * intensidade))
                s += dur_steps

    # Normaliza pico com folga e salva WAV temporário -> M4A (-16 LUFS)
    pico = max((abs(x) for x in buf), default=1.0) or 1.0
    escala = 0.88 / pico
    pcm = array.array("h", (max(-32767, min(32767, int(x * escala * 32767))) for x in buf))
    wav_tmp = destino_m4a.with_suffix(".wav")
    m4a_tmp = destino_m4a.with_suffix(".tmp.m4a")
    with wave.open(str(wav_tmp), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(wav_tmp),
                "-af", "acompressor=threshold=-16dB:ratio=2.5,aecho=0.8:0.7:45:0.18,loudnorm=I=-16:TP=-1.5:LRA=11",
                "-ar", "44100", "-ac", "2", "-c:a", "aac", "-b:a", "160k",
                str(m4a_tmp),
            ],
            check=True,
            stdin=subprocess.DEVNULL,
        )
        m4a_tmp.replace(destino_m4a)
    finally:
        wav_tmp.unlink(missing_ok=True)
        m4a_tmp.unlink(missing_ok=True)


def garantir_faixas_forro(pasta_musicas):
    """Garante que existam faixas autorais de Forró Pé de Serra Instrumental prontas no aparelho."""
    pasta = Path(pasta_musicas)
    pasta.mkdir(exist_ok=True)
    prontas = []
    for spec in FAIXAS:
        alvo = pasta / spec["arquivo"]
        if not alvo.exists():
            print(f"gerando faixa autoral: {spec['nome']} ({spec['ritmo']}, {spec['bpm']} BPM)", flush=True)
            sintetizar_faixa(spec, alvo)
        prontas.append(alvo)
    return prontas


if __name__ == "__main__":
    base = Path(__file__).resolve().parent / "musicas"
    arqs = garantir_faixas_forro(base)
    print(f"Pronto! {len(arqs)} faixas de Forró Pé de Serra em {base}")
