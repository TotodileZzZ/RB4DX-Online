#pragma once
#include <stdint.h>
#include <stdbool.h>

/* Desliga a verificacao de certificado TLS do jogo, para ele aceitar o
   nosso servidor HTTPS com certificado self-signed. */
bool InitSslBypass(uint64_t base);
