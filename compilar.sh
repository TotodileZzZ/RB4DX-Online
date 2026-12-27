#!/usr/bin/env bash
# Compila o plugin para um dos consoles (no Windows, use o Git Bash).
#
#   OO_PS4_TOOLCHAIN=... GOLDHEN_SDK=... bash compilar.sh ps4|ps5 [saida.prx]
#
# Precisa do OpenOrbis PS4 Toolchain, do GoldHEN Plugins SDK (codigo-fonte) e do LLVM.
# LLVM=<pasta bin> se o clang nao estiver no PATH. OO_INCLUDE=<pasta> se os cabecalhos
# do OpenOrbis estiverem fora do toolchain.
set -e
AQUI="$(cd "$(dirname "$0")" && (pwd -W 2>/dev/null || pwd))"
CONSOLE="$(echo "${1:-}" | tr a-z A-Z)"
case "$CONSOLE" in
  PS4) DEFS="-DPS5_DEBUG -DRB4DX_PS4"; NOME="RB4DX-Plugin.prx" ;;
  PS5) DEFS="-DPS5_DEBUG"; NOME="RB4DX-Plugin-PS5.prx" ;;
  *) echo "uso: bash compilar.sh ps4|ps5 [saida.prx]"; exit 1 ;;
esac
: "${OO_PS4_TOOLCHAIN:?defina OO_PS4_TOOLCHAIN}" "${GOLDHEN_SDK:?defina GOLDHEN_SDK}"
TC="$OO_PS4_TOOLCHAIN"; SDK="$GOLDHEN_SDK"; L="${LLVM:+$LLVM/}"
B="$AQUI/build/$CONSOLE"; SAIDA="${2:-$AQUI/bin/$NOME}"
rm -rf "$B"; mkdir -p "$B/sdk" "$B/inc" "$B/obj" "$(dirname "$SAIDA")"
BASE="--target=x86_64-pc-freebsd12-elf -fPIC -funwind-tables -c -isysroot $TC ${OO_INCLUDE:+-isystem $OO_INCLUDE} -isystem $TC/include"

for f in "$SDK"/source/*.c; do "${L}clang" $BASE -DDEBUG=0 -D__USE_KLOG__ -I"$SDK/include" -o "$B/sdk/$(basename "${f%.c}").o" "$f"; done
"${L}llvm-ar" rcs "$B/libGoldHEN_Hook.a" "$B"/sdk/*.o
"${L}clang" $BASE -I"$SDK/include" -o "$B/crtprx.o" "$SDK/crt/crtprx.c"
cp -r "$SDK/include" "$B/inc/GoldHEN"          # o codigo usa <GoldHEN/Common.h>

for f in "$AQUI"/source/*.c; do
  # sem -fno-builtin-bcmp o compilador passa a chamar bcmp, que o plugin nao importa
  "${L}clang" $BASE -D__USE_KLOG__ -D__FINAL__=1 $DEFS -I"$B/inc" -I"$SDK/include" -I"$AQUI/include" -O3 -fno-builtin-bcmp -o "$B/obj/$(basename "${f%.c}").o" "$f"
done
"${L}ld.lld" "$B/crtprx.o" "$B"/obj/*.o -o "$B/plugin.elf" -m elf_x86_64 -pie --script "$TC/link.x" -e _init --eh-frame-hdr -L"$TC/lib" -L"$B" -lGoldHEN_Hook -lkernel -lSceLibcInternal -lSceSysmodule -lScePad -lSceHttp
case "$(uname -s)" in Linux) F="$TC/bin/linux/create-fself" ;; Darwin) F="$TC/bin/macos/create-fself" ;; *) F="$TC/bin/windows/create-fself.exe" ;; esac
# de dentro da pasta: o create-fself grava no plugin o caminho que recebe em -in
(cd "$B" && "$F" -in=plugin.elf -out=plugin.oelf --lib=plugin.prx --paid 0x3800000000000011)
cp "$B/plugin.prx" "$SAIDA"
ls -la "$SAIDA"
