#!/bin/bash
# Gera a biblioteca de rede usada pelo Python.  Windows: rede.dll; Linux: rede.so
# Precisa dos objetos do RakNet (compila_raknet.sh) na pasta O.
D="$(cd "$(dirname "$0")" && pwd)"; O="${O:-$D/obj}"
F="-std=c++14 -O2 -g0 -w -D_CRT_SECURE_NO_WARNINGS -D_WINSOCK_DEPRECATED_NO_WARNINGS -DWIN32_LEAN_AND_MEAN -D_RAKNET_LIB -D_RAKNET_SUPPORT_IPV6=0 -Wno-c++11-narrowing"
if [ "$(uname -s)" = Linux ]; then "${CXX:-c++}" $F -fPIC -fpermissive -Wno-narrowing -shared -static-libstdc++ -static-libgcc -Wl,--no-undefined -I "$D/raknet" "$D/rede.cpp" "$O"/*.o -lpthread -o "$D/rede.so"; ls -la "$D/rede.so"
else "${CXX:-/c/Program Files/LLVM/bin/clang++.exe}" $F -shared -I "$D/raknet" "$D/rede.cpp" "$O"/*.o -lws2_32 -Wl,-debug:none -o "$D/rede.dll"; rm -f "$D/rede.lib" "$D/rede.exp"; ls -la "$D/rede.dll"; fi
