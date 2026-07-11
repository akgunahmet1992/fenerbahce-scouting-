"""FM26 attribute adları, kısaltmaları ve DB kolon isimleri arası eşleme.

FM'in editor/advanced-search export'u, kullanıcının o an açık olan "view"e göre
kolon başlıklarını tam isim (Corners) ya da kısaltma (Cor) olarak verebilir.
Bu modül her iki formu da normalize edilmiş DB kolon adına çevirir.
"""
from __future__ import annotations

TECHNICAL = [
    "corners", "crossing", "dribbling", "finishing", "first_touch",
    "free_kick_taking", "heading", "long_shots", "long_throws", "marking",
    "passing", "penalty_taking", "tackling", "technique",
]

MENTAL = [
    "aggression", "anticipation", "bravery", "composure", "concentration",
    "decisions", "determination", "flair", "leadership", "off_the_ball",
    "positioning", "teamwork", "vision", "work_rate",
]

PHYSICAL = [
    "acceleration", "agility", "balance", "jumping_reach",
    "natural_fitness", "pace", "stamina", "strength",
]

GOALKEEPING = [
    "aerial_reach", "command_of_area", "communication", "eccentricity",
    "handling", "kicking", "one_on_ones", "reflexes", "rushing_out",
    "punching_tendency", "throwing",
]

ATTRIBUTE_COLUMNS = TECHNICAL + MENTAL + PHYSICAL + GOALKEEPING

# Export başlığı (küçük harfe çevrilip boşluk/nokta silindikten sonra) -> DB kolonu.
# Hem tam isim hem de FM'in yaygın kısaltmaları burada.
HEADER_ALIASES: dict[str, str] = {
    # Kimlik / meta
    "uid": "fm_uid", "name": "name", "nat": "nationality", "nationality": "nationality",
    "2ndnat": "second_nationality", "secondnationality": "second_nationality",
    "dob": "dob", "dateofbirth": "dob", "age": "age", "club": "club",
    "position": "positions", "pos": "positions", "preferredfoot": "preferred_foot",
    "foot": "preferred_foot", "personality": "personality",
    "mediahandling": "media_handling", "ca": "current_ability",
    "pa": "potential_ability", "wage": "wage_eur", "value": "transfer_value_eur",
    "transfervalue": "transfer_value_eur", "expires": "contract_expiry",
    "contractexpires": "contract_expiry",

    # Teknik (tam isim + kısaltma)
    "corners": "corners", "cor": "corners",
    "crossing": "crossing", "cro": "crossing",
    "dribbling": "dribbling", "dri": "dribbling",
    "finishing": "finishing", "fin": "finishing",
    "firsttouch": "first_touch", "fir": "first_touch",
    "freekicktaking": "free_kick_taking", "fre": "free_kick_taking",
    "heading": "heading", "hea": "heading",
    "longshots": "long_shots", "lon": "long_shots",
    "longthrows": "long_throws", "lth": "long_throws", "lthr": "long_throws",
    "marking": "marking", "mar": "marking",
    "passing": "passing", "pas": "passing",
    "penaltytaking": "penalty_taking", "pen": "penalty_taking",
    "tackling": "tackling", "tck": "tackling",
    "technique": "technique", "tec": "technique",

    # Zihinsel
    "aggression": "aggression", "agg": "aggression",
    "anticipation": "anticipation", "ant": "anticipation",
    "bravery": "bravery", "bra": "bravery",
    "composure": "composure", "cmp": "composure",
    "concentration": "concentration", "cnt": "concentration",
    "decisions": "decisions", "dec": "decisions",
    "determination": "determination", "det": "determination",
    "flair": "flair", "fla": "flair",
    "leadership": "leadership", "ldr": "leadership",
    "offtheball": "off_the_ball", "otb": "off_the_ball",
    "positioning": "positioning",
    "teamwork": "teamwork", "tea": "teamwork",
    "vision": "vision", "vis": "vision",
    "workrate": "work_rate", "wor": "work_rate",

    # Fiziksel
    "acceleration": "acceleration", "acc": "acceleration",
    "agility": "agility", "agi": "agility",
    "balance": "balance", "bal": "balance",
    "jumpingreach": "jumping_reach", "jum": "jumping_reach",
    "naturalfitness": "natural_fitness", "natfit": "natural_fitness",
    "pace": "pace", "pac": "pace",
    "stamina": "stamina", "sta": "stamina",
    "strength": "strength", "str": "strength",

    # Kaleci
    "aerialreach": "aerial_reach", "aer": "aerial_reach",
    "commandofarea": "command_of_area", "cmd": "command_of_area",
    "communication": "communication", "com": "communication",
    "eccentricity": "eccentricity", "ecc": "eccentricity",
    "handling": "handling", "han": "handling",
    "kicking": "kicking", "kic": "kicking",
    "oneonones": "one_on_ones", "1v1": "one_on_ones",
    "reflexes": "reflexes", "ref": "reflexes",
    "tendencytorushout": "rushing_out", "tro": "rushing_out",
    "tendencytopunch": "punching_tendency", "pun": "punching_tendency",
    "throwing": "throwing", "thr": "throwing",
}


def normalize_header(raw: str) -> str | None:
    """'Long Throws', 'L Th', 'l_throws' gibi varyasyonları tek forma indirger."""
    key = "".join(ch for ch in raw.lower() if ch.isalnum())
    return HEADER_ALIASES.get(key)
