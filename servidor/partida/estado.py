"""Estado da sala: o que o servidor replica para todos os consoles.

E o objeto 0 do ReplicaManager3 (canal 1). O jogo guarda 4 lugares na banda, 6
pessoas na sala e os dados gerais. Cada campo vai como 1 bit "mudou" + valor cru;
aqui vai sempre tudo. A ordem e as posicoes sao as da leitura do jogo (0xa862d0),
conferidas com ela em tools/banco/confere_estado.py.
"""
try:
    from .fluxo import Escrita, Leitura
except ImportError:
    from fluxo import Escrita, Leitura

SEM_DONO = (1 << 64) - 1
SEM_JOGADOR = (0, 0, 0, 0)
SEM_LUGAR = 4

# (posicao no objeto do jogo, tipo, nome, valor inicial)
# u64 u32 i32: numeros; b: sim/nao; s: texto; g: identificador de jogador
USUARIO = [
    (0x00, "u64", "dono", SEM_DONO),            # console (GUID do RakNet)
    (0x10, "g", "jogador", SEM_JOGADOR),
    (0x30, "u32", "lugar", SEM_LUGAR),          # tem de ser igual a posicao na lista
    (0x34, "u32", "faixa", 6),                  # ver FAIXA e PARTES em sala.py
    (0x38, "u32", "instrumento", 6), (0x3c, "u32", "dificuldade", 0),
    (0x40, "u32", "x40", 0), (0x44, "u32", "x44", 0),
    (0x50, "i32", "x50", -1), (0x54, "i32", "x54", 0), (0x58, "i32", "x58", 6), (0x5c, "i32", "x5c", -1),
    (0x60, "b", "x60", False), (0x61, "b", "x61", False),
    (0x68, "u64", "x68", 0),
    *[(0x70 + 4 * i, "i32", "x%x" % (0x70 + 4 * i), -1) for i in range(8)],
    *[(0x90 + 8 * i, "s", "x%x" % (0x90 + 8 * i), "") for i in range(16)],
    (0x110, "u64", "x110", -1),
    *[(0x118 + 8 * i, "s", "x%x" % (0x118 + 8 * i), "") for i in range(7)],
    (0x158, "b", "pronto", False), (0x159, "b", "provoca", False),      # tela de resultados
    # paineis dos resultados: 0x160 qual esta aberto, 0x168 quantos sao, 0x170.. o tipo de
    # cada um (ate 5), 0x198 quantos premios, 0x1a0..0x1dc os premios (ate 3)
    *[(0x160 + 8 * i, "u64", "x%x" % (0x160 + 8 * i), -1 if 2 <= i <= 6 else 0) for i in range(11)],
    (0x1b8, "s", "x1b8", ""), (0x1c0, "s", "x1c0", ""), (0x1c8, "s", "x1c8", ""),
    (0x1d0, "i32", "x1d0", -1), (0x1d4, "i32", "x1d4", -1), (0x1d8, "i32", "x1d8", -1),
    (0x1dc, "b", "x1dc", False), (0x1dd, "b", "x1dd", False), (0x1de, "b", "x1de", False),
    (0x1e0, "b", "x1e0", False), (0x1e1, "b", "x1e1", True), (0x1e2, "b", "x1e2", False),
    (0x1e3, "b", "x1e3", False), (0x1e4, "b", "ativo", False), (0x1e5, "b", "x1e5", False),
    (0x1e6, "b", "x1e6", True),
    (0x20, "s", "nome", ""), (0x28, "s", "conta", ""),
    (0x1e7, "b", "x1e7", False), (0x1e8, "b", "x1e8", False), (0x1e9, "b", "x1e9", False),
    (0x1ea, "b", "x1ea", True), (0x1eb, "b", "x1eb", False), (0x1ec, "b", "x1ec", False),
    (0x1f0, "s", "x1f0", ""),                   # visual do braco da guitarra (0x1f8: numero dele)
    (0x1f8, "u64", "x1f8", -1),
]
PESSOA = [
    (0x00, "u64", "dono", SEM_DONO),
    (0x10, "g", "jogador", SEM_JOGADOR),
    (0x20, "s", "nome", ""), (0x28, "s", "conta", ""),
    (0x30, "b", "lider", False),
    (0x31, "b", "na_banda", False),
    (0x32, "b", "x32", True),
]
SALA = [
    (0x1d40, "u64", "pessoas", 0),
    (0x1d48, "u32", "fase", 0),                 # 0 = sala de espera; ver sala.py
    (0x1d4c, "u32", "situacao", 0),             # o lider informa, o servidor devolve
    (0x1d50, "s", "musica", ""), (0x1d58, "s", "artista", ""),
    (0x1d60, "u64", "x1d60", 0), (0x1d68, "u64", "x1d68", 0),
    (0x1d70, "i32", "x1d70", 0), (0x1d74, "b", "x1d74", False), (0x1d78, "i32", "x1d78", 0),
    (0x1d7c, "i32", "session_privacy", -1), (0x1d80, "i32", "setlist_type", -1),
    (0x1d84, "i32", "setlist_order", -1), (0x1d88, "i32", "setlist_length", -1),
    (0x1d94, "i32", "objective", -1), (0x1d98, "i32", "song_picks", -1),
    (0x1d9c, "i32", "min_skill", -1), (0x1da0, "i32", "min_shared_dlc", -1),
    *[(0x1d8c + i, "b", "mod%d" % i, False) for i in range(8)],
    (0x1da4, "b", "x1da4", False), (0x1da8, "u32", "x1da8", 0), (0x1dac, "b", "x1dac", False),
]
OPCOES = ("session_privacy", "setlist_type", "setlist_order", "setlist_length",
          "objective", "song_picks", "min_skill", "min_shared_dlc")


def novo(tabela):
    return {nome: valor for _, _, nome, valor in tabela}


def _poe(e, t, v):
    if t == "g":
        for x in v:
            e.bool(True)
            e.cru(x, 32)
        return
    e.bool(True)                                # "mudou"
    if t == "b":
        e.bool(v)
    elif t == "s":
        e.texto_cru(v)
    else:
        e.cru(v, int(t[1:]))


def escreve(usuarios, pessoas, sala):
    e = Escrita()
    for lista, tabela in ((usuarios, USUARIO), (pessoas, PESSOA), ([sala], SALA)):
        for item in lista:
            for _, t, nome, _ in tabela:
                _poe(e, t, item[nome])
    return e


def le(r, anterior=None):
    """Le um estado (testes). Campos sem o bit "mudou" ficam como estavam."""
    def tira(t, v):
        if t == "g":
            v = list(v)
            for i in range(4):
                if r.bool():
                    x = r.cru(32)
                    v[i] = x - (1 << 32) if x >> 31 else x
            return tuple(v)
        if not r.bool():
            return v
        if t == "b":
            return r.bool()
        if t == "s":
            return r.texto_cru()
        n = int(t[1:])
        x = r.cru(n)
        return x - (1 << n) if t[0] == "i" and x >> (n - 1) else x

    us, ps, s = anterior or ([novo(USUARIO) for _ in range(4)], [novo(PESSOA) for _ in range(6)], novo(SALA))
    for lista, tabela in ((us, USUARIO), (ps, PESSOA), ([s], SALA)):
        for item in lista:
            for _, t, nome, _ in tabela:
                item[nome] = tira(t, item[nome])
    return us, ps, s
