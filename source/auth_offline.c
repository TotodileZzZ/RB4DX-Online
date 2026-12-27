/*
    auth_offline.c - RB4DX (adicao para PS5/servidor privado)

    O jogo pega um "codigo de autorizacao" da PSN antes de logar no servidor.
    Offline isso falha e o online nem comeca. Esta funcao e uma maquina de
    estados (tick) em eboot+0x33ec50 que recebe o objeto de auth em rdi:
        [obj+0x00] usuario do console
        [obj+0x04] id do pedido assincrono
        [obj+0x08] issuer id (int)
        [obj+0x10] estado (0..7; 4 = sucesso, 7 = falha)
        [obj+0xb4] buffer do codigo (SceNpAuthorizationCode: 128 letras + 0)
    Em vez de chamar a PSN, preenchemos um codigo nosso e marcamos estado 4.
    O servidor privado aceita qualquer codigo; o nosso diz quem esta jogando,
    porque o jogo nao manda o nome do perfil junto com as pontuacoes:
        RB4DX:<numero da conta>:<nome do perfil>
*/
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include <GoldHEN/Common.h>
#include "plugin_common.h"
#include "auth_offline.h"
#include "psn_local.h"

#define OFF_ISSUER 0x08
#define OFF_STATE  0x10
#define OFF_CODE   0xb4
#define STATE_OK   4
#define STATE_FAIL 7
#define TICK_OFFSET 0x33ec50
#define TAM_CODE   0x80
#define FAKE_CODE  "RB4DX-OFFLINE"   /* se nao der para saber quem e */

/* --- log em arquivo (so no build debug), pra sabermos se o hook dispara --- */
#ifdef PS5_DEBUG
#include <fcntl.h>
#include <unistd.h>
static int auth_calls = 0;
static void auth_file(const char *msg) {
    int fd = open(LOG_ONLINE,
                  O_WRONLY | O_CREAT | O_APPEND, 0777);
    if (fd >= 0) { write(fd, msg, strlen(msg)); write(fd, "\n", 1); close(fd); }
}
static void auth_logf(const char *fmt, int a, int b) {
    char m[160]; snprintf(m, sizeof(m), fmt, a, b); auth_file(m);
}
#endif

void (*GetAuthTick)(void *obj);
HOOK_INIT(GetAuthTick);

void GetAuthTick_hook(void *obj)
{
    if (obj == NULL) {
#ifdef PS5_DEBUG
        if (auth_calls < 20) { auth_calls++; auth_file("auth hook: obj NULL"); }
#endif
        return;
    }
    int32_t *state = (int32_t *)((char *)obj + OFF_STATE);
#ifdef PS5_DEBUG
    if (auth_calls < 20) { auth_calls++; auth_logf("auth hook: chamada, estado=%d (call #%d)", *state, auth_calls); }
#endif
    if (*state == STATE_OK || *state == STATE_FAIL)
        return; /* ja terminou, nao mexe */

    char *code = (char *)obj + OFF_CODE;
    uint64_t conta;
    char nome[17];
    bool sei_quem = IdentidadeDoUsuario(*(int32_t *)obj, &conta, nome);
    if (sei_quem)
        snprintf(code, TAM_CODE, "RB4DX:%llu:%s", (unsigned long long)conta, nome);
    else
        strcpy(code, FAKE_CODE);
    *(int32_t *)((char *)obj + OFF_ISSUER) = 0;
    *state = STATE_OK;
#ifdef PS5_DEBUG
    auth_file(sei_quem ? "auth hook: codigo com o nome do perfil, estado->4" : "auth hook: codigo SEM nome, estado->4");
#else
    final_printf("auth offline: codigo falso injetado, estado=4\n");
#endif
    /* de proposito NAO chamamos a funcao original (nao fala com a PSN) */
}

void InitAuthOfflineHook(uint64_t base)
{
    GetAuthTick = (void (*)(void *))(base + TICK_OFFSET);
    HOOK(GetAuthTick);
#ifdef PS5_DEBUG
    auth_file("auth offline: hook instalado em 0x33ec50");
#else
    final_printf("auth offline: hook instalado em 0x%lx\n", base + TICK_OFFSET);
#endif
}

void DestroyAuthOfflineHook(void)
{
    UNHOOK(GetAuthTick);
}
