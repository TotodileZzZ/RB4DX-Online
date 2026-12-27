"""Pacotes da partida: leitura e escrita bit a bit, iguais as do RakNet 4.081.

O jogo grava numeros "compactados" (WriteCompressed), textos em Huffman
(RakString::SerializeCompressed) e, no estado da sala, valores crus. Conferido
com o codigo do proprio jogo (tools/banco/confere_msgs.py e confere_estado.py).
"""
import ctypes
import os
import struct
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
_lib = ctypes.CDLL(os.path.join(AQUI, "rede.dll" if os.name == "nt" else "rede.so"))
_u8 = ctypes.POINTER(ctypes.c_ubyte)
_lib.rede_abre.restype = ctypes.c_void_p
_lib.rede_abre.argtypes = [ctypes.c_int, ctypes.c_int]
_lib.rede_fecha.argtypes = [ctypes.c_void_p]
_lib.rede_guid.restype = ctypes.c_ulonglong
_lib.rede_guid.argtypes = [ctypes.c_void_p]
_lib.rede_conecta.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
_lib.rede_recebe.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_ulonglong),
                             ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int]
_lib.rede_manda.argtypes = [ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_char_p, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int]
_lib.rede_desliga.argtypes = [ctypes.c_void_p, ctypes.c_ulonglong]
_lib.rede_ping.argtypes = [ctypes.c_void_p, ctypes.c_ulonglong]
_lib.rede_texto.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int]
_lib.rede_numero.argtypes = [ctypes.c_ulonglong, ctypes.c_int, ctypes.c_void_p]


class Curto(Exception):
    """A mensagem acabou antes do esperado."""


# --- tabela de letras (Huffman), montada a partir da propria biblioteca ------

def _bits_do_texto(b):
    saida = ctypes.create_string_buffer(8192)
    n = _lib.rede_texto(b, saida, len(saida))
    return n, saida.raw


def _numero(bits):
    return int(bits, 2) if bits else 0


def _monta_letras():
    """Codigo de cada letra. A biblioteca so da o texto inteiro, com sobra no fim
    ate fechar o byte: repetir a letra 8 vezes elimina a sobra."""
    letras = [None]
    for c in range(1, 256):
        n, dados = _bits_do_texto(bytes([c]) * 8)
        r = Leitura(dados)
        total = r.comp(32)
        letras.append(r.pega(total)[:total // 8])
    return letras


class Escrita:
    def __init__(self):
        self.p = []
        self.n = 0

    def poe(self, bits):
        self.p.append(bits)
        self.n += len(bits)

    def bool(self, v):
        self.poe("1" if v else "0")

    def cru(self, v, n):
        self.poe(format(int(v) & ((1 << n) - 1), "0%db" % n))

    def real(self, v):
        self.cru(struct.unpack(">I", struct.pack(">f", v))[0], 32)

    def comp(self, v, n):
        """WriteCompressed: olha o byte mais baixo primeiro (peculiaridade do RakNet
        em maquinas como as nossas); byte zero vira um bit 1."""
        b = (int(v) & ((1 << n) - 1)).to_bytes(n // 8, "big")
        i = len(b) - 1
        while i > 0:
            if b[i]:
                self.poe("0")
                self.cru(int.from_bytes(b[:i + 1], "big"), 8 * (i + 1))
                return
            self.poe("1")
            i -= 1
        if b[0] & 0xf0:
            self.poe("0")
            self.cru(b[0], 8)
        else:
            self.poe("1")
            self.cru(b[0], 4)

    def alinha(self):
        if self.n % 8:
            self.poe("0" * (8 - self.n % 8))

    def texto(self, s):
        """Texto compactado (mensagens)."""
        bits = "".join(LETRAS[c] for c in _em_bytes(s))
        falta = -len(bits) % 8
        if falta:
            bits += next(l for l in LETRAS if l and len(l) > falta)[:falta]
        self.comp(len(bits), 32)
        self.poe(bits)

    def texto_cru(self, s):
        """Texto do estado da sala: tamanho em 16 bits, alinha, letras. Vazio nao
        alinha (o jogo difere aqui da biblioteca publica do RakNet)."""
        b = _em_bytes(s)
        self.cru(len(b), 16)
        if b:
            self.alinha()
            self.cru(int.from_bytes(b, "big"), 8 * len(b))

    def junta(self, outra):
        self.p.extend(outra.p)
        self.n += outra.n

    def bytes(self):
        bits = "".join(self.p)
        bits += "0" * (-len(bits) % 8)
        return int(bits, 2).to_bytes(len(bits) // 8, "big") if bits else b""


class Leitura:
    def __init__(self, dados, bits=None):
        self.b = format(int.from_bytes(dados, "big"), "0%db" % (8 * len(dados))) if dados else ""
        if bits is not None:
            self.b = self.b[:bits]
        self.i = 0

    def pega(self, n):
        if self.i + n > len(self.b):
            raise Curto("faltam %d bits" % (self.i + n - len(self.b)))
        s = self.b[self.i:self.i + n]
        self.i += n
        return s

    def sobra(self):
        return len(self.b) - self.i

    def bool(self):
        return self.pega(1) == "1"

    def cru(self, n):
        return _numero(self.pega(n))

    def real(self):
        return struct.unpack(">f", struct.pack(">I", self.cru(32)))[0]

    def comp(self, n):
        i, zeros = n // 8 - 1, 0
        while i > 0:
            if self.pega(1) == "0":
                return self.cru(8 * (i + 1)) << zeros
            zeros += 8
            i -= 1
        return self.cru(4 if self.pega(1) == "1" else 8) << zeros

    def com_sinal(self, n):
        v = self.comp(n)
        return v - (1 << n) if v >> (n - 1) else v

    def alinha(self):
        self.i += -self.i % 8

    def texto(self):
        fim = self.comp(32)
        bits = self.pega(fim)
        saida, a = bytearray(), 0
        while a < fim:
            for t in TAMANHOS:
                c = CODIGOS.get(bits[a:a + t])
                if c is not None and a + t <= fim:
                    saida.append(c)
                    a += t
                    break
            else:
                break                       # sobra do ultimo byte
        return saida.decode("utf-8", "replace")

    def texto_cru(self):
        n = self.cru(16)
        if not n:
            return ""
        self.alinha()
        return self.cru(8 * n).to_bytes(n, "big").decode("utf-8", "replace")


def _em_bytes(s):
    return (s if isinstance(s, bytes) else str(s).encode("utf-8")).replace(b"\0", b"")


LETRAS = _monta_letras()
CODIGOS = {l: c for c, l in enumerate(LETRAS) if l}
TAMANHOS = sorted({len(l) for l in CODIGOS})


# --- a porta ---------------------------------------------------------------

class Rede:
    """Uma porta UDP do RakNet. vagas=0: cliente."""

    def __init__(self, porta=0, vagas=0):
        self.h = _lib.rede_abre(porta, vagas)
        if not self.h:
            raise OSError("porta UDP %d ocupada" % porta)
        self.guid = _lib.rede_guid(self.h)
        self._buf = ctypes.create_string_buffer(1 << 20)

    def conecta(self, ip, porta):
        return bool(_lib.rede_conecta(self.h, ip.encode(), porta))

    def recebe(self, ms):
        """(guid de quem mandou, endereco, bytes) ou None."""
        g, de = ctypes.c_ulonglong(), ctypes.create_string_buffer(128)
        n = _lib.rede_recebe(self.h, ms, ctypes.byref(g), de, self._buf, len(self._buf))
        if n <= 0:
            return None
        return g.value, de.value.decode("ascii", "replace"), ctypes.string_at(self._buf, n)

    def manda(self, guid, dados, confiavel=True):
        return bool(_lib.rede_manda(self.h, guid, dados, len(dados), 3 if confiavel else 0, 0))

    def desliga(self, guid):
        _lib.rede_desliga(self.h, guid)

    def ping(self, guid):
        return _lib.rede_ping(self.h, guid)

    def fecha(self):
        h, self.h = self.h, None
        if h:
            _lib.rede_fecha(h)
