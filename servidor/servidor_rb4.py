"""Servidor privado do Rock Band 4.

Feito menu por menu: login, menu online (Quickplay), salas, pontuacoes e placares
respondem; o que falta e registrado em logs/ para irmos preenchendo endpoint por
endpoint. As pontuacoes ficam em dados/ (ver placares.py). A partida em si corre
por UDP (30840 em diante), neste mesmo programa: ver partida/sala.py.

- O jogo so fala HTTPS: rode servidor_https.py, que usa este Handler.
- Envelope lido pelo eboot em 0x358300 (tipos conferidos no disassembly):
      { "result": 1, "response": {...}, "version": 1, "env": "live" }
    result   numero; 1 = sucesso, qualquer outro valor = falha
    version  INTEIRO, e o login exige 1. O jogo converte sem checar o tipo:
             objeto/lista/texto aqui faz o jogo fechar (CE-108255-1)
    env      texto nao vazio
- Login (auth/authenticate_by_auth_code/) devolve session_id sem falar com a
  PSN. O codigo vem do plugin no console: RB4DX:<conta>:<nome do perfil>.
- Os pedidos chegam como params=<json>; a sessao vem em params["hmx.sid"].
- Endpoint ainda nao implementado responde falha (result 0) e fica em logs/.
- O jogo converte os campos sem checar o tipo: texto onde ele espera texto,
  numero onde espera numero. Campo que falta vale vazio/0 e e seguro.

Rodar:  python servidor_rb4.py [porta]     (padrao 8080)
"""
import json
import os
import re
import sys
import threading
import time
import traceback
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import opcoes_sala
import placares
from partida import sala as salas

if hasattr(sys.stdout, "reconfigure"):      # nome com letra estranha nao derruba o log
    sys.stdout.reconfigure(errors="replace")

PORTA = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
BASE = os.path.dirname(os.path.abspath(__file__))
# RB4_DADOS (testes) separa tambem os registros dos do console
PASTA_LOG = os.path.join(os.environ.get("RB4_DADOS") or BASE, "logs")
os.makedirs(PASTA_LOG, exist_ok=True)
ARQ_SESSOES = os.path.join(placares.PASTA, "sessoes.json")

# Versao do envelope: tem de ser o inteiro 1 (comparado em 0x3572fd).
VERSION = 1
SUCESSO = 1
FALHA = 0
ENV = "live"

trava = threading.Lock()
contador = 0
pedido = threading.local()      # pedido.ip: endereco deste servidor visto pelo console
# sessoes: sid -> {criado, conta}. Fica em arquivo para o jogo aberto continuar
# reconhecido quando o servidor reinicia.
sessoes = placares.ler_json(ARQ_SESSOES, {})


def agora():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def gravar(reg):
    nome = os.path.join(PASTA_LOG, datetime.now().strftime("%Y-%m-%d") + ".jsonl")
    with trava:
        with open(nome, "a", encoding="utf-8") as f:
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")


def envelope(dados, result=SUCESSO):
    return {
        "result": result,
        "response": dados if dados is not None else {},
        "version": VERSION,
        "env": ENV,
    }


class Recusa(Exception):
    """O pedido foi entendido, mas a resposta e "nao" (result 0)."""


# ---------------------------------------------------------------------------
# Handlers por endpoint. Recebem (params, sid) e devolvem o "response" (dict ou
# lista); raise Recusa("motivo") responde falha.
# 'params' = o JSON que o jogo manda no campo params do POST.
# ---------------------------------------------------------------------------

def conta_de(params, sid):
    """Quem esta pedindo: o jogo manda platform_uid em alguns pedidos; nos outros
    vale a conta informada no login."""
    conta = params.get("platform_uid")
    return conta if isinstance(conta, str) and conta else sessoes.get(sid, {}).get("conta")


def h_auth(params, sid):
    """Login. O jogo manda auth_code + env_id; devolvemos uma sessao."""
    conta, nome = placares.identificar(params.get("auth_code"))
    if conta:
        placares.lembrar(conta, nome)
    print("     login:", nome or "plugin sem nome de perfil", flush=True)
    novo = uuid.uuid4().hex
    with trava:
        for velho in [s for s, d in sessoes.items() if time.time() - d["criado"] > 2 * 86400]:
            del sessoes[velho]
        sessoes[novo] = {"criado": time.time(), "conta": conta}
        placares.salvar_json(ARQ_SESSOES, sessoes)
    return {
        "session_id": novo,
        "seconds_until_expiration": 86400,
        "timed_events": [],
    }


def h_refresh(params, sid):
    return {"session_id": sid or uuid.uuid4().hex, "seconds_until_expiration": 86400}


# --- menu online (somp = modo online do jogo) ------------------------------

def h_hub(params, sid):
    """Abre o menu. instrument_skill: chaves "0".."3" (int); sessions: salas."""
    return {"instrument_skill": {str(i): 0 for i in range(4)}, "sessions": []}


def h_opcoes(params, sid):
    return {"settings": opcoes_sala.lista()}


def h_emotes(params, sid):
    """Frases prontas da sala: listas de {id, parent_id, text, long_text, action_id}."""
    return {"categories": [], "messages": []}


def h_convidaveis(params, sid):
    """Amigos que podem ser convidados. Sem PSN nao ha lista de amigos."""
    return {"online_cnt": 0, "total_cnt": 0}


POR_PAGINA = 10
MAX_NOMES = 4                   # com mais de 4 jogadores o jogo recusa a sala


def _na_lista(r):
    """Uma sala na tela de busca (lida em 0xd8e200): campo que falta = sala escondida."""
    gente = sorted(r["pessoas"], key=lambda p: (not p["lider"], p["banda"] is None, p["banda"] or 0))
    return {
        "platform_session_guid": r["guid"],
        "leader_name": gente[0]["nome"] or "?",
        "in_progress": r["fase"] != salas.SALA,
        "band_state": r["fase"],
        "has_invite": False, "has_accepted": False, "has_friends": False, "has_clanmates": False,
        "current_shared_dlc": 0,
        "current_song_name": "", "current_song_artist": "",
        "status_icon_url": "", "objective_icon_url": "",
        "gameplay_mods": [m for m in r["mods"] if m < 3], **r["opcoes"],
        "duration": max(0, int(time.time() - r["criada"])),
        "players": [{"name": p["nome"] or "?", "platform_uid": p["conta"], "slot": 4 if p["banda"] is None else p["banda"],
                     "is_leader": p["lider"], "is_friend": False, "is_clanmate": False}
                    for p in gente[:MAX_NOMES]],
    }


def _salas_abertas(conta):
    """Salas com alguem dentro, menos as que ja tem esta conta."""
    return [r for r in salas.retratos() if r["pessoas"] and all(p["conta"] != conta for p in r["pessoas"])]


def h_navegar(params, sid):
    """Busca de salas. session_privacy: 0 = aba das publicas, 1 = as outras.
    Sem lista de amigos, as outras aparecem para todos, menos as so por convite."""
    conta = conta_de(params, sid)
    abertas = [r for r in _salas_abertas(conta) if r["opcoes"]["session_privacy"] != opcoes_sala.SO_CONVITE]
    publicas = [r for r in abertas if r["opcoes"]["session_privacy"] == opcoes_sala.PUBLICA]
    outras = [r for r in abertas if r not in publicas]
    lista = outras if params.get("session_privacy") else publicas
    pagina = params.get("page")
    pagina = pagina if type(pagina) is int and 1 <= pagina < 10000 else 1
    return {"num_pages": max(1, -(-len(lista) // POR_PAGINA)), "total_entries": len(lista),
            "page_size": POR_PAGINA, "private_session_count": len(outras),
            "sessions": [_na_lista(r) for r in lista[(pagina - 1) * POR_PAGINA:pagina * POR_PAGINA]]}


def h_quick_join(params, sid):
    """Entrar em qualquer sala publica que esteja esperando gente. Texto vazio:
    "nao ha sala", e o jogo cria uma."""
    for r in _salas_abertas(conta_de(params, sid)):
        if (r["opcoes"]["session_privacy"] == opcoes_sala.PUBLICA and r["fase"] == salas.SALA
                and sum(p["banda"] is not None for p in r["pessoas"]) < salas.MAX_BANDA
                and len(r["pessoas"]) < salas.MAX_PESSOAS):
            return {"platform_session_guid": r["guid"]}
    return {"platform_session_guid": ""}


def _guid_da_sala(params):
    guid = params.get("platform_session_guid")
    if not isinstance(guid, str) or not 0 < len(guid) < 128:
        raise Recusa("pedido de sala sem platform_session_guid")
    return guid


def h_criar_sala(params, sid):
    """Abre o servidor da partida e devolve o endereco dele."""
    print("     criar sala:", opcoes_sala.descrever(params), flush=True)
    sala = salas.criar(_guid_da_sala(params), params, conta_de(params, sid))
    if sala is None:
        raise Recusa("todas as portas de partida estao em uso")
    return salas.endereco(sala, pedido.ip)


def h_entrar_sala(params, sid):
    sala = salas.achar(_guid_da_sala(params))
    if sala is None:
        raise Recusa("essa sala nao existe mais")
    return salas.endereco(sala, pedido.ip)


# --- pontuacoes e placares ---------------------------------------------------

def h_pontuacoes(params, sid):
    """Fim da musica. O jogo so olha se deu certo."""
    for frase in placares.registrar(params.get("scores")):
        print("     ", frase, flush=True)
    return {}


def h_pontos_carreira(params, sid):
    conta = conta_de(params, sid)
    if not conta or not placares.registrar_campanha(conta, params.get("campaign_score")):
        raise Recusa("carreira sem jogador ou sem pontos")
    return {}


def h_painel_biblioteca(params, sid):
    painel = placares.painel_biblioteca(params, conta_de(params, sid))
    if painel is None:
        raise Recusa("pedido de placar sem musica ou instrumento")
    return painel


def h_itens_liberados(params, sid):
    """Itens que o servidor da de presente (numeros); a lista so acrescenta."""
    return {"entitlements": []}


def h_avisos(params, sid):
    return {"alerts": []}


def h_mural(params, sid):
    """Novidades do menu principal. Lista vazia = "nada recente"."""
    return {"inbox": []}


def h_lista_vazia(params, sid):
    return []


def h_ok(params, sid):
    return {}


ROTAS = {
    "auth/authenticate_by_auth_code/": h_auth,
    "auth/refresh_auth/": h_refresh,
    "somp/somp_hub/": h_hub,
    "somp/get_settings_info/": h_opcoes,
    "somp/get_emote_info/": h_emotes,
    "somp/get_eligible_invitee_count/": h_convidaveis,
    "somp/get_invite_status/": h_lista_vazia,          # convites enviados
    "somp/check_name_for_profanity/": h_lista_vazia,   # nomes reprovados
    "somp/browse_sessions/": h_navegar,
    "somp/quick_join/": h_quick_join,
    "somp/create_session/": h_criar_sala,
    "somp/join_by_session/": h_entrar_sala,
    "somp/update_session/": h_ok,                      # o lider conta o que mudou; ja sabemos
    "leaderboards/scores/submit/": h_pontuacoes,
    "leaderboards/scores/campaign/submit/": h_pontos_carreira,
    "events/song_leaderboard/": h_painel_biblioteca,
    "leaderboards/player/update/": h_ok,               # musicas que o jogador tem
    "leaderboards/player/update_songs/": h_ok,
    "leaderboards/player/featured_icon/get/": h_ok,    # sem icone escolhido
    "client_entitlements/get/": h_itens_liberados,
    "client_alerts/get/": h_avisos,
    "feed/recent/": h_mural,
    "feed/inbox/": h_mural,
    "datapoint/record/single/": h_ok,                  # estatisticas de uso
}
for _rota in ("song/player/", "song/friends/", "rb4/player/", "rb4/friends/", "player/",
              "friends/", "rb4/campaign/", "rb4/campaign/friends/"):
    # sem PSN nao ha lista de amigos: "amigos" mostra todos do servidor
    ROTAS["leaderboards/" + _rota] = (
        lambda params, sid, rota="leaderboards/" + _rota: placares.placar(rota, params, conta_de(params, sid)))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        pass

    def _tratar(self):
        global contador
        inicio = time.time()
        pedido.ip = self.connection.getsockname()[0]
        n = int(self.headers.get("Content-Length") or 0)
        corpo = self.rfile.read(n) if n else b""
        try:
            texto = corpo.decode("utf-8")
        except UnicodeDecodeError:
            texto = ""
        campos = {k: v[0] for k, v in parse_qs(texto).items()} if texto else {}

        # o jogo pede "/1/psn//events/...", com barra dobrada
        caminho = re.sub(r"/{2,}", "/", urlparse(self.path).path).lstrip("/")
        # O Dingo versiona o path: /<versao>/<plataforma>/<endpoint>.
        # Tira o prefixo (ex.: "1/psn/") pra casar com as chaves de ROTAS.
        rota = re.sub(r"^\d+/[^/]+/", "", caminho)
        try:
            params = json.loads(campos.get("params", "{}"))
        except ValueError:
            params = {}
        if not isinstance(params, dict):
            params = {}
        sid = params.get("hmx.sid") or None

        handler = ROTAS.get(rota)
        implementado = handler is not None
        if implementado:
            try:
                corpo_resp = envelope(handler(params, sid))
            except Recusa as e:
                corpo_resp = envelope({}, FALHA)
                print("     recusado: %s" % e, flush=True)
            except Exception:                   # defeito nosso: responde falha em vez de sumir
                corpo_resp = envelope({}, FALHA)
                print("     ERRO em %s\n%s" % (rota, traceback.format_exc()), flush=True)
        else:
            corpo_resp = envelope({}, FALHA)

        payload = json.dumps(corpo_resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

        with trava:
            contador += 1
            c = contador
        gravar({
            "n": c, "hora": agora(), "ms": int((time.time() - inicio) * 1000),
            "cliente": self.client_address[0], "metodo": self.command,
            "caminho": caminho, "implementado": implementado,
            "cab": dict(self.headers), "corpo_pedido": campos or texto,
            "resposta": corpo_resp,
        })
        marca = "ok " if implementado else "!! "
        print("%s%4d %s %s" % (marca, c, self.command, caminho or "/"), flush=True)

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _tratar


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", PORTA), Handler)
    print("Servidor RB4 na porta %d (logs em %s)" % (PORTA, PASTA_LOG), flush=True)
    print("Linhas com !! = endpoint que o jogo pediu e ainda nao implementamos.", flush=True)
    srv.serve_forever()
