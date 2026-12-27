"""Serve o servidor RB4 em HTTPS.   python servidor_https.py [porta]     (padrao 30800)

O jogo conecta via TLS mesmo com use_ssl FALSE no net.dta, entao precisamos falar
HTTPS. Usa o certificado proprio feito por cria_certificado.py (cert.pem/key.pem).
Loga no console se o handshake TLS falhou (ex.: o jogo rejeitou o certificado).
"""
import os
import ssl
import sys
import traceback
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import servidor_rb4 as s

AQUI = os.path.dirname(os.path.abspath(__file__))
CERT = os.path.join(AQUI, "cert.pem")
KEY = os.path.join(AQUI, "key.pem")
PORTA = int(sys.argv[1]) if len(sys.argv) > 1 else 30800


class HTTPSServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        et, ev, _ = sys.exc_info()
        if isinstance(ev, ssl.SSLError):
            print("TLS FALHOU de %s: %s" % (client_address[0], ev), flush=True)
        else:
            print("erro de %s: %r" % (client_address[0], ev), flush=True)


def main():
    if not (os.path.exists(CERT) and os.path.exists(KEY)):
        sys.exit("falta o certificado: rode antes  python cria_certificado.py <ip deste servidor>")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT, KEY)
    # o jogo e antigo: libera TLS 1.0+ e ciphers fracos (RSA, etc.)
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1
    except Exception:
        pass
    try:
        ctx.set_ciphers("ALL:@SECLEVEL=0")
    except ssl.SSLError:
        ctx.set_ciphers("ALL")

    srv = HTTPSServer(("0.0.0.0", PORTA), s.Handler)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    print("Servidor RB4 HTTPS na porta %d (cert %s)" % (PORTA, CERT), flush=True)
    print("Logs em %s" % s.PASTA_LOG, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
