"""O servidor inteiro, como no console: HTTPS para criar, procurar e entrar na sala,
e a partida por UDP. Sobe uma copia separada (dados numa pasta temporaria).
   python testa_servidor.py
"""
import base64
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from console_falso import AQUI, SERVIDOR, Console

PORTA = 8453
URL = "https://127.0.0.1:%d" % PORTA
ctx = ssl._create_unverified_context()


def pede(rota, **params):
    corpo = urllib.parse.urlencode({"params": json.dumps(params)}).encode()
    with urllib.request.urlopen(urllib.request.Request(URL + "/1/psn/" + rota, corpo), context=ctx, timeout=5) as r:
        j = json.loads(r.read())
    assert j["version"] == 1 and j["env"] and type(j["result"]) is int
    return j["response"] if j["result"] == 1 else None


def confere(cond, texto):
    assert cond, texto
    print("  ok ", texto)


def entra(conta, nome):
    return pede("auth/authenticate_by_auth_code/", auth_code="RB4DX:%s:%s" % (conta, nome), env_id=0)["session_id"]


INTEIROS = ("current_shared_dlc", "band_state", "session_privacy", "objective", "setlist_type", "setlist_order",
            "setlist_length", "song_picks", "min_skill", "min_shared_dlc", "duration")


def linha(s):
    """As exigencias do jogo (0xd8e200): faltou um campo ou veio de outro tipo, a sala some."""
    assert isinstance(s["platform_session_guid"], str) and s["platform_session_guid"]
    assert isinstance(s["leader_name"], str) and s["leader_name"]
    assert all(type(s[k]) is bool for k in ("in_progress", "has_invite", "has_friends", "has_clanmates", "has_accepted"))
    assert all(type(s[k]) is int and -2**31 <= s[k] < 2**31 for k in INTEIROS)
    assert all(isinstance(s[k], str) for k in ("current_song_name", "current_song_artist", "status_icon_url", "objective_icon_url"))
    assert isinstance(s["gameplay_mods"], list) and all(x in (0, 1, 2) for x in s["gameplay_mods"])
    assert 1 <= len(s["players"]) <= 4
    for p in s["players"]:
        assert isinstance(p["name"], str) and isinstance(p["platform_uid"], str) and p["slot"] in range(5)
        assert all(type(p[k]) is bool for k in ("is_leader", "is_friend", "is_clanmate"))
    return s


def procura(sid, **k):
    r = pede("somp/browse_sessions/", **{"hmx.sid": sid, "session_privacy": 0, "page": 1, "available_slot": 0, **k})
    assert all(type(r[x]) is int for x in ("num_pages", "total_entries", "page_size", "private_session_count"))
    assert r["num_pages"] >= 1 and len(r["sessions"]) <= r["page_size"]
    return r["private_session_count"], [linha(s) for s in r["sessions"]]


EU, OUTRO, TERCEIRO = "1000000000000000001", "1000000000000000002", "1000000000000000003"
SALA = "RB4DX-" + "d" * 32

TELA = os.path.join(os.environ["RB4_DADOS"], "tela.txt")
srv = subprocess.Popen([sys.executable, "-u", "-X", "utf8", os.path.join(SERVIDOR, "servidor_https.py"), str(PORTA)],
                       stdout=open(TELA, "w"), stderr=subprocess.STDOUT)
try:
    for _ in range(50):
        try:
            sid = entra(EU, "Primeiro")
            break
        except OSError:
            time.sleep(0.1)
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(AQUI, "valida.py"), URL, "--gravar"],
                       capture_output=True, text=True, errors="replace")
    assert r.stdout.strip().endswith("TUDO CERTO"), r.stdout[-500:] + r.stderr[-1500:]
    print("  ok  valida.py: %d conferencias dos menus e placares" % r.stdout.count("OK"))
    sid, sid2, sid3 = entra(EU, "Primeiro"), entra(OUTRO, "Segundo"), entra(TERCEIRO, "Terceiro")

    confere(procura(sid) == (0, []) and pede("somp/quick_join/", **{"hmx.sid": sid}) == {"platform_session_guid": ""}, "sem salas")
    confere(pede("somp/join_by_session/", **{"hmx.sid": sid, "platform_session_guid": SALA}) is None, "entrar em sala que nao existe: recusado")
    onde = pede("somp/create_session/", **{
        "desired_version": "2.3.7.1299228", "hmx.sid": sid, "min_shared_dlc": 0, "min_skill": 0, "objective": 101,
        "patch_number": 23, "platform_session_guid": SALA, "project_major_version": 2, "rivals_enabled": True,
        "session_privacy": 0, "setlist_order": 1, "setlist_type": 0, "song_picks": 0})
    confere(onde["instance_ip"] == "127.0.0.1" and type(onde["instance_port"]) is int and 0 < onde["instance_port"] < 65536
            and isinstance(onde["session_guid"], str) and onde["session_guid"]
            and len(base64.b64decode(onde["instance_public_key"], validate=True)) == 64, "sala criada, com endereco")
    confere(procura(sid2) == (0, []), "sala sem ninguem nao aparece na busca")
    a = Console(onde["instance_port"], [1, 2, 3], "Primeiro", EU)
    a.entra(setlist_length=2, setlist_order=1, objective=101)
    s = procura(sid2)[1]
    confere(len(s) == 1 and s[0]["platform_session_guid"] == SALA and s[0]["leader_name"] == "Primeiro" and not s[0]["in_progress"]
            and (s[0]["setlist_length"], s[0]["setlist_order"], s[0]["objective"]) == (2, 1, 101)
            and [(p["platform_uid"], p["slot"], p["is_leader"]) for p in s[0]["players"]] == [(EU, 4, True)], "outro jogador ve a sala")
    confere(procura(sid)[1] == [], "eu nao vejo a minha")
    confere(procura(sid2, session_privacy=1) == (0, []) and procura(sid2, page=2)[1] == [], "outra aba e segunda pagina vazias")
    confere(pede("somp/quick_join/", **{"hmx.sid": sid2}) == {"platform_session_guid": SALA}, "entrada rapida acha a sala")
    confere(pede("somp/join_by_session/", **{"hmx.sid": sid2, "platform_session_guid": SALA}) == onde, "e recebe o mesmo endereco")
    b = Console(onde["instance_port"], [2, 3, 4], "Segundo", OUTRO)
    b.entra()
    a.banda(), b.banda()
    confere(pede("somp/update_session/", **{"hmx.sid": sid, "session_guid": onde["session_guid"], "band_state": 0,
                                            "current_song_name": "", "players": []}) == {}, "aviso do lider aceito")
    a.pede("ContinueToLibrary")
    confere(b.espera("ContinueToLibrary_Response")["musicas"] == [2, 3], "os dois na biblioteca, com as musicas em comum")
    time.sleep(0.2)
    s = procura(sid3)[1][0]
    confere(s["in_progress"] and s["band_state"] == 1 and [p["slot"] for p in s["players"]] == [0, 3], "na busca: em andamento")
    confere(pede("somp/quick_join/", **{"hmx.sid": sid3}) == {"platform_session_guid": ""}, "entrada rapida nao cai em sala ocupada")
    fechada = pede("somp/create_session/", **{"hmx.sid": sid3, "platform_session_guid": SALA[:-1] + "e", "session_privacy": 1})
    c = Console(fechada["instance_port"], [1], "Terceiro", TERCEIRO)
    c.entra(session_privacy=1)
    n, publicas = procura(sid2)
    confere(n == 1 and publicas == [] and len(procura(sid2, session_privacy=1)[1]) == 1
            and pede("somp/quick_join/", **{"hmx.sid": entra("1000000000000000004", "Quatro")}) == {"platform_session_guid": ""},
            "sala so para amigos fica na outra aba e fora da entrada rapida")
    for ruim in ({}, {"platform_session_guid": 5}, {"platform_session_guid": ""}, {"platform_session_guid": "x" * 500}):
        assert pede("somp/create_session/", **ruim) is None and pede("somp/join_by_session/", **ruim) is None
    pede("somp/browse_sessions/", page="x", session_privacy=None)
    confere(entra(EU, "Primeiro"), "pedidos estragados nao derrubam o servidor")
    print("TUDO CERTO")
finally:
    srv.terminate()
    srv.wait(10)
    saida = open(TELA, encoding="utf-8", errors="replace").read()
    if "-v" in sys.argv or "ERRO" in saida:
        print(saida[-6000:])
