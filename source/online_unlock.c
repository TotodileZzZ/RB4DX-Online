/*
    online_unlock.c - RB4DX (PS5/servidor privado)

    "PSN simulada" no proprio processo.

    O jogo bloqueia os menus online quando acha que nao ha conta PSN logada.
    Toda a decisao passa por DUAS funcoes da libSceNpManager, chamadas via os
    stubs PLT do eboot (confirmado por engenharia reversa do eboot 2.21):

      - sceNpGetState(userId, &state): o jogo considera "logado" quando
        retorna 0 E state == 2 (SCE_NP_STATE_SIGNED_IN).   (wrapper em 0x370cb0)
      - sceNpCheckNpAvailabilityA(reqId, userId): o jogo considera "online
        disponivel" quando retorna >= 0. Essa e a chamada que, sem PSN, dispara
        o erro do firmware [PFAuthClient] INVALID_NP_ENVIRONMENT.  (0x370d80)

    Em vez de caçar cada checagem no codigo do jogo (que falhou antes), reescrevemos
    os proprios stubs PLT para responderem "sim" sem nunca chamar a PSN real:

      sceNpGetState  -> mov dword[rsi],2 ; xor eax,eax ; ret   (logado, ret 0)
      sceNpCheckNpAvailabilityA -> xor eax,eax ; ret           (disponivel, ret 0)

    Isso cobre TODOS os callers (os wrappers sao chamados por ponteiro/vtable,
    entao patchar o leaf e o unico ponto robusto).

    Ao entrar no modo online o jogo faz mais tres perguntas a PSN, em sequencia
    (0x371000 -> 0x375410 -> 0x375870):

      1. sceNpPollAsync(reqId, &result): espera a checagem acima terminar. Como
         ela nunca e enviada, a PSN responde "pedido invalido" e a tela ficava
         presa em "Contacting PlayStation Network". Agora: result=0, ret 0.
      2. sceNpGetOnlineId(userId, &id): so o retorno e usado (unico caller
         0x3758f0); sem conta da erro e o jogo pede para entrar na PSN. Agora: 0.
      3. sceNpCheckPlus(reqId, param, &result): PS Plus. Agora: authorized=1.

    O codigo de autorizacao falso (para o login no servidor proprio) continua
    vindo do hook em auth_offline.c.

    Cada patch so e aplicado se os bytes originais baterem - se o eboot for
    diferente do analisado, nada e escrito.
*/
#include <stdint.h>
#include <string.h>
#include <stdbool.h>
#include <GoldHEN/Common.h>
#include <orbis/libkernel.h>
#include "plugin_common.h"
#include "online_unlock.h"

typedef struct {
    const char *nome;
    uint64_t off;       /* deslocamento a partir da base do eboot (vaddr do stub PLT) */
    uint8_t len;
    uint8_t orig[16];
    uint8_t neu[16];
} Patch;

static const Patch patches[] = {
    /* stub de sceNpGetState @ vaddr 0x1244b10
       C7 06 02 00 00 00  mov dword ptr [rsi], 2   (state = SCE_NP_STATE_SIGNED_IN)
       31 C0              xor eax, eax             (ret = 0 / SCE_OK)
       C3                 ret                                                        */
    { "sceNpGetState", 0x1244b10, 9,
      {0xff,0x25,0xe2,0x6d,0x76,0x00,0x68,0x91,0x01},
      {0xc7,0x06,0x02,0x00,0x00,0x00,0x31,0xc0,0xc3} },

    /* stub de sceNpCheckNpAvailabilityA @ vaddr 0x1244a50
       31 C0  xor eax,eax ; C3 ret ; 90 90 90 (pad)   -> "disponivel", pula a PPR     */
    { "sceNpCheckNpAvailabilityA", 0x1244a50, 6,
      {0xff,0x25,0x42,0x6e,0x76,0x00},
      {0x31,0xc0,0xc3,0x90,0x90,0x90} },

    /* stub de sceNpPollAsync @ vaddr 0x1244b30 (rsi = int *result)
       C7 06 00 00 00 00  mov dword ptr [rsi], 0 ; 31 C0 xor eax,eax ; C3 ret
       -> "a checagem terminou e deu certo"                                          */
    { "sceNpPollAsync", 0x1244b30, 9,
      {0xff,0x25,0xd2,0x6d,0x76,0x00,0x68,0x93,0x01},
      {0xc7,0x06,0x00,0x00,0x00,0x00,0x31,0xc0,0xc3} },

    /* stub de sceNpGetOnlineId @ vaddr 0x1244b00 -> ret 0 (o id nao e lido)          */
    { "sceNpGetOnlineId", 0x1244b00, 6,
      {0xff,0x25,0xea,0x6d,0x76,0x00},
      {0x31,0xc0,0xc3,0x90,0x90,0x90} },

    /* stub de sceNpCheckPlus @ vaddr 0x1244a60 (rdx = SceNpCheckPlusResult*, cujo
       primeiro byte e "authorized")
       C6 02 01  mov byte ptr [rdx], 1 ; 31 C0 xor eax,eax ; C3 ret                    */
    { "sceNpCheckPlus", 0x1244a60, 6,
      {0xff,0x25,0x3a,0x6e,0x76,0x00},
      {0xc6,0x02,0x01,0x31,0xc0,0xc3} },

    /* conexao com o servidor da partida (RakNet) @ vaddr 0x98b879
       mov dword ptr [rbx+0x300], 2 (PKM_USE_KNOWN_PUBLIC_KEY) -> 0 (PKM_INSECURE_CONNECTION)
       O nosso servidor nao usa a criptografia da libcat.                             */
    { "RakNet sem criptografia", 0x98b879, 10,
      {0xc7,0x83,0x00,0x03,0x00,0x00,0x02,0x00,0x00,0x00},
      {0xc7,0x83,0x00,0x03,0x00,0x00,0x00,0x00,0x00,0x00} },

    /* quem soma os pontos deste jogador? @ vaddr 0x12381b0 (rdi = jogador na rede)
       original: cmp qword [rdi+0x10],0 ; sete al ; ret   -> o console, so no offline;
       no online o servidor original simulava a musica. O nosso nao simula, entao no
       online tambem e o console, para quem joga NELE: jne -> jmp 0x1238190 (que responde
       "e deste console?"). O outro jogador continua vindo da rede.                    */
    { "pontos somados no console", 0x12381b0, 15,
      {0x48,0x83,0x7f,0x10,0x00,0x0f,0x94,0xc0,0xc3,0x90,0x90,0x90,0x90,0x90,0x90},
      {0x48,0x83,0x7f,0x10,0x00,0x75,0x03,0xb0,0x01,0xc3,0xe9,0xd1,0xff,0xff,0xff} },

    /* a banda falhou @ vaddr 0xa3dc7c: test al,al ; je (sai: no online quem diz e o
       servidor) -> test al,al ; nop nop. O console decide, como no offline.          */
    { "falha da banda no console", 0xa3dc7c, 4,
      {0x84,0xc0,0x74,0xde},
      {0x84,0xc0,0x90,0x90} },

    /* porta do servidor @ vaddr 0x33b635 (r13w = porta usada, bx = porta do net.dta)
       original: mov r13w, 443 ; test r15b, r15b ; cmove r13w, bx
       A classe do nosso servidor sempre responde "usa SSL", e com SSL o jogo troca a
       porta por 443. cmove -> mov r13w, bx ; nop: vale a porta do net.dta (se la estiver
       443, nada muda). O nosso servidor usa outra porta.                             */
    { "porta do net.dta", 0x33b635, 13,
      {0x66,0x41,0xbd,0xbb,0x01,0x45,0x84,0xff,0x66,0x44,0x0f,0x44,0xeb},
      {0x66,0x41,0xbd,0xbb,0x01,0x45,0x84,0xff,0x66,0x41,0x89,0xdd,0x90} },

    /* loja do jogo (Rock Shop): tudo liberado @ vaddr 0xe69547
       A loja pergunta "esta peca ja e desta banda?": test al,al ; je (nao: ve se esta
       trancada pela campanha ou quanto custa) -> test al,al ; nop. Toda peca aparece
       como ja sua e pode ser vestida: nao cobra nem marca nada como comprado no save.
       So aqui: a funcao da pergunta (0xd590d0) tambem mede o progresso da campanha
       (0x9339b0) e nao pode mudar.                                                   */
    { "loja liberada", 0xe69547, 8,
      {0x84,0xc0,0x0f,0x84,0x96,0x00,0x00,0x00},
      {0x84,0xc0,0x66,0x0f,0x1f,0x44,0x00,0x00} },
};
#define NPATCH ((int)(sizeof(patches)/sizeof(patches[0])))

int InitOnlineUnlock(uint64_t base, int *total)
{
    if (total) *total = NPATCH;
    int ok = 0;
    for (int i = 0; i < NPATCH; i++) {
        const Patch *p = &patches[i];
        uint8_t *alvo = (uint8_t *)(base + p->off);
        /* deixa a pagina gravavel */
        void *pagina = (void *)((uintptr_t)alvo & ~0x3FFFULL);
        if (sceKernelMprotect(pagina, 0x8000, VM_PROT_ALL) < 0) {
            final_printf("online: mprotect falhou em %s\n", p->nome);
            continue;
        }
        if (memcmp(alvo, p->orig, p->len) != 0) {
            final_printf("online: %s ja diferente/offset errado, pulado\n", p->nome);
            continue;
        }
        memcpy(alvo, p->neu, p->len);
        final_printf("online: patch aplicado em %s\n", p->nome);
        ok++;
    }
    return ok;
}
