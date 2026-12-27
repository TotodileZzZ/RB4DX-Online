"""Pontuacoes e placares do servidor RB4.

Cada pontuacao recebida vira uma linha em dados/pontuacoes.jsonl, com o envio
original do jogo dentro. Nada e apagado: ao abrir, o servidor le o arquivo e
refaz os placares na memoria.

Formatos conferidos no eboot (detalhes em analise/NOTAS-ONLINE.md):
  leaderboards/scores/submit/   envio (0xd22d90). Cada jogador manda duas
                                entradas: o instrumento que tocou e o 6 (geral)
  leaderboards/...              telas de placar (0xdb5e20, 0xc3b490, 0x9f5ea0)
  events/song_leaderboard/      painel da biblioteca de musicas (0xd24c20)

Tipo errado na resposta derruba o jogo: texto e sempre texto, numero e sempre
inteiro de ate 31 bits.
"""
import json
import os
import re
import threading
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
PASTA = os.environ.get("RB4_DADOS") or os.path.join(BASE, "dados")
ARQ_PONTOS = os.path.join(PASTA, "pontuacoes.jsonl")
ARQ_JOGADORES = os.path.join(PASTA, "jogadores.json")

TITULO = "Placar do servidor"
POR_PAGINA = 25
MAX_BIBLIOTECA = 20       # o jogo so le 20 linhas no painel
SEM_CLASSE = 6            # tier_rank que o jogo usa quando nao ha classe
DOURADA, VERMELHA = 6, 7  # valores de "stars" (confirmar com um envio real)
INT_MAX = 2**31 - 1

trava = threading.RLock()
jogadores = {}            # conta -> nome do perfil
melhores = {}             # (modo, musica, instrumento) -> {conta: melhor}
campanha = {}             # conta -> melhor total da carreira


# --- arquivos --------------------------------------------------------------

def ler_json(arquivo, padrao):
    try:
        with open(arquivo, encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return padrao
    return dados if isinstance(dados, type(padrao)) else padrao


def salvar_json(arquivo, dados):
    """Troca o arquivo de uma vez, para nunca ficar pela metade."""
    os.makedirs(PASTA, exist_ok=True)
    temporario = arquivo + ".novo"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(temporario, arquivo)


def _acrescentar(registro):
    os.makedirs(PASTA, exist_ok=True)
    with open(ARQ_PONTOS, "ab+") as f:
        if f.seek(0, os.SEEK_END):
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":        # linha cortada (queda de luz): nao colar nela
                f.write(b"\n")
        f.write(json.dumps(registro, ensure_ascii=False).encode("utf-8") + b"\n")


# --- jogadores -------------------------------------------------------------

def identificar(codigo):
    """Codigo de login montado pelo plugin: RB4DX:<conta>:<nome do perfil>."""
    m = re.fullmatch(r"RB4DX:([0-9]{1,20}):(.{1,16})", codigo if isinstance(codigo, str) else "")
    return (m[1], m[2]) if m else (None, None)


def lembrar(conta, nome):
    with trava:
        if jogadores.get(conta) != nome:
            jogadores[conta] = nome
            salvar_json(ARQ_JOGADORES, jogadores)


def nome_de(conta):
    return jogadores.get(conta) or "Jogador " + conta[-4:]


# --- receber pontuacoes ----------------------------------------------------

def _inteiro(v, minimo=0, maximo=INT_MAX):
    return v if type(v) is int and minimo <= v <= maximo else None


def _ler(envio):
    """Entrada do jogo -> campos usados aqui; None se faltar o essencial."""
    if not isinstance(envio, dict):
        return None
    conta = envio.get("platform_uid")
    musica = _inteiro(envio.get("song_id"), -2**31, 2**32)
    instrumento = _inteiro(envio.get("instrument"), 0, 99)
    pontos = _inteiro(envio.get("score"))
    if not isinstance(conta, str) or not re.fullmatch(r"[0-9]{1,20}", conta):
        return None
    if musica is None or instrumento is None or pontos is None:
        return None
    return {
        "conta": conta, "musica": musica, "instrumento": instrumento, "pontos": pontos,
        "modo": "brutal" if envio.get("game_mode") == "brutal" else "score",
        "estrelas": _inteiro(envio.get("stars"), 0, 9) or 0,
        "dificuldade": _inteiro(envio.get("difficulty"), 0, 9) or 0,
        "porcento": _inteiro(envio.get("percentage"), 0, 100) or 0,
        "combo": envio.get("full_combo") is True,
        "trapaca": bool(envio.get("cheated")),
    }


def _aplicar(p, hora):
    """Poe no placar se for a melhor do jogador na musica; devolve True se foi."""
    if p["trapaca"] or p["pontos"] == 0:
        return False
    quadro = melhores.setdefault((p["modo"], p["musica"], p["instrumento"]), {})
    antes = quadro.get(p["conta"])
    # maior dificuldade em que ja fez combo completo (-1 = nunca) e mais estrelas
    combo_em = max(p["dificuldade"] if p["combo"] else -1, antes["combo_em"] if antes else -1)
    estrelas = max(p["estrelas"], antes["estrelas"] if antes else 0)
    if antes is None or p["pontos"] > antes["pontos"]:
        quadro[p["conta"]] = {**p, "hora": hora, "combo_em": combo_em, "estrelas": estrelas}
        return True
    antes["combo_em"], antes["estrelas"] = combo_em, estrelas
    return False


def registrar(envios):
    """Guarda as pontuacoes de um envio; devolve frases para o terminal."""
    frases = []
    hora = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    with trava:
        for envio in envios if isinstance(envios, list) else []:
            p = _ler(envio)
            if p is None:
                frases.append("pontuacao incompleta, ignorada")
                continue
            _acrescentar({"hora": hora, "envio": envio})
            melhor = _aplicar(p, hora)
            nota = "recorde" if melhor else "nao passou o recorde"
            if p["trapaca"]:
                nota = "FORA DO PLACAR, o jogo marcou trapaca: %s" % (envio.get("cheat_reason") or "?")
            frases.append("%s: musica %d, instrumento %d, %d pontos, %d estrelas, %d%% (%s)" % (
                nome_de(p["conta"]), p["musica"], p["instrumento"], p["pontos"],
                p["estrelas"], p["porcento"], nota))
    return frases


def registrar_campanha(conta, pontos):
    pontos = _inteiro(pontos, 0, 2**62)
    if pontos is None:
        return False
    with trava:
        _acrescentar({"hora": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                      "conta": conta, "campanha": pontos})
        campanha[conta] = max(pontos, campanha.get(conta, 0))
    return True


def carregar():
    """Refaz tudo a partir dos arquivos. Linha estragada e pulada."""
    with trava:
        jogadores.clear()
        melhores.clear()
        campanha.clear()
        jogadores.update({c: n for c, n in ler_json(ARQ_JOGADORES, {}).items() if isinstance(n, str)})
        try:
            linhas = open(ARQ_PONTOS, encoding="utf-8", errors="replace").read().splitlines()
        except OSError:
            linhas = []
        for linha in linhas:
            try:
                r = json.loads(linha)
                if "campanha" in r:
                    campanha[r["conta"]] = max(r["campanha"], campanha.get(r["conta"], 0))
                else:
                    p = _ler(r["envio"])
                    if p:
                        _aplicar(p, r["hora"])
            except (ValueError, KeyError, TypeError):
                continue


# --- montar os placares ----------------------------------------------------

def _linhas(quadro, eu):
    """Do maior para o menor; empate fica com quem fez primeiro."""
    ordem = sorted(quadro.items(), key=lambda i: (-i[1]["pontos"], i[1]["hora"]))
    saida = []
    for posicao, (conta, m) in enumerate(ordem, 1):
        combo_em = m.get("combo_em", -1)
        linha = {
            "username": nome_de(conta), "platform_uid": conta, "is_you": conta == eu,
            "rank": posicao, "score": min(m["pontos"], INT_MAX),
            "percentage": m.get("porcento", 0), "difficulty": m.get("dificuldade", 0),
            # 2 = o recorde foi combo completo; 1 = foi em outra tentativa (0xdb6464)
            "high_score_fc": 2 if m.get("combo") else 1 if combo_em >= 0 else 0,
        }
        if combo_em >= 0:
            linha["highest_fc_diff"] = combo_em
        saida.append(linha)
    return saida


# placares gerais: quanto cada musica vale (os tipos "skill" e "streakblocks"
# dependem de contas do servidor original e por ora ficam vazios)
GERAIS = {
    "score": lambda m: m["pontos"],
    "brutal": lambda m: m["pontos"],
    "goldstars": lambda m: int(m["estrelas"] >= DOURADA),
    "redstars": lambda m: int(m["estrelas"] >= VERMELHA),
    "fullcombos": lambda m: int(m["combo_em"] >= 0),
    "totalstars": lambda m: min(m["estrelas"], 5),
}


def _somar_musicas(tipo, instrumento):
    total = {}
    valor = GERAIS.get(tipo)
    modo = "brutal" if tipo == "brutal" else "score"
    for (m, _, i), quadro in melhores.items():
        if valor and m == modo and i == instrumento:
            for conta, melhor in quadro.items():
                t = total.setdefault(conta, {"pontos": 0, "hora": ""})
                t["pontos"] += valor(melhor)
                t["hora"] = max(t["hora"], melhor["hora"])
    return {conta: t for conta, t in total.items() if t["pontos"]}


def placar(rota, params, eu):
    """Uma pagina de placar. Sem "page" no pedido, abre onde o jogador esta.
    Antes da musica o jogo pede a pagina 0 com 100 linhas: e a primeira."""
    tipo = params.get("type") if isinstance(params.get("type"), str) else "score"
    instrumento = _inteiro(params.get("instrument"), 0, 99)
    por_pagina = _inteiro(params.get("count"), 1, 100) or POR_PAGINA
    pagina = _inteiro(params.get("page"))
    if pagina == 0:
        pagina = 1
    with trava:
        if "/campaign/" in rota:
            quadro = {c: {"pontos": p, "hora": ""} for c, p in campanha.items() if p}
        elif rota.startswith("leaderboards/song/"):
            musica = _inteiro(params.get("song_id"), -2**31, 2**32)
            quadro = melhores.get(("brutal" if tipo == "brutal" else "score", musica, instrumento), {})
        else:
            quadro = _somar_musicas(tipo, instrumento)
        linhas = _linhas(quadro, eu)
    if pagina is None:
        meu = next((l["rank"] for l in linhas if l["is_you"]), 1)
        pagina = (meu - 1) // por_pagina + 1
    inicio = (pagina - 1) * por_pagina
    return {"leaderboard": linhas[inicio:inicio + por_pagina],
            "leaderboard_count": len(linhas), "page": pagina}


def painel_biblioteca(params, eu):
    """Placar da musica escolhida na biblioteca. None se o pedido nao servir.

    O jogo exige todos os campos do cabecalho e descarta a resposta se song_id
    ou instrument nao forem os do pedido."""
    musica = _inteiro(params.get("song_id"), -2**31, INT_MAX)
    instrumento = _inteiro(params.get("instrument"), 0, 99)
    if musica is None or instrumento is None:
        return None
    with trava:
        linhas = _linhas(melhores.get(("score", musica, instrumento), {}), eu)
    mostrar = linhas[:MAX_BIBLIOTECA]
    meu = next((l["rank"] for l in linhas if l["is_you"]), 0)
    if meu > MAX_BIBLIOTECA:                      # longe do topo: 10 primeiros + vizinhos
        inicio = min(meu - 6, len(linhas) - 10)
        mostrar = linhas[:10] + linhas[inicio:inicio + 10]
    for l in mostrar:
        l["player_type"] = "self" if l.pop("is_you") else "top" if l["rank"] == 1 else "friend"
        l["rank_points"] = 0
    return {
        "song_id": musica, "instrument": instrumento, "tier_rank": SEM_CLASSE,
        "total": len(linhas), "rank_points_eligible": False,
        "clan_rank_points": 0, "max_clan_rank_points": 0,
        "text_title": TITULO, "leaderboard": mostrar,
    }


carregar()
