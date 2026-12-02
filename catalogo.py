"""Catálogo de materiales de Minecraft (Java) — nombres en español e inglés.

Cada entrada: (id, nombre_es, nombre_en, alias)
- id: nombre interno de Minecraft (sirve para buscar la textura).
- alias: otras formas de escribirlo (sin tildes, otros idiomas comunes).
"""

CATALOGO = [
    # ── Redstone ─────────────────────────────────────────────
    ("redstone", "Polvo de redstone", "Redstone Dust", ["redstone", "polvo redstone"]),
    ("redstone_torch", "Antorcha de redstone", "Redstone Torch", ["antorcha redstone"]),
    ("repeater", "Repetidor", "Repeater", ["repetidor de redstone"]),
    ("comparator", "Comparador", "Comparator", []),
    ("observer", "Observador", "Observer", []),
    ("piston", "Pistón", "Piston", ["piston"]),
    ("sticky_piston", "Pistón pegajoso", "Sticky Piston", ["pegajoso"]),
    ("lever", "Palanca", "Lever", []),
    ("stone_button", "Botón de piedra", "Stone Button", ["boton", "button"]),
    ("stone_pressure_plate", "Placa de presión de piedra", "Stone Pressure Plate",
     ["placa de presion", "pressure plate", "placa de presión"]),
    ("hopper", "Tolva", "Hopper", []),
    ("dropper", "Expulsador", "Dropper", []),
    ("dispenser", "Dispensador", "Dispenser", []),
    ("oak_trapdoor", "Trampilla de roble", "Oak Trapdoor", ["trampilla", "trapdoor"]),
    ("iron_trapdoor", "Trampilla de hierro", "Iron Trapdoor", []),
    ("oak_door", "Puerta de roble", "Oak Door", ["puerta", "door"]),
    ("iron_door", "Puerta de hierro", "Iron Door", []),
    ("note_block", "Bloque de nota", "Note Block", ["noteblock"]),
    ("target", "Diana", "Target", []),
    ("daylight_detector", "Sensor de luz solar", "Daylight Detector", ["sensor de luz"]),
    ("tnt", "TNT", "TNT", []),
    ("slime_block", "Bloque de slime", "Slime Block", ["slime"]),
    ("slime_ball", "Bola de slime", "Slimeball", ["bola de slime"]),
    ("honey_block", "Bloque de miel", "Honey Block", ["miel"]),
    ("glowstone", "Piedra luminosa", "Glowstone", ["glowstone"]),
    ("glowstone_dust", "Polvo de piedra luminosa", "Glowstone Dust", []),
    ("redstone_lamp", "Lámpara de redstone", "Redstone Lamp", ["lampara", "lampara redstone"]),
    ("sea_lantern", "Linterna marina", "Sea Lantern", []),
    ("rail", "Raíl", "Rail", ["rieles", "riel"]),
    ("powered_rail", "Raíl propulsor", "Powered Rail", ["raíl impulsado", "rail propulsor"]),
    ("detector_rail", "Raíl detector", "Detector Rail", []),
    ("minecart", "Vagoneta", "Minecart", ["carrito"]),

    # ── Construcción y utilidades ────────────────────────────
    ("torch", "Antorcha", "Torch", ["antorcha"]),
    ("lantern", "Linterna", "Lantern", []),
    ("ladder", "Escalera", "Ladder", []),
    ("chest", "Cofre", "Chest", ["cofre"]),
    ("barrel", "Barril", "Barrel", []),
    ("furnace", "Horno", "Furnace", []),
    ("crafting_table", "Mesa de trabajo", "Crafting Table", ["mesa", "workbench"]),
    ("anvil", "Yunque", "Anvil", []),
    ("ender_chest", "Cofre del End", "Ender Chest", []),
    ("shulker_box", "Caja de shulker", "Shulker Box", ["shulker"]),
    ("enchanting_table", "Mesa de encantamientos", "Enchanting Table", ["mesa de encantamiento"]),
    ("beacon", "Baliza", "Beacon", ["faro"]),
    ("end_rod", "Varilla del End", "End Rod", []),
    ("cobblestone", "Piedra redondeada", "Cobblestone", ["cobble", "adoquin", "adoquín"]),
    ("stone", "Piedra", "Stone", []),
    ("stone_bricks", "Ladrillos de piedra", "Stone Bricks", []),
    ("deepslate", "Pizarra profunda", "Deepslate", []),
    ("oak_planks", "Tablas de roble", "Oak Planks", ["tablas", "planks"]),
    ("oak_log", "Tronco de roble", "Oak Log", ["tronco", "log"]),
    ("oak_slab", "Losa de roble", "Oak Slab", ["losa"]),
    ("oak_stairs", "Escaleras de roble", "Oak Stairs", ["escalera de roble"]),
    ("oak_fence", "Valla de roble", "Oak Fence", ["valla"]),
    ("glass", "Vidrio", "Glass", ["vidrio"]),
    ("sand", "Arena", "Sand", ["arena"]),
    ("gravel", "Grava", "Gravel", ["grava"]),
    ("obsidian", "Obsidiana", "Obsidian", []),
    ("bricks", "Ladrillos", "Bricks", ["ladrillo"]),
    ("white_wool", "Lana blanca", "White Wool", ["lana"]),
    ("white_concrete", "Hormigón blanco", "White Concrete", ["hormigon", "hormigón"]),
    ("bookshelf", "Estantería", "Bookshelf", ["estanteria"]),
    ("bamboo", "Bambú", "Bamboo", ["bambu"]),
    ("netherrack", "Netherrack", "Netherrack", []),
    ("soul_sand", "Arena de almas", "Soul Sand", ["almas"]),
    ("blackstone", "Piedra negra", "Blackstone", []),
    ("end_stone", "Piedra del End", "End Stone", ["end stone"]),

    # ── Recursos y materiales ────────────────────────────────
    ("stick", "Palo", "Stick", ["palos"]),
    ("coal", "Carbón", "Coal", ["carbon", "carbón"]),
    ("charcoal", "Carbón vegetal", "Charcoal", []),
    ("iron_ingot", "Lingote de hierro", "Iron Ingot", ["hierro", "iron"]),
    ("gold_ingot", "Lingote de oro", "Gold Ingot", ["oro", "gold"]),
    ("copper_ingot", "Lingote de cobre", "Copper Ingot", ["cobre", "copper"]),
    ("netherite_ingot", "Lingote de netherita", "Netherite Ingot", ["netherita"]),
    ("diamond", "Diamante", "Diamond", ["diamantes"]),
    ("emerald", "Esmeralda", "Emerald", ["esmeraldas"]),
    ("lapis_lazuli", "Lapis lázuli", "Lapis Lazuli", ["lapis", "lapiz"]),
    ("quartz", "Cuarzo del Nether", "Nether Quartz", ["cuarzo", "quartz"]),
    ("amethyst_shard", "Fragmento de amatista", "Amethyst Shard", ["amatista"]),
    ("raw_iron", "Hierro en bruto", "Raw Iron", []),
    ("raw_gold", "Oro en bruto", "Raw Gold", []),
    ("raw_copper", "Cobre en bruto", "Raw Copper", []),
    ("gunpowder", "Pólvora", "Gunpowder", ["polvora", "pólvora"]),
    ("ender_pearl", "Perla del End", "Ender Pearl", ["perla"]),
    ("ender_eye", "Ojo de Ender", "Eye of Ender", ["ojo de ender"]),
    ("blaze_rod", "Vara de blaze", "Blaze Rod", ["vara"]),
    ("blaze_powder", "Polvo de blaze", "Blaze Powder", []),
    ("nether_star", "Estrella del Nether", "Nether Star", ["estrella"]),
    ("ghast_tear", "Lágrima de ghast", "Ghast Tear", ["lagrima", "lágrima"]),
    ("magma_cream", "Crema de magma", "Magma Cream", []),
    ("string", "Hilo", "String", ["hilo"]),
    ("bone", "Hueso", "Bone", ["hueso"]),
    ("bone_meal", "Harina de hueso", "Bone Meal", []),
    ("leather", "Cuero", "Leather", ["cuero"]),
    ("sugar_cane", "Caña de azúcar", "Sugar Cane", ["cana", "caña"]),
    ("sugar", "Azúcar", "Sugar", ["azucar", "azúcar"]),
    ("paper", "Papel", "Paper", ["papel"]),
    ("book", "Libro", "Book", ["libro"]),
    ("clay_ball", "Bola de arcilla", "Clay Ball", ["arcilla"]),
    ("honeycomb", "Panal de abeja", "Honeycomb", ["panal"]),
    ("hay_block", "Bala de heno", "Hay Bale", ["heno"]),
    ("prismarine_shard", "Fragmento de prismarina", "Prismarine Shard", ["prismarina"]),
    ("flint_and_steel", "Pedernal y acero", "Flint and Steel", ["encendedor", "pedernal"]),
    ("compass", "Brújula", "Compass", ["brujula"]),
    ("clock", "Reloj", "Clock", ["reloj"]),
    ("bucket", "Cubo", "Bucket", ["balde"]),
    ("water_bucket", "Cubo de agua", "Water Bucket", ["agua"]),
    ("cake", "Pastel", "Cake", ["torta"]),
]


def _norm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s.lower().strip())
    return "".join(c for c in s if not unicodedata.combining(c))


_INDICE = None


def buscar(texto, limite=12):
    """Devuelve entradas del catálogo que coinciden con el texto (ES o EN, con o sin tildes)."""
    global _INDICE
    if _INDICE is None:
        _INDICE = [(_norm(f"{es} {en} {id_} {' '.join(al)}"), e)
                   for e in CATALOGO for (id_, es, en, al) in [e]]
    q = _norm(texto)
    if not q:
        return []
    exactos, empiezan, contienen = [], [], []
    for (haystack, e) in _INDICE:
        id_, es, en, al = e
        claves = [_norm(es), _norm(en), _norm(id_.replace("_", " "))] + [_norm(a) for a in al]
        if q in claves:
            exactos.append(e)
        elif any(c.startswith(q) for c in claves):
            empiezan.append(e)
        elif q in haystack:
            contienen.append(e)
    return (exactos + empiezan + contienen)[:limite]


def resolver(texto):
    """Si el texto corresponde a un solo material conocido, devuelve su entrada; si no, None."""
    q = _norm(texto)
    if not q:
        return None
    for e in CATALOGO:
        id_, es, en, al = e
        if q in {_norm(es), _norm(en), _norm(id_.replace("_", " "))} | {_norm(a) for a in al}:
            return e
    coincidencias = buscar(texto, limite=2)
    return coincidencias[0] if len(coincidencias) == 1 else None


def entrada(id_):
    """Entrada del catálogo por su id de Minecraft (o None)."""
    for e in CATALOGO:
        if e[0] == id_:
            return e
    return None


# Texturas cuyo nombre de archivo no coincide con el id del material.
_TEXTURA_ALT = {
    "barrel": "block/barrel_side",
    "furnace": "block/furnace_front",
    "crafting_table": "block/crafting_table_front",
    "daylight_detector": "block/daylight_detector_side",
    "dispenser": "block/dispenser_front",
    "dropper": "block/dropper_front",
    "enchanting_table": "block/enchanting_table_side",
    "hay_block": "block/hay_block_side",
    "honey_block": "block/honey_block_side",
    "observer": "block/observer_front",
    "piston": "block/piston_side",
    "sticky_piston": "block/piston_top_sticky",
    "target": "block/target_side",
    "tnt": "block/tnt_side",
    "clock": "item/clock_00",
    "compass": "item/compass_00",
}
# Materiales que no tienen textura pública utilizable (se muestran sin imagen).
_SIN_TEXTURA = {"chest", "ender_chest", "stone_button", "stone_pressure_plate",
                "oak_stairs", "oak_slab", "oak_fence"}


def rutas_textura(id_):
    """Rutas (dentro de textures/) donde buscar la imagen del material, en orden."""
    if id_ in _SIN_TEXTURA:
        return []
    if id_ in _TEXTURA_ALT:
        return [_TEXTURA_ALT[id_]]
    return [f"item/{id_}", f"block/{id_}"]
