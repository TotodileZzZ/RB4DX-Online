#!/bin/bash
# compila o RakNet (4.081) como biblioteca.  Windows: clang da LLVM; Linux: c++
D="$(cd "$(dirname "$0")" && pwd)"; SRC="$D/raknet"; O="${O:-$D/obj}"; mkdir -p "$O"
CXX="${CXX:-/c/Program Files/LLVM/bin/clang++.exe}"; F="-std=c++14 -O2 -g0 -w -D_CRT_SECURE_NO_WARNINGS -D_WINSOCK_DEPRECATED_NO_WARNINGS -DWIN32_LEAN_AND_MEAN -D_RAKNET_LIB -D_RAKNET_SUPPORT_IPV6=0 -Wno-c++11-narrowing"
[ "$(uname -s)" = Linux ] && F="$F -fPIC -fpermissive -Wno-narrowing"
cd "$SRC" && ls *.cpp | sed 's/\.cpp$//' | xargs -P 12 -I{} sh -c '"$0" '"$F"' -c -o "$1/{}.o" "{}.cpp" 2>"$1/{}.err" || echo "FALHOU {}"' "$CXX" "$O"; ls "$O"/*.o | wc -l
