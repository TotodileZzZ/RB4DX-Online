"""As 114 mensagens da partida do Rock Band 4 (formato tirado do codigo do jogo).

Cada linha: numero, nome (o nome viaja no pacote) e os campos na ordem.
  i8 i16 i32 i64  numero compactado      f32  numero real     b  sim/nao      c32  32 bits crus
  s  texto        g  identificador de jogador (4 numeros)     *  resto cru
  [T] lista       <s:T> mapa             T*n  n vezes         Nome  estrutura
0 a 65 vao do console para o servidor; 66 em diante, do servidor para o console.
"xNN" = campo cujo significado ainda nao foi lido (NN = posicao no objeto).
"""
import re

try:
    from .fluxo import Curto, Escrita, Leitura
except ImportError:
    from fluxo import Curto, Escrita, Leitura

ESTRUTURAS = {
    "Opcoes": "session_privacy:i32 setlist_type:i32 setlist_order:i32 setlist_length:i32 mods:b*8 "
              "objective:i32 song_picks:i32 min_skill:i32 min_shared_dlc:i32",
    "Recorde": "a:i32 b:s c:s d:i32 e:i32 f:f32 g:i64 h:i64",
    "Vaga": "a:i32 b:b c:i64 d:i64 e:b",
    "Musica": "a:s b:i32 c:s",
    "Icone": "a:s b:s",
    "Parte": "instrumento:i32 livre:b",
    # aparencia de um personagem (0xf90 bytes no jogo). Vai e volta sem mudar nada
    "Tinta": "a:s b:i32",
    "Cor": "a:b cor:c32*4 b:i8",
    "Peca": "a:s b:b tintas:Tinta*4 cores:Cor*3",
    "Personagem": "nome:s a:b b:i32 pecas:Peca*26 c:b",
    # numeros finais de um jogador (0x470 bytes no jogo). Vao e voltam sem mudar nada
    "Trecho": "a:b b:i32 c:c32 d:i32 e:i32 f:b",
    "Media": "a:c32 b:c32 c:i32 d:i32 e:c32",
    "Marco": "a:s b:i32 c:i32 d:b e:b",
    "Numeros": "versao:i32 x0:i32*30 x78:Trecho*10 x168:i32*12 x198:[s] x1b8:i32*2 x1c0:c32*7 x1dc:i32 "
               "x1e0:c32 x1e4:i32 x1e8:c32 x1ec:b*4 x1f0:c32*3 x200:i64 x208:c32*3 x214:Media*4 x264:c32*2 "
               "x26c:i32*4 x284:c32*3 x290:i32*7 x2b0:c32*2 x2b8:Media*4 x308:c32 x30c:Media*4 x35c:c32 "
               "x360:i32*3 x36c:c32*2 x374:b*2 x388:s x390:Marco*4 x450:i32*5 x464:c32*2 x46c:i32",
    "Fim": "faixa:i32 numeros:Numeros",
}

_TABELA = """
0 SyncOffset tempo:f32 quem:i32 atraso:f32
1 ChangeSettingsInGame tempo:f32 quem:i32 x14:b
2 ChangeDifficultyInGame tempo:f32 quem:i32 dificuldade:i32
3 OvershellSetActivated tempo:f32 quem:i32 ativo:b
4 BeatMatcherSwing tempo:f32 quem:i32 x14:i32 x18:i32 x1c:b x1d:b x1e:b x1f:b x20:i32
5 BeatMatcherReleaseSwing tempo:f32 quem:i32
6 BeatMatcherNonStrumSwing tempo:f32 quem:i32 x14:i32 x18:b x19:b
7 BeatMatcherMercurySwitch tempo:f32 quem:i32 x14:f32
8 BeatMatcherForceMercurySwitch tempo:f32 quem:i32 x14:b
9 BeatMatcherFretButtonDown tempo:f32 quem:i32 x14:i32 x18:i32
10 BeatMatcherFretButtonUp tempo:f32 quem:i32 x14:i32
11 BeatMatcherWhammy tempo:f32 quem:i32 x14:f32
12 BeatMatcherPoll tempo:f32 quem:i32
13 SingerPitchData tempo:f32 quem:i32 resto:*
14 VocalButtonPress tempo:f32 quem:i32 x14:i32
15 GameFinished tempo:f32 quem:i32
16 GameCheat tempo:f32 quem:i32 x14:i32
17 RequestSongRestart jogador:g
18 ReadyToPlay
19 JoinGreenRoom v1:i32 v2:i32 v3:i32 versao:i32 soma:i32 v6:i32 x24:b jogador:g nome:s conta:s perfil:s simbolo:s textos:[s] musicas:[i32] opcoes:Opcoes
20 LeaveGreenRoom jogador:g
21 RequestStandins_Response jogador:g personagens:Personagem*4
22 ChangeSettings jogador:g x1c:i32 x20:i32 bits:b*6
23 ChangeSessionOptions jogador:g opcoes:Opcoes
24 ReadyUp jogador:g x1c:i32 controle:s musicas:[i32]
25 Unready jogador:g
26 KickUser jogador:g x20:s x28:s
27 ContinueToLibrary jogador:g
28 ContinueToDifficultySelect_DEPRECATED
29 SetUserSongChoicesConfirmed jogador:g sim:b
30 ContinueToGame jogador:g
31 ReturnToLibrary jogador:g
32 ReturnToGreenRoom jogador:g
33 ReportUnmountableSong jogador:g x1c:i32 x20:i32 musica:s
34 ReportMountedSetlist jogador:g x1c:i32 x20:i64
35 ReportMountingProgress jogador:g x1c:i32 x20:i64 prontas:[s] faltam:[s]
36 DropOutToGreenRoom jogador:g
37 OvershellStateUpdate pos:i64 x50:i32 x54:i32 x58:i32 x5c:i32 x60:b x61:b x68:i64 x70:i32*8 x90:s*16 x110:i64 x118:s*7
38 CharOutfitUpdate jogador:g personagem:Personagem
39 TrackTextureUpdate jogador:g x20:s x28:i64
40 ControllerConnectionUpdate jogador:g ligado:b
41 LibrarySetSongSelection jogador:g musica:s x28:i32
42 DifficultySelectQuery jogador:g x1c:i32
43 DifficultySelectSetInstrument jogador:g x1c:i32 instrumento:i32
44 DifficultySelectSetDifficulty jogador:g x1c:i32 dificuldade:i32
45 DifficultySelectClearSelection jogador:g x1c:i32 x20:b x21:b
46 StatsPanelUpdate jogador:g x1c:i32 x20:[i64] x40:[i64] x60:[s] x80:[i32] xa0:[b]
48 StatsPanelFocusUpdate jogador:g x1c:i32 x20:i64
49 ReadyUpOnSongResults jogador:g x1c:i32 sim:b
50 TauntingUpdateOnSongResults jogador:g x1c:i32 sim:b
51 RestartSongFromSongResults jogador:g x1c:i32
52 ContinueToNextSong jogador:g x1c:i32
53 SkipToNextSong jogador:g x1c:i32
54 ClientToServerHeartbeat tempo:f32
55 SongFileChunk x10:s x18:s x20:b x28:i64 x30:i64 x38:i64 x40:i64 tamanho:i64 resto:*
56 Cheat x0c:i32
57 ClientToServerSetSessionStatus estado:i32
58 ClientActivity
59 AddNotification tipo:i32 x10:s x18:s x20:i32 x24:i32 x28:i64 x30:i64
60 UpdateGreenRoomUserGuid jogador:g conta:s
61 UploadLocalStats jogador:g x1c:i32 numeros:Numeros
62 UserEmoteRequest jogador:g x20:s x28:s x30:i32 x34:i32
63 UploadSetlistLengths jogador:g tempos:<i32:i64>
64 LateDropInSync jogador:g
65 LateDropInStartSong jogador:g x1c:i32
66 JoinGreenRoom_Response indice:i16 sucesso:b com_codigo:b codigo:i32 outro_erro:b pode_sozinho:b x10:<s:Recorde> x48:<s:Recorde>
67 LeaveGreenRoom_Response sucesso:b x10:i32
68 RequestStandins jogador:g
69 ReadyUp_Response jogador:g pos:i32 sucesso:b motivo:i32 agir:b fase:i32 musicas:[i32] lista:[s] indice:i64 palco:s vez:i32
70 Unready_Response jogador:g sucesso:b
71 KickUser_Response jogador:g x20:s x28:s sucesso:b
72 YouWereKicked x10:s x18:s x20:i32
73 UserStatusChanged x10:s x18:s x20:i32 x24:i32 x28:i32
74 FeaturedIconsUpdate icones:[Icone]
75 SetlistChanged x10:i64 musicas:[Musica] vagas:Vaga*4 xb8:i32 xbc:i32 xc0:i32 xc8:i64
76 ContinueToLibrary_Response jogador:g sucesso:b musicas:[i32] x58:b x59:b x5a:b
77 ContinueToDifficultySelect_Response jogador:g sucesso:b x20:[s]
78 ReturnToLibrary_Response jogador:g sucesso:b musicas:[i32] x58:b x59:b x5a:b
79 ReturnToGreenRoom_Response jogador:g sucesso:b x20:i32
80 SetUserSongChoicesConfirmed_Response jogador:g sucesso:b sim:b
81 DifficultySelectQuery_Response jogador:g sucesso:b pos:i32 partes:[Parte] dificuldades:[i32]
82 DifficultySelect_AllowedPartsUpdate jogador:g pos:i32 partes:[Parte] dificuldades:[i32]
83 DifficultySelect_ResetDifficultySelect jogador:g pos:i32
84 DifficultySelectSetInstrument_Response jogador:g sucesso:b instrumento:i32
85 DifficultySelectSetDifficulty_Response jogador:g sucesso:b dificuldade:i32
86 StartSongLoad musicas:[s] palco:s vez:i32
87 PrepareToRestart x0c:b indice:i64 vez:i32
88 StartSong indice:i64
89 CommonPhraseHitLastGem x0c:i32 x10:i32
90 CommonPhraseFail x0c:i32 x10:i32
91 BreFillHit x0c:i32 x10:i32 x14:i32
92 BreFinish x0c:i32 x10:b
93 SongWin itens:[Fim] indice:i64
94 SongLose indice:i64
95 EventHighwayNotification x0c:i32 x10:i32 x18:s x20:s x28:i32 x2c:i32 x30:f32 x38:i64 x40:i64
96 ContinueToNextSong_Response jogador:g sucesso:b indice:i64 vez:i32
97 SkipToNextSong_Response jogador:g sucesso:b indice:i64 vez:i32
99 ServerToClientHeartbeat
100 Cheat_Response x0c:i32 x10:b
101 GoToLayout x0c:i32 tela:s
102 DisconnectWarning
103 ForceDisconnect
104 SongUploadComplete
105 ResendMountStateRequest
106 ChangeSessionOptions_Response jogador:g sucesso:b
107 PlayerDroppedIn jogador:g x1c:i32
108 LibraryUnreadyNotification x0c:b x0d:b x0e:b x0f:b
109 UserEmoteResponse jogador:g sucesso:b x20:i32
110 UserEmoteNotification x10:s x18:s x20:i32 x24:i32
111 LateDropInSync_Response jogador:g x1c:i32 x20:i32 x24:b x28:i32
112 LateDropInStartSong_Response jogador:g x1c:i32 x20:i32 x24:b x28:f32 x2c:i32
113 UpdateLibrarySongs musicas:[i32] x48:b x49:b x4a:b x4b:b
"""


def _campos(txt):
    return [tuple(c.split(":", 1)) for c in txt.split()]


ESTRUTURAS = {k: _campos(v) for k, v in ESTRUTURAS.items()}
MENSAGENS = {}          # nome -> (numero, campos)
NOMES = {}              # numero -> nome
for _l in _TABELA.split("\n"):
    if _l.strip():
        _n, _nome, *_resto = _l.split(None, 2)
        MENSAGENS[_nome] = (int(_n), _campos(_resto[0]) if _resto else [])
        NOMES[int(_n)] = _nome


def _grava(e, t, v):
    if t.endswith("]"):
        v = v or []
        e.comp(len(v), 64)
        for x in v:
            _grava(e, t[1:-1], x)
    elif t.startswith("<"):
        k, w = t[1:-1].split(":")
        v = v or {}
        e.comp(len(v), 64)
        for a, b in v.items():
            _grava(e, k, a)
            _grava(e, w, b)
    elif "*" in t and t != "*":
        k, n = t.split("*")
        for x in v if v is not None else [None] * int(n):
            _grava(e, k, x)
    elif t == "b":
        e.bool(v)
    elif t == "s":
        e.texto(v or "")
    elif t == "f32":
        e.real(v or 0.0)
    elif t == "g":
        for x in v or (0, 0, 0, 0):
            e.comp(x, 32)
    elif t == "*":
        e.poe(v or "")
    elif t == "c32":
        e.cru(v or 0, 32)
    elif t[0] == "i":
        e.comp(v or 0, int(t[1:]))
    else:
        for nome, tt in ESTRUTURAS[t]:
            _grava(e, tt, (v or {}).get(nome))


def _le(r, t):
    if t.endswith("]"):
        n = r.comp(64)
        if n > r.sobra():               # lista impossivel: mensagem estragada
            raise Curto("lista de %d itens" % n)
        return [_le(r, t[1:-1]) for _ in range(n)]
    if t.startswith("<"):
        k, w = t[1:-1].split(":")
        n = r.comp(64)
        if n > r.sobra():
            raise Curto("mapa de %d itens" % n)
        return {_le(r, k): _le(r, w) for _ in range(n)}
    if "*" in t and t != "*":
        k, n = t.split("*")
        return [_le(r, k) for _ in range(int(n))]
    if t == "b":
        return r.bool()
    if t == "s":
        return r.texto()
    if t == "f32":
        return r.real()
    if t == "g":
        return tuple(r.com_sinal(32) for _ in range(4))
    if t == "*":
        return r.pega(r.sobra())
    if t == "c32":
        return r.cru(32)
    if t[0] == "i":
        return r.com_sinal(int(t[1:]))
    return {nome: _le(r, tt) for nome, tt in ESTRUTURAS[t]}


def corpo(nome, campos):
    e = Escrita()
    conhecidos = MENSAGENS[nome][1]
    sobra = set(campos) - {c for c, _ in conhecidos}
    if sobra:
        raise KeyError("%s nao tem %s" % (nome, sobra))
    for c, t in conhecidos:
        _grava(e, t, campos.get(c))
    return e


def le_corpo(nome, r):
    return {c: _le(r, t) for c, t in MENSAGENS[nome][1]}


ID_RPC, RPC_SINAL, ID_ESTADO = 0x4a, 2, 0x29


def pacote(nome, /, **campos):
    """Mensagem pronta para mandar (sinal do RPC4: nome compactado + corpo)."""
    e = Escrita()
    e.cru(ID_RPC, 8)
    e.cru(RPC_SINAL, 8)
    e.texto(nome)
    e.alinha()
    e.junta(corpo(nome, campos))
    return e.bytes()


def le_pacote(dados):
    """(nome, campos) de um sinal do RPC4, ou None se for outro tipo de pacote.
    Mensagem desconhecida ou estragada vem com {"cru": bits, "erro": motivo}."""
    if len(dados) < 3 or dados[0] != ID_RPC or dados[1] != RPC_SINAL:
        return None
    r = Leitura(dados[2:])
    try:
        nome = r.texto()
        r.alinha()
    except Curto as erro:
        return "?", {"cru": r.b, "erro": str(erro)}
    ini = r.i
    if nome not in MENSAGENS:
        return nome, {"cru": r.b[ini:], "erro": "nome desconhecido"}
    try:
        return nome, le_corpo(nome, r)
    except Curto as erro:
        return nome, {"cru": r.b[ini:], "erro": str(erro)}


def estado(rede_id, canais):
    """Pacote de estado (ReplicaManager3 SERIALIZE). canais: {numero: Escrita}."""
    e = Escrita()
    e.cru(ID_ESTADO, 8)
    e.cru(0, 8)                             # mundo 0
    e.cru(rede_id, 64)
    for c in range(16):
        s = canais.get(c)
        e.bool(s is not None)
        if s is not None:
            e.comp(s.n, 32)
            e.alinha()
            e.junta(s)
    return e.bytes()


# como o jogo deixa um lugar sem personagem (0x9902f0)
_COR = {"cor": [0, 0, 0, 0x3f800000]}
SEM_PERSONAGEM = {"nome": "", "pecas": [{"b": True, "cores": [_COR] * 3}] * 26}


def personagens(banda, padrao=()):
    """Estado do segundo objeto do jogo (0xa8f1b0): a aparencia de cada um no palco.
    banda: {lugar na banda: Personagem}; padrao: os 4 que tocam onde nao ha jogador
    (0 baixo, 1 bateria, 2 guitarra, 3 voz). So vai o que estiver aqui."""
    e = Escrita()
    for i in range(4):
        e.bool(i in banda)
        if i in banda:
            _grava(e, "Personagem", banda[i] or SEM_PERSONAGEM)
    for i in range(4):
        e.bool(i < len(padrao))
        if i < len(padrao):
            _grava(e, "Personagem", padrao[i])
    return estado(1, {0: e})


# o que o plugin manda durante a musica (src/source/partida_online.c, MandaAoVivo), na
# ordem; os reais vao como os 32 bits deles. O numero e o lugar na vaga do jogador.
MARCA_AO_VIVO = 0x52423441
AO_VIVO = (("faixa", None), ("pontos", 0x00), ("x04", 0x04), ("x08", 0x08), ("x0c", 0x0c), ("publico", 0x10),
           ("sequencia", 0x14), ("energia", 0x1c), ("inicio_energia", 0x20), ("situacao", 0x24), ("x28", 0x28),
           ("x2c", 0x2c), ("acertando", 0x31), ("saiu", 0x38), ("tempo", None), ("reinicio", None))
VAGAS, VAGA_BITS = 6, {0x30: 1, 0x31: 1, 0x38: 1}
VAGA = tuple(range(0, 0x30, 4)) + (0x30, 0x31, 0x34, 0x38)
FIM_VAGAS = tuple(range(0x168, 0x19c, 4)) + (0x19c, 0x19d)


def ao_vivo(numero, vagas, tempo, reinicio):
    """Estado do objeto da partida (0xa91ba0, NetworkID 2 + numero do console na sala,
    canal 2): os valores ao vivo dos OUTROS jogadores. vagas: {faixa: {lugar: valor}}.
    O jogo ignora tudo se reinicio nao for o numero dele de recomecos (partida+0x14c)."""
    e = Escrita()

    def campo(v, n):                        # um bit "mudou", e o valor so se mudou
        e.bool(v is not None)
        if v is not None:
            e.cru(v, n)

    for f in range(VAGAS):
        vaga = vagas.get(f, {})
        for k in VAGA:
            campo(vaga.get(k), VAGA_BITS.get(k, 32))
    fim = {0x188: tempo, 0x198: reinicio}
    for k in FIM_VAGAS:
        campo(fim.get(k), 1 if k >= 0x19c else 32)
    return estado(2 + numero, {2: e})


def resumo(campos, limite=300):
    """Campos em uma linha, para o registro."""
    t = " ".join("%s=%s" % (k, ("%d bits" % len(v) if k in ("resto", "cru") else v)) for k, v in campos.items())
    t = re.sub(r"\s+", " ", t)
    return t if len(t) <= limite else t[:limite] + "..."
