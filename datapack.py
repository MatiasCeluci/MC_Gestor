"""Genera un datapack de Minecraft (Java 26.x) con los lugares guardados en MC Gestor.

En el juego, cualquier jugador (sin trucos ni ser operador) escribe:
    /trigger coordenadas            -> lista de lugares, cada uno se puede clickear
y al hacer clic en un lugar se ven sus coordenadas, con la equivalencia Overworld/Nether.

Estructura generada dentro de <mundo>/datapacks/mc_gestor/:
    pack.mcmeta
    data/minecraft/tags/function/load.json, tick.json
    data/mc_gestor/function/load.mcfunction, tick.mcfunction, mostrar.mcfunction,
                            menu.mcfunction, lugar/<n>.mcfunction
"""

import json
import shutil
from pathlib import Path

CARPETA = "mc_gestor"
OBJETIVO = "coordenadas"
BASE_LUGAR = 100          # /trigger coordenadas set 100+n  -> muestra el lugar n
COLOR_DIM = {"Overworld": "green", "Nether": "red", "End": "light_purple"}
# Formatos de data pack: 26.1 empieza alrededor de 101; dejamos margen hacia adelante.
MIN_FORMATO, MAX_FORMATO = 101, 199


def _s(texto):
    """Cadena válida para SNBT dentro de un comando (comillas y barras escapadas)."""
    return json.dumps(str(texto), ensure_ascii=False)


def _componente(texto, color=None, negrita=False, clic=None, copiar=None, ayuda=None):
    partes = [f"text:{_s(texto)}"]
    if color:
        partes.append(f"color:{_s(color)}")
    if negrita:
        partes.append("bold:true")
    if clic:
        partes.append(f'click_event:{{action:"run_command",command:{_s(clic)}}}')
    if copiar:
        partes.append(f'click_event:{{action:"copy_to_clipboard",value:{_s(copiar)}}}')
    if ayuda:
        partes.append(f'hover_event:{{action:"show_text",value:{_s(ayuda)}}}')
    return "{" + ",".join(partes) + "}"


def _tellraw(*componentes):
    return "tellraw @s [" + ",".join(componentes) + "]"


def _equivalente(dim, x, z):
    if dim == "Nether":
        return f"Overworld: {x * 8} {z * 8}"
    if dim == "Overworld":
        return f"Nether: {x // 8} {z // 8}"
    return ""


def generar(mundo_dir, lugares, nombre_mundo=""):
    """Escribe el datapack en <mundo_dir>/datapacks/mc_gestor. Devuelve la ruta.

    lugares: lista de dicts con nombre, x, y, z, dimension, categoria (en el orden a mostrar).
    """
    mundo_dir = Path(mundo_dir)
    destino = mundo_dir / "datapacks" / CARPETA
    if destino.exists():
        shutil.rmtree(destino)            # se regenera completo: así no quedan lugares borrados
    fn = destino / "data" / CARPETA / "function"
    (fn / "lugar").mkdir(parents=True)
    tags = destino / "data" / "minecraft" / "tags" / "function"
    tags.mkdir(parents=True)

    def escribir(ruta, lineas):
        ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    (destino / "pack.mcmeta").write_text(json.dumps({"pack": {
        "description": f"MC Gestor: coordenadas {nombre_mundo}".strip(),
        "min_format": [MIN_FORMATO, 0], "max_format": [MAX_FORMATO, 0]}},
        ensure_ascii=False, indent=2), encoding="utf-8")
    (tags / "load.json").write_text(json.dumps({"values": [f"{CARPETA}:load"]}), encoding="utf-8")
    (tags / "tick.json").write_text(json.dumps({"values": [f"{CARPETA}:tick"]}), encoding="utf-8")

    escribir(fn / "load.mcfunction", [
        f"scoreboard objectives add {OBJETIVO} trigger",
    ])
    escribir(fn / "tick.mcfunction", [
        f"scoreboard players enable @a {OBJETIVO}",
        f"execute as @a[scores={{{OBJETIVO}=1..}}] run function {CARPETA}:mostrar",
    ])

    mostrar = [f"execute if score @s {OBJETIVO} matches 1..{BASE_LUGAR - 1} run function {CARPETA}:menu"]
    menu = [_tellraw(_componente("━━ Tus lugares", "gold", True),
                     _componente(f"  ({nombre_mundo})" if nombre_mundo else "", "gray"))]
    if not lugares:
        menu.append(_tellraw(_componente("Todavía no hay lugares guardados en MC Gestor.", "gray")))

    for n, l in enumerate(lugares):
        valor = BASE_LUGAR + n
        dim = l.get("dimension") or "Overworld"
        color = COLOR_DIM.get(dim, "white")
        x, y, z = int(l["x"]), int(l["y"]), int(l["z"])
        mostrar.append(f"execute if score @s {OBJETIVO} matches {valor} run function {CARPETA}:lugar/{n}")
        menu.append(_tellraw(
            _componente(" • ", "dark_gray"),
            _componente(l["nombre"], color, clic=f"/trigger {OBJETIVO} set {valor}",
                        ayuda=f"Ver coordenadas de {l['nombre']}"),
            _componente(f"  {dim}" + (f" · {l['categoria']}" if l.get("categoria") else ""), "gray"),
        ))
        xyz = f"{x} {y} {z}"
        lineas = [
            _tellraw(_componente(l["nombre"], color, True), _componente(f"  ({dim})", "gray")),
            _tellraw(_componente("  X Y Z: ", "gray"), _componente(xyz, "yellow", True),
                     _componente("   [copiar]", "aqua", copiar=xyz, ayuda="Copiar las coordenadas")),
        ]
        equiv = _equivalente(dim, x, z)
        if equiv:
            lineas.append(_tellraw(_componente(f"  {equiv}", "gray")))
        lineas.append(_tellraw(_componente("  « volver a la lista", "dark_aqua",
                                           clic=f"/trigger {OBJETIVO}", ayuda="Ver todos los lugares")))
        escribir(fn / "lugar" / f"{n}.mcfunction", lineas)

    menu.append(_tellraw(_componente("Hacé clic en un lugar para ver sus coordenadas.", "dark_gray")))
    mostrar.append(f"scoreboard players set @s {OBJETIVO} 0")
    escribir(fn / "mostrar.mcfunction", mostrar)
    escribir(fn / "menu.mcfunction", menu)
    return destino


def carpeta_saves():
    """Carpeta de mundos del launcher oficial en Windows (puede no existir)."""
    import os
    appdata = os.environ.get("APPDATA")
    return Path(appdata) / ".minecraft" / "saves" if appdata else Path.home() / ".minecraft" / "saves"


def es_mundo(carpeta):
    return (Path(carpeta) / "level.dat").exists()
