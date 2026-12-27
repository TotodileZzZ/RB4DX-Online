"""Um console de mentira: conecta numa sala, fala como o jogo e guarda o que chega.

Usado por testa_sala.py e testa_servidor.py. Importe antes de qualquer outra parte
do servidor: aqui os registros sao desviados para uma pasta temporaria.
"""
import os
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
SERVIDOR = os.path.normpath(os.path.join(AQUI, ".."))
os.environ.setdefault("RB4_DADOS", tempfile.mkdtemp(prefix="rb4_teste_"))
sys.path.insert(0, SERVIDOR)
from partida import estado, fluxo, mensagens as m                       # noqa: E402


def le_estado(dados):
    """Pacote 0x29 -> (usuarios, pessoas, sala) do canal 1 do objeto 0."""
    r = fluxo.Leitura(dados)
    assert (r.cru(8), r.cru(8), r.cru(64)) == (0x29, 0, 0)
    for canal in range(16):
        if r.bool():
            n = r.comp(32)
            r.alinha()
            assert canal == 1
            sub = fluxo.Leitura(b"")
            sub.b = r.pega(n)
            fora = estado.le(sub)
            assert sub.sobra() == 0
    return fora


def le_vivo(dados, vagas):
    """Pacote 0x29 do objeto da partida -> NetworkID; vagas[faixa][lugar] recebe o que mudou
    (os campos soltos do fim ficam em vagas["fim"])."""
    r = fluxo.Leitura(dados)
    assert (r.cru(8), r.cru(8)) == (0x29, 0)
    objeto = r.cru(64)
    assert not r.bool() and not r.bool() and r.bool(), "canal 2"
    r.comp(32)
    r.alinha()
    for onde, lugares in [(f, m.VAGA) for f in range(m.VAGAS)] + [("fim", m.FIM_VAGAS)]:
        for k in lugares:
            if r.bool():
                vagas.setdefault(onde, {})[k] = r.cru(1 if k in m.VAGA_BITS or k >= 0x19c else 32)
    return objeto


def le_personagens(dados):
    """Pacote 0x29 do objeto 1 -> {posicao: personagem} (0 a 3 banda, 4 a 7 padrao)."""
    r = fluxo.Leitura(dados)
    assert (r.cru(8), r.cru(8), r.cru(64)) == (0x29, 0, 1)
    assert [r.bool()] == [True]
    n = r.comp(32)
    r.alinha()
    ini = r.i
    fora = {i: m._le(r, "Personagem") for i in range(8) if r.bool()}
    assert r.i - ini == n and not any(r.bool() for _ in range(15)) and r.sobra() < 8
    return fora


def personagem(nome, peca="camisa"):
    return {"nome": nome, "a": True, "b": 3, "c": False, "pecas": [
        {"a": "%s_%d" % (peca, i), "b": False, "tintas": [{"a": "t%d" % k, "b": k} for k in range(4)],
         "cores": [{"a": True, "cor": [0x3f000000, 0, 1, 0x3f800000], "b": 7}] * 3} for i in range(26)]}


class Console:
    n = 0

    def __init__(self, s, musicas, nome=None, conta=None):
        """s: a sala, ou so a porta dela."""
        Console.n += 1
        self.id = (Console.n, -Console.n, 7, 9)
        self.nome, self.conta = nome or "Jogador %d" % Console.n, conta or str(1000 + Console.n)
        self.musicas = musicas
        self.rede = fluxo.Rede()
        assert self.rede.conecta(os.environ.get("RB4_IP", "127.0.0.1"), getattr(s, "porta", s))
        self.servidor, self.msgs, self.est, self.fora = None, [], None, False
        self.palco, self.vestidos = {}, 0       # personagens recebidos
        self.vivo, self.objeto = {}, None       # pontos ao vivo recebidos e em qual objeto
        self.padrao = [personagem("%s %d" % (self.nome, i)) for i in range(4)]
        self.ate(lambda: self.servidor, "conectar")

    def escuta(self, ms=20):
        r = self.rede.recebe(ms)
        while r:
            guid, _, d = r
            if d[0] == 0x10:
                self.servidor = guid
            elif d[0] == 0x29 and d[9] == 1:
                self.vestidos += 1
                self.palco.update(le_personagens(d))
            elif d[0] == 0x29 and int.from_bytes(d[2:10], "big") >= 2:
                self.objeto = le_vivo(d, self.vivo)
            elif d[0] == 0x29:
                self.est = le_estado(d)
            elif d[0] in (0x15, 0x16):
                self.fora = True
            else:
                x = m.le_pacote(d)
                if x:
                    assert "erro" not in x[1], x
                    self.msgs.append(x)
                    if x[0] == "RequestStandins":       # o jogo responde na hora (0x98db60)
                        assert x[1]["jogador"] == self.id
                        self.manda("RequestStandins_Response", jogador=self.id, personagens=self.padrao)
            r = self.rede.recebe(0)

    def ate(self, cond, oque, s=6):
        fim = time.time() + s
        while time.time() < fim:
            self.escuta()
            v = cond()
            if v:
                return v
        raise AssertionError("%s: nao aconteceu: %s; ultimas: %s" % (self.nome, oque, [x[0] for x in self.msgs[-5:]]))

    def manda(self, nome, /, **c):
        self.rede.manda(self.servidor, m.pacote(nome, **c))

    def espera(self, nome):
        """Proxima mensagem com este nome (as anteriores sao descartadas)."""
        def acha():
            for i, (n, c) in enumerate(self.msgs):
                if n == nome:
                    del self.msgs[:i + 1]
                    return c, True
        return self.ate(acha, nome)[0]

    def entra(self, mods=(), **opcoes):
        self.manda("JoinGreenRoom", v1=1, versao=23, jogador=self.id, nome=self.nome, conta=self.conta,
                   musicas=self.musicas, opcoes={**opcoes, "mods": [i in mods for i in range(8)]})
        # o jogo repete aqui o "sem falhar" das opcoes da sala (0xd43410)
        self.manda("ChangeSettings", jogador=self.id, bits=[0 in mods] + [False] * 5)
        r = self.espera("JoinGreenRoom_Response")
        if r["sucesso"]:
            self.ate(lambda: self.est and self.eu(), "aparecer na sala")
        return r

    def eu(self):
        return next((p for p in self.est[1][:self.est[2]["pessoas"]] if p["conta"] == self.conta), None)

    def banda(self, tipo=0, compradas=None):
        """tipo do controle: 0 guitarra, 1 bateria, 2 voz."""
        self.manda("ReadyUp", jogador=self.id, x1c=tipo, controle="joypad", musicas=self.musicas if compradas is None else compradas)
        r = self.espera("ReadyUp_Response")
        assert r["sucesso"] and not r["agir"] and r["jogador"] == self.id
        self.ate(lambda: self.eu()["na_banda"], "entrar na banda")
        u = self.est[0][r["pos"]]
        assert u["ativo"] and u["lugar"] == r["pos"] and u["conta"] == self.conta and u["dono"] == self.rede.guid, u
        return r["pos"]

    def pede(self, nome, /, **c):
        self.manda(nome, jogador=self.id, **c)
