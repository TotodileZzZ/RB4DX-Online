"""Salas do modo online: as regras da partida.

Cada sala e uma thread com a sua porta UDP. O console do lider cria a sala por
HTTPS (somp/create_session/), recebe daqui o endereco e conecta. Dai em diante e
tudo por mensagens (mensagens.py) mais o estado da sala (estado.py), que o
servidor manda para todos sempre que muda.

So a thread da sala mexe nos dados dela. O HTTPS le apenas "retrato", um
dicionario pronto, trocado inteiro a cada mudanca.

Fases (o jogo confere: tela diferente da fase por 3 s = volta para a sala):
0 sala de espera, 1 biblioteca, 2 dificuldade, 3 musica (carregar, tocar, somar os
pontos e tela de resultados).
"""
import base64
import json
import os
import random
import threading
import time
import traceback
import uuid
from datetime import datetime

from . import estado, mensagens
from .fluxo import Rede

SALA, BIBLIOTECA, DIFICULDADE, MUSICA = range(4)
FASES = ("sala", "biblioteca", "dificuldade", "musica")

# dentro da fase da musica
CARREGANDO, TOCANDO, SOMANDO, RESULTADOS = range(4)

# lugar na banda = tipo do controle: 0 guitarra, 1 bateria, 2 voz, 3 segunda guitarra (ou baixo).
# O console usa a mesma ordem: outro lugar desenharia o jogador errado
LUGARES = {0: (0, 3), 3: (3, 0), 1: (1,), 2: (2,)}
# instrumentos: 0 guitarra, 1 baixo, 2 bateria, 3 bateria pro, 4 voz, 5 harmonia, 6 nenhum
PARTES = {0: (0, 1), 3: (0, 1), 1: (2, 3), 2: (4, 5)}
FAIXA = (1, 2, 0, 0, 3, 3, 6)   # instrumento -> faixa da musica (0 bateria, 1 guitarra, 2 baixo, 3 voz)
NENHUM = 6
DIFICULDADES = [0, 1, 2, 3]     # facil, medio, dificil, expert

PORTAS = range(30840, 30872)
CHAVE = base64.b64encode(bytes(64)).decode()    # a criptografia e desligada no console pelo plugin
MAX_PESSOAS, MAX_BANDA = 6, 4

SEM_NINGUEM_NO_INICIO = 90      # segundos sem ninguem ate a sala fechar
SEM_NINGUEM_DEPOIS = 20
ESPERA_MONTAR = 30              # tempo para todos carregarem as musicas da lista
ESPERA_COMECAR = 1.5            # todos escolheram a dificuldade: ainda da para voltar atras
ESPERA_CARREGAR = 60            # carregar a musica: depois disso comeca sem quem falta
REPETE_ENVIO = 1                # carregando: de quanto em quanto tempo libera quem espera o arquivo
ESPERA_ACABAR = 20              # um acabou a musica: limite para os outros
ESPERA_NUMEROS = 4              # fim da musica: limite para chegarem os pontos de todos

# musicas por setlist_length (curta, longa, epica)
PICKS_CADA = (1, 3, 5)          # setlist_type 0: cada um escolhe a sua parte
PICKS_UM_SO = (3, 6, 10)        # tipos 1 e 2: so o lider ou so o vocalista escolhe
PICKS_LIVRE = (5, 10, 20)       # tipo 3: todos escolhem ate encher a lista

# identificadores do RakNet que interessam ao servidor
CONECTOU, SAIU, CAIU = 0x13, 0x15, 0x16
# o console repete estas o tempo todo: so as primeiras vao para o registro
SILENCIOSAS = {"ClientToServerHeartbeat", "ClientActivity", "BeatMatcherPoll", "SingerPitchData",
               "BeatMatcherSwing", "BeatMatcherReleaseSwing", "BeatMatcherNonStrumSwing",
               "BeatMatcherFretButtonDown", "BeatMatcherFretButtonUp", "BeatMatcherWhammy",
               "BeatMatcherMercurySwitch", "BeatMatcherForceMercurySwitch", "AoVivo"}


# --- registro ----------------------------------------------------------------

_trava_log = threading.Lock()
PASTA_LOG = os.path.join(os.environ.get("RB4_DADOS") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")


def _grava_log(reg):
    nome = os.path.join(PASTA_LOG, "partida_" + datetime.now().strftime("%Y-%m-%d") + ".jsonl")
    with _trava_log:
        os.makedirs(PASTA_LOG, exist_ok=True)
        with open(nome, "a", encoding="utf-8") as f:
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")


# --- quem esta na sala ---------------------------------------------------------

class Pessoa:
    """Um console na sala. Na banda, "banda" e a posicao dele (0 a 3)."""

    def __init__(self, guid, numero, c):
        self.guid, self.numero = guid, numero
        self.jogador, self.nome, self.conta = c["jogador"], c["nome"], c["conta"]
        self.do_jogo = frozenset(c["musicas"])  # as do disco e da expansao: so vem aqui, na entrada
        self.musicas = self.do_jogo             # e as compradas, que vem ao entrar na banda (ReadyUp)
        self.personagem = None          # aparencia, como o console mandou
        self.banda = None
        self.painel = {}                # o que o console informa do painel do jogador
        self.braco = {}                 # visual do braco da guitarra dele
        self.resultado = {}             # resultados: paineis que ele tem e qual esta aberto
        self.reinicio = None            # vezes que a musica recomecou, pela conta do console dele
        self.confirmou = False          # biblioteca: escolhas confirmadas
        self.montou = None              # biblioteca: numero da lista que ele ja carregou
        self.instrumento, self.dificuldade = NENHUM, None
        self.pronto = False             # musica: carregada; resultados: pode seguir
        self.provoca = False            # resultados: esta provocando os outros
        self.acabou = False             # musica: tocou ate o fim
        self.numeros = None             # musica: pontos finais, como o console mandou

    def __str__(self):
        return self.nome or self.conta or "%x" % self.guid


class Sala(threading.Thread):
    def __init__(self, guid, opcoes, porta, dono=None):
        super().__init__(daemon=True, name="sala " + guid[-6:])
        self.guid = guid                                # platform_session_guid: o que o jogo mostra e procura
        self.sessao = str(uuid.uuid4())                 # session_guid: volta em somp/update_session/
        self.opcoes = {k: _inteiro(opcoes.get(k)) for k in estado.OPCOES}
        self.mods = [False] * 8                         # o primeiro e o "sem falhar"
        for m in opcoes.get("gameplay_mods") or []:
            if isinstance(m, int) and 0 <= m < 8:
                self.mods[m] = True
        self.porta = porta
        self.rede = Rede(porta, MAX_PESSOAS + 2)        # 2 a mais: para poder dizer "esta cheia"
        self.pessoas = []                               # ordem de chegada; ver "lider"
        self.lider = None
        self.dono, self.falta_dono = dono, True         # conta de quem criou, ate ela entrar
        self.criada = time.time()
        self.numero = 0
        self.fase, self.situacao = SALA, 0
        self.lista, self.num_lista = [], 0              # biblioteca: [(musica, id, Pessoa)]
        self.prazo = None                               # biblioteca: todos confirmaram; limite para carregar
        self.passo = CARREGANDO                         # fase da musica
        self.indice, self.vez = 0, 0                    # musica da lista; vezes que uma musica comecou
        self.tocando = set()                            # faixas (instrumentos) de quem comecou a musica
        self.depois = None                              # (hora, o que fazer): so um de cada vez
        self.tique = 0
        self.libera = 0                                 # hora do proximo SongUploadComplete
        self.fim = False
        self.vazia_desde, self.teve_gente = time.monotonic(), False
        self.repetir = []                               # horas em que o estado sera repetido
        self.palco = [None] * 4                         # personagem de cada lugar da banda, ja enviado a todos
        self.padrao = ()                                # personagens dos lugares sem jogador (os do lider)
        self.vestir = []                                # [(hora, Pessoa)]: quem chegou recebe todos os personagens
        self.contagem = {}
        self._retrata()

    # --- laco ------------------------------------------------------------------

    def run(self):
        self.anota("aberta na porta %d" % self.porta)
        try:
            while not self.fim:
                chegou = self.rede.recebe(50)
                while chegou:
                    self._trata(*chegou)
                    chegou = self.rede.recebe(0)
                self._relogio(time.monotonic())
        except Exception:
            self.anota("ERRO, sala encerrada\n" + traceback.format_exc())
        finally:
            _esquece(self)
            self.rede.fecha()
            self.anota("fechada; mensagens recebidas: %s" % (self.contagem or "nenhuma"))

    def _trata(self, guid, endereco, dados):
        try:
            if dados[0] == CONECTOU:
                self.anota("conectou: %s" % endereco)
            elif dados[0] in (SAIU, CAIU):
                p = self._quem(guid)
                self.anota("%s: %s" % ("saiu" if dados[0] == SAIU else "caiu", p or endereco))
                if p:
                    self._tira(p)
            else:
                m = mensagens.le_pacote(dados)
                if m:
                    self._mensagem(guid, *m, dados)
        except Exception:                       # um pedido com defeito nao derruba a sala
            self.anota("ERRO tratando %s\n%s" % (dados[:64].hex(), traceback.format_exc()))

    def _mensagem(self, guid, nome, c, dados):
        p = self._quem(guid)
        if nome == "StatsPanelUpdate" and c.get("x1c") == mensagens.MARCA_AO_VIVO:
            nome = "AoVivo"                     # nao e o painel: sao os pontos durante a musica
        n = self.contagem[nome] = self.contagem.get(nome, 0) + 1
        if n <= (2 if nome in SILENCIOSAS else 400) or nome == "AoVivo" and n % 200 == 0:
            self.anota("<- %s %s %s" % (p or "?", nome, mensagens.resumo(c)),
                       de=str(p or "?"), nome=nome, hex=dados.hex())
        if "erro" in c:
            return
        trata = getattr(self, "m_" + nome, None)
        if trata and (p or nome == "JoinGreenRoom"):
            trata(p if p else guid, c)

    def _relogio(self, agora):
        if self.repetir and agora >= self.repetir[0]:
            self.repetir.pop(0)
            self.manda_estado()
            if not self.padrao and self.lider:
                self.manda(self.lider, "RequestStandins", jogador=self.lider.jogador)
        if self.vestir and agora >= self.vestir[0][0]:
            p = self.vestir.pop(0)[1]
            if p in self.pessoas:
                self.rede.manda(p.guid, mensagens.personagens(dict(enumerate(self.palco)), self.padrao))
        if self.depois and agora >= self.depois[0]:
            faz, self.depois = self.depois[1], None
            faz()
        if self.prazo:
            if agora >= self.prazo:
                self._dificuldade()
            elif agora >= self.tique:           # contagem regressiva na tela
                self.tique = agora + 1
                self.manda_estado()
        if self.fase == MUSICA and self.passo == CARREGANDO and agora >= self.libera:
            self.libera = agora + REPETE_ENVIO
            self._libera_carga()
        if self.pessoas:
            self.vazia_desde = agora
        elif agora - self.vazia_desde > (SEM_NINGUEM_DEPOIS if self.teve_gente else SEM_NINGUEM_NO_INICIO):
            self.fim = True

    def _daqui(self, segundos, faz):
        self.depois = (time.monotonic() + segundos, faz)

    # --- envio -----------------------------------------------------------------

    def manda(self, p, nome, /, **campos):
        guid = p.guid if isinstance(p, Pessoa) else p
        self.rede.manda(guid, mensagens.pacote(nome, **campos))
        if nome != "ServerToClientHeartbeat":
            self.anota("-> %s %s %s" % (p if isinstance(p, Pessoa) else "?", nome, mensagens.resumo(campos)))

    def manda_banda(self, nome, /, **campos):
        for p in self.banda():
            self.manda(p, nome, **campos)

    def manda_estado(self, para=None):
        dados = mensagens.estado(0, {1: estado.escreve(*self._estado())})
        for p in [para] if para else self.pessoas:
            self.rede.manda(p.guid, dados)

    def mudou(self):
        """Alguem entrou, saiu ou mudou algo: todos recebem o estado novo."""
        self.manda_estado()
        self._veste()
        self._retrata()

    def _veste(self):
        """Quem mudou de lugar ou de roupa: todos recebem o personagem novo."""
        novo = [None] * 4
        for p in self.banda():
            novo[p.banda] = p.personagem
        muda = {i: x for i, x in enumerate(novo) if x != self.palco[i]}
        self.palco = novo
        if muda:
            dados = mensagens.personagens(muda)
            for p in self.pessoas:
                self.rede.manda(p.guid, dados)

    def m_CharOutfitUpdate(self, p, c):
        p.personagem = c["personagem"]
        self._veste()

    def m_RequestStandins_Response(self, p, c):
        """Os personagens que tocam nos lugares sem jogador: valem os do lider."""
        if p is self.lider and c["personagens"] != self.padrao:
            self.padrao = c["personagens"]
            dados = mensagens.personagens({}, self.padrao)
            for q in self.pessoas:
                self.rede.manda(q.guid, dados)

    def _estado(self):
        us = [estado.novo(estado.USUARIO) for _ in range(MAX_BANDA)]
        ps = [estado.novo(estado.PESSOA) for _ in range(MAX_PESSOAS)]
        s = estado.novo(estado.SALA)
        for d, p in zip(ps, self.pessoas):
            d.update(dono=p.guid, jogador=p.jogador, nome=p.nome, conta=p.conta,
                     lider=p is self.lider, na_banda=p.banda is not None)
        for p in self.banda():
            us[p.banda].update(p.painel, **p.braco, **p.resultado, dono=p.guid, jogador=p.jogador, nome=p.nome, conta=p.conta,
                               lugar=p.banda, ativo=True, faixa=FAIXA[p.instrumento],
                               instrumento=p.instrumento, dificuldade=p.dificuldade or 0,
                               pronto=self.fase == MUSICA and self.passo == RESULTADOS and p.pronto,
                               provoca=p.provoca)
        s.update(self.opcoes, pessoas=len(self.pessoas), fase=self.fase, situacao=self.situacao)
        s.update({"mod%d" % i: v for i, v in enumerate(self.mods)})
        if self.fase == MUSICA:
            s.update(x1d60=self.indice + 1, x1d68=len(self.lista))
        if self.prazo:                          # "todos confirmaram, esperando carregar"
            s.update(x1d74=True, x1d78=max(0, int(self.prazo - time.monotonic())))
        return us, ps, s

    def _retrata(self):
        """O que o HTTPS mostra na busca de salas."""
        self.retrato = {
            "guid": self.guid, "sessao": self.sessao, "fase": self.fase, "opcoes": dict(self.opcoes),
            "criada": self.criada,
            "mods": [i for i, v in enumerate(self.mods) if v],
            "pessoas": [{"nome": p.nome, "conta": p.conta, "banda": p.banda, "lider": p is self.lider}
                        for p in self.pessoas],
        }

    def anota(self, texto, **mais):
        print("     [%s] %s" % (self.guid[-6:], texto), flush=True)
        _grava_log({"hora": datetime.now().isoformat(timespec="milliseconds"), "sala": self.guid,
                    "texto": texto, **mais})

    # --- pessoas ---------------------------------------------------------------

    def _quem(self, guid):
        return next((p for p in self.pessoas if p.guid == guid), None)

    def banda(self):
        return sorted((p for p in self.pessoas if p.banda is not None), key=lambda p: p.banda)

    def m_JoinGreenRoom(self, quem, c):
        guid = quem.guid if isinstance(quem, Pessoa) else quem
        for p in [p for p in self.pessoas if p.guid == guid or p.conta and p.conta == c["conta"]]:
            self._tira(p)                       # voltou antes de a conexao velha cair
        if len(self.pessoas) >= MAX_PESSOAS:
            self.manda(guid, "JoinGreenRoom_Response", indice=-1, sucesso=False, outro_erro=True)
            return
        p = Pessoa(guid, self.numero, c)
        self.numero += 1
        self.pessoas.append(p)
        self.teve_gente = True
        if self.falta_dono and self.dono in (None, p.conta):
            # quem criou a sala: so aqui vem o tamanho da lista e os modificadores
            # (o jogo os esquece em somp/create_session/)
            self.falta_dono, self.lider = False, p
            self._opcoes(c["opcoes"])
        elif self.lider is None:
            self.lider = p
        self.manda(p, "JoinGreenRoom_Response", indice=p.numero, sucesso=True, pode_sozinho=True)
        self.mudou()
        # o jogo so aceita o estado depois de abrir a tela da sala
        agora = time.monotonic()
        self.repetir = sorted(self.repetir + [agora + s for s in (0.5, 1, 2, 4, 8)])
        self.vestir += [(agora + s, p) for s in (1, 5)]
        self.vestir.sort(key=lambda x: x[0])

    def _tira(self, p):
        self.pessoas.remove(p)
        if p is self.lider:
            self.lider = next(iter(self.banda() or self.pessoas), None)
        self._saiu_da_banda(p)
        self.mudou()

    def m_LeaveGreenRoom(self, p, c):
        self.manda(p, "LeaveGreenRoom_Response", sucesso=True)
        self._tira(p)

    def m_KickUser(self, p, c):
        alvo = next((q for q in self.pessoas if q is not p and c["x28"] and q.conta == c["x28"]), None) or \
               next((q for q in self.pessoas if q is not p and c["x20"] in (q.conta, q.nome)), None)
        pode = p is self.lider and alvo is not None
        self.manda(p, "KickUser_Response", jogador=p.jogador, x20=c["x20"], x28=c["x28"], sucesso=pode)
        if pode:
            self.manda(alvo, "YouWereKicked", x10=c["x20"], x18=c["x28"])
            self._tira(alvo)

    # --- sala de espera ----------------------------------------------------------

    def m_ReadyUp(self, p, c):
        """Entrar na banda. x1c e o tipo do controle (ver LUGARES)."""
        p.musicas = p.do_jogo | frozenset(c["musicas"])
        ocupados = {q.banda for q in self.pessoas if q is not p}
        livres = [i for i in LUGARES.get(c["x1c"], ()) if i not in ocupados]
        if not livres or p.banda is None and self.fase not in (SALA, BIBLIOTECA):
            # ja tem quem toque isso, ou a musica ja comecou: o jogo so fecha o painel
            self.manda(p, "ReadyUp_Response", jogador=p.jogador, sucesso=False, motivo=-1)
            return
        novo = p.banda is None
        if novo:
            p.banda = livres[0]
        if novo and self.fase == BIBLIOTECA:    # a banda ja esta escolhendo: vai direto para la
            self._chegou_na_biblioteca(p)
        else:
            self.manda(p, "ReadyUp_Response", jogador=p.jogador, pos=p.banda, sucesso=True, motivo=-1)
            self.mudou()

    def m_Unready(self, p, c):
        self._saiu_da_banda(p)
        self.manda(p, "Unready_Response", jogador=p.jogador, sucesso=True)
        self.mudou()

    def m_DropOutToGreenRoom(self, p, c):
        """O console voltou sozinho para a sala (controle desligado, erro...)."""
        self._saiu_da_banda(p)
        self.mudou()

    def _saiu_da_banda(self, p):
        p.banda = None
        p.instrumento, p.dificuldade = NENHUM, None
        if self.fase == SALA:
            return
        if not self.banda():
            self._fase(SALA)
        elif self.fase == DIFICULDADE:          # a parte dele ficou livre
            self._avisa_partes(p)
            self._confere_escolhas()
        elif self.fase == MUSICA:
            self._confere_musica()
        elif self.fase == BIBLIOTECA:           # as escolhas de quem saiu vao embora
            if any(q is p for _, _, q in self.lista):
                self.lista = [x for x in self.lista if x[2] is not p]
                self._lista_nova()
            else:
                self._manda_lista()
            self._confere_confirmacoes()

    def m_OvershellStateUpdate(self, p, c):
        painel = {k: v for k, v in c.items() if k[0] == "x" and not isinstance(v, list)}
        for nome, passo in (("x70", 4), ("x90", 8), ("x118", 8)):
            inicio = int(nome[1:], 16)
            painel.update({"x%x" % (inicio + passo * i): v for i, v in enumerate(c[nome])})
        if painel != p.painel:
            p.painel = painel
            self.mudou()

    def m_ClientToServerSetSessionStatus(self, p, c):
        if p is self.lider and c["estado"] != self.situacao:
            self.situacao = c["estado"]
            self.mudou()

    def _opcoes(self, novas):
        self.opcoes.update({k: novas[k] for k in estado.OPCOES})
        self.mods = list(novas["mods"])

    def m_ChangeSessionOptions(self, p, c):
        pode = p is self.lider
        if pode:
            self._opcoes(c["opcoes"])
        self.manda(p, "ChangeSessionOptions_Response", jogador=p.jogador, sucesso=pode)
        self.mudou()

    def m_ChangeSettings(self, p, c):
        """Opcoes do jogador, mandadas ao entrar e quando ele muda. So o "sem falhar" e da
        sala, e vale o do lider (o jogo tambem o muda por aqui na tela de musica perdida)."""
        if p is self.lider and self.mods[0] != c["bits"][0]:
            self.mods[0] = c["bits"][0]
            self.mudou()

    def m_ClientToServerHeartbeat(self, p, c):
        self.manda(p, "ServerToClientHeartbeat")

    # --- troca de fase -------------------------------------------------------------

    def _fase(self, fase):
        self.anota("fase: %s" % FASES[fase])
        self.fase, self.prazo, self.depois = fase, None, None
        if fase in (SALA, BIBLIOTECA):
            self.lista = []
            self.num_lista += 1
        for p in self.pessoas:
            p.pronto = p.acabou = p.provoca = False
            if fase != MUSICA:
                p.confirmou, p.montou = False, None
                p.instrumento, p.dificuldade = NENHUM, None

    def m_ContinueToLibrary(self, p, c):
        self._biblioteca(p, "ContinueToLibrary_Response")

    def m_ReturnToLibrary(self, p, c):
        self._biblioteca(p, "ReturnToLibrary_Response")

    def _biblioteca(self, p, resposta):
        if p is not self.lider or p.banda is None:
            self.manda(p, resposta, jogador=p.jogador, sucesso=False)
            return
        self._fase(BIBLIOTECA)
        self.mudou()
        self.manda_banda(resposta, jogador=p.jogador, sucesso=True, musicas=sorted(self._em_comum()))
        self._manda_lista()

    def m_ReturnToGreenRoom(self, p, c):
        pode = p is self.lider
        if pode:
            self._fase(SALA)
            self.mudou()
            self.manda_banda("ReturnToGreenRoom_Response", jogador=p.jogador, sucesso=True)
        else:
            self.manda(p, "ReturnToGreenRoom_Response", jogador=p.jogador, sucesso=False)

    # --- biblioteca ------------------------------------------------------------------

    def _chegou_na_biblioteca(self, p):
        """Alguem entrou na banda com a escolha ja aberta: saem as musicas que ele nao tem."""
        comum = self._em_comum()
        fica = [x for x in self.lista if x[1] in comum]
        saiu_musica = len(fica) != len(self.lista)
        self.lista = fica
        self.prazo = None
        self.mudou()
        self.manda(p, "ReadyUp_Response", jogador=p.jogador, pos=p.banda, sucesso=True, motivo=-1,
                   agir=True, fase=BIBLIOTECA, musicas=sorted(comum))
        for q in self.banda():
            q.confirmou = False
            if q is not p:
                self.manda(q, "UpdateLibrarySongs", musicas=sorted(comum), x49=saiu_musica, x4a=saiu_musica)
        self._lista_nova()

    def _em_comum(self):
        """Musicas que todos da banda tem."""
        conjuntos = [p.musicas for p in self.banda()]
        return frozenset.intersection(*conjuntos) if conjuntos else frozenset()

    def _limites(self):
        """(maximo da lista, {posicao: quantas cada um pode escolher})"""
        tipo, tam = self.opcoes["setlist_type"], min(max(self.opcoes["setlist_length"], 0), 2)
        banda = self.banda()
        if tipo == 0:
            return PICKS_CADA[tam] * len(banda), {p.banda: PICKS_CADA[tam] for p in banda}
        if tipo == 3:
            return PICKS_LIVRE[tam], {p.banda: PICKS_LIVRE[tam] for p in banda}
        # so um escolhe. O vocalista so e conhecido na tela de dificuldade: vale o lider
        dono = self.lider if self.lider in banda else (banda[0] if banda else None)
        return PICKS_UM_SO[tam], {p.banda: PICKS_UM_SO[tam] if p is dono else 0 for p in banda}

    def _escolhidas(self, p):
        return [x for x in self.lista if x[2] is p]

    def _lista_nova(self):
        """A lista mudou: numero novo, e todos carregam as musicas de novo."""
        self.num_lista += 1
        self._manda_lista()

    def _manda_lista(self):
        total, cada = self._limites()
        vagas = [{} for _ in range(MAX_BANDA)]
        for p in self.banda():
            vagas[p.banda] = {"a": int(bool(self.lista) and p.montou == self.num_lista), "b": p.confirmou,
                              "c": len(self._escolhidas(p)), "d": cada[p.banda]}
        self.manda_banda("SetlistChanged", x10=self.num_lista, vagas=vagas, xc8=total,
                         musicas=[{"a": m, "b": p.banda or 0, "c": p.conta} for m, _, p in self._em_ordem()],
                         xb8=self.opcoes["setlist_type"], xbc=self.opcoes["setlist_order"],
                         xc0=self.opcoes["setlist_length"])

    def _em_ordem(self):
        """Rodizio (padrao): uma de cada jogador por vez. Em ordem: como foram escolhidas."""
        if self.opcoes["setlist_order"] != 0:
            return list(self.lista)
        filas = [self._escolhidas(p) for p in self.banda()]
        return [f[i] for i in range(max(map(len, filas), default=0)) for f in filas if i < len(f)]

    def m_LibrarySetSongSelection(self, p, c):
        """Escolheu uma musica (vazio = desfaz a ultima escolha)."""
        if self.fase != BIBLIOTECA or p.banda is None:
            return
        total, cada = self._limites()
        minhas = self._escolhidas(p)
        if not c["musica"]:
            if minhas:
                self.lista.remove(minhas[-1])
        elif len(minhas) < cada[p.banda] and len(self.lista) < total and c["x28"] in self._em_comum():
            self.lista.append((c["musica"], c["x28"], p))
        else:
            self._manda_lista()                 # nao cabe: o console volta a mostrar a lista certa
            return
        p.confirmou = False
        self._lista_nova()
        self._confere_confirmacoes()

    def m_SetUserSongChoicesConfirmed(self, p, c):
        if self.fase != BIBLIOTECA or p.banda is None:
            return
        p.confirmou = c["sim"]
        self.manda(p, "SetUserSongChoicesConfirmed_Response", jogador=p.jogador, sucesso=True, sim=c["sim"])
        self._manda_lista()
        self._confere_confirmacoes()

    def m_ReportMountedSetlist(self, p, c):
        if self.fase == BIBLIOTECA and c["x20"] == self.num_lista:
            p.montou = self.num_lista
            self._manda_lista()
            self._confere_confirmacoes()

    def m_ReportUnmountableSong(self, p, c):
        """Uma musica nao abriu em algum console: sai da lista de todos."""
        if self.fase == BIBLIOTECA and any(m == c["musica"] for m, _, _ in self.lista):
            ruins = {i for m, i, _ in self.lista if m == c["musica"]}
            p.musicas -= ruins
            self.lista = [x for x in self.lista if x[0] != c["musica"]]
            for q in self.banda():
                q.confirmou = False
            self.manda_banda("UpdateLibrarySongs", musicas=sorted(self._em_comum()), x48=True)
            self._lista_nova()
            self._confere_confirmacoes()

    def _confere_confirmacoes(self):
        """Todos confirmaram? Entao espera as musicas carregarem e segue."""
        _, cada = self._limites()
        banda = self.banda()
        prontos = bool(self.lista) and all(p.confirmou or not cada[p.banda] for p in banda)
        if prontos and all(p.montou == self.num_lista for p in banda):
            self._dificuldade()
        elif prontos != bool(self.prazo):
            self.prazo = time.monotonic() + ESPERA_MONTAR if prontos else None
            self.mudou()

    # --- dificuldade ---------------------------------------------------------------

    def _dificuldade(self):
        ordem = self._em_ordem()
        if self.opcoes["setlist_order"] == 2:
            random.shuffle(ordem)
        self.lista = ordem
        self._fase(DIFICULDADE)
        self.mudou()
        self.manda_banda("ContinueToDifficultySelect_Response", jogador=(self.lider or self.banda()[0]).jogador,
                         sucesso=True, x20=[m for m, _, _ in ordem])

    def _partes(self, p):
        """Instrumentos que o controle dele toca; livre = ninguem mais escolheu."""
        usados = {q.instrumento for q in self.banda() if q is not p}
        return [{"instrumento": i, "livre": i not in usados} for i in PARTES[p.banda]]

    def _avisa_partes(self, menos=None):
        """Alguem pegou ou largou um instrumento: muda a lista de quem ainda escolhe."""
        for q in self.banda():
            if q is not menos and q.instrumento == NENHUM:
                self.manda(q, "DifficultySelect_AllowedPartsUpdate", jogador=q.jogador, pos=q.banda,
                           partes=self._partes(q), dificuldades=DIFICULDADES)

    def m_DifficultySelectQuery(self, p, c):
        """Abriu a escolha: o que ele pode tocar?"""
        pode = self.fase == DIFICULDADE and p.banda is not None
        self.manda(p, "DifficultySelectQuery_Response", jogador=p.jogador, sucesso=pode, pos=p.banda or 0,
                   partes=self._partes(p) if pode else [], dificuldades=DIFICULDADES if pode else [])

    def m_DifficultySelectClearSelection(self, p, c):
        """Voltou um passo (o console tambem manda ao abrir a tela)."""
        if self.fase != DIFICULDADE or p.banda is None:
            return
        largou = c["x20"] and p.instrumento != NENHUM
        if c["x20"]:
            p.instrumento = NENHUM
        if c["x20"] or c["x21"]:
            p.dificuldade = None
        self.mudou()
        if largou:
            self._avisa_partes(p)
        self._confere_escolhas()

    def m_DifficultySelectSetInstrument(self, p, c):
        i = c["instrumento"]
        pode = self.fase == DIFICULDADE and p.banda is not None and {"instrumento": i, "livre": True} in self._partes(p)
        if pode:
            p.instrumento, p.dificuldade = i, None
            self.mudou()
        self.manda(p, "DifficultySelectSetInstrument_Response", jogador=p.jogador, sucesso=pode, instrumento=i)
        if pode:
            self._avisa_partes(p)

    def m_DifficultySelectSetDifficulty(self, p, c):
        d = c["dificuldade"]
        pode = self.fase == DIFICULDADE and p.instrumento != NENHUM and d in DIFICULDADES
        if pode:
            p.dificuldade = d
            self.mudou()
        self.manda(p, "DifficultySelectSetDifficulty_Response", jogador=p.jogador, sucesso=pode, dificuldade=d)
        self._confere_escolhas()

    def _confere_escolhas(self):
        """Todos escolheram? Entao a musica carrega daqui a pouco."""
        self.depois = None
        if self.fase == DIFICULDADE and all(p.dificuldade is not None for p in self.banda()):
            self._daqui(ESPERA_COMECAR, self._carrega_lista)

    # --- musica ----------------------------------------------------------------------
    # Cada console soma os proprios pontos (o plugin cuida disso). A sala so faz todos
    # comecarem juntos, junta os pontos do fim e acompanha a tela de resultados.

    def _carrega_lista(self):
        self.indice = 0
        self._fase(MUSICA)
        self._carregando()
        self.manda_banda("StartSongLoad", musicas=[m for m, _, _ in self.lista], palco="", vez=self.vez)

    def _carregando(self):
        """Uma musica vai comecar (de novo): espera todos carregarem."""
        self.passo = CARREGANDO
        self.vez += 1
        for p in self.pessoas:
            p.pronto = p.acabou = p.provoca = False
            p.numeros, p.resultado, p.reinicio = None, {}, None
        self._daqui(ESPERA_CARREGAR, self._comeca)
        self.libera = time.monotonic() + REPETE_ENVIO / 2
        self.mudou()

    def _libera_carga(self):
        """So o console do lider manda o arquivo da musica (55 SongFileChunk); os outros nao
        carregam a deles enquanto a sala nao disser que ele chegou. Nao usamos o arquivo,
        entao liberamos logo. Repete porque o jogo esquece o aviso ao trocar de musica, e um
        que chegue antes da troca se perde; quem ja carregou nao recebe mais."""
        for p in self.banda():
            if not p.pronto:
                self.rede.manda(p.guid, mensagens.pacote("SongUploadComplete"))
                self.contagem["-> SongUploadComplete"] = self.contagem.get("-> SongUploadComplete", 0) + 1

    def _comeca(self):
        self.passo, self.depois = TOCANDO, None
        self.tocando = {FAIXA[p.instrumento] for p in self.banda()}
        self.anota("musica %d de %d: %s" % (self.indice + 1, len(self.lista), self.lista[self.indice][0]))
        self.manda_banda("StartSong", indice=self.indice)

    def _confere_musica(self):
        """Falta alguem para o proximo passo?"""
        banda = self.banda()
        if self.passo == CARREGANDO and all(p.pronto for p in banda):
            self._comeca()
        elif self.passo == TOCANDO and all(p.acabou for p in banda):
            self._soma()
        elif self.passo == SOMANDO and all(p.numeros for p in banda):
            self._resultados()

    def m_ReadyToPlay(self, p, c):
        if self.fase == MUSICA and self.passo == CARREGANDO:
            p.pronto = True
            self._confere_musica()

    def m_ChangeDifficultyInGame(self, p, c):
        if self.fase == MUSICA and p.banda is not None and c["dificuldade"] in DIFICULDADES:
            p.dificuldade = c["dificuldade"]
            self.mudou()

    def m_GameFinished(self, p, c):
        if self.fase == MUSICA and self.passo == TOCANDO and p.banda is not None:
            p.acabou = True
            if not self.depois:
                self._daqui(ESPERA_ACABAR, self._soma)
            self._confere_musica()

    def _soma(self):
        """A musica acabou. O primeiro aviso, sem numeros, faz cada console mandar os
        seus; o segundo leva os de todos e fecha a musica."""
        self.passo = SOMANDO
        self._daqui(ESPERA_NUMEROS, self._resultados)
        self.manda_banda("SongWin", itens=[], indice=self.indice)

    def m_UploadLocalStats(self, p, c):
        if self.fase == MUSICA and self.passo == SOMANDO and p.banda is not None:
            p.numeros = c["numeros"]
            self._confere_musica()

    def _resultados(self):
        self.passo, self.depois = RESULTADOS, None
        for p in self.pessoas:
            p.pronto = False
        self.mudou()
        # um item por jogador, mesmo de quem saiu: sem ele a musica nao acaba nos outros.
        # O jogo procura cada um pela faixa (0x9ae1c4), nao pelo lugar na banda
        numeros = {**dict.fromkeys(self.tocando), **{FAIXA[p.instrumento]: p.numeros for p in self.banda()}}
        self.manda_banda("SongWin", indice=self.indice,
                         itens=[{"faixa": i, "numeros": n or {"versao": 3}} for i, n in sorted(numeros.items())])

    # --- resultados -----------------------------------------------------------------

    def _nos_resultados(self, p):
        return self.fase == MUSICA and self.passo == RESULTADOS and p.banda is not None

    def m_AoVivo(self, p, c):
        """Pontos, sequencia, energia e se esta acertando, 10 vezes por segundo (plugin).
        Vai so para os outros: o proprio console teria a energia dele corrigida."""
        v = dict(zip((nome for nome, _ in mensagens.AO_VIVO), c["x80"]))
        if len(c["x80"]) != len(mensagens.AO_VIVO) or not 0 <= v["faixa"] < mensagens.VAGAS or self.fase != MUSICA:
            return
        p.reinicio = v["reinicio"]
        vaga = {lugar: v[nome] for nome, lugar in mensagens.AO_VIVO if lugar is not None}
        vaga.update({0x18: 0, 0x30: 1, 0x34: 0})
        for q in self.pessoas:
            if q is not p:
                self.rede.manda(q.guid, mensagens.ao_vivo(q.numero, {v["faixa"]: vaga}, v["tempo"],
                                                          v["reinicio"] if q.reinicio is None else q.reinicio))

    def m_StatsPanelUpdate(self, p, c):
        """Os paineis que este jogador mostra: os outros consoles leem do estado
        (0xc50d20, 0xc4d890); sem isso a tela dele aparece vazia para os outros."""
        if p.banda is None:
            return
        r = {"x168": len(c["x20"][:5]), "x198": len(c["x40"][:3])}
        r.update(("x%x" % (0x170 + 8 * i), v) for i, v in enumerate(c["x20"][:5]))
        for ini, passo, lista in ((0x1a0, 8, c["x40"]), (0x1b8, 8, c["x60"]), (0x1d0, 4, c["x80"]), (0x1dc, 1, c["xa0"])):
            r.update(("x%x" % (ini + passo * i), v) for i, v in enumerate(lista[:3]))
        p.resultado = {"x160": p.resultado.get("x160", 0), **r}
        self.mudou()

    def m_StatsPanelFocusUpdate(self, p, c):
        if p.banda is not None:
            p.resultado["x160"] = c["x20"]
            self.mudou()

    def m_TrackTextureUpdate(self, p, c):
        p.braco = {"x1f0": c["x20"], "x1f8": c["x28"]}
        self.mudou()

    def m_ReadyUpOnSongResults(self, p, c):
        """Quando todos estao prontos, o console do lider mostra as opcoes dele."""
        if self._nos_resultados(p):
            p.pronto = c["sim"]
            self.mudou()

    def m_TauntingUpdateOnSongResults(self, p, c):
        if self._nos_resultados(p):
            p.provoca = c["sim"]
            self.mudou()

    def m_ContinueToNextSong(self, p, c):
        self._proxima(p, "ContinueToNextSong_Response")

    def m_SkipToNextSong(self, p, c):
        self._proxima(p, "SkipToNextSong_Response")

    def _proxima(self, p, resposta):
        """Proxima musica; depois da ultima, de volta para a sala."""
        if self.fase != MUSICA or p is not self.lider or p.banda is None:
            self.manda(p, resposta, jogador=p.jogador, sucesso=False)
        elif self.indice + 1 >= len(self.lista):
            self.m_ReturnToGreenRoom(p, {})
        else:
            self.indice += 1
            self._carregando()
            self.manda_banda(resposta, jogador=p.jogador, sucesso=True, indice=self.indice, vez=self.vez)

    def m_RequestSongRestart(self, p, c):
        self._repete(p, False)

    def m_RestartSongFromSongResults(self, p, c):
        self._repete(p, True)

    def _repete(self, p, dos_resultados):
        """Toca a mesma musica de novo. x0c: ela ja tinha contado como tocada."""
        if self.fase == MUSICA and p is self.lider and p.banda is not None:
            self._carregando()
            self.manda_banda("PrepareToRestart", x0c=dos_resultados, indice=self.indice, vez=self.vez)


def _inteiro(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and -2**31 <= v < 2**31 else 0


# --- as salas abertas -------------------------------------------------------------

_trava = threading.Lock()
_salas = {}                     # platform_session_guid -> Sala


def _esquece(sala):
    with _trava:
        if _salas.get(sala.guid) is sala:
            del _salas[sala.guid]


def criar(guid, opcoes, dono=None):
    """Abre uma sala (ou devolve a que ja existe com este guid). dono: a conta de
    quem criou. Devolve None se todas as portas estao em uso."""
    with _trava:
        if guid in _salas and not _salas[guid].fim:
            return _salas[guid]
        usadas = {s.porta for s in _salas.values()}
        for porta in PORTAS:
            if porta in usadas:
                continue
            try:
                sala = Sala(guid, opcoes, porta, dono)
            except OSError:                     # porta de outro programa: tenta a proxima
                continue
            _salas[guid] = sala
            sala.start()
            return sala
    return None


def achar(guid):
    with _trava:
        sala = _salas.get(guid)
        return sala if sala and not sala.fim else None


def retratos():
    with _trava:
        return [s.retrato for s in _salas.values() if not s.fim]


def endereco(sala, ip):
    """Resposta de create_session e join_by_session. ip: por onde o console chega aqui."""
    sala.vazia_desde = time.monotonic()         # alguem vem: nao feche agora
    return {"session_guid": sala.sessao, "instance_ip": ip, "instance_port": sala.porta,
            "instance_public_key": CHAVE}
