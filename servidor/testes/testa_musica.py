"""Da tela de dificuldade ate os resultados, com consoles de mentira e a sala de verdade.

   python testa_musica.py [-v]     (registros vao para uma pasta temporaria)
"""
import struct
import sys
import time

from console_falso import Console
from partida import mensagens, sala

if "-v" not in sys.argv:
    sala.print = lambda *a, **k: None
sala.ESPERA_COMECAR = 0.6


def confere(cond, texto):
    assert cond, texto
    print("  ok ", texto)


def ate_a_dificuldade(lider, outros=(), musicas=((5, "cinco"),)):
    """Lider chama a biblioteca, escolhe, todos confirmam e carregam."""
    todos = [lider, *outros]
    for q in todos:                             # o que sobrou da rodada anterior
        q.escuta(200)
        q.msgs.clear()
    lider.pede("ContinueToLibrary")
    for q in todos:
        q.espera("SetlistChanged")
    for i, n in musicas:
        lider.pede("LibrarySetSongSelection", musica=n, x28=i)
        listas = [q.espera("SetlistChanged") for q in todos]
    for q in outros:                            # cada um escolhe pelo menos uma
        q.pede("LibrarySetSongSelection", musica=musicas[0][1], x28=musicas[0][0])
        listas = [z.espera("SetlistChanged") for z in todos]
    for q in todos:
        q.pede("SetUserSongChoicesConfirmed", sim=True)
        q.pede("ReportMountedSetlist", x20=listas[0]["x10"])
    for q in todos:
        r = q.espera("ContinueToDifficultySelect_Response")
        assert q.est[2]["fase"] == 2, q.est[2]
    return r["x20"]


def lugar(c):
    return next(u for u in c.est[0] if u["conta"] == c.conta)


def quieto(c, nome, s=0.8):
    """Certeza de que esta mensagem NAO chega."""
    fim = time.time() + s
    while time.time() < fim:
        c.escuta()
    return all(n != nome for n, _ in c.msgs)


def pontos(n):
    """Numeros finais reconheciveis."""
    return {"versao": 3, "x0": [n + i for i in range(30)], "x168": [n] * 12, "x198": ["a", "musica %d" % n],
            "x390": [{"a": str(n), "b": 1, "c": 2, "d": True, "e": False}] * 4, "x388": "nada", "x46c": -n}


print("um console, duas musicas")
s = sala.criar("RB4DX-" + "a" * 32, {}, "1001")
a = Console(s, [1, 5, 9])
a.entra(setlist_type=0, setlist_length=1)
a.banda()
nomes = ate_a_dificuldade(a, musicas=((5, "cinco"), (9, "nove")))
confere(nomes == ["cinco", "nove"], "chegou na dificuldade")
a.pede("DifficultySelectClearSelection", x1c=0, x20=True, x21=True)
a.pede("DifficultySelectQuery", x1c=0)
r = a.espera("DifficultySelectQuery_Response")
confere(r["sucesso"] and r["pos"] == 0 and r["jogador"] == a.id and r["dificuldades"] == [0, 1, 2, 3], "a sala responde a tela de dificuldade")
confere(r["partes"] == [{"instrumento": 0, "livre": True}, {"instrumento": 1, "livre": True}], "guitarra e baixo livres")
a.pede("DifficultySelectSetDifficulty", x1c=0, dificuldade=3)
confere(not a.espera("DifficultySelectSetDifficulty_Response")["sucesso"], "dificuldade antes do instrumento e recusada")
a.pede("DifficultySelectSetInstrument", x1c=0, instrumento=2)
confere(not a.espera("DifficultySelectSetInstrument_Response")["sucesso"], "bateria no controle de guitarra e recusada")
a.pede("DifficultySelectSetInstrument", x1c=0, instrumento=1)
r = a.espera("DifficultySelectSetInstrument_Response")
confere(r["sucesso"] and r["instrumento"] == 1 and (lugar(a)["faixa"], lugar(a)["instrumento"]) == (2, 1), "baixo aceito e no estado")
a.pede("DifficultySelectSetDifficulty", x1c=0, dificuldade=3)
r = a.espera("DifficultySelectSetDifficulty_Response")
confere(r["sucesso"] and r["dificuldade"] == 3 and lugar(a)["dificuldade"] == 3, "expert aceito e no estado")
a.pede("DifficultySelectClearSelection", x1c=0, x20=False, x21=True)
confere(quieto(a, "StartSongLoad") and a.est[2]["fase"] == 2 and lugar(a)["instrumento"] == 1, "voltar atras segura o comeco")
a.pede("DifficultySelectClearSelection", x1c=0, x20=True, x21=True)
a.pede("DifficultySelectQuery", x1c=0)
a.espera("DifficultySelectQuery_Response")
a.pede("DifficultySelectSetInstrument", x1c=0, instrumento=0)
a.espera("DifficultySelectSetInstrument_Response")
a.pede("DifficultySelectSetDifficulty", x1c=0, dificuldade=0)
r = a.espera("StartSongLoad")
confere(r["musicas"] == ["cinco", "nove"] and r["vez"] == 1 and a.est[2]["fase"] == 3, "todos escolheram: carrega, ja na fase 3")
confere((lugar(a)["faixa"], lugar(a)["instrumento"], lugar(a)["dificuldade"]) == (1, 0, 0), "instrumento continua no estado")
confere((a.est[2]["x1d60"], a.est[2]["x1d68"]) == (1, 2), "musica 1 de 2")
confere(quieto(a, "StartSong"), "espera o console carregar")
a.manda("ReadyToPlay")
confere(a.espera("StartSong")["indice"] == 0, "carregou: comeca")
for i in range(5):
    a.manda("BeatMatcherPoll", tempo=1000.0 * i, quem=0)
a.manda("ChangeDifficultyInGame", tempo=5000.0, quem=0, dificuldade=2)
a.ate(lambda: lugar(a)["dificuldade"] == 2, "trocar a dificuldade tocando")
a.manda("GameFinished", tempo=180000.0, quem=0)
r = a.espera("SongWin")
confere(r["itens"] == [] and r["indice"] == 0, "fim: a sala pede os numeros")
a.pede("UploadLocalStats", x1c=0, numeros=pontos(700))
r = a.espera("SongWin")
confere([i["faixa"] for i in r["itens"]] == [1] and r["itens"][0]["numeros"]["x0"] == list(range(700, 730)) and
        r["itens"][0]["numeros"]["x390"][0]["a"] == "700", "e devolve os de todos")
confere(not lugar(a)["pronto"], "ninguem pronto ainda")
a.pede("TauntingUpdateOnSongResults", x1c=0, sim=True)
a.pede("ReadyUpOnSongResults", x1c=0, sim=True)
a.ate(lambda: lugar(a)["pronto"] and lugar(a)["provoca"], "pronto nos resultados")
print("  ok  pronto nos resultados")
a.pede("ContinueToNextSong", x1c=0)
r = a.espera("ContinueToNextSong_Response")
confere(r["sucesso"] and r["indice"] == 1 and r["vez"] == 2 and a.est[2]["x1d60"] == 2, "proxima musica")
confere(not lugar(a)["pronto"] and not lugar(a)["provoca"], "prontos zerados")
a.manda("ReadyToPlay")
confere(a.espera("StartSong")["indice"] == 1, "segunda musica comeca")
# a banda perdeu: o console mostra a tela dele e so manda o que o lider escolher
a.pede("ChangeSettings", bits=[True] + [False] * 5)
a.ate(lambda: a.est[2]["mod0"], "ligar o sem falhar na tela de musica perdida")
print("  ok  liga o sem falhar na tela de musica perdida")
a.pede("RequestSongRestart")
r = a.espera("PrepareToRestart")
confere((r["x0c"], r["indice"], r["vez"]) == (False, 1, 3), "recomecar no meio")
a.manda("ReadyToPlay")
confere(a.espera("StartSong")["indice"] == 1, "recomeca")
a.manda("GameFinished", tempo=1.0, quem=0)
a.espera("SongWin")
a.pede("UploadLocalStats", x1c=0, numeros=pontos(1))
confere(len(a.espera("SongWin")["itens"]) == 1, "fim da segunda")
a.pede("RestartSongFromSongResults", x1c=0)
r = a.espera("PrepareToRestart")
confere((r["x0c"], r["indice"], r["vez"]) == (True, 1, 4), "tocar de novo pelos resultados")
a.manda("ReadyToPlay")
a.espera("StartSong")
a.manda("GameFinished", tempo=1.0, quem=0)
a.espera("SongWin")
a.pede("UploadLocalStats", x1c=0, numeros=pontos(2))
a.espera("SongWin")
a.pede("ContinueToNextSong", x1c=0)
confere(a.espera("ReturnToGreenRoom_Response")["sucesso"] and a.est[2]["fase"] == 0, "depois da ultima, volta para a sala")
confere((lugar(a)["instrumento"], lugar(a)["faixa"]) == (6, 6) and a.eu()["na_banda"], "sem instrumento, ainda na banda")

print("dois consoles com guitarra")
b = Console(s, [1, 5])
b.entra()
confere(b.banda() == 3, "o segundo ganha o lugar 3")
ate_a_dificuldade(a, [b])
for q in (a, b):
    q.pede("DifficultySelectQuery", x1c=0)
    assert [p["livre"] for p in q.espera("DifficultySelectQuery_Response")["partes"]] == [True, True]
a.pede("DifficultySelectSetInstrument", x1c=0, instrumento=0)
a.espera("DifficultySelectSetInstrument_Response")
r = b.espera("DifficultySelect_AllowedPartsUpdate")
confere(r["jogador"] == b.id and r["pos"] == 3 and [p["livre"] for p in r["partes"]] == [False, True], "guitarra ocupada some para o outro")
b.pede("DifficultySelectSetInstrument", x1c=3, instrumento=0)
confere(not b.espera("DifficultySelectSetInstrument_Response")["sucesso"], "nao da para pegar a mesma")
a.pede("DifficultySelectClearSelection", x1c=0, x20=True, x21=True)
confere([p["livre"] for p in b.espera("DifficultySelect_AllowedPartsUpdate")["partes"]] == [True, True], "largou: livre de novo")
a.pede("DifficultySelectSetInstrument", x1c=0, instrumento=0)
a.espera("DifficultySelectSetInstrument_Response")
b.pede("DifficultySelectSetInstrument", x1c=3, instrumento=1)
confere(b.espera("DifficultySelectSetInstrument_Response")["sucesso"], "o outro fica com o baixo")
a.pede("DifficultySelectSetDifficulty", x1c=0, dificuldade=3)
confere(quieto(a, "StartSongLoad"), "espera o segundo escolher")
b.pede("DifficultySelectSetDifficulty", x1c=3, dificuldade=1)
ra, rb = a.espera("StartSongLoad"), b.espera("StartSongLoad")
confere(ra == rb and ra["musicas"] == ["cinco", "cinco"] and ra["vez"] == 5, "os dois carregam juntos")
a.manda("ReadyToPlay")
b.espera("SongUploadComplete")
a.escuta(200)
a.msgs.clear()
confere(quieto(a, "StartSong", 1.6) and quieto(a, "SongUploadComplete", 0), "um carregou, espera o outro")
b.espera("SongUploadComplete")
b.manda("ReadyToPlay")
print("  ok  quem espera o arquivo da musica e liberado, e o aviso se repete ate ele carregar")
a.espera("StartSong"), b.espera("StartSong")
b.pede("RequestSongRestart")
confere(quieto(b, "PrepareToRestart", 0.3), "so o lider recomeca")
def ao_vivo(faixa, pontos, sequencia, reinicio, tempo=4000.0):
    v = [faixa, pontos, pontos, 0, 0, bits(.5), sequencia, bits(.25), bits(-3.4028234663852886e+38), 0, 0, 0,
         int(sequencia > 0), 0, bits(tempo), reinicio]
    return dict(jogador=(0, 0, 0, 0), x1c=mensagens.MARCA_AO_VIVO, x80=v)


bits = lambda x: struct.unpack("<i", struct.pack("<f", x))[0]
b.manda("StatsPanelUpdate", **ao_vivo(2, 768, 5, 7))
a.ate(lambda: a.vivo.get(2), "pontos do outro durante a musica")
v = a.vivo[2]
confere((v[0], v[0x14], v[0x1c], v[0x30], v[0x31], v[0x38]) == (768, 5, bits(.25), 1, 1, 0) and list(a.vivo) == [2, "fim"]
        and a.vivo["fim"] == {0x188: bits(4000.0), 0x198: 7}, "um ve os pontos do outro ao vivo")
a.manda("StatsPanelUpdate", **ao_vivo(1, 19860, 0, 4))
b.ate(lambda: b.vivo.get(1), "e o outro ve os dele")
confere(b.vivo[1][0] == 19860 and b.vivo[1][0x31] == 0 and b.vivo["fim"][0x198] == 7 and 2 not in b.vivo,
        "cada um so recebe o do outro, com o numero de recomecos do proprio console")
b.manda("StatsPanelUpdate", **ao_vivo(2, 800, 6, 7))
a.ate(lambda: a.vivo[2][0] == 800, "atualiza")
confere(a.vivo["fim"][0x198] == 4 and a.objeto != b.objeto and min(a.objeto, b.objeto) >= 2, "no objeto certo de cada console")
confere(a.est[0][3]["x168"] == 0, "os pontos ao vivo nao viram painel de resultados")
b.manda("StatsPanelUpdate", jogador=(0, 0, 0, 0), x1c=mensagens.MARCA_AO_VIVO, x80=[9, 1])
a.manda("GameFinished", tempo=9.0, quem=0)
confere(quieto(a, "SongWin", 0.4), "espera o outro acabar")
b.manda("GameFinished", tempo=9.0, quem=3)
for q, n in ((a, 10), (b, 20)):
    assert q.espera("SongWin")["itens"] == []
    q.pede("UploadLocalStats", x1c=0, numeros=pontos(n))
ra, rb = a.espera("SongWin"), b.espera("SongWin")
confere(ra == rb and [(i["faixa"], i["numeros"]["x0"][0]) for i in ra["itens"]] == [(1, 10), (2, 20)], "cada um recebe os pontos dos dois")
vazio = [a.est[0][3][k] for k in ("x160", "x168", "x170", "x198", "x1a0")]
confere(vazio == [0, 0, (1 << 64) - 1, 0, 0], "resultados: paineis do outro ainda vazios")
b.pede("StatsPanelUpdate", x1c=3, x20=[2, 4], x40=[77, 78], x60=["premio", "outro"], x80=[5, 6], xa0=[True, False])
b.pede("StatsPanelFocusUpdate", x1c=3, x20=1)
b.pede("TrackTextureUpdate", x20="braco_azul", x28=33)
a.ate(lambda: a.est[0][3]["x1f0"] == "braco_azul" and a.est[0][3]["x1f8"] == 33, "visual do braco do outro")
u = a.est[0][3]
confere([u["x%x" % k] for k in (0x160, 0x168, 0x170, 0x178, 0x198, 0x1a0, 0x1a8)] == [1, 2, 2, 4, 2, 77, 78]
        and u["x180"] == (1 << 64) - 1 and [u["x1b8"], u["x1c0"], u["x1c8"], u["x1d0"], u["x1d4"], u["x1dc"], u["x1dd"]]
        == ["premio", "outro", "", 5, 6, True, False], "um ve os paineis do outro")
b.pede("ContinueToNextSong", x1c=3)
confere(not b.espera("ContinueToNextSong_Response")["sucesso"], "so o lider passa para a proxima")
b.pede("ReadyUpOnSongResults", x1c=3, sim=True)
a.ate(lambda: a.est[0][3]["pronto"] and not a.est[0][0]["pronto"], "um ve o outro pronto")
for q in (a, b):
    q.msgs.clear()
a.pede("ContinueToNextSong", x1c=0)
a.espera("ContinueToNextSong_Response"), b.espera("ContinueToNextSong_Response")
b.espera("SongUploadComplete")
print("  ok  liberado tambem na musica seguinte")
confere(a.est[0][3]["x168"] == 0 and a.est[0][3]["x1f0"] == "braco_azul", "musica nova: paineis limpos, braco continua")
a.manda("ReadyToPlay"), b.manda("ReadyToPlay")
a.espera("StartSong"), b.espera("StartSong")
b.rede.fecha()
a.ate(lambda: a.est[2]["pessoas"] == 1, "o outro caiu", 40)
a.manda("GameFinished", tempo=9.0, quem=0)
a.espera("SongWin")
a.pede("UploadLocalStats", x1c=0, numeros=pontos(5))
r = a.espera("SongWin")
confere([(i["faixa"], i["numeros"]["x0"][0]) for i in r["itens"]] == [(1, 5), (2, 0)], "quem caiu entra zerado, para a musica acabar")
a.pede("ReturnToLibrary")
confere(a.espera("ReturnToLibrary_Response")["sucesso"] and a.est[2]["fase"] == 1, "dos resultados para a biblioteca")

print("limites de tempo")
sala.ESPERA_CARREGAR = sala.ESPERA_NUMEROS = 0.5
sala.ESPERA_ACABAR = 1
c = Console(s, [1, 5])
c.entra()
c.pede("ReadyUp", x1c=1, controle="drum", musicas=c.musicas)
c.espera("ReadyUp_Response")
a.pede("ReturnToGreenRoom")
c.espera("ReturnToGreenRoom_Response")
ate_a_dificuldade(a, [c])
c.pede("DifficultySelectQuery", x1c=1)
confere([p["instrumento"] for p in c.espera("DifficultySelectQuery_Response")["partes"]] == [2, 3], "bateria: normal e pro")
for q, i in ((a, 0), (c, 3)):
    q.pede("DifficultySelectSetInstrument", x1c=0, instrumento=i)
    q.pede("DifficultySelectSetDifficulty", x1c=0, dificuldade=2)
a.espera("StartSongLoad"), c.espera("StartSongLoad")
confere((lugar(c)["faixa"], lugar(c)["instrumento"]) == (0, 3), "bateria pro usa a faixa da bateria")
a.manda("ReadyToPlay")
a.espera("StartSong"), c.espera("StartSong")
print("  ok  quem nao carrega a tempo nao segura os outros")
a.manda("GameFinished", tempo=9.0, quem=0)
a.espera("SongWin")
r = a.espera("SongWin")
confere([i["faixa"] for i in r["itens"]] == [0, 1] and all(i["numeros"]["versao"] == 3 for i in r["itens"]), "nem quem nao acaba ou nao manda os numeros")
c.pede("LeaveGreenRoom")
c.espera("LeaveGreenRoom_Response")
a.pede("DropOutToGreenRoom")
a.ate(lambda: a.est[2]["fase"] == 0 and not a.eu()["na_banda"], "saiu da musica: sala de espera")
print("  ok  saiu da musica: sala de espera")
s.fim = True
s.join(10)
print("TUDO CERTO")
