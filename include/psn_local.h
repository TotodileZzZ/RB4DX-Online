#pragma once
#include <stdint.h>
#include <stdbool.h>

// Identidade e salas da PSN resolvidas no proprio console, sem falar com a Sony.
// base = endereco base do eboot (base_address do plugin).
bool InitPsnLocal(uint64_t base);

// Conta e nome do perfil que o jogo esta usando (a conta e inventada se o console
// nao tiver uma). Devolve false se nao houver nome ou identidade instalada.
bool IdentidadeDoUsuario(int32_t usuario, uint64_t *conta, char nome[17]);
