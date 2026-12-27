// Rede da partida: RakNet 4.081 (o mesmo do jogo) exposto ao Python por funcoes
// simples. So abre a porta, recebe e manda pacotes; as regras da sala ficam em
// sala.py. Serve tambem de cliente nos testes.  Compilar: compila_rede.sh
#include <string.h>
#include "RakPeerInterface.h"
#include "MessageIdentifiers.h"
#include "BitStream.h"
#include "StringCompressor.h"
#include "RakSleep.h"
#include "GetTime.h"
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif
using namespace RakNet;

// porta 0 = qualquer (cliente).  Devolve 0 se a porta estiver ocupada.
API void *rede_abre(int porta, int vagas)
{
    StringCompressor::AddReference();
    RakPeerInterface *p = RakPeerInterface::GetInstance();
    SocketDescriptor sd((unsigned short)porta, 0);
    if (p->Startup(vagas > 0 ? vagas : 1, &sd, 1) != RAKNET_STARTED) { RakPeerInterface::DestroyInstance(p); return 0; }
    p->SetMaximumIncomingConnections((unsigned short)(vagas > 0 ? vagas : 0));
    p->SetTimeoutTime(20000, UNASSIGNED_SYSTEM_ADDRESS);
    p->SetOccasionalPing(true);
    return p;
}

API void rede_fecha(void *h)
{
    RakPeerInterface *p = (RakPeerInterface *)h;
    p->Shutdown(300, 0, LOW_PRIORITY);
    RakPeerInterface::DestroyInstance(p);
}

API unsigned long long rede_guid(void *h) { return ((RakPeerInterface *)h)->GetMyGUID().g; }

API int rede_conecta(void *h, const char *ip, int porta)
{
    return ((RakPeerInterface *)h)->Connect(ip, (unsigned short)porta, 0, 0) == CONNECTION_ATTEMPT_STARTED;
}

// Espera ate "ms" por um pacote.  Devolve o tamanho em bytes (0 = nada, -1 = nao coube).
API int rede_recebe(void *h, int ms, unsigned long long *guid, char *de, unsigned char *dados, int cabe)
{
    RakPeerInterface *p = (RakPeerInterface *)h;
    TimeMS fim = GetTimeMS() + (TimeMS)ms;
    for (;;) {
        Packet *k = p->Receive();
        if (k) {
            int n = (int)k->length <= cabe ? (int)k->length : -1;
            if (n > 0) memcpy(dados, k->data, n);
            *guid = k->guid.g;
            k->systemAddress.ToString(true, de);
            p->DeallocatePacket(k);
            return n;
        }
        if ((int)(fim - GetTimeMS()) <= 0) return 0;
        RakSleep(2);
    }
}

// confiabilidade: 0 sem garantia, 3 garantida e em ordem (numeros do RakNet)
API int rede_manda(void *h, unsigned long long guid, const unsigned char *dados, int n, int confiabilidade, int canal)
{
    RakPeerInterface *p = (RakPeerInterface *)h;
    return p->Send((const char *)dados, n, HIGH_PRIORITY, (PacketReliability)confiabilidade, (char)canal, AddressOrGUID(RakNetGUID(guid)), false) != 0;
}

API void rede_desliga(void *h, unsigned long long guid)
{
    ((RakPeerInterface *)h)->CloseConnection(AddressOrGUID(RakNetGUID(guid)), true, 0, LOW_PRIORITY);
}

API int rede_ping(void *h, unsigned long long guid)
{
    return ((RakPeerInterface *)h)->GetAveragePing(AddressOrGUID(RakNetGUID(guid)));
}

// Texto compactado do RakNet (sem o tamanho na frente), para o Python montar a
// tabela dele e para conferir o resultado.  Devolve a quantidade de bits.
API int rede_texto(const char *s, unsigned char *saida, int cabe)
{
    StringCompressor::AddReference();
    BitStream b;
    StringCompressor::Instance()->EncodeString(s, 0xffff, &b, 0);
    int bits = (int)b.GetNumberOfBitsUsed();
    if ((bits + 7) / 8 > cabe) return -1;
    memcpy(saida, b.GetData(), (bits + 7) / 8);
    return bits;
}

// Numero compactado do RakNet, para conferir a versao em Python.
API int rede_numero(unsigned long long v, int bits, unsigned char *saida)
{
    BitStream b;
    if (bits == 8) b.WriteCompressed((unsigned char)v);
    else if (bits == 16) b.WriteCompressed((unsigned short)v);
    else if (bits == 32) b.WriteCompressed((unsigned int)v);
    else b.WriteCompressed((unsigned long long)v);
    memcpy(saida, b.GetData(), b.GetNumberOfBytesUsed());
    return (int)b.GetNumberOfBitsUsed();
}
