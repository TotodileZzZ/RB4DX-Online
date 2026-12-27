/*
    psn_local.c - RB4DX (PS5/servidor privado)

    Identidade e "salas" da PSN resolvidas no proprio console.

    1) Identidade (sceNpGetAccountIdA)
       O jogo so considera o jogador conectado se tiver um numero de conta valido
       (eboot+0xd53c50). Se o console tiver um, usamos o dele. Se nao tiver,
       devolvemos um numero inventado, mas sempre igual para o mesmo usuario.

    2) Salas
       Antes de falar com o servidor da Harmonix, o jogo cria/entra numa "sala"
       da PSN (libSceNpToolkit2) so para ter um codigo em comum entre os consoles;
       a partida em si nao passa por ela. Sem PSN isso falha e, por um defeito do
       jogo (0x371f73 monta o aviso de erro mas nao o envia), a tela fica presa.
       Aqui criamos o codigo localmente e avisamos o jogo exatamente como ele
       faria se a PSN tivesse respondido "ok".

       Gerente da plataforma (rdi em todas as funcoes), campo +0x118 -> dados:
         +0x068 bool  esta numa sala
         +0x069 char  codigo da sala [0x30]  (SceNpSessionId)
         +0x09c int   o que fazer depois de sair: 0 nada, 1 criar, 2 entrar
         +0x0a0 int   usuario da criacao pendente
         +0x290       pedido de entrada pendente [0x50]
       Pedido de entrada: +0x08 usuario, +0x20 codigo da sala [0x30]
*/
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdbool.h>
#include <GoldHEN/Common.h>
#include <orbis/libkernel.h>
#include "plugin_common.h"
#include "psn_local.h"
#include "desvio_stub.h"

/* funcoes do jogo (vaddr no eboot 2.21) */
#define VA_CRIAR_SALA     0x372240  /* (gerente, usuario)            */
#define VA_ENTRAR_SALA    0x371bb0  /* (gerente, pedido)             */
#define VA_SAIR_SALA      0x371cf0  /* (gerente, usuario, codigo)    */
#define VA_SAIDA_PRONTA   0x372140  /* (gerente) - conclui a saida   */
#define VA_AVISO_CRIOU    0x365a10  /* monta "session_creation_result" */
#define VA_AVISO_CRIOU_D  0x03ee20
#define VA_AVISO_ENTROU   0x365d30  /* monta "session_join_result"   */
#define VA_AVISO_ENTROU_D 0x03e990
#define VA_ENVIAR_AVISO   0x11819c0 /* (gerente, aviso)              */
#define VA_SYMBOL         0x256fd0
#define VA_TEXTO_VAZIO    0x18efb28

/* stubs (jmp [rip+got]) */
#define STUB_ACCOUNT_ID   0x1244af0 /* sceNpGetAccountIdA            */
#define STUB_USER_NAME    0x1244c50 /* sceUserServiceGetUserName     */

#define D_NA_SALA    0x068
#define D_CODIGO     0x069
#define D_DEPOIS     0x09c
#define D_USUARIO    0x0a0
#define D_PEDIDO     0x290
#define TAM_CODIGO   0x30
#define TAM_PEDIDO   0x50
#define P_CODIGO     0x20
#define DEPOIS_CRIAR  1
#define DEPOIS_ENTRAR 2

#ifdef PS5_DEBUG
#include <fcntl.h>
#include <unistd.h>
#define psn_log(...) do { \
        char m_[200]; int n_ = snprintf(m_, sizeof(m_) - 1, __VA_ARGS__); \
        int f_ = open(LOG_ONLINE, O_WRONLY | O_CREAT | O_APPEND, 0777); \
        if (n_ > (int)sizeof(m_) - 2) n_ = sizeof(m_) - 2; \
        if (f_ >= 0 && n_ > 0) { m_[n_] = '\n'; write(f_, m_, n_ + 1); } \
        if (f_ >= 0) close(f_); \
    } while (0)
#else
#define psn_log(...) do { } while (0)
#endif

static uint64_t g_base = 0;

/* ------------------------------------------------------------------ identidade */

typedef int (*GetAccountIdFn)(int32_t usuario, uint64_t *conta);
typedef int (*GetUserNameFn)(int32_t usuario, char *nome, size_t tam);
static Desvio desvio_conta;
static bool tem_identidade = false;

static int account_id_local(int32_t usuario, uint64_t *conta)
{
    static bool avisou = false;
    int r = ((GetAccountIdFn)FuncaoVerdadeira(&desvio_conta))(usuario, conta);
    if (r >= 0 && *conta != 0) {
        if (!avisou) { avisou = true; psn_log("psn local: usando a conta do proprio console"); }
        return r;
    }

    char nome[32];
    memset(nome, 0, sizeof(nome));
    ((GetUserNameFn)(g_base + STUB_USER_NAME))(usuario, nome, 0x11);

    uint64_t h = 0xcbf29ce484222325ULL;                 /* FNV-1a do nome */
    for (const char *c = nome; *c; c++) h = (h ^ (uint8_t)*c) * 0x100000001b3ULL;
    h ^= (uint32_t)usuario;
    *conta = (h & 0x0fffffffffffffffULL) | 0x1000000000000000ULL;
    if (!avisou) { avisou = true; psn_log("psn local: console sem conta (ret 0x%x), identidade criada", r); }
    return 0;
}

bool IdentidadeDoUsuario(int32_t usuario, uint64_t *conta, char nome[17])
{
    *conta = 0;
    memset(nome, 0, 17);
    if (!tem_identidade) return false;
    ((GetUserNameFn)(g_base + STUB_USER_NAME))(usuario, nome, 17);
    nome[16] = 0;
    return nome[0] != 0 && account_id_local(usuario, conta) >= 0;
}

/* ----------------------------------------------------------------------- salas */

typedef void (*SymbolFn)(void **sym, const char *texto);
typedef void (*AvisoCriouFn)(void *aviso, int ok, const char *codigo, void *erro);
typedef void (*AvisoEntrouFn)(void *aviso, int ok, const char *codigo, void *erro, int extra);
typedef void (*FimAvisoFn)(void *aviso);
typedef int  (*EnviarFn)(void *gerente, void *dados);
typedef void (*SaidaProntaFn)(void *gerente);

void (*CriarSala)(void *gerente, int32_t usuario);
void (*EntrarSala)(void *gerente, uint8_t *pedido);
void (*SairSala)(void *gerente, int32_t usuario, const char *codigo);
HOOK_INIT(CriarSala);
HOOK_INIT(EntrarSala);
HOOK_INIT(SairSala);

static uint8_t *dados_de(void *gerente) { return *(uint8_t **)((uint8_t *)gerente + 0x118); }

static void *sem_erro(void)
{
    void *sym = 0;
    ((SymbolFn)(g_base + VA_SYMBOL))(&sym, *(const char **)(g_base + VA_TEXTO_VAZIO));
    return sym;
}

static uint64_t embaralhar(uint64_t x)                  /* splitmix64 */
{
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

void SairSala_hook(void *gerente, int32_t usuario, const char *codigo)
{
    psn_log("sala local: saindo de %.44s", codigo ? codigo : "?");
    /* a rotina do jogo limpa o estado e faz o que estiver pendente (criar/entrar) */
    ((SaidaProntaFn)(g_base + VA_SAIDA_PRONTA))(gerente);
}

void CriarSala_hook(void *gerente, int32_t usuario)
{
    uint8_t *d = dados_de(gerente);
    if (d[D_NA_SALA]) {
        *(int32_t *)(d + D_DEPOIS) = DEPOIS_CRIAR;
        *(int32_t *)(d + D_USUARIO) = usuario;
        SairSala_hook(gerente, usuario, (const char *)d + D_CODIGO);
        return;
    }

    uint64_t a = embaralhar(__builtin_ia32_rdtsc() ^ (uint32_t)usuario);
    uint64_t b = embaralhar(a ^ __builtin_ia32_rdtsc());
    char codigo[TAM_CODIGO];
    memset(codigo, 0, sizeof(codigo));
    snprintf(codigo, sizeof(codigo), "RB4DX-%016llx%016llx", (unsigned long long)a, (unsigned long long)b);
    memcpy(d + D_CODIGO, codigo, TAM_CODIGO);
    d[D_NA_SALA] = 1;
    psn_log("sala local: criada %s", codigo);

    uint8_t aviso[0x100] __attribute__((aligned(32)));
    memset(aviso, 0, sizeof(aviso));
    ((AvisoCriouFn)(g_base + VA_AVISO_CRIOU))(aviso, 1, (const char *)d + D_CODIGO, sem_erro());
    ((EnviarFn)(g_base + VA_ENVIAR_AVISO))(gerente, *(void **)(aviso + 8));
    ((FimAvisoFn)(g_base + VA_AVISO_CRIOU_D))(aviso);
}

void EntrarSala_hook(void *gerente, uint8_t *pedido)
{
    uint8_t *d = dados_de(gerente);
    if (d[D_NA_SALA]) {
        *(int32_t *)(d + D_DEPOIS) = DEPOIS_ENTRAR;
        memcpy(d + D_PEDIDO, pedido, TAM_PEDIDO);
        SairSala_hook(gerente, *(int32_t *)(pedido + 8), (const char *)d + D_CODIGO);
        return;
    }

    memcpy(d + D_CODIGO, pedido + P_CODIGO, TAM_CODIGO);
    d[D_CODIGO + TAM_CODIGO - 1] = 0;
    d[D_NA_SALA] = 1;
    psn_log("sala local: entrou em %.44s", (const char *)d + D_CODIGO);

    uint8_t aviso[0x100] __attribute__((aligned(32)));
    memset(aviso, 0, sizeof(aviso));
    ((AvisoEntrouFn)(g_base + VA_AVISO_ENTROU))(aviso, 1, (const char *)d + D_CODIGO, sem_erro(), 0);
    ((EnviarFn)(g_base + VA_ENVIAR_AVISO))(gerente, *(void **)(aviso + 8));
    ((FimAvisoFn)(g_base + VA_AVISO_ENTROU_D))(aviso);
}

/* ------------------------------------------------------------------------------ */

typedef struct { uint64_t va; uint8_t n; uint8_t b[18]; } Conferir;

/* inicio das funcoes que substituimos ou chamamos: se o eboot for outro, nao mexe */
static const Conferir confere[] = {
    { VA_CRIAR_SALA,     18, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x54,0x53,0x48,0x81,0xec,0x70,0x11,0x00,0x00} },
    { VA_ENTRAR_SALA,    18, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x54,0x53,0x48,0x81,0xec,0xa0,0x00,0x00,0x00} },
    { VA_SAIR_SALA,      18, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x48,0x81,0xec,0xb8,0x01} },
    { VA_SAIDA_PRONTA,   13, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x53,0x48,0x83,0xec,0x68} },
    { VA_AVISO_CRIOU,    10, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55} },
    { VA_AVISO_ENTROU,   10, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55} },
    { VA_AVISO_CRIOU_D,  11, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x54,0x53} },
    { VA_AVISO_ENTROU_D, 11, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x54,0x53} },
    { VA_ENVIAR_AVISO,   14, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x54,0x53,0x49,0x89,0xfc} },
    { VA_SYMBOL,         17, {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x48,0x83,0xec,0x38} },
};

bool InitPsnLocal(uint64_t base)
{
    g_base = base;

    tem_identidade = DesviarStub(base, STUB_ACCOUNT_ID, (void *)&account_id_local, &desvio_conta);
    psn_log("psn local: identidade %s", tem_identidade ? "ok" : "NAO aplicada");

    for (int i = 0; i < (int)(sizeof(confere) / sizeof(confere[0])); i++) {
        if (memcmp((void *)(base + confere[i].va), confere[i].b, confere[i].n) != 0) {
            psn_log("psn local: eboot diferente em 0x%llx, salas NAO aplicadas", (unsigned long long)confere[i].va);
            return false;
        }
    }
    CriarSala = (void *)(base + VA_CRIAR_SALA);
    EntrarSala = (void *)(base + VA_ENTRAR_SALA);
    SairSala = (void *)(base + VA_SAIR_SALA);
    HOOK(CriarSala);
    HOOK(EntrarSala);
    HOOK(SairSala);
    psn_log("psn local: salas ok");
    return tem_identidade;
}
