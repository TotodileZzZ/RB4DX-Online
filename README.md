# RB4DX-Online

Online próprio para o **Rock Band 4** no **PS4** (GoldHEN) e no **PS5** (nexHEN), sem PSN: você roda o servidor na sua casa e joga em banda entre os consoles.

> **In English:** a fork of [RB4DX-Plugin](https://github.com/LlysiX/RB4DX-Plugin) that also loads on PS5 (nexHEN) and points Rock Band 4's online Quickplay to a self-hosted server (included in `servidor/`), with no PSN involved. PS4 and PS5 can play together. Docs are in Portuguese.

Este é um fork do [RB4DX-Plugin](https://github.com/LlysiX/RB4DX-Plugin), de LlysiX. **Não é um projeto oficial** do Rock Band 4 Deluxe, da Harmonix ou da Sony. Se algo daqui der problema, não leve para a equipe do RB4DX: abra uma issue aqui.

## O que funciona

- Login, menu online, criar sala, procurar sala e entrada rápida
- Banda com os dois consoles, PS4 e PS5 juntos
- Biblioteca com as músicas que todos têm, escolha das músicas e da dificuldade
- Pontos, sequência e pista do companheiro ao vivo
- Resultados iguais nos dois consoles e várias músicas seguidas
- Placares guardados no seu servidor
- Rock Shop liberada: todas as peças podem ser vestidas, sem gastar o dinheiro do jogo e sem mexer no progresso da campanha

**Não tem:** lista de amigos, convites, crews e Rivals. O Rock Band 4 também não tem modo versus online, só banda.

## Testado em

| Console | Sistema | Jogo |
|---|---|---|
| PS4 Pro, firmware 11.00 | GoldHEN | CUSA02084, versão 2.21 |
| PS5, firmware 13.60 | nexHEN 1.00 | CUSA02084, versão 2.21 |

O plugin só altera o jogo se o código for exatamente o da versão 2.21. O servidor foi testado no Debian 13 e no Windows 11.

## Instalar

Precisa de um console desbloqueado, do Rock Band 4 atualizado na 2.21 e do mod **Rock Band 4 Deluxe**, que se baixa no [site oficial](https://rb4dx.milohax.org/). Os arquivos do mod e do jogo não estão aqui.

### 1. Servidor (PC ou notebook ligado na mesma rede)

Baixe `RB4DX-Online-Servidor.zip` nos [Releases](../../releases), extraia e, na pasta `servidor`, com o Python 3 instalado (testado do 3.11 ao 3.14):

```
python cria_certificado.py 192.168.0.10
python servidor_https.py
```

Troque `192.168.0.10` pelo IP do computador onde o servidor roda, e deixe esse IP fixo no roteador. O primeiro comando é só na primeira vez. Libere no firewall as portas **TCP 30800** e **UDP 30840 a 30871**.

No Linux dá para deixar ligado sempre: veja [`servidor/linux/rb4-online.service`](servidor/linux/rb4-online.service).

### 2. Console (com o jogo fechado, por FTP)

1. Instale o Rock Band 4 Deluxe em `/data/GoldHEN/RB4DX`. O caminho é o mesmo no PS5.
2. Copie o plugin do release:
   - PS4: `RB4DX-Plugin.prx` para `/data/GoldHEN/plugins/`, no lugar do original
   - PS5: `RB4DX-Plugin-PS5.prx` para `/data/nexHEN/plugins/`
3. Confira se o jogo está no `plugins.ini` da mesma pasta de cima. Se já existir um, só acrescente as linhas:

   PS4, em `/data/GoldHEN/plugins.ini`:
   ```
   [CUSA02084]
   /data/GoldHEN/plugins/RB4DX-Plugin.prx
   ```
   PS5, em `/data/nexHEN/plugins.ini`:
   ```
   [CUSA02084]
   /data/nexHEN/plugins/RB4DX-Plugin-PS5.prx?autoload
   ```

### 3. Endereço do servidor no console

Na pasta `ferramentas`, com o FTP do console ligado na porta 2121:

```
python endereco.py console <ip do console> <ip do servidor> 30800
```

Ou crie o arquivo e copie você mesmo para `/data/GoldHEN/RB4DX/ps4/config/include/net.dta_dta_ps4`:

```
python endereco.py criar net.dta_dta_ps4 <ip do servidor> 30800
```

### 4. Jogar

Abra o jogo nos consoles, entre no Quickplay online, crie a sala em um e entre com o outro. Se algo falhar, o registro do plugin fica em `/data/GoldHEN/RB4DX/ps4_debug.txt` ou `ps5_debug.txt`.

## Segurança

O servidor **não tem senha**: quem alcança as portas consegue entrar e gravar pontos. Use na rede de casa ou por uma VPN (ZeroTier, Tailscale), e não abra as portas para a internet. O `key.pem` é a chave do seu servidor, não publique.

## Compilar

**Plugin**, com o [OpenOrbis PS4 Toolchain](https://github.com/OpenOrbis/OpenOrbis-PS4-Toolchain), o [GoldHEN Plugins SDK](https://github.com/GoldHEN/GoldHEN_Plugins_SDK) e o LLVM (no Windows, pelo Git Bash):

```
OO_PS4_TOOLCHAIN=... GOLDHEN_SDK=... OO_INCLUDE=<OpenOrbis-PS4-Toolchain>/include bash compilar.sh ps4
```

Troque `ps4` por `ps5` para o outro console. `OO_INCLUDE` aponta para os cabeçalhos do repositório atual do OpenOrbis, necessários se o seu toolchain for mais antigo. O `Makefile` original foi mantido, mas só o `compilar.sh` foi testado.

**Biblioteca de rede do servidor** (já vem pronta no release):

```
bash servidor/partida/compila_raknet.sh
bash servidor/partida/compila_rede.sh
```

No Linux, use `CXX=c++` antes dos dois comandos.

**Testes do servidor**, com consoles simulados (o `testa_servidor.py` precisa do certificado criado):

```
cd servidor/testes
python testa_sala.py
python testa_musica.py
python testa_servidor.py
```

## Pastas

| Pasta | O que é |
|---|---|
| `source/`, `include/` | plugin: o RB4DX-Plugin com o online próprio, o carregamento no PS5 e a loja liberada |
| `servidor/` | servidor em Python: login, salas, placares e a partida |
| `servidor/partida/raknet/` | RakNet 4.081, usado na conexão da partida |
| `ferramentas/` | endereço do servidor no console |

## Créditos e licença

- [LlysiX](https://github.com/LlysiX) e colaboradores: RB4DX-Plugin, base deste projeto
- [MiloHax](https://github.com/hmxmilohax/Rock-Band-4-Deluxe): Rock Band 4 Deluxe
- [GoldHEN Plugins SDK](https://github.com/GoldHEN/GoldHEN_Plugins_SDK) (MIT) e [OpenOrbis](https://github.com/OpenOrbis/OpenOrbis-PS4-Toolchain)
- RakNet, da Oculus VR (BSD, em [`servidor/partida/raknet/LICENSE`](servidor/partida/raknet/LICENSE))
- Código do online e do servidor escrito com a IA Claude (Claude Code), dirigido e testado nos consoles por [TotodileZzZ](https://github.com/TotodileZzZ)

Licença **LGPL 2.1 ou posterior**, a mesma do plugin original (veja [LICENSE](LICENSE)). O RakNet segue a licença própria.

Rock Band é marca da Harmonix; PlayStation, PS4 e PS5 são marcas da Sony. Use com a sua cópia do jogo.
