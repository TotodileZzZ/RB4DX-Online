#pragma once
#include <stdint.h>

// Desvio de login offline: faz a busca do codigo de autorizacao da PSN
// terminar com sucesso usando um codigo falso, sem contatar a PSN.
// base = endereco base do eboot (base_address do plugin).
void InitAuthOfflineHook(uint64_t base);
void DestroyAuthOfflineHook(void);
