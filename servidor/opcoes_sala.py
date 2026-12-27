"""Opcoes do menu "Create Session" (somp/get_settings_info/).

Copiadas da lista que a propria Harmonix deixou embutida no jogo (eboot
0xd330b0, nao usada na versao final): mesmos nomes, mesma ordem e mesmos
numeros. A ordem importa: a primeira opcao de cada lista e a padrao.

Os numeros de privacidade, tipo, ordem e tamanho sao fixos no jogo; os de
objetivo (100+), preferencia (200+), habilidade (300+) e DLC (400+) so
interessam ao servidor, que os recebe de volta em somp/create_session/.

O jogo procura cada titulo no arquivo de idioma dele e, se nao achar, mostra
o proprio texto (0x35e9b0). Por isso o texto pode ser escrito aqui direto.
"""

PUBLICA, SO_AMIGOS, SO_EQUIPE, AMIGOS_E_EQUIPE, SO_CONVITE = range(5)

_OPCOES = [
    ("session_privacy", "Privacy", "The visibility of your session.", [
        (PUBLICA, "Public", "Anyone can join."),
        (SO_AMIGOS, "Friends Only", "Just for friends."),
        (SO_EQUIPE, "Crew Only", "Just for your crew."),
        (AMIGOS_E_EQUIPE, "Friends and Crew", "For friends and crew members alike."),
        (SO_CONVITE, "Invite Only", "Only for those you invite."),
    ]),
    ("objective", "Objective", "The suggested purpose of your session.", [
        (0, "None", "No suggested purpose."),
        (100, "Just For Fun", "Play for the fun of it."),
        (101, "High Scores", "Go for the highest scores."),
        (102, "Full Combos", "Go for full combos."),
    ]),
    ("setlist_type", "Setlist Type", "The method by which players pick songs.", [
        (0, "Picks Per Player", "Each player gets the same number of picks."),
        (1, "Leader Picks All", "The leader gets to pick."),
        (2, "Vocalist Picks All", "The singer gets to choose what to play."),
        (3, "Free For All", "Anyone can add as many songs as they like."),
    ]),
    ("setlist_order", "Setlist Order", "The order in which songs of your setlist are played.", [
        (1, "In Order", "Each song is played in order."),
        (0, "Round Robin", "We rotate through each player before repeating a player."),
        (2, "Shuffle", "Songs are played in random order."),
    ]),
    ("setlist_length", "Setlist Length", "The length of the setlist that will be played.", [
        (0, "Short", "A short setlist."),
        (1, "Long", "A long setlist."),
        (2, "Epic", "An epic setlist."),
    ]),
    ("song_picks", "Song Preference", "The preferred songs you want to play in this session.", [
        (0, "None", "No preference."),
        (200, "Anything", "Any song is welcome."),
        (201, "Rivals Challenge", "Songs from the current Rivals challenge."),
        (202, "Recent DLC", "Recently released songs."),
        (203, "Easy Songs", "Easier songs."),
        (204, "Hard Songs", "Harder songs."),
        (205, "Deep Cuts", "Songs that are not played often."),
    ]),
    ("min_skill", "Skill Filter", "The suggested skill level for players in this session.", [
        (0, "None", "No suggested skill."),
        (300, "Any", "Any skill level."),
        (301, "300+", "Skill of 300 or more."),
        (302, "500+", "Skill of 500 or more."),
        (303, "700+", "Skill of 700 or more."),
        (304, "900+", "Skill of 900 or more."),
    ]),
    ("min_shared_dlc", "DLC Filter", "The suggested amount of DLC players in this session should have in common with you.", [
        (0, "None", "No suggested amount."),
        (400, "5+", "5 or more songs in common."),
        (401, "25+", "25 or more songs in common."),
        (402, "50+", "50 or more songs in common."),
        (403, "100+", "100 or more songs in common."),
    ]),
]


def lista():
    return [{
        "setting_name": nome,
        "title": titulo,
        "description": desc,
        "has_threshold": False,
        "values": [{
            "value": valor, "title": t, "long_title": t, "description": d, "threshold": -1,
        } for valor, t, d in valores],
    } for nome, titulo, desc, valores in _OPCOES]


def descrever(params):
    """Traduz os numeros enviados em somp/create_session/ para o log."""
    return {nome: next((t for v, t, _ in valores if v == params.get(nome)), params.get(nome))
            for nome, _, _, valores in _OPCOES if nome in params}
