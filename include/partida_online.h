#pragma once
#include <stdint.h>
#include <stdbool.h>

/* Musica no online: fecha os pontos de quem joga neste console quando ele termina e
   manda os pontos dele aos outros durante a musica (ver partida_online.c).
   false = codigo do jogo diferente, nada foi alterado. */
bool InitPartidaOnline(uint64_t base);
