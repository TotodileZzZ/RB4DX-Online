# aplica as mesmas regras de leitura do eboot nas respostas do servidor (tipo errado = jogo fecha)
# uso: valida.py [URL] [--gravar]   --gravar envia pontuacoes de teste: so em servidor com RB4_DADOS separado
import ssl,json,urllib.request,urllib.parse,sys
ctx=ssl._create_unverified_context(); GRAVAR="--gravar" in sys.argv; A=[a for a in sys.argv[1:] if a!="--gravar"]; URL=A[0] if A else "https://127.0.0.1:30800"
def post(p,params):
    b=urllib.parse.urlencode({"params":json.dumps(params)}).encode()
    r=urllib.request.urlopen(urllib.request.Request(URL+"/1/psn/"+p,b),context=ctx,timeout=5)
    return json.loads(r.read())
num=lambda v:isinstance(v,(int,float)) and not isinstance(v,bool)
I=lambda v:v is None or type(v) in(int,bool)          # asInt
S=lambda v:v is None or isinstance(v,str)              # asCString
B=lambda v:v is None or type(v) in(bool,int)           # asBool
def base(j,lista=False):
    assert num(j["result"]); assert isinstance(j["response"],list if lista else dict)
    assert type(j["version"]) is int, "version derrubaria o jogo"
    assert isinstance(j["env"],str) and j["env"]
def completa(j): # flag "success" vista pelos tratadores (0x358816..0x358863)
    return j["response"] is not None and j["result"] not in(-11,-4,-3,-1,-5003)
def login(j):
    base(j); assert j["version"]==1 and j["result"]==1 and j["response"]
    r=j["response"]; assert isinstance(r["session_id"],str) and r["session_id"]
    assert num(r["seconds_until_expiration"]); assert isinstance(r.get("timed_events",[]),list)
a=post("auth/authenticate_by_auth_code/",{"auth_code":"RB4DX-OFFLINE","env_id":0,"hmx.sid":""}); login(a); s=a["response"]["session_id"]; print("login OK")
b=post("auth/refresh_auth/",{"hmx.sid":s}); login(b); assert b["response"]["session_id"]==s; print("refresh OK")
P={"hmx.sid":s}
h=post("somp/somp_hub/",P); base(h); assert h["result"]==1 and completa(h)
assert isinstance(h["response"]["instrument_skill"],dict) and all(I(h["response"]["instrument_skill"].get(str(i))) for i in range(4)); assert isinstance(h["response"]["sessions"],list); print("hub OK: abre o menu")
o=post("somp/get_settings_info/",P); base(o); assert o["result"]==1
NOMES={"session_privacy":range(5),"objective":None,"setlist_type":range(5),"setlist_order":range(3),"gameplay_mods":range(3),"song_picks":None,"min_skill":None,"min_shared_dlc":None,"setlist_length":range(3)}
for c in o["response"]["settings"]:
    assert c["setting_name"] in NOMES and S(c["title"]) and S(c["description"]) and B(c["has_threshold"]) and len(c["values"])>0
    vs=[v["value"] for v in c["values"]]; assert len(set(vs))==len(vs)
    for v in c["values"]:
        assert S(v["title"]) and S(v["long_title"]) and S(v["description"]) and type(v["value"]) is int and type(v["threshold"]) is int
        assert v["title"] and (NOMES[c["setting_name"]] is None or v["value"] in NOMES[c["setting_name"]])
print("opcoes OK:",len(o["response"]["settings"]),"categorias")
e=post("somp/get_emote_info/",P); base(e); assert e["result"]==1 and all(isinstance(e["response"][k],list) for k in("categories","messages")); print("emotes OK")
c=post("somp/get_eligible_invitee_count/",P); base(c); assert type(c["response"]["online_cnt"]) is int and type(c["response"]["total_cnt"]) is int; print("convidaveis OK")
for p in("somp/get_invite_status/","somp/check_name_for_profanity/"):
    r=post(p,P); base(r,True); assert r["result"]==1 and completa(r) and r["response"]==[]; print(p,"OK (lista vazia)")
n=post("somp/browse_sessions/",P); base(n); r=n["response"]; assert all(type(r[k]) is int for k in("num_pages","total_entries","page_size","private_session_count")) and isinstance(r["sessions"],list); print("navegar OK")
q=post("somp/quick_join/",P); base(q); assert q["result"]==1 and completa(q) and isinstance(q["response"]["platform_session_guid"],str); print("quick join OK")
for p in("somp/create_session/","somp/join_by_session/"):   # sem o nome da sala: recusado
    r=post(p,{**P,"session_privacy":0,"setlist_type":1}); base(r); assert r["result"]!=1; print(p,"sem nome de sala: recusado OK")
d=post("datapoint/record/single/",P); base(d); assert d["result"]==1; print("datapoint OK")
x=post("wars/player/profile/mine/",P); base(x); assert x["result"]!=1; print("nao implementado OK")

# --- pontuacoes e placares ------------------------------------------------------------------------------------
I32=lambda v:type(v) is int and -2**31<=v<2**31        # asInt/asLargestInt sem estourar
EU="1000000000000000001"
def linha(l):   # tela de placar 0xdb5e20 / resultados 0xc3b490 / na musica 0x9f5ea0
    assert isinstance(l["username"],str) and l["username"] and isinstance(l["platform_uid"],str) and l["platform_uid"]
    assert all(I32(l[k]) for k in("rank","score","percentage","difficulty")) and l["high_score_fc"] in(0,1,2) and type(l["is_you"]) is bool
    assert "percentile" not in l and ("highest_fc_diff" not in l or I32(l["highest_fc_diff"]))
def placar(tipo="score",rota="song/player/",**k):
    j=post("leaderboards/"+rota,{**P,"count":25,"platform_uid":EU,"type":tipo,**k}); base(j); r=j["response"]; assert j["result"]==1
    assert isinstance(r["leaderboard"],list) and I32(r["leaderboard_count"]) and I32(r["page"]) and r["page"]>=1 and len(r["leaderboard"])<=k.get("count",25)
    for l in r["leaderboard"]: linha(l)
    return r
def painel(musica,instrumento,quem=EU):   # biblioteca 0xd24c20 (cabecalho) e 0xd25220 (linhas)
    j=post("/events/song_leaderboard/",{**P,"song_id":musica,"instrument":instrumento,"platform_uid":quem}); base(j); r=j["response"]; assert j["result"]==1
    assert r["song_id"]==musica and r["instrument"]==instrumento and type(r["rank_points_eligible"]) is bool and isinstance(r["text_title"],str)
    assert all(I32(r[k]) for k in("song_id","instrument","tier_rank","total","clan_rank_points","max_clan_rank_points")) and isinstance(r["leaderboard"],list) and len(r["leaderboard"])<=20
    for l in r["leaderboard"]:
        assert l["player_type"] in("self","clan","top","friend") and all(isinstance(l[k],str) and l[k] for k in("platform_uid","username"))
        assert all(I32(l[k]) for k in("rank","score","difficulty","percentage","rank_points")) and l["high_score_fc"] in(0,1,2)
    return r
for p in("leaderboards/player/update/","leaderboards/player/update_songs/","leaderboards/player/featured_icon/get/"):
    r=post(p,{**P,"song_ids":[1,2,3]}); base(r); assert r["result"]==1
r=post("client_entitlements/get/",P); base(r); assert r["result"]==1 and isinstance(r["response"]["entitlements"],list) and all(I32(x) for x in r["response"]["entitlements"])
r=post("client_alerts/get/",{**P,"alert_type":"main"}); base(r); assert r["result"]==1 and isinstance(r["response"]["alerts"],list)
r=post("feed/recent/",{**P,"platform_uid":EU,"feed_type":1}); base(r); assert r["result"]==1 and isinstance(r["response"]["inbox"],(list,dict)); print("pedidos repetidos OK: icone, musicas, itens, avisos, mural")
for t in("score","brutal","goldstars","fullcombos","redstars","skill","totalstars","streakblocks","?"):
    for rota in("song/player/","song/friends/","rb4/player/","rb4/friends/","player/","friends/","rb4/campaign/","rb4/campaign/friends/"): placar(t,rota,song_id=1,instrument=0)
painel(1,0); print("placares OK: 8 telas x 9 tipos e painel da biblioteca")
for ruim in({"song_id":None},{"song_id":[1],"instrument":{}},{"song_id":1,"instrument":"x"}):
    for p in("leaderboards/song/player/","events/song_leaderboard/"): base(post(p,{**P,**ruim}))
for ruim in(None,5,"x",[None],[5],[{}],[{"platform_uid":7}],[{"platform_uid":EU,"song_id":"1","instrument":0,"score":5}]): r=post("leaderboards/scores/submit/",{**P,"scores":ruim}); base(r); assert r["result"]==1
print("pedidos estragados OK: nenhum derruba o servidor")

if GRAVAR:
    M=999001
    def envio(uid,pontos,inst=0,**k): return {"platform_uid":uid,"instrument":inst,"song_id":M,"score_no_cheat":pontos,"score":pontos,"wars_score":0,"stars":5,"difficulty":3,"percentage":97,"checksum":"x","scoretype_checksum":"x","leaderboard_version":1,"most_recent_cl":1,"game_mode":"quickplay","actual_game_mode":"quickplay","full_combo":False,"cheated":False,"cheat_reason":"","stats":{},**k}
    def manda(*e): r=post("leaderboards/scores/submit/",{**P,"scores":list(e)}); base(r); assert r["result"]==1
    def entra(uid,nome): j=post("auth/authenticate_by_auth_code/",{"auth_code":"RB4DX:%s:%s"%(uid,nome),"env_id":0,"hmx.sid":""}); login(j); return j["response"]["session_id"]
    P={"hmx.sid":entra(EU,"Jogador_Um")}
    assert painel(M,0)["leaderboard"]==[] and placar(song_id=M,instrument=0)["leaderboard_count"]==0
    manda(envio(EU,50000),envio(EU,50000,6)); r=placar(song_id=M,instrument=0); assert r["leaderboard_count"]==1
    l=r["leaderboard"][0]; assert (l["username"],l["score"],l["rank"],l["is_you"],l["high_score_fc"],l["percentage"])==("Jogador_Um",50000,1,True,0,97) and "highest_fc_diff" not in l
    manda(envio(EU,40000,full_combo=True,difficulty=1,stars=6)); l=placar(song_id=M,instrument=0)["leaderboard"][0]; assert (l["score"],l["difficulty"],l["high_score_fc"],l["highest_fc_diff"])==(50000,3,1,1)
    manda(envio(EU,60000,full_combo=True)); l=placar(song_id=M,instrument=0)["leaderboard"][0]; assert (l["score"],l["high_score_fc"],l["highest_fc_diff"])==(60000,2,3)
    manda(envio(EU,999999,cheated=True,cheat_reason="autoplay")); assert placar(song_id=M,instrument=0)["leaderboard"][0]["score"]==60000
    manda(envio(EU,70000,game_mode="brutal")); assert placar(song_id=M,instrument=0)["leaderboard"][0]["score"]==60000 and placar("brutal",song_id=M,instrument=0)["leaderboard"][0]["score"]==70000
    print("recorde, combo completo, trapaca e modo brutal OK")
    S2={"hmx.sid":entra("1000000000000000002","Dois")}; manda(envio("1000000000000000002",60000),envio("1000000000000000003",80000))
    r=painel(M,0); assert [(l["username"],l["player_type"],l["rank"]) for l in r["leaderboard"]]==[("Jogador 0003","top",1),("Jogador_Um","self",2),("Dois","friend",3)] and r["total"]==3; print("ordem, empate e nomes OK")
    manda(*[envio(str(2000000000000000000+i),1000+i) for i in range(60)])
    r=placar(song_id=M,instrument=0); assert r["page"]==1 and len(r["leaderboard"])==25 and r["leaderboard_count"]==63
    q=placar(song_id=M,instrument=0,platform_uid="2000000000000000000"); assert q["page"]==3 and len(q["leaderboard"])==13 and q["leaderboard"][-1]["is_you"]
    z=placar(rota="song/friends/",song_id=M,instrument=0,page=0,count=100,platform_uid="2000000000000000000"); assert z["page"]==1 and len(z["leaderboard"])==63 and z["leaderboard"][0]["rank"]==1
    assert placar(song_id=M,instrument=0,page=9)["leaderboard"]==[]; v=[l["rank"] for p in(1,2,3) for l in placar(song_id=M,instrument=0,page=p)["leaderboard"]]; assert v==list(range(1,64))
    r=painel(M,0,"2000000000000000010"); rs=[l["rank"] for l in r["leaderboard"]]; assert len(rs)==20 and rs==sorted(set(rs)) and any(l["player_type"]=="self" for l in r["leaderboard"])
    for u in("2000000000000000000","2000000000000000042"): r=painel(M,0,u); rs=[l["rank"] for l in r["leaderboard"]]; assert len(rs)==20 and rs==sorted(set(rs)) and sum(l["player_type"]=="self" for l in r["leaderboard"])==1
    print("paginas e vizinhos OK (63 jogadores)")
    manda(*[{**envio(EU,2000000000),"song_id":M+i} for i in range(1,4)]); g=placar(rota="player/",instrument=0)["leaderboard"][0]; assert g["score"]==2**31-1 and g["is_you"]
    assert placar("goldstars","player/",instrument=0)["leaderboard"][0]["score"]==1 and placar("fullcombos","player/",instrument=0)["leaderboard"][0]["score"]==1 and placar("skill","player/",instrument=0)["leaderboard"]==[]; print("placares gerais OK (soma enorme nao estoura)")
    r=post("leaderboards/scores/campaign/submit/",{**P,"campaign_score":5000000000}); base(r); assert r["result"]==1; l=placar(rota="rb4/campaign/")["leaderboard"]; assert len(l)==1 and l[0]["username"]=="Jogador_Um" and l[0]["score"]==2**31-1; print("carreira OK")
print("TUDO CERTO")
