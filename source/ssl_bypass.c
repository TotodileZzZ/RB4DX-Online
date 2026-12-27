/*
    ssl_bypass.c - RB4DX (PS5/servidor privado)

    O jogo conecta no servidor "dingo" via HTTPS (porta 443, TLS) e valida o
    certificado contra a store de CAs do firmware. Com um servidor proprio
    (cert self-signed) a validacao falha e o online nao conecta.

    O jogo monta a rede assim (eboot 2.21, ~0x35a340):
        sceSslInit -> sceHttpInit -> sceHttpCreateTemplate("HMX PS4") -> ...
    e NUNCA chama sceHttpsDisableOption, entao a verificacao fica ligada (padrao).

    Nao da pra usar o HOOK/Detour do SDK no stub de sceHttpCreateTemplate: o stub
    e um "jmp [rip+slot]" e o motor de detour copia o prologo SEM realocar
    rip-relative. Entao o stub passa a saltar para uma funcao nossa (desvio_stub.c),
    que chama a original e em seguida sceHttpsDisableOption(tmpl, <todos os flags>)
    para desligar a checagem de cert.

    stub sceHttpCreateTemplate @ vaddr 0x1244570 (usado so em 0x35a398)
*/
#include <stdint.h>
#include <string.h>
#include <stdbool.h>
#include <GoldHEN/Common.h>
#include <orbis/libkernel.h>
#include "plugin_common.h"
#include "ssl_bypass.h"
#include "desvio_stub.h"

#define STUB_CREATE_TEMPLATE 0x1244570

/* flags de verificacao TLS do libSceHttp (desligar todos) */
#define SCE_HTTPS_FLAG_SERVER_VERIFY    0x01
#define SCE_HTTPS_FLAG_CLIENT_VERIFY    0x02
#define SCE_HTTPS_FLAG_CN_CHECK         0x04
#define SCE_HTTPS_FLAG_NOT_AFTER_CHECK  0x08
#define SCE_HTTPS_FLAG_NOT_BEFORE_CHECK 0x10
#define SCE_HTTPS_FLAG_KNOWN_CA_CHECK   0x20
#define HTTPS_FLAGS_ALL (SCE_HTTPS_FLAG_SERVER_VERIFY | SCE_HTTPS_FLAG_CLIENT_VERIFY | \
                         SCE_HTTPS_FLAG_CN_CHECK | SCE_HTTPS_FLAG_NOT_AFTER_CHECK | \
                         SCE_HTTPS_FLAG_NOT_BEFORE_CHECK | SCE_HTTPS_FLAG_KNOWN_CA_CHECK)

extern int sceHttpsDisableOption(int32_t id, uint32_t flags);

#ifdef PS5_DEBUG
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
static void ssl_file(const char *msg) {
    int fd = open(LOG_ONLINE, O_WRONLY | O_CREAT | O_APPEND, 0777);
    if (fd >= 0) { write(fd, msg, strlen(msg)); write(fd, "\n", 1); close(fd); }
}
static void ssl_logf(const char *fmt, int a, int b) { char m[160]; snprintf(m, sizeof(m), fmt, a, b); ssl_file(m); }
#endif

typedef int (*CreateTemplateFn)(int32_t ctx, const char *ua, int32_t ver, int32_t proxy);
static Desvio desvio_template;

static int create_template_hook(int32_t ctx, const char *ua, int32_t ver, int32_t proxy)
{
    int t = ((CreateTemplateFn)FuncaoVerdadeira(&desvio_template))(ctx, ua, ver, proxy);
    if (t >= 0) {
        int r = sceHttpsDisableOption(t, HTTPS_FLAGS_ALL);
#ifdef PS5_DEBUG
        ssl_logf("ssl bypass: template=%d, DisableOption ret=0x%x", t, r);
#endif
        (void)r;
    }
    return t;
}

bool InitSslBypass(uint64_t base)
{
    bool ok = DesviarStub(base, STUB_CREATE_TEMPLATE, (void *)&create_template_hook, &desvio_template);
#ifdef PS5_DEBUG
    ssl_file(ok ? "ssl bypass: sceHttpCreateTemplate desviada" : "ssl bypass: ERRO, stub inesperado, nao aplicado");
#endif
    return ok;
}
