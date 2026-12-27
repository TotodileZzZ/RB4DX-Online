"""Endereco do servidor no console: cria, mostra e troca o net.dta do Rock Band 4.

    python endereco.py criar    <saida> <ip do servidor> <porta>
    python endereco.py ler      <arquivo>
    python endereco.py trocar   <arquivo> <saida> <ip do servidor> <porta>
    python endereco.py console  <ip do console> <ip do servidor> <porta>    (por FTP, jogo fechado)

No console o arquivo fica em /data/GoldHEN/RB4DX/ps4/config/include/net.dta_dta_ps4
(no PS4 e no PS5). "criar" monta o arquivo do zero: nao precisa de nenhum arquivo do jogo.
"console" cria ou troca o endereco direto no console e guarda uma copia do anterior aqui.
"""
import ftplib
import io
import os
import re
import struct
import sys
import time

ALVO = "/data/GoldHEN/RB4DX/ps4/config/include/net.dta_dta_ps4"
PORTA_FTP = 2121
# ... texto "hostname", texto IP, [ "root" ... ], [ "port" inteiro ]
BLOCO = re.compile(rb"(hostname\x12\0\0\0)(.{4})(\d+\.\d+\.\d+\.\d+)(.{1,90}?port\0\0\0\0)(.{4})", re.S)


class Nome(str):
    """palavra sem aspas"""


def _no(itens, linha=1):
    """Uma lista (...) no formato compilado do jogo."""
    b = struct.pack("<iHH", 1, len(itens), linha)
    for x in itens:
        if isinstance(x, (list, tuple)):
            b += struct.pack("<i", 0x10) + _no(x, linha)
        elif isinstance(x, int):
            b += struct.pack("<ii", 0, x)
        else:
            t = x.encode()
            b += struct.pack("<ii", 5 if isinstance(x, Nome) else 0x12, len(t)) + t
    return b


def confere(ip, porta):
    if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ip) or not 0 < porta < 65536:
        sys.exit("endereco invalido: %s:%s" % (ip, porta))


def cria(ip, porta):
    confere(ip, porta)
    n = Nome
    # o jogo usa HTTPS sempre, mesmo com FALSE; a porta vale por causa do plugin
    lugar = [[n("hostname"), ip], [n("root"), ""], [n("port"), porta], [n("use_ssl"), n("FALSE")]]
    return b"\1" + _no([
        [n("default_environment"), n("live")],
        [n("default_server"), n("metadata")],
        [n("user_agent"), "HMX - PS4"],
        [n("client_id_scea"), "3523519d-7473-44d3-a42f-8f2c69c809fe"],
        [n("client_id_scee"), "1a50c4c3-d495-490b-9faa-63a4eaad8b2a"],
        [n("activity_feed_art_url"), "https://rb4-activityfeed.s3.amazonaws.com"],
        [n("live"), [n("servers"), [n("dingo")] + lugar, [n("metadata")] + lugar]],
    ])


def blocos(b):
    return [(m[3].decode(), struct.unpack("<I", m[5])[0]) for m in BLOCO.finditer(b)]


def troca(b, ip, porta):
    """So muda o endereco e a porta; o resto do arquivo fica igual."""
    confere(ip, porta)
    if len(blocos(b)) != 2:
        sys.exit("este net.dta nao aponta para um servidor proprio: use 'criar'")
    n = BLOCO.sub(lambda m: m[1] + struct.pack("<I", len(ip)) + ip.encode() + m[4] + struct.pack("<I", porta), b)
    assert blocos(n) == [(ip, porta)] * 2
    return n


def console(alvo, ip, porta):
    f = ftplib.FTP()
    f.connect(alvo, PORTA_FTP, timeout=15)
    f.login()
    l = []
    f.cwd("/mnt/sandbox")
    f.retrlines("LIST", l.append)
    if any("CUSA02084" in x or "CUSA02901" in x for x in l):
        sys.exit("o jogo esta aberto: feche antes")

    def baixa():
        b = io.BytesIO()
        f.retrbinary("RETR " + ALVO, b.write)
        return b.getvalue()

    try:
        velho = baixa()
    except ftplib.error_perm:
        velho = None
    if velho is not None:
        copia = "net.dta_%s_%s" % (alvo, time.strftime("%Y%m%d_%H%M%S"))
        with open(copia, "xb") as a:
            a.write(velho)
        print("antes: ", blocos(velho) or "servidor original", "- copia em", os.path.abspath(copia))
    novo = troca(velho, ip, porta) if velho is not None and len(blocos(velho)) == 2 else cria(ip, porta)
    parte = ""
    for x in ALVO.split("/")[1:-1]:             # pastas que faltam
        parte += "/" + x
        try:
            f.cwd(parte)
        except ftplib.error_perm:
            f.mkd(parte)
    f.storbinary("STOR " + ALVO + ".novo", io.BytesIO(novo))
    f.rename(ALVO + ".novo", ALVO)
    if baixa() != novo:
        sys.exit("ERRO: o arquivo gravado nao confere")
    print("depois:", blocos(novo), "- gravado e conferido")
    f.quit()


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "ler":
        print(blocos(open(a[1], "rb").read()) or "nao aponta para um servidor proprio")
    elif len(a) == 4 and a[0] == "criar":
        open(a[1], "wb").write(cria(a[2], int(a[3])))
        print("criado", a[1], blocos(open(a[1], "rb").read()))
    elif len(a) == 5 and a[0] == "trocar":
        open(a[2], "wb").write(troca(open(a[1], "rb").read(), a[3], int(a[4])))
        print(blocos(open(a[2], "rb").read()))
    elif len(a) == 4 and a[0] == "console":
        console(a[1], a[2], int(a[3]))
    else:
        sys.exit(__doc__)
