/*
    partida_online.c - RB4DX (servidor privado, PS4 e PS5)

    No online original o console nao fechava os pontos: mandava os toques, e o servidor,
    que simulava a musica, devolvia os numeros prontos no fim. O nosso servidor so junta
    os numeros de cada console (mensagem UploadLocalStats) e devolve a todos.

    Quem soma durante a musica ja e o console (ver online_unlock.c). Falta a conta final
    (0xa5e2f0: pontuacao, sequencia, precisao...), que o jogo so faz no offline. Aqui ela
    e feita no momento em que o jogador termina, antes de o console avisar a sala.

    O aviso e uma funcao virtual do "jogador na rede" (tabela em 0x19a8b30, posicao 0x20,
    funcao 0x1237130). Trocamos o endereco na tabela; a original continua inteira.

    AO VIVO. O servidor original tambem mandava, durante a musica, os pontos, a energia e
    se o jogador esta acertando ("no automatico": as notas dele batem sozinhas na tela dos
    outros; desligado, passam sem bater). O jogo aplica isso a cada quadro (0x9aea30,
    0x1237800) lendo um objeto replicado. Aqui, no mesmo quadro, cada console manda os
    valores de quem joga nele (mensagem 46 StatsPanelUpdate com uma marca, 10 vezes por
    segundo) e o nosso servidor preenche o objeto dos outros consoles. A sequencia, que o
    jogo nao le da rede, vai num campo livre e e gravada aqui.
*/
#include <stdint.h>
#include <stdbool.h>
#include <GoldHEN/Common.h>
#include <orbis/libkernel.h>
#include "plugin_common.h"
#include "partida_online.h"

#define TERMINOU        0x1237130   /* (tempo, rede): manda GameFinished            */
#define TERMINOU_TABELA 0x19a8b50   /* 0x19a8b30 + 0x20                              */
#define DESTE_CONSOLE   0x1238190   /* (rede): o jogador e deste console?            */
#define FECHA_PONTOS    0xa5e2f0    /* (jogador): conta final                        */

#define QUADRO          0x9aea30    /* (tempo, partida, posicao): aplica o objeto    */
#define QUADRO_TABELA   0x19625a0   /* 0x19624f8 + 0xa8                              */
#define JOGADORES       0xa45f40    /* (partida): lista de jogadores                 */
#define MANDA           0x98b690    /* (conexao, mensagem)                           */
#define BATIDA          0xa3260     /* (tique, mapa): tempo em batidas               */
#define RELOGIO         0x1aefce0   /* relogio da musica; *(+0x48)+0xb0 = o mapa     */
#define MSG_PAINEL      0x196a8f8   /* tabela da mensagem 46                         */
#define MARCA           0x52423441  /* "RB4A" no campo x1c: nao e painel, e ao vivo  */
#define INTERVALO       100.0f      /* ms                                            */
#define NUNCA           (-3.4028235e+38f)

/* rede: +0x08 o jogador, +0x10 a conexao com a sala (0 no offline) */
typedef struct { void *tabela; uint8_t *jogador; void *conexao; } Rede;

typedef struct { void *ini, *fim, *cap, *aloc; } Lista;
typedef struct {                    /* mensagem 46, como o jogo monta */
    void *tabela;
    int32_t tipo, quem[4], x1c;
    Lista x20, x40, x60, x80, xa0;
} Painel;
_Static_assert(__builtin_offsetof(Painel, x1c) == 0x1c && __builtin_offsetof(Painel, x80) == 0x80, "formato da mensagem 46");

#define DO(tipo, base, desl) (*(tipo *)((uint8_t *)(base) + (desl)))

static void (*terminou)(float, Rede *);
static char (*deste_console)(Rede *);
static void (*fecha_pontos)(void *);

static void Terminou(float tempo, Rede *rede)
{
    /* no offline o jogo faz a conta sozinho, um pouco depois */
    if (rede->conexao && deste_console(rede)) fecha_pontos(rede->jogador);
    terminou(tempo, rede);
}

static uint64_t jogo;
static void (*quadro)(float, uint8_t *, uint8_t *);
static uint8_t ***(*jogadores)(uint8_t *);
static void (*manda)(void *, void *);
static float (*batida)(float, void *);

static int32_t bits(float f) { union { float f; int32_t i; } u = { .f = f }; return u.i; }

/* os valores de quem joga aqui. A ordem e a de servidor/partida/sala.py (AO_VIVO). */
static void MandaAoVivo(float tempo, uint8_t *partida, uint8_t *posicao, Rede *rede)
{
    static float ultimo[6];
    uint8_t *j = rede->jogador;
    int32_t faixa = DO(int32_t, j, 0x510);      /* 0 bateria, 1 guitarra, 2 baixo, 3 voz */
    if (faixa < 0 || faixa > 5) return;
    float passou = tempo - ultimo[faixa];
    if (passou >= 0.0f && passou < INTERVALO) return;
    ultimo[faixa] = tempo;

    uint8_t *publico = DO(uint8_t *, j, 0x4e8);
    uint8_t *relogio = DO(uint8_t *, jogo, RELOGIO);
    int32_t sequencia = DO(int32_t, j, 0x28);
    float inicio = NUNCA;                       /* energia sendo gasta: desde qual batida */
    if (DO(uint8_t, j, 0x591) && relogio && posicao)
        inicio = batida((float)DO(int32_t, posicao, 4), DO(uint8_t *, relogio, 0x48) + 0xb0);

    int32_t v[] = {
        faixa,
        (int32_t)(DO(float, j, 0x524) + 0.01f), /* pontos */
        (int32_t)(DO(float, j, 0x528) + 0.01f),
        DO(int32_t, j, 0x1ec),                  /* f32 */
        DO(int32_t, j, 0x644),
        publico ? DO(int32_t, publico, 4) : 0,  /* f32 */
        sequencia,
        DO(int32_t, j, 0x568),                  /* energia, f32 */
        bits(inicio),
        DO(int32_t, j, 0x514),                  /* situacao: 0 tocando, 1 falhou */
        DO(int32_t, j, 0x4a8),                  /* f32 */
        DO(int32_t, j, 0x544),                  /* f32 */
        faixa == 3 || sequencia > 0 || DO(int32_t, j, 0x70) == 0,   /* esta acertando? */
        DO(uint8_t, j, 0x5a2) != 0,             /* saiu */
        bits(tempo),
        DO(int32_t, partida, 0x14c),            /* vezes que a musica recomecou */
    };
    Painel m = { .tabela = (void *)(jogo + MSG_PAINEL), .tipo = 46, .x1c = MARCA,
                 .x80 = { v, v + sizeof(v) / sizeof(v[0]), v + sizeof(v) / sizeof(v[0]), 0 } };
    manda(rede->conexao, &m);
}

static void Quadro(float tempo, uint8_t *partida, uint8_t *posicao)
{
    quadro(tempo, partida, posicao);
    uint8_t *objeto = DO(uint8_t *, partida, 0x400) ? DO(uint8_t *, partida, 0x408) : 0;
    if (!objeto) return;
    uint8_t ***lista = jogadores(partida);
    if (!lista) return;
    uint8_t *vagas = objeto + 0x13d0;
    bool vale = DO(int32_t, vagas, 0x198) == DO(int32_t, partida, 0x14c);
    for (uint8_t **p = lista[0]; p != lista[1]; p++) {
        Rede *rede = *p ? DO(Rede *, *p, 0x4f8) : 0;
        if (!rede || !rede->conexao || rede->jogador != *p) continue;
        if (deste_console(rede)) { MandaAoVivo(tempo, partida, posicao, rede); continue; }
        int32_t faixa = DO(int32_t, *p, 0x510);
        if (vale && faixa >= 0 && faixa < 6 && DO(uint8_t, vagas, faixa * 0x3c + 0x30))
            DO(int32_t, *p, 0x28) = DO(int32_t, vagas, faixa * 0x3c + 0x14);    /* sequencia */
    }
}

/* troca um endereco numa tabela do jogo */
static bool Troca(uint64_t tabela, void *nosso)
{
    void *volatile *lugar = (void *volatile *)tabela;
    void *pagina = (void *)((uintptr_t)lugar & ~0x3FFFULL);
    if (sceKernelMprotect(pagina, 0x4000, VM_PROT_RW) < 0 &&
        sceKernelMprotect(pagina, 0x4000, VM_PROT_ALL) < 0) return false;
    *lugar = nosso;
    return true;
}

bool InitPartidaOnline(uint64_t base)
{
    /* confere as duas antes de mexer em qualquer uma */
    if (*(void *volatile *)(base + TERMINOU_TABELA) != (void *)(base + TERMINOU) ||
        *(void *volatile *)(base + QUADRO_TABELA) != (void *)(base + QUADRO)) return false;

    jogo = base;
    terminou = (void *)(base + TERMINOU);
    deste_console = (void *)(base + DESTE_CONSOLE);
    fecha_pontos = (void *)(base + FECHA_PONTOS);
    quadro = (void *)(base + QUADRO);
    jogadores = (void *)(base + JOGADORES);
    manda = (void *)(base + MANDA);
    batida = (void *)(base + BATIDA);

    return Troca(base + TERMINOU_TABELA, (void *)Terminou) && Troca(base + QUADRO_TABELA, (void *)Quadro);
}
