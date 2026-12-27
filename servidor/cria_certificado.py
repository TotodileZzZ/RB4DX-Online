"""Cria o certificado HTTPS do servidor (cert.pem e key.pem). Uma vez so.

    python cria_certificado.py <ip do servidor>

Usa o openssl: no Linux ja vem instalado; no Windows vale o que acompanha o Git.
O key.pem e a chave do SEU servidor: nao publique nem passe para ninguem.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
CFG = """[req]
distinguished_name=dn
x509_extensions=v3
prompt=no
[dn]
CN=%(ip)s
[v3]
subjectAltName=@alt
basicConstraints=CA:TRUE
[alt]
IP.1=%(ip)s
DNS.1=rb-rivals-prod-p16.hmxservices.com
DNS.2=*.hmxservices.com
"""

if __name__ == "__main__":
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit(__doc__)
    cert, key = os.path.join(AQUI, "cert.pem"), os.path.join(AQUI, "key.pem")
    if os.path.exists(cert) or os.path.exists(key):
        sys.exit("ja existe um certificado aqui; apague cert.pem e key.pem para criar outro")
    git = os.path.join(os.environ.get("ProgramFiles", ""), "Git", "usr", "bin", "openssl.exe")
    ssl = shutil.which("openssl") or (git if os.path.exists(git) else None)
    if not ssl:
        sys.exit("nao achei o openssl (no Windows, instale o Git; no Linux, o pacote openssl)")
    with tempfile.TemporaryDirectory() as t:
        cfg = os.path.join(t, "san.cnf")
        with open(cfg, "w") as f:
            f.write(CFG % {"ip": sys.argv[1]})
        subprocess.run([ssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650", "-sha256",
                        "-config", cfg, "-keyout", key, "-out", cert], check=True, stderr=subprocess.DEVNULL)
    os.chmod(key, 0o600)
    print("criados:", cert, "e", key)
