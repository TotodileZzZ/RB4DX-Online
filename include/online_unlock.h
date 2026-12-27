#pragma once
#include <stdint.h>

// Faz o jogo acreditar que ha uma conta PSN conectada, respondendo "sim" as
// perguntas is_user_signed_in / is_user_signed_into_live / has_online_privilege.
// Devolve quantos patches foram aplicados (so aplica se os bytes originais baterem).
// total recebe quantos patches existem no total.
int InitOnlineUnlock(uint64_t base, int *total);
