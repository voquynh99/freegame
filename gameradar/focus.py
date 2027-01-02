"""Focused Steam/Epic alerts: a strict sale floor and transparent hot/AAA criteria."""
from dataclasses import replace
import re
from .core import apply_v3_defaults, normalize, store_key

# Editorial seed list, not an official AAA classification. Exact App IDs or
# exact normalized titles work even when review data are unavailable.
AAA = {
    1593500: "God of War", 2322010: "God of War Ragnarök",
    2358720: "Black Myth: Wukong", 1245620: "ELDEN RING",
    292030: "The Witcher 3: Wild Hunt", 1091500: "Cyberpunk 2077",
    1174180: "Red Dead Redemption 2", 1716740: "Starfield",
    2050650: "Resident Evil 4", 1196590: "Resident Evil Village",
    883710: "Resident Evil 2", 952060: "Resident Evil 3",
    418370: "Resident Evil 7 Biohazard", 1817070: "Marvel's Spider-Man Remastered",
    1817190: "Marvel's Spider-Man: Miles Morales", 2651280: "Marvel's Spider-Man 2",
    1888930: "The Last of Us Part I", 2531310: "The Last of Us Part II Remastered",
    1151640: "Horizon Zero Dawn Complete Edition", 2420110: "Horizon Forbidden West Complete Edition",
    990080: "Hogwarts Legacy", 1086940: "Baldur's Gate 3",
    814380: "Sekiro: Shadows Die Twice", 374320: "DARK SOULS III",
    570940: "DARK SOULS REMASTERED", 1446780: "MONSTER HUNTER RISE",
    582010: "MONSTER HUNTER: WORLD", 2246340: "Monster Hunter Wilds",
    1687950: "Persona 5 Royal", 2161700: "Persona 3 Reload",
    601150: "Devil May Cry 5", 367500: "Dragon's Dogma: Dark Arisen",
    2054970: "Dragon's Dogma 2", 2009100: "Immortals of Aveum",
    1774580: "STAR WARS Jedi: Survivor", 1172380: "STAR WARS Jedi: Fallen Order",
    1238810: "Battlefield V", 1238840: "Battlefield 1", 1517290: "Battlefield 2042",
    1238860: "Battlefield 4", 1237970: "Titanfall 2",
    782330: "DOOM Eternal", 379720: "DOOM", 1030840: "Mafia: Definitive Edition",
    1030830: "Mafia II: Definitive Edition", 2668510: "Red Dead Redemption",
    1190460: "DEATH STRANDING", 1850570: "DEATH STRANDING DIRECTOR'S CUT",
    1659420: "UNCHARTED: Legacy of Thieves Collection", 1938090: "Call of Duty",
    750920: "Shadow of the Tomb Raider", 391220: "Rise of the Tomb Raider",
    203160: "Tomb Raider", 812140: "Assassin's Creed Odyssey",
    582160: "Assassin's Creed Origins", 2208920: "Assassin's Creed Valhalla",
    201870: "Assassin's Creed Revelations", 242050: "Assassin's Creed IV Black Flag",
    289650: "Assassin's Creed Unity", 368500: "Assassin's Creed Syndicate",
    13520: "Far Cry", 220240: "Far Cry 3", 298110: "Far Cry 4", 552520: "Far Cry 5",
    2369390: "Far Cry 6", 646910: "The Crew 2", 1551360: "Forza Horizon 5",
    1293830: "Forza Horizon 4", 1846380: "Need for Speed Unbound",
    1222680: "Need for Speed Heat", 244210: "Assetto Corsa",
    1250410: "Microsoft Flight Simulator", 2300320: "Farming Simulator 25",
    870780: "Control Ultimate Edition", 108710: "Alan Wake",
    1080110: "F1 2020", 2108330: "F1 23", 2509200: "F1 24",
    311210: "Call of Duty: Black Ops III", 209650: "Call of Duty: Advanced Warfare",
    15100: "Assassin's Creed", 220: "Half-Life 2", 546560: "Half-Life: Alyx",
    1235140: "Yakuza: Like a Dragon", 2072450: "Like a Dragon: Infinite Wealth",
    553850: "HELLDIVERS 2", 1282100: "REMNANT II", 617290: "Remnant: From the Ashes",
    1222730: "STAR WARS: Squadrons", 976730: "Halo: The Master Chief Collection",
    1240440: "Halo Infinite", 1811260: "EA SPORTS FIFA 23",
    2195250: "EA SPORTS FC 24", 2669320: "EA SPORTS FC 25",
    1599340: "Lost Ark", 489830: "The Elder Scrolls V: Skyrim Special Edition",
    377160: "Fallout 4", 22380: "Fallout: New Vegas", 1151340: "Fallout 76",
    1237950: "STAR WARS Battlefront II",
    286690: "Metro 2033 Redux", 287390: "Metro: Last Light Redux",
    412020: "Metro Exodus", 239140: "Dying Light", 534380: "Dying Light 2 Stay Human",
    414340: "Hellblade: Senua's Sacrifice", 2461850: "Senua's Saga: Hellblade II",
    477160: "Human: Fall Flat", 632360: "Risk of Rain 2",
    1966720: "Lethal Company", 1145360: "Hades", 1145350: "Hades II",
    105600: "Terraria", 413150: "Stardew Valley", 1172470: "Apex Legends",
    730: "Counter-Strike 2", 1259420: "Days Gone",
    1061910: "Metal: Hellsinger", 1049410: "Superliminal",
    1604030: "V Rising",
    927380: "Yakuza Kiwami 2",
    1222690: "Dragon Age: Inquisition", 1845910: "Dragon Age: The Veilguard",
    1328670: "Mass Effect Legendary Edition", 1238000: "Mass Effect: Andromeda",
    221100: "DayZ", 108600: "Project Zomboid", 892970: "Valheim",
    1623730: "Palworld", 284160: "BeamNG.drive", 1462040: "FINAL FANTASY VII REMAKE INTERGRADE",
    2909400: "FINAL FANTASY VII REBIRTH", 851850: "DRAGON BALL Z: KAKAROT",
    1790600: "DRAGON BALL: Sparking! ZERO", 1971870: "Mortal Kombat 1",
    976310: "Mortal Kombat 11", 1364780: "Street Fighter 6", 1778820: "TEKKEN 8",
    1771300: "Kingdom Come: Deliverance II", 379430: "Kingdom Come: Deliverance",
    367520: "Hollow Knight", 1030300: "Hollow Knight: Silksong",
    2215430: "Ghost of Tsushima DIRECTOR'S CUT", 1868140: "DAVE THE DIVER",
}
# Remove unverified/ambiguous IDs rather than risk labeling another title.
for _id in (1212480, 1598690, 1930, 1938090):
    AAA.pop(_id, None)
HOT_NAMES = ["Alan Wake 2", "Grand Theft Auto V", "Grand Theft Auto V Enhanced",
             "Grand Theft Auto V Legacy", "Fortnite", "Dead Island 2", "S.T.A.L.K.E.R. 2: Heart of Chornobyl",
             "The Last of Us Part I", "Control", "The Witcher 3: Wild Hunt – Complete Edition",
             "Cyberpunk 2077: Ultimate Edition", "Horizon Zero Dawn Remastered",
             "Horizon Forbidden West", "Marvel’s Spider-Man Remastered", "Red Dead Redemption 2",
             "Dying Light 2 Stay Human: Reloaded Edition", "DEATHLOOP",
             "Borderlands 2", "Borderlands 3", "Borderlands 4", "Tiny Tina's Wonderlands",
             "BioShock Remastered","BioShock 2 Remastered","BioShock Infinite","BioShock: The Collection",
             "HITMAN World of Assassination","Hitman 3","HITMAN 2","HITMAN",
             "Assassin's Creed Mirage","Assassin's Creed Shadows","Prince of Persia: The Lost Crown",
             "Avatar: Frontiers of Pandora","Watch Dogs","Watch Dogs 2","Watch Dogs: Legion",
             "Tom Clancy's The Division","Tom Clancy's The Division 2","Tom Clancy's Ghost Recon Wildlands",
             "Tom Clancy's Ghost Recon Breakpoint","Tom Clancy's Rainbow Six Siege",
             "Assassin's Creed III Remastered","Assassin's Creed Rogue Remastered",
             "Batman: Arkham Knight","Batman: Arkham City","Batman: Arkham Asylum","Gotham Knights",
             "Suicide Squad: Kill the Justice League","Hogwarts Legacy","The Callisto Protocol",
             "The Outer Worlds","The Outer Worlds 2","The Outer Worlds: Spacer's Choice Edition",
             "Dying Light: The Beast","Dead Island","Dead Island 2","Dead Island Riptide",
             "A Plague Tale: Innocence","A Plague Tale: Requiem","World War Z","World War Z: Aftermath",
             "SnowRunner","Expeditions: A MudRunner Game","MudRunner","Sifu","Kena: Bridge of Spirits",
             "Marvel's Guardians of the Galaxy","Marvel's Midnight Suns","Marvel's Avengers",
             "Dishonored","Dishonored 2","Dishonored: Death of the Outsider","Prey","RAGE 2",
             "Civilization VI","Sid Meier's Civilization VI","Sid Meier's Civilization VII",
             "XCOM 2","XCOM: Enemy Unknown","Frostpunk","Frostpunk 2",
             "Cities: Skylines","Cities: Skylines II","Jurassic World Evolution","Jurassic World Evolution 2",
             "Saints Row","Saints Row IV","Mafia III: Definitive Edition","Mafia: The Old Country",
             "Kingdom Come: Deliverance Royal Edition","Crysis Remastered","Crysis 2 Remastered","Crysis 3 Remastered",
             "The Lord of the Rings: Return to Moria","Subnautica","Subnautica: Below Zero",
             "No Man's Sky","Outer Wilds","Disco Elysium","INSIDE","LIMBO","Celeste","Cuphead",
             "It Takes Two","A Way Out","Split Fiction","Unravel Two","Overcooked! 2","Overcooked! All You Can Eat",
             "Darkest Dungeon","Darkest Dungeon II","Slay the Spire","Dead Cells","Blasphemous","Blasphemous 2",
             "Ghostrunner","Ghostrunner 2","PAYDAY 2","PAYDAY 3","Killing Floor 2",
             "The Surge","The Surge 2","Lords of the Fallen","Lies of P","Nioh","Nioh 2",
             "Final Fantasy XVI","FINAL FANTASY XV WINDOWS EDITION","NieR:Automata","NieR Replicant",
             "Control","Alan Wake Remastered","Returnal","Ratchet & Clank: Rift Apart",
             "Death Stranding 2: On the Beach","Demon's Souls","Sackboy: A Big Adventure",
             "Star Wars Outlaws","STAR WARS Battlefront II: Celebration Edition","Star Wars Jedi: Fallen Order",
             "LEGO Star Wars: The Skywalker Saga","LEGO Batman 3: Beyond Gotham","LEGO Marvel Super Heroes",
             "The Walking Dead: The Telltale Definitive Series","Life is Strange","Life is Strange: True Colors",
             "Detroit: Become Human","Heavy Rain","Beyond: Two Souls","The Quarry","Until Dawn",
             "Outlast","Outlast 2","The Outlast Trials","Amnesia: The Bunker","SOMA",
             "Little Nightmares","Little Nightmares II","Little Nightmares III","Alien: Isolation",
             "HITMAN World of Assassination Part One","Football Manager 2024","Football Manager 26"]

def apply_v4_defaults(cfg):
    old_ids = cfg.get("steam_aaa_appids", [])
    names=cfg.get("hot_titles",[])
    floor=cfg.get("min_discount",70)
    if not isinstance(old_ids,list) or not all(type(i) is int and i>0 for i in old_ids):
        raise ValueError("steam_aaa_appids phải là danh sách App ID.")
    if not isinstance(names,list) or not all(isinstance(n,str) for n in names):
        raise ValueError("hot_titles phải là danh sách tên game.")
    if type(floor) is not int or not 0<=floor<=100:
        raise ValueError("min_discount phải từ 0 đến 100.")
    base = apply_v3_defaults(cfg)
    return {**base,
            "focus_mode": True,
            "stores": ["Steam", "Epic Games Store"],
            # Deliberately supersede v2's automatic 50% migration.
            "min_discount": max(70, floor),
            "steam_aaa_appids": list(dict.fromkeys([*AAA, *old_ids])),
            "hot_titles": list(dict.fromkeys(names + list(AAA.values()) + HOT_NAMES)),
            "hot_min_reviews": cfg.get("hot_min_reviews", 5000),
            "hot_min_positive": cfg.get("hot_min_positive", 80),
            "steam_aaa_checks": cfg.get("steam_aaa_checks", 6),
            "steam_free_pages": cfg.get("steam_free_pages", 2),
            "steam_free_checks": cfg.get("steam_free_checks", 10),
            "epic_catalog_seconds":cfg.get("epic_catalog_seconds",480),
            "epic_catalog_page_limit":cfg.get("epic_catalog_page_limit",0),
            "epic_sale_scope":cfg.get("epic_sale_scope","hot")}

def validate_focus(cfg):
    for key, low, high in (("hot_min_reviews", 1000, 10000000),
                           ("hot_min_positive", 50, 100), ("steam_aaa_checks", 0, 20),
                           ("steam_free_pages", 0, 4), ("steam_free_checks", 0, 20),
                           ("epic_catalog_seconds",15,900),("epic_catalog_page_limit",0,500)):
        val = cfg[key]
        if type(val) is not int or not low <= val <= high:
            raise ValueError("Cấu hình không hợp lệ: " + key)
    if cfg["epic_sale_scope"] not in ("hot","all"):
        raise ValueError("epic_sale_scope phải là hot hoặc all.")
    if not isinstance(cfg["hot_titles"], list) or not all(isinstance(x,str) for x in cfg["hot_titles"]):
        raise ValueError("hot_titles phải là danh sách tên game.")

def epic_title_key(title):
    # Remove trademark glyphs before NFKC expands ™ to TM.
    # Match full-game editions conservatively; no fuzzy substring matching.
    key=normalize(str(title or "").replace("™","").replace("®","").replace("©",""))
    return re.sub(r" (?:standard|deluxe|digital deluxe|gold|ultimate|complete|definitive|premium|enhanced|game of the year|goty|anniversary|legendary|collector s) edition$","",key).strip()

def curated(offer, cfg):
    if store_key(offer.store)=="epic":
        return epic_title_key(offer.title) in {epic_title_key(t) for t in cfg.get("hot_titles",[])}
    return ((store_key(offer.store) == "steam" and offer.appid in cfg.get("steam_aaa_appids", []))
            or normalize(offer.title) in {normalize(t) for t in cfg.get("hot_titles", [])})

def is_hot(offer, cfg):
    return curated(offer, cfg) or (store_key(offer.store) == "steam"
            and (offer.review_count or 0) >= cfg.get("hot_min_reviews", 5000)
            and (offer.review_percent or 0) >= cfg.get("hot_min_positive", 80))

def eligible_sale(offer,cfg):
    return (bool(cfg.get("notify_sales")) and offer.kind == "sale"
            and store_key(offer.store) in {"steam","epic"}
            and offer.price is not None and offer.price > 0
            and offer.regular is not None and offer.regular > offer.price
            and max(70, cfg["min_discount"]) <= offer.discount <= 99
            and (is_hot(offer,cfg) or (store_key(offer.store)=="epic" and cfg.get("epic_sale_scope")=="all"))
            and not offer.expires)

def rotate_aaa(cfg, state):
    ids = cfg["steam_aaa_appids"]
    count = min(cfg["steam_aaa_checks"], len(ids))
    if not count:
        return []
    cursor = state.data.get("aaa_cursor",0)
    if type(cursor) is not int:
        cursor = 0
    cursor %= len(ids)
    state.data["aaa_cursor"] = (cursor + count) % len(ids)
    return [ids[(cursor+i) % len(ids)] for i in range(count)]


def apply_v6_defaults(cfg):
    """Two stores, two alert types, one game per message. Old config cannot
    accidentally enable the removed cross-store matching or batch alerts."""
    base = apply_v4_defaults(cfg)
    for key in ("price_compare", "compare_lookup_limit", "compare_seconds"):
        base.pop(key, None)
    base.update(simple_mode=True, epic_sale_scope="hot",
                notify_free=True, notify_sales=True, notify_weekend=False,
                notify_history_low=False, smart_deals=False, steamdb_links=False,
                daily_top_enabled=False, sale_batch_size=1)
    return base
