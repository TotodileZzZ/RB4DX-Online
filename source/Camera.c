#include <stdio.h>
#include <string.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include <GoldHEN/Common.h>
#include <orbis/libkernel.h>
#include <orbis/Sysmodule.h>
#include "plugin_common.h"

void(*ApplyCameraShake)(long, void*, void*, void*);
HOOK_INIT(ApplyCameraShake);
void ApplyCameraShake_hook(long param_1, void* param_2, void* param_3, void* param_4) {
    bool noshake = (get_plugin_var("noshake") != 0);
    if (noshake)
        return;
    HOOK_CONTINUE(ApplyCameraShake, void (*)(long, void*, void*, void*), param_1, param_2, param_3, param_4);
    return;
}

bool(*IsEmoteCamGroup)(void*);
HOOK_INIT(IsEmoteCamGroup);
bool IsEmoteCamGroup_hook(void* param_1) {
    int force = get_plugin_var("player_intros");
    if (force == 1)
        return true;
    //HOOK_CONTINUE doesn't work here so I just copied the ghidra pseudocode
    //this sucks - LX
    if (*(char*)(param_1 + 0x8990) == '\0') {
        return false;
    }
    if (*(char*)(param_1 + 0x8991) != '\0') {
        return false;
    }
    return *(char*)(param_1 + 0xb54) != '\0';
}

/* reflexos de luz do RB4 1.0 (LysiX / Aloquendiar).
   PS5: cada troca so e feita se os bytes originais (eboot 2.21) baterem; as quatro valem
   juntas, entao se uma nao bater nenhuma e aplicada. */
typedef struct {
    uint64_t off;
    uint8_t len;
    uint8_t orig[8];
    uint8_t neu[8];
} FlarePatch;

static const FlarePatch flares[] = {
    { 0x0047d27e, 8, {0x48,0xc7,0x45,0xa8,0x00,0x00,0x00,0x00}, {0xc7,0x45,0xac,0x00,0x00,0x80,0x3f,0x90} },
    { 0x0047cdb9, 8, {0x41,0x8b,0x94,0x24,0xf4,0x00,0x00,0x00}, {0x31,0xd2,0x90,0x90,0x90,0x90,0x90,0x90} },
    { 0x0047d033, 8, {0xc5,0xe2,0x59,0x1d,0xd9,0x9a,0xe0,0x00}, {0xc5,0xea,0x59,0xd2,0x90,0x90,0x90,0x90} },
    { 0x0047d069, 6, {0x0f,0x84,0xbe,0x00,0x00,0x00}, {0xe9,0xbf,0x00,0x00,0x00,0x90} },
};
#define N_FLARES (sizeof(flares) / sizeof(flares[0]))

bool ApplyLensFlares(uint64_t base)
{
    for (size_t i = 0; i < N_FLARES; i++)
        if (memcmp((void*)(base + flares[i].off), flares[i].orig, flares[i].len) != 0)
            return false;
    for (size_t i = 0; i < N_FLARES; i++) {
        void* p = (void*)(base + flares[i].off);
        if (sceKernelMprotect(p, flares[i].len, VM_PROT_ALL) < 0)
            return false;
        memcpy(p, flares[i].neu, flares[i].len);
    }
    return true;
}

bool lens_flares_ok = false;

void InitCameraHooks()
{
    uint64_t base_address = get_base_address();

    ApplyCameraShake = (void*)(base_address + 0x0104c480);
    IsEmoteCamGroup = (void*)(base_address + 0x00d2a250);

    lens_flares_ok = ApplyLensFlares(base_address);

    HOOK(ApplyCameraShake);
    HOOK(IsEmoteCamGroup);
}

void DestroyCameraHooks()
{
    UNHOOK(ApplyCameraShake);
    UNHOOK(IsEmoteCamGroup);
}
