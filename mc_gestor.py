#!/usr/bin/env python3
"""
MC Gestor — Coordenadas y proyectos para tus mundos de Minecraft.

Requisitos: Python 3.8+ (Tkinter y SQLite vienen incluidos en Windows/macOS).
Ejecutar:   python mc_gestor.py
Datos:      se guardan en  ~/.mc_gestor/datos.db
"""
import json
import math
import re
import sqlite3
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import catalogo
import datapack
import queue
import threading
import urllib.request
import shutil
import subprocess
import tempfile

APP_DIR = Path.home() / ".mc_gestor"
APP_VERSION = "1.2.7"                       # subir junto con el tag de la release (v1.1.0, v1.2.0...)
REPO_ACTUALIZACIONES = "MatiasCeluci/MC_Gestor"

# ── Ruta Nether: geometría de la guía ──────────────────────────────────────
DIRECCIONES = {(1, 0): "Este (+X)", (-1, 0): "Oeste (−X)", (0, 1): "Sur (+Z)",
               (0, -1): "Norte (−Z)", (1, 1): "Sureste (diagonal)",
               (1, -1): "Noreste (diagonal)", (-1, 1): "Suroeste (diagonal)",
               (-1, -1): "Noroeste (diagonal)"}


def ruta_recta(a, b):
    """Línea de bloques entre a y b (Bresenham). Devuelve la lista de puntos (x, z)."""
    x0, z0 = a
    x1, z1 = b
    dx, dz = abs(x1 - x0), -abs(z1 - z0)
    sx = 1 if x0 < x1 else -1
    sz = 1 if z0 < z1 else -1
    err = dx + dz
    pts = [(x0, z0)]
    while (x0, z0) != (x1, z1):
        e2 = 2 * err
        if e2 >= dz:
            err += dz
            x0 += sx
        if e2 <= dx:
            err += dx
            z0 += sz
        pts.append((x0, z0))
    return pts


def ruta_diagonal(a, b):
    """Primero en diagonal hasta quedar alineado con B, y después recto."""
    (x, z), (bx, bz) = a, b
    sx = (bx > x) - (bx < x)
    sz = (bz > z) - (bz < z)
    d = min(abs(bx - x), abs(bz - z))
    pts = [(x, z)]
    for _ in range(d):
        x += sx
        z += sz
        pts.append((x, z))
    while x != bx:
        x += sx
        pts.append((x, z))
    while z != bz:
        z += sz
        pts.append((x, z))
    return pts


def instrucciones(pts):
    """Agrupa pasos iguales: [(direccion, cantidad, (x, z) al terminar)]."""
    pasos = []
    for p, q in zip(pts, pts[1:]):
        paso = (q[0] - p[0], q[1] - p[1])
        if pasos and pasos[-1][0] == paso:
            pasos[-1][1] += 1
            pasos[-1][2] = q
        else:
            pasos.append([paso, 1, q])
    return [(DIRECCIONES[s], n, f) for s, n, f in pasos]


# ── Actualizaciones ────────────────────────────────────────────────────────
def version_tupla(texto):
    return tuple(int(n) for n in re.findall(r"\d+", texto)[:3]) or (0,)


def consultar_actualizacion():
    """Devuelve (tag, url_instalador o None) de la última release publicada en GitHub."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO_ACTUALIZACIONES}/releases/latest",
        headers={"User-Agent": "MC-Gestor", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        datos = json.load(r)
    url = next((a["browser_download_url"] for a in datos.get("assets", [])
                if a.get("name") == "MC_Gestor_Setup.exe"), None)
    return datos.get("tag_name", "0"), url


DB_PATH = APP_DIR / "datos.db"

DIMENSIONES = ["Overworld", "Nether", "End"]
CATEGORIAS = ["Base", "Granja", "Portal", "Aldea", "Bioma", "Estructura",
              "Mina", "Spawner", "Tesoro", "Otro"]
ESTADOS = ["Idea", "Planificado", "En progreso", "Pausado", "Terminado"]
PRIORIDADES = ["Alta", "Media", "Baja"]

DIM_MC = {"overworld": "Overworld", "the_nether": "Nether", "the_end": "End"}
DIM_CMD = {v: k for k, v in DIM_MC.items()}

SCHEMA = """
CREATE TABLE IF NOT EXISTS mundos(
  id INTEGER PRIMARY KEY, nombre TEXT NOT NULL,
  semilla TEXT DEFAULT '', version TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS coordenadas(
  id INTEGER PRIMARY KEY,
  mundo_id INTEGER NOT NULL REFERENCES mundos(id) ON DELETE CASCADE,
  nombre TEXT NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
  dimension TEXT NOT NULL DEFAULT 'Overworld', categoria TEXT DEFAULT 'Otro',
  notas TEXT DEFAULT '', creado TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS proyectos(
  id INTEGER PRIMARY KEY,
  mundo_id INTEGER NOT NULL REFERENCES mundos(id) ON DELETE CASCADE,
  nombre TEXT NOT NULL, estado TEXT DEFAULT 'Idea', prioridad TEXT DEFAULT 'Media',
  descripcion TEXT DEFAULT '',
  coord_id INTEGER REFERENCES coordenadas(id) ON DELETE SET NULL,
  creado TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS tareas(
  id INTEGER PRIMARY KEY,
  proyecto_id INTEGER NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
  texto TEXT NOT NULL, hecha INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS materiales(
  id INTEGER PRIMARY KEY,
  proyecto_id INTEGER NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
  item TEXT NOT NULL, necesario INTEGER DEFAULT 0, conseguido INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS ajustes(clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS listas(
  id INTEGER PRIMARY KEY,
  mundo_id INTEGER NOT NULL REFERENCES mundos(id) ON DELETE CASCADE,
  nombre TEXT NOT NULL, creado TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS lista_items(
  id INTEGER PRIMARY KEY,
  lista_id INTEGER NOT NULL REFERENCES listas(id) ON DELETE CASCADE,
  texto TEXT NOT NULL, clave TEXT DEFAULT '',
  necesario INTEGER DEFAULT 0, hecha INTEGER DEFAULT 0);
"""


# ════════════════════════════════════════════════════════════════════
#  Lógica pura (sin interfaz)
# ════════════════════════════════════════════════════════════════════
def fmt_stacks(n):
    """1800 -> '1 shulker + 1 st + 8'"""
    n = int(n)
    partes = []
    sh, n = divmod(n, 1728)
    st, r = divmod(n, 64)
    if sh:
        partes.append(f"{sh} shulker")
    if st:
        partes.append(f"{st} st")
    if r or not partes:
        partes.append(str(r))
    return " + ".join(partes)


def parse_cantidad(texto):
    """'200', '3st', '1sh+5st+10' -> número de ítems."""
    s = texto.lower().replace(" ", "")
    if not s:
        raise ValueError("vacío")
    total = 0
    for parte in s.split("+"):
        m = re.fullmatch(r"(\d+)(shulkers?|sh|stacks?|st|s)?", parte)
        if not m:
            raise ValueError(parte)
        unidad = m.group(2) or ""
        if unidad.startswith("sh"):
            mult = 1728
        elif unidad.startswith("st") or unidad == "s":
            mult = 64
        else:
            mult = 1
        total += int(m.group(1)) * mult
    return total


RE_F3C = re.compile(
    r"in minecraft:(\w+) run tp @s (-?[\d.]+) (-?[\d.]+) (-?[\d.]+)")


def parsear_f3c(texto):
    """Lee lo que copia F3+C en Java. Devuelve (dimensión|None, x, y, z) o None."""
    m = RE_F3C.search(texto)
    if m:
        x, y, z = (math.floor(float(g)) for g in m.group(2, 3, 4))
        return DIM_MC.get(m.group(1), "Overworld"), x, y, z
    nums = re.findall(r"-?\d+(?:[.,]\d+)?", texto)
    if len(nums) >= 3:
        x, y, z = (math.floor(float(n.replace(",", "."))) for n in nums[:3])
        return None, x, y, z
    return None


def a_nether(x, z):
    return math.floor(x / 8), math.floor(z / 8)


def a_overworld(x, z):
    return x * 8, z * 8


def direccion(dx, dz):
    """Rumbo cardinal en Minecraft (-Z = norte, +X = este)."""
    if dx == 0 and dz == 0:
        return "aquí mismo"
    ang = math.degrees(math.atan2(dx, -dz)) % 360
    nombres = ["Norte", "Noreste", "Este", "Sureste",
               "Sur", "Suroeste", "Oeste", "Noroeste"]
    return nombres[int((ang + 22.5) // 45) % 8]


def yaw_hacia(dx, dz):
    """Ángulo 'Facing' que muestra F3 para mirar hacia el destino."""
    return math.degrees(math.atan2(-dx, dz))


# --- Slime chunks (Java Edition) ---------------------------------------
def _i32(v):
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v & 0x80000000 else v


def _i64(v):
    v &= (1 << 64) - 1
    return v - (1 << 64) if v >> 63 else v


def semilla_a_int(texto):
    texto = (texto or "").strip()
    if not texto:
        return None
    try:
        return _i64(int(texto))
    except ValueError:  # semilla de texto -> String.hashCode() de Java
        h = 0
        for ch in texto:
            h = _i32(31 * h + ord(ch))
        return h


def es_slime_chunk(seed, cx, cz):
    s = (seed
         + _i32(cx * cx * 0x4C1906) + _i32(cx * 0x5AC0DB)
         + _i32(cz * cz) * 0x4307A7 + _i32(cz * 0x5F24F))
    s = _i64(_i64(s) ^ 0x3AD8025F)
    mask = (1 << 48) - 1
    s = (s ^ 0x5DEECE66D) & mask
    while True:  # java.util.Random.nextInt(10)
        s = (s * 0x5DEECE66D + 0xB) & mask
        bits = s >> 17
        val = bits % 10
        if _i32(bits - val + 9) >= 0:
            return val == 0


# ════════════════════════════════════════════════════════════════════
#  Base de datos
# ════════════════════════════════════════════════════════════════════
class DB:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(SCHEMA)
        cols = [r["name"] for r in self.q("PRAGMA table_info(coordenadas)")]
        if "orden" not in cols:
            self.con.execute("ALTER TABLE coordenadas ADD COLUMN orden INTEGER DEFAULT 0")
            self.con.execute("UPDATE coordenadas SET orden = id")
        self.con.execute(
            "CREATE TRIGGER IF NOT EXISTS coord_orden AFTER INSERT ON coordenadas "
            "WHEN NEW.orden = 0 BEGIN UPDATE coordenadas SET orden = "
            "(SELECT COALESCE(MAX(orden),0)+1 FROM coordenadas WHERE mundo_id = NEW.mundo_id) "
            "WHERE id = NEW.id; END")
        self.con.commit()
        if not self.q("SELECT 1 FROM mundos"):
            self.ex("INSERT INTO mundos(nombre) VALUES ('Mi mundo')")

    def q(self, sql, p=()):
        return self.con.execute(sql, p).fetchall()

    def uno(self, sql, p=()):
        return self.con.execute(sql, p).fetchone()

    def ex(self, sql, p=()):
        cur = self.con.execute(sql, p)
        self.con.commit()
        return cur.lastrowid

    def ajuste(self, clave, defecto=None):
        r = self.uno("SELECT valor FROM ajustes WHERE clave=?", (clave,))
        return r["valor"] if r else defecto

    def set_ajuste(self, clave, valor):
        self.ex("INSERT OR REPLACE INTO ajustes(clave, valor) VALUES (?,?)", (clave, valor))

    def progreso(self, pid):
        t = self.q("SELECT hecha FROM tareas WHERE proyecto_id=?", (pid,))
        m = self.q("SELECT necesario, conseguido FROM materiales WHERE proyecto_id=?", (pid,))
        partes = [1.0 if r["hecha"] else 0.0 for r in t]
        partes += [min(1.0, r["conseguido"] / r["necesario"]) if r["necesario"] > 0 else 1.0
                   for r in m]
        return round(100 * sum(partes) / len(partes)) if partes else 0

    # --- exportar / importar ---
    def exportar(self, mundo_ids):
        salida = {"app": "MC Gestor", "formato": 1, "mundos": []}
        for mid in mundo_ids:
            m = dict(self.uno("SELECT * FROM mundos WHERE id=?", (mid,)))
            m["coordenadas"] = [dict(r) for r in self.q(
                "SELECT * FROM coordenadas WHERE mundo_id=?", (mid,))]
            m["proyectos"] = []
            for p in self.q("SELECT * FROM proyectos WHERE mundo_id=?", (mid,)):
                d = dict(p)
                d["tareas"] = [dict(r) for r in self.q(
                    "SELECT texto, hecha FROM tareas WHERE proyecto_id=?", (p["id"],))]
                d["materiales"] = [dict(r) for r in self.q(
                    "SELECT item, necesario, conseguido FROM materiales WHERE proyecto_id=?",
                    (p["id"],))]
                m["proyectos"].append(d)
            m["listas"] = []
            for lst in self.q("SELECT * FROM listas WHERE mundo_id=?", (mid,)):
                ld = dict(lst)
                ld["items"] = [dict(r) for r in self.q(
                    "SELECT texto, clave, necesario, hecha FROM lista_items WHERE lista_id=?",
                    (lst["id"],))]
                m["listas"].append(ld)
            salida["mundos"].append(m)
        return salida

    def importar(self, datos):
        nuevos = []
        for m in datos.get("mundos", []):
            mid = self.ex("INSERT INTO mundos(nombre, semilla, version) VALUES (?,?,?)",
                          (m.get("nombre", "Importado"), m.get("semilla", ""), m.get("version", "")))
            nuevos.append(mid)
            mapa = {}
            for c in m.get("coordenadas", []):
                mapa[c.get("id")] = self.ex(
                    "INSERT INTO coordenadas(mundo_id,nombre,x,y,z,dimension,categoria,notas,orden)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (mid, c["nombre"], c["x"], c["y"], c["z"], c.get("dimension", "Overworld"),
                     c.get("categoria", "Otro"), c.get("notas", ""), c.get("orden", 0)))
            for p in m.get("proyectos", []):
                pid = self.ex(
                    "INSERT INTO proyectos(mundo_id,nombre,estado,prioridad,descripcion,coord_id)"
                    " VALUES (?,?,?,?,?,?)",
                    (mid, p["nombre"], p.get("estado", "Idea"), p.get("prioridad", "Media"),
                     p.get("descripcion", ""), mapa.get(p.get("coord_id"))))
                for t in p.get("tareas", []):
                    self.ex("INSERT INTO tareas(proyecto_id,texto,hecha) VALUES (?,?,?)",
                            (pid, t["texto"], t.get("hecha", 0)))
                for mt in p.get("materiales", []):
                    self.ex("INSERT INTO materiales(proyecto_id,item,necesario,conseguido)"
                            " VALUES (?,?,?,?)",
                            (pid, mt["item"], mt.get("necesario", 0), mt.get("conseguido", 0)))
            for lst in m.get("listas", []):
                lid = self.ex("INSERT INTO listas(mundo_id,nombre) VALUES (?,?)",
                              (mid, lst.get("nombre", "Lista")))
                for it in lst.get("items", []):
                    self.ex("INSERT INTO lista_items(lista_id,texto,clave,necesario,hecha)"
                            " VALUES (?,?,?,?,?)",
                            (lid, it["texto"], it.get("clave", ""),
                             it.get("necesario", 0), it.get("hecha", 0)))
        return nuevos



# ════════════════════════════════════════════════════════════════════
#  Tema visual
# ════════════════════════════════════════════════════════════════════
TEMAS = {
    "oscuro": dict(bg="#15171b", side="#101215", surface="#1c1f24", surface2="#262a31",
                   border="#2d323a", text="#e8eaed", muted="#8b929c", accent="#74c77a",
                   accent_hover="#88d48d", accent_txt="#0d1a0f", sel="#263a2b",
                   danger="#e5737a", ow="#1b2320", ne="#261d20", en="#211f2a",
                   dot_ow="#74c77a", dot_ne="#e5737a", dot_en="#b39ddb"),
    "claro": dict(bg="#f5f6f8", side="#eceef2", surface="#ffffff", surface2="#eef0f3",
                  border="#e1e4e8", text="#1c2026", muted="#6b7280", accent="#3d9a50",
                  accent_hover="#348745", accent_txt="#ffffff", sel="#e0f0e3",
                  danger="#d64550", ow="#f5faf6", ne="#fdf5f5", en="#f8f5fd",
                  dot_ow="#3d9a50", dot_ne="#d64550", dot_en="#8a6cc9"),
}
DIM_KEY = {"Overworld": "ow", "Nether": "ne", "End": "en"}


def barra_titulo(win, oscuro):
    """Barra de título oscura/clara en Windows 10/11 (en otros sistemas no hace nada)."""
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        v = ctypes.c_int(1 if oscuro else 0)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0:
                break
    except Exception:
        pass


class PhEntry(ttk.Entry):
    """Entry con texto de ejemplo (placeholder)."""

    def __init__(self, master, placeholder, **kw):
        super().__init__(master, **kw)
        self.ph = placeholder
        self._ph_on = False
        self.bind("<FocusIn>", self._in, add="+")
        self.bind("<FocusOut>", self._out, add="+")
        self._out()

    def _out(self, _e=None):
        if not super().get():
            self._ph_on = True
            self.insert(0, self.ph)
            self.configure(style="Ph.TEntry")

    def _in(self, _e=None):
        if self._ph_on:
            self.delete(0, "end")
            self._ph_on = False
            self.configure(style="TEntry")

    def get(self):
        return "" if self._ph_on else super().get()

    def limpiar(self):
        if not self._ph_on:
            self.delete(0, "end")
        if self.focus_get() is not self:
            self._out()


# ════════════════════════════════════════════════════════════════════
#  Formulario (diálogo)
# ════════════════════════════════════════════════════════════════════
class Iconos:
    """Descarga en segundo plano las texturas de los materiales y las guarda en caché."""
    BASE = ("https://raw.githubusercontent.com/InventivetalentDev/"
            "minecraft-assets/1.20.4/assets/minecraft/textures/")

    def __init__(self, carpeta, al_listo):
        self.carpeta = carpeta
        carpeta.mkdir(parents=True, exist_ok=True)
        self.al_listo = al_listo
        self.listos = {}          # clave -> PhotoImage (ya cargada en Tk)
        self.fallidos = set()
        self.pendientes = set()
        self._pedidos = queue.Queue()
        self._resultados = queue.Queue()
        threading.Thread(target=self._trabajador, daemon=True).start()

    INCLUIDOS = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "iconos"

    def obtener(self, clave, rutas):
        """Devuelve la imagen si ya está lista; si no, la pide y devuelve None."""
        if clave in self.listos:
            return self.listos[clave]
        propio = self.INCLUIDOS / f"{clave}.png"   # imagen del Excel, ya en 32x32
        if clave not in self.fallidos and propio.exists():
            try:
                self.listos[clave] = tk.PhotoImage(file=str(propio))
                return self.listos[clave]
            except tk.TclError:
                pass
        if clave not in self.fallidos and clave not in self.pendientes:
            self.pendientes.add(clave)
            self._pedidos.put((clave, rutas))
        return None

    def sondear(self):
        """Llamar desde el hilo de la interfaz (Tk no es seguro entre hilos)."""
        hubo = False
        while True:
            try:
                clave, archivo = self._resultados.get_nowait()
            except queue.Empty:
                break
            self.pendientes.discard(clave)
            if archivo is None:
                self.fallidos.add(clave)
                continue
            try:
                self.listos[clave] = tk.PhotoImage(file=str(archivo)).zoom(2, 2)
                hubo = True
            except tk.TclError:
                self.fallidos.add(clave)
        if hubo:
            self.al_listo()

    def _trabajador(self):
        while True:
            clave, rutas = self._pedidos.get()
            destino = self.carpeta / f"{clave}.png"
            encontrado = destino if destino.exists() else None
            for ruta in rutas:
                if encontrado:
                    break
                try:
                    with urllib.request.urlopen(self.BASE + ruta + ".png", timeout=6) as r:
                        datos = r.read()
                    if datos[:8] == b"\x89PNG\r\n\x1a\n":
                        destino.write_bytes(datos)
                        encontrado = destino
                except Exception:
                    continue
            self._resultados.put((clave, encontrado))


class Formulario(tk.Toplevel):
    """campos = [(clave, etiqueta, tipo, opciones)]  — una lista anidada = misma fila.
    tipos: text, int, cantidad, combo, combo_libre, multiline"""

    def __init__(self, app, titulo, campos, valores=None, boton="Guardar"):
        super().__init__(app)
        c = app.c
        self.configure(bg=c["bg"])
        self.title(titulo)
        self.resizable(False, False)
        self.transient(app)
        self.resultado = None
        self.widgets = {}
        valores = valores or {}

        frm = ttk.Frame(self, padding=(28, 24, 28, 22))
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=titulo, style="H2.TLabel").pack(anchor="w", pady=(0, 18))
        primero = None
        for campo in campos:
            grupo = campo if isinstance(campo, list) else [campo]
            fila = ttk.Frame(frm)
            fila.pack(fill="x", pady=(0, 14))
            for j, (clave, etq, tipo, ops) in enumerate(grupo):
                col = ttk.Frame(fila)
                col.pack(side="left", fill="x", expand=True, padx=(0 if j == 0 else 10, 0))
                ttk.Label(col, text=etq, style="Muted.TLabel").pack(anchor="w", pady=(0, 5))
                val = valores.get(clave, "")
                val = "" if val is None else val
                ancho = 44 if len(grupo) == 1 else 8
                if tipo == "multiline":
                    w = tk.Text(col, width=ancho, height=4, wrap="word", relief="flat",
                                bg=c["surface2"], fg=c["text"], insertbackground=c["text"],
                                selectbackground=c["sel"], selectforeground=c["text"],
                                highlightthickness=1, highlightbackground=c["border"],
                                highlightcolor=c["accent"], padx=10, pady=8, font=app.F(10))
                    w.insert("1.0", str(val))
                elif tipo in ("combo", "combo_libre"):
                    w = ttk.Combobox(col, values=ops, width=ancho - 2,
                                     state="readonly" if tipo == "combo" else "normal")
                    w.set(val if (val in ops or tipo == "combo_libre") and val != "" else ops[0])
                else:
                    w = ttk.Entry(col, width=ancho)
                    w.insert(0, fmt_stacks(val) if tipo == "cantidad" and val != "" else str(val))
                    w.bind("<Return>", lambda e: self.aceptar())
                w.pack(fill="x")
                self.widgets[clave] = (tipo, etq, w)
                primero = primero or w

        bot = ttk.Frame(frm)
        bot.pack(fill="x", pady=(8, 0))
        app.btn(bot, boton, self.aceptar, "Primary.TButton").pack(side="right")
        app.btn(bot, "Cancelar", self.destroy, "Ghost.TButton").pack(side="right", padx=8)
        self.bind("<Escape>", lambda e: self.destroy())

        self.update_idletasks()
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_width()) // 2
        y = app.winfo_rooty() + (app.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        barra_titulo(self, app.tema == "oscuro")
        self.grab_set()
        if primero is not None:
            primero.focus_set()
        self.wait_window()

    def aceptar(self):
        res = {}
        for clave, (tipo, etq, w) in self.widgets.items():
            v = w.get("1.0", "end").strip() if tipo == "multiline" else w.get().strip()
            try:
                if tipo == "int":
                    v = math.floor(float(v.replace(",", ".")))
                elif tipo == "cantidad":
                    v = parse_cantidad(v or "0")
            except ValueError:
                messagebox.showerror("Dato inválido", f"Revisa el campo «{etq}».", parent=self)
                return
            res[clave] = v
        for clave in ("nombre", "item"):
            if clave in res and not res[clave]:
                messagebox.showerror("Falta un dato", "El nombre no puede quedar vacío.", parent=self)
                return
        self.resultado = res
        self.destroy()


# ════════════════════════════════════════════════════════════════════
#  Aplicación
# ════════════════════════════════════════════════════════════════════
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MC Gestor")
        icono = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "icono.ico"
        if icono.exists():
            try:
                self.iconbitmap(default=str(icono))
            except tk.TclError:
                pass
        self.geometry("1260x800")
        self.minsize(1080, 680)
        self.db = DB(DB_PATH)
        self.tema = self.db.ajuste("tema", "oscuro")
        self.mundo_id = self.mundo = self.proyecto_id = None
        self.mundos = []
        self.orden_coords = ("orden", False)
        self.filtro_dim = "Todas"
        self._combos = []
        self._toast_id = None
        self._coords_herr = []
        self.lista_id = None
        self.iconos = Iconos(APP_DIR / "iconos", self.refrescar_items)

        self.style = ttk.Style(self)
        self.style.theme_use("clam")
        self._fuentes()
        self.aplicar_tema()
        self._construir()
        self.cargar_mundos()
        self.mostrar_pagina("coords")

        self.bind_all("<Control-n>", lambda e: self._atajo_nuevo())
        self.bind_all("<Control-f>", lambda e: (self.mostrar_pagina("coords"),
                                                self.ent_buscar.focus_set()))
        for i, k in enumerate(("coords", "proy", "listas", "nether", "herr"), 1):
            self.bind_all(f"<Control-Key-{i}>", lambda e, k=k: self.mostrar_pagina(k))
        self.after(60, lambda: barra_titulo(self, self.tema == "oscuro"))
        self.after(250, self._sondear_iconos)
        self.bind_all("<MouseWheel>", self._rueda, add="+")

    # ════════════════════════════════════════════ estilo
    def _fuentes(self):
        fams = set(tkfont.families(self))
        sans = next((f for f in ("Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text",
                                 "Helvetica Neue", "Ubuntu", "Cantarell", "DejaVu Sans")
                     if f in fams), "TkDefaultFont")
        self.mono = next((f for f in ("Cascadia Mono", "Consolas", "JetBrains Mono", "SF Mono",
                                      "Menlo", "DejaVu Sans Mono") if f in fams), "TkFixedFont")
        self.F = lambda size=10, peso="normal": (sans, size, peso)
        self.f_tachado = tkfont.Font(family=sans, size=10, overstrike=True)

    def aplicar_tema(self):
        c = self.c = TEMAS.get(self.tema, TEMAS["oscuro"])
        s, F = self.style, self.F
        self.configure(bg=c["bg"])
        s.configure(".", background=c["bg"], foreground=c["text"], font=F(10),
                    bordercolor=c["border"], lightcolor=c["bg"], darkcolor=c["bg"],
                    troughcolor=c["surface2"], focuscolor=c["bg"], fieldbackground=c["surface2"],
                    selectbackground=c["sel"], selectforeground=c["text"], insertcolor=c["text"])
        s.configure("TFrame", background=c["bg"])
        s.configure("Side.TFrame", background=c["side"])
        s.configure("Card.TFrame", background=c["surface"])
        s.configure("TSeparator", background=c["border"])

        # etiquetas (sobre fondo, barra lateral y tarjeta)
        for pre, bg in (("", c["bg"]), ("Side.", c["side"]), ("Card.", c["surface"])):
            s.configure(f"{pre}TLabel", background=bg, foreground=c["text"], font=F(10))
            s.configure(f"{pre}Muted.TLabel", background=bg, foreground=c["muted"], font=F(9))
            s.configure(f"{pre}Sec.TLabel", background=bg, foreground=c["muted"], font=F(8, "bold"))
            s.configure(f"{pre}H1.TLabel", background=bg, foreground=c["text"], font=F(22, "bold"))
            s.configure(f"{pre}H2.TLabel", background=bg, foreground=c["text"], font=F(15, "bold"))
            s.configure(f"{pre}Bold.TLabel", background=bg, foreground=c["text"], font=F(10, "bold"))
        s.configure("Side.Brand.TLabel", background=c["side"], foreground=c["accent"], font=F(16, "bold"))
        s.configure("Side.BrandText.TLabel", background=c["side"], foreground=c["text"], font=F(16, "bold"))
        s.configure("Card.Mono.TLabel", background=c["surface"], foreground=c["text"], font=(self.mono, 15))
        s.configure("Card.MonoSm.TLabel", background=c["surface"], foreground=c["text"], font=(self.mono, 11))
        s.configure("Card.MonoAccent.TLabel", background=c["surface"], foreground=c["accent"],
                    font=(self.mono, 15, "bold"))
        for dim, k in DIM_KEY.items():
            s.configure(f"Card.Dot{dim}.TLabel", background=c["surface"],
                        foreground=c[f"dot_{k}"], font=F(10))
        s.configure("Toast.TLabel", background=c["text"], foreground=c["bg"],
                    padding=(16, 9), font=F(9, "bold"))

        # botones planos
        def boton(nombre, bg, fg, hover, font=F(10), pad=(14, 7), anchor="center", fg_hover=None):
            s.configure(nombre, background=bg, foreground=fg, bordercolor=bg, lightcolor=bg,
                        darkcolor=bg, borderwidth=0, focusthickness=0, focuscolor=bg,
                        padding=pad, font=font, anchor=anchor, relief="flat")
            s.map(nombre, background=[("pressed", hover), ("active", hover), ("disabled", bg)],
                  bordercolor=[("active", hover)], lightcolor=[("active", hover)],
                  darkcolor=[("active", hover)],
                  foreground=[("disabled", c["border"]), ("active", fg_hover or fg)])

        boton("TButton", c["surface2"], c["text"], c["border"])
        boton("Primary.TButton", c["accent"], c["accent_txt"], c["accent_hover"], F(10, "bold"))
        boton("Ghost.TButton", c["bg"], c["muted"], c["surface2"], fg_hover=c["text"])
        boton("CardGhost.TButton", c["surface"], c["muted"], c["surface2"], fg_hover=c["text"])
        boton("Danger.TButton", c["surface"], c["danger"], c["surface2"])
        boton("Nav.TButton", c["side"], c["muted"], c["surface2"], F(10), (16, 10), "w", c["text"])
        boton("NavOn.TButton", c["surface2"], c["text"], c["surface2"], F(10, "bold"), (16, 10), "w")
        boton("SideMini.TButton", c["side"], c["muted"], c["surface2"], F(9), (8, 5), "w", c["text"])
        boton("SideMiniC.TButton", c["side"], c["muted"], c["surface2"], F(9), (2, 5), "center", c["text"])
        boton("Chip.TButton", c["bg"], c["muted"], c["surface2"], F(9), (12, 6), fg_hover=c["text"])
        boton("ChipOn.TButton", c["surface2"], c["text"], c["surface2"], F(9, "bold"), (12, 6))

        # campos
        s.configure("TEntry", fieldbackground=c["surface2"], foreground=c["text"],
                    bordercolor=c["border"], lightcolor=c["surface2"], darkcolor=c["surface2"],
                    insertcolor=c["text"], padding=(10, 7))
        s.map("TEntry", bordercolor=[("focus", c["accent"])],
              fieldbackground=[("disabled", c["surface"])], foreground=[("disabled", c["muted"])])
        s.configure("Ph.TEntry", foreground=c["muted"])
        s.configure("TCombobox", fieldbackground=c["surface2"], background=c["surface2"],
                    foreground=c["text"], arrowcolor=c["muted"], bordercolor=c["border"],
                    lightcolor=c["surface2"], darkcolor=c["surface2"], padding=(10, 6),
                    arrowsize=12)
        s.map("TCombobox", fieldbackground=[("readonly", c["surface2"])],
              background=[("readonly", c["surface2"]), ("active", c["surface2"])],
              bordercolor=[("focus", c["accent"])], arrowcolor=[("active", c["text"])],
              foreground=[("readonly", c["text"])],
              selectbackground=[("readonly", c["surface2"])],
              selectforeground=[("readonly", c["text"])])
        lista = {"background": c["surface2"], "foreground": c["text"], "selectBackground": c["sel"],
                 "selectForeground": c["text"], "borderWidth": 0, "relief": "flat"}
        for k, v in lista.items():
            self.option_add(f"*TCombobox*Listbox.{k}", v)
        self.option_add("*TCombobox*Listbox.font", F(10))
        for cb in self._combos:  # desplegables ya creados
            try:
                pd = self.tk.call("ttk::combobox::PopdownWindow", cb)
                self.tk.call(f"{pd}.f.l", "configure", "-background", c["surface2"],
                             "-foreground", c["text"], "-selectbackground", c["sel"],
                             "-selectforeground", c["text"])
            except tk.TclError:
                pass

        # tablas
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Treeview", background=c["surface"], fieldbackground=c["surface"],
                    foreground=c["text"], bordercolor=c["surface"], lightcolor=c["surface"],
                    darkcolor=c["surface"], borderwidth=0, rowheight=36, font=F(10))
        s.map("Treeview", background=[("selected", c["sel"])], foreground=[("selected", c["text"])])
        s.configure("Treeview.Heading", background=c["surface"], foreground=c["muted"],
                    font=F(8, "bold"), relief="flat", borderwidth=0, bordercolor=c["surface"],
                    lightcolor=c["surface"], darkcolor=c["surface"], padding=(6, 10))
        s.map("Treeview.Heading", background=[("active", c["surface"])],
              foreground=[("active", c["text"])])

        # barra de desplazamiento fina, sin flechas
        s.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {
            "sticky": "ns", "children": [("Vertical.Scrollbar.thumb",
                                          {"expand": "1", "sticky": "nswe"})]})])
        s.configure("Vertical.TScrollbar", troughcolor=c["surface"], background=c["border"],
                    bordercolor=c["surface"], lightcolor=c["border"], darkcolor=c["border"],
                    gripcount=0, arrowsize=7, width=7)
        s.map("Vertical.TScrollbar", background=[("active", c["muted"])],
              lightcolor=[("active", c["muted"])], darkcolor=[("active", c["muted"])])

        s.configure("Horizontal.TProgressbar", troughcolor=c["surface2"], background=c["accent"],
                    bordercolor=c["surface2"], lightcolor=c["accent"], darkcolor=c["accent"],
                    thickness=6)

    def _retag(self):
        c = self.c
        for dim, k in DIM_KEY.items():
            self.tv_coords.tag_configure(dim, background=c[k])
        self.tv_proy.tag_configure("Terminado", foreground=c["muted"])
        self.tv_tareas.tag_configure("hecha", foreground=c["muted"])
        self.tv_mat.tag_configure("completo", foreground=c["accent"])

    def cambiar_tema(self):
        self.tema = "claro" if self.tema == "oscuro" else "oscuro"
        self.db.set_ajuste("tema", self.tema)
        self.aplicar_tema()
        self._retag()
        self.btn_tema.config(text="☀  Tema claro" if self.tema == "oscuro" else "☾  Tema oscuro")
        self.refrescar_items()
        if hasattr(self, "cv_nether"):
            self.tx_guia.configure(bg=self.c["surface"], fg=self.c["text"])
            self._dibujar_nether()
        barra_titulo(self, self.tema == "oscuro")

    # ════════════════════════════════════════════ piezas reutilizables
    def btn(self, parent, texto, cmd, estilo="TButton"):
        return ttk.Button(parent, text=texto, command=cmd, style=estilo,
                          takefocus=False, cursor="hand2")

    def combo(self, parent, valores, ancho, readonly=True):
        cb = ttk.Combobox(parent, values=valores, width=ancho,
                          state="readonly" if readonly else "normal")
        self._combos.append(cb)
        return cb

    def tarjeta(self, parent, titulo=None, padding=20):
        f = ttk.Frame(parent, style="Card.TFrame", padding=padding)
        if titulo:
            f.sec = ttk.Label(f, text=titulo.upper(), style="Card.Sec.TLabel")
            f.sec.pack(anchor="w", pady=(0, 12))
        return f

    def encabezado(self, parent, titulo, sub=""):
        h = ttk.Frame(parent)
        h.pack(fill="x", pady=(0, 22))
        izq = ttk.Frame(h)
        izq.pack(side="left")
        ttk.Label(izq, text=titulo, style="H1.TLabel").pack(anchor="w")
        lbl = ttk.Label(izq, text=sub, style="Muted.TLabel")
        lbl.pack(anchor="w", pady=(2, 0))
        acc = ttk.Frame(h)
        acc.pack(side="right", anchor="s")
        return lbl, acc

    def tabla(self, parent, cols, show="headings", height=None):
        """cols: [(clave, título, ancho, anchor, estirar)]"""
        frm = ttk.Frame(parent, style="Card.TFrame")
        frm.pack(fill="both", expand=True)
        kw = {"height": height} if height else {}
        tv = ttk.Treeview(frm, columns=[c[0] for c in cols], show=show, selectmode="browse", **kw)
        for clave, titulo, ancho, anchor, estirar in cols:
            tv.heading(clave, text=titulo, anchor=anchor)
            tv.column(clave, width=ancho, minwidth=30, anchor=anchor, stretch=estirar)
        sb = ttk.Scrollbar(frm, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y", padx=(4, 0))
        return tv

    def campo(self, parent, etiqueta, ancho=10, col=0, row=0):
        f = ttk.Frame(parent, style="Card.TFrame")
        f.grid(row=row, column=col, sticky="w", padx=(0, 12))
        ttk.Label(f, text=etiqueta, style="Card.Muted.TLabel").pack(anchor="w", pady=(0, 5))
        e = ttk.Entry(f, width=ancho)
        e.pack(fill="x")
        return e

    def tile(self, parent, titulo, col, row=0):
        f = ttk.Frame(parent, style="Card.TFrame")
        f.grid(row=row, column=col, sticky="nw", padx=(0, 34), pady=(0, 10))
        ttk.Label(f, text=titulo.upper(), style="Card.Sec.TLabel").pack(anchor="w")
        v = ttk.Label(f, text="—", style="Card.Mono.TLabel")
        v.pack(anchor="w", pady=(3, 0))
        return v

    def toast(self, texto):
        self.lbl_toast.config(text=texto)
        self.lbl_toast.place(relx=1, rely=1, x=-30, y=-26, anchor="se")
        self.lbl_toast.lift()
        if self._toast_id:
            self.after_cancel(self._toast_id)
        self._toast_id = self.after(1800, self.lbl_toast.place_forget)

    # ════════════════════════════════════════════ estructura
    def _construir(self):
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._sidebar()
        self.contenido = ttk.Frame(self, padding=(36, 30, 36, 28))
        self.contenido.grid(row=0, column=1, sticky="nsew")
        self.contenido.columnconfigure(0, weight=1)
        self.contenido.rowconfigure(0, weight=1)
        self.paginas = {}
        for clave, constructor in (("coords", self._pag_coords), ("proy", self._pag_proyectos),
                                   ("listas", self._pag_listas), ("nether", self._pag_nether),
                                   ("herr", self._pag_herramientas)):
            f = ttk.Frame(self.contenido)
            f.grid(row=0, column=0, sticky="nsew")
            constructor(f)
            self.paginas[clave] = f
        self.lbl_toast = ttk.Label(self, style="Toast.TLabel")
        self._retag()

    def _sidebar(self):
        s = ttk.Frame(self, style="Side.TFrame", padding=(16, 26, 16, 18), width=236)
        s.grid(row=0, column=0, sticky="ns")
        s.pack_propagate(False)

        marca = ttk.Frame(s, style="Side.TFrame")
        marca.pack(anchor="w", padx=6, pady=(0, 30))
        ttk.Label(marca, text="MC", style="Side.Brand.TLabel").pack(side="left")
        ttk.Label(marca, text=" Gestor", style="Side.BrandText.TLabel").pack(side="left")
        ttk.Label(marca, text=f"  v{APP_VERSION}", style="Side.Muted.TLabel").pack(
            side="left", anchor="s", pady=(0, 3))

        ttk.Label(s, text="MUNDO", style="Side.Sec.TLabel").pack(anchor="w", padx=6, pady=(0, 7))
        self.cb_mundo = self.combo(s, [], 20)
        self.cb_mundo.pack(fill="x")
        self.cb_mundo.bind("<<ComboboxSelected>>",
                           lambda e: self.seleccionar_mundo(self.cb_mundo.current()))
        self.lbl_info_mundo = ttk.Label(s, style="Side.Muted.TLabel", wraplength=196, justify="left")
        self.lbl_info_mundo.pack(anchor="w", padx=6, pady=(8, 0))
        fila = ttk.Frame(s, style="Side.TFrame")
        fila.pack(fill="x", pady=(4, 26))
        fila.columnconfigure((0, 1, 2), weight=1, uniform="m")
        for i, (t, cmd) in enumerate((("+ Nuevo", self.nuevo_mundo), ("Editar", self.editar_mundo),
                                      ("Borrar", self.eliminar_mundo))):
            self.btn(fila, t, cmd, "SideMiniC.TButton").grid(row=0, column=i, sticky="ew")

        self.nav = {}
        for clave, texto in (("coords", "Coordenadas"), ("proy", "Proyectos"),
                             ("listas", "Listas"), ("nether", "Ruta Nether"),
                             ("herr", "Herramientas")):
            b = self.btn(s, texto, lambda k=clave: self.mostrar_pagina(k), "Nav.TButton")
            b.pack(fill="x", pady=1)
            self.nav[clave] = b

        abajo = ttk.Frame(s, style="Side.TFrame")
        abajo.pack(side="bottom", fill="x")
        self.lbl_stats = ttk.Label(abajo, style="Side.Muted.TLabel", justify="left")
        self.lbl_stats.pack(anchor="w", padx=8, pady=(0, 12))
        ttk.Separator(abajo).pack(fill="x", pady=(0, 10))
        self.btn_tema = self.btn(abajo, "☀  Tema claro" if self.tema == "oscuro" else "☾  Tema oscuro",
                                 self.cambiar_tema, "SideMini.TButton")
        self.btn_tema.pack(fill="x")
        for t, cmd in (("↓  Exportar copia", self.exportar), ("↑  Importar", self.importar),
                       ("⟳  Actualizaciones", self.buscar_actualizaciones),
                       ("?  Ayuda", self.ayuda)):
            self.btn(abajo, t, cmd, "SideMini.TButton").pack(fill="x")

    def mostrar_pagina(self, clave):
        self.paginas[clave].tkraise()
        for k, b in self.nav.items():
            b.configure(style="NavOn.TButton" if k == clave else "Nav.TButton")
        self.pagina = clave

    def _atajo_nuevo(self):
        if getattr(self, "pagina", "") == "proy":
            self.nuevo_proyecto()
        else:
            self.mostrar_pagina("coords")
            self.nueva_coord()

    # ════════════════════════════════════════════ mundos
    CAMPOS_MUNDO = [("nombre", "Nombre", "text", None),
                    [("semilla", "Semilla", "text", None), ("version", "Versión", "text", None)]]

    def cargar_mundos(self, seleccionar_id=None):
        self.mundos = self.db.q("SELECT * FROM mundos ORDER BY nombre COLLATE NOCASE")
        self.cb_mundo["values"] = [m["nombre"] for m in self.mundos]
        objetivo = seleccionar_id or self.mundo_id
        idx = next((i for i, m in enumerate(self.mundos) if m["id"] == objetivo), 0)
        self.cb_mundo.current(idx)
        self.seleccionar_mundo(idx)

    def seleccionar_mundo(self, idx):
        self.mundo = self.mundos[idx]
        self.mundo_id = self.mundo["id"]
        info = []
        if self.mundo["version"]:
            info.append(f"Versión {self.mundo['version']}")
        if self.mundo["semilla"]:
            info.append(f"Semilla {self.mundo['semilla']}")
        self.lbl_info_mundo.config(text="  ·  ".join(info) or "Sin semilla configurada")
        self.proyecto_id = None
        self.lista_id = None
        self.refrescar_coords()
        self.refrescar_proyectos()
        self.refrescar_listas()
        self.lbl_chunk_extra.config(text="")

    def nuevo_mundo(self):
        f = Formulario(self, "Nuevo mundo", self.CAMPOS_MUNDO, boton="Crear")
        if f.resultado:
            r = f.resultado
            mid = self.db.ex("INSERT INTO mundos(nombre,semilla,version) VALUES (?,?,?)",
                             (r["nombre"], r["semilla"], r["version"]))
            self.cargar_mundos(mid)

    def editar_mundo(self):
        f = Formulario(self, "Editar mundo", self.CAMPOS_MUNDO, dict(self.mundo))
        if f.resultado:
            r = f.resultado
            self.db.ex("UPDATE mundos SET nombre=?, semilla=?, version=? WHERE id=?",
                       (r["nombre"], r["semilla"], r["version"], self.mundo_id))
            self.cargar_mundos()

    def eliminar_mundo(self):
        if len(self.mundos) <= 1:
            messagebox.showinfo("No se puede", "Debe quedar al menos un mundo.")
            return
        if messagebox.askyesno("Eliminar mundo",
                               f"¿Eliminar «{self.mundo['nombre']}» con todas sus coordenadas "
                               "y proyectos?\n\nEsto no se puede deshacer.", icon="warning"):
            self.db.ex("DELETE FROM mundos WHERE id=?", (self.mundo_id,))
            self.mundo_id = None
            self.cargar_mundos()

    # ════════════════════════════════════════════ página: coordenadas
    COLS_COORDS = [("nombre", "  NOMBRE", 190, "w", True), ("x", "X", 62, "e", False),
                   ("y", "Y", 46, "e", False), ("z", "Z", 62, "e", False),
                   ("dimension", "DIMENSIÓN", 96, "center", False),
                   ("categoria", "CATEGORÍA  ", 100, "w", False)]

    def _pag_coords(self, p):
        self.sub_coords, acc = self.encabezado(p, "Coordenadas")
        b_mc = self.btn(acc, "⛏  Enviar a Minecraft", self.enviar_a_minecraft, "Ghost.TButton")
        b_mc.pack(side="left", padx=(0, 8))
        b_mc.bind("<Button-3>", lambda e: self.enviar_a_minecraft(elegir=True))
        self.btn(acc, "Pegar F3+C", self.desde_f3c, "Ghost.TButton").pack(side="left", padx=(0, 8))
        self.btn(acc, "+  Nueva", self.nueva_coord, "Primary.TButton").pack(side="left")

        barra = ttk.Frame(p)
        barra.pack(fill="x", pady=(0, 16))
        self.ent_buscar = PhEntry(barra, "Buscar por nombre, nota o categoría…", width=36)
        self.ent_buscar.pack(side="left")
        self.ent_buscar.bind("<KeyRelease>", lambda e: self.refrescar_coords())
        chips = ttk.Frame(barra)
        chips.pack(side="left", padx=(18, 0))
        self.chips = {}
        for d in ["Todas"] + DIMENSIONES:
            b = self.btn(chips, d, lambda d=d: self.set_filtro_dim(d), "Chip.TButton")
            b.pack(side="left", padx=(0, 4))
            self.chips[d] = b
        self.btn(barra, "▲", lambda: self.mover_coord(-1), "Chip.TButton").pack(side="right", padx=(4, 0))
        self.btn(barra, "▼", lambda: self.mover_coord(1), "Chip.TButton").pack(side="right", padx=(4, 0))
        self.btn(barra, "Mi orden", self.orden_manual, "Chip.TButton").pack(side="right", padx=(8, 0))
        self.cb_fcat = self.combo(barra, ["Todas las categorías"], 20)
        self.cb_fcat.set("Todas las categorías")
        self.cb_fcat.pack(side="right")
        self.cb_fcat.bind("<<ComboboxSelected>>", lambda e: self.refrescar_coords())

        cuerpo = ttk.Frame(p)
        cuerpo.pack(fill="both", expand=True)
        cuerpo.columnconfigure(0, weight=1)
        cuerpo.rowconfigure(0, weight=1)
        lista = self.tarjeta(cuerpo, padding=8)
        lista.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        self.tv_coords = self.tabla(lista, self.COLS_COORDS)
        for clave, *_ in self.COLS_COORDS:
            self.tv_coords.heading(clave, command=lambda c=clave: self.ordenar_coords(c))
        self.tv_coords.bind("<<TreeviewSelect>>", lambda e: self.detalle_coord())
        self.tv_coords.bind("<Double-1>", lambda e: self.editar_coord())
        self.tv_coords.bind("<ButtonPress-1>", self._drag_inicio, add="+")
        self.tv_coords.bind("<B1-Motion>", self._drag_mover, add="+")
        self.tv_coords.bind("<ButtonRelease-1>", self._drag_fin, add="+")
        self.tv_coords.bind("<Alt-Up>", lambda e: self.mover_coord(-1))
        self.tv_coords.bind("<Alt-Down>", lambda e: self.mover_coord(1))
        self.tv_coords.bind("<Delete>", lambda e: self.eliminar_coord())
        self.vacio_coords = ttk.Label(lista, style="Card.Muted.TLabel", justify="center")

        det = self.tarjeta(cuerpo, padding=24)
        det.grid(row=0, column=1, sticky="nsew")
        det.configure(width=300)
        det.pack_propagate(False)
        self._detalle_coords(det)
        self.set_filtro_dim("Todas", refrescar=False)

    def _detalle_coords(self, d):
        self.det_vacio = ttk.Label(d, text="Selecciona un lugar\npara ver sus detalles",
                                   style="Card.Muted.TLabel", justify="center")
        self.det = f = ttk.Frame(d, style="Card.TFrame")

        acciones = ttk.Frame(f, style="Card.TFrame")
        acciones.pack(side="bottom", fill="x")
        acciones.columnconfigure((0, 1), weight=1, uniform="a")
        self.btn(acciones, "Copiar X Y Z", self.copiar_xyz).grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 6))
        self.btn(acciones, "Copiar /tp", self.copiar_tp).grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=(0, 6))
        self.btn(acciones, "Editar", self.editar_coord, "CardGhost.TButton").grid(row=1, column=0, sticky="ew", padx=(0, 4))
        self.btn(acciones, "Eliminar", self.eliminar_coord, "Danger.TButton").grid(row=1, column=1, sticky="ew", padx=(4, 0))

        self.d_nombre = ttk.Label(f, style="Card.H2.TLabel", wraplength=250, justify="left")
        self.d_nombre.pack(anchor="w")
        meta = ttk.Frame(f, style="Card.TFrame")
        meta.pack(anchor="w", pady=(4, 20))
        self.d_dot = ttk.Label(meta, text="●", style="Card.DotOverworld.TLabel")
        self.d_dot.pack(side="left")
        self.d_meta = ttk.Label(meta, style="Card.Muted.TLabel")
        self.d_meta.pack(side="left", padx=(6, 0))

        xyz = ttk.Frame(f, style="Card.TFrame")
        xyz.pack(fill="x")
        self.d_xyz = []
        for i, eje in enumerate("XYZ"):
            xyz.columnconfigure(i, weight=1, uniform="xyz")
            ttk.Label(xyz, text=eje, style="Card.Sec.TLabel").grid(row=0, column=i, sticky="w")
            v = ttk.Label(xyz, style="Card.Mono.TLabel")
            v.grid(row=1, column=i, sticky="w", pady=(2, 0))
            self.d_xyz.append(v)
        ttk.Separator(f).pack(fill="x", pady=20)

        def bloque(titulo, estilo="Card.TLabel"):
            t = ttk.Label(f, text=titulo, style="Card.Sec.TLabel")
            t.pack(anchor="w")
            v = ttk.Label(f, style=estilo, wraplength=250, justify="left")
            v.pack(anchor="w", pady=(3, 14))
            return t, v

        self.d_eq_t, self.d_eq = bloque("EN EL NETHER", "Card.MonoSm.TLabel")
        _, self.d_chunk = bloque("CHUNK · REGIÓN", "Card.MonoSm.TLabel")
        _, self.d_proy = bloque("PROYECTOS AQUÍ")
        _, self.d_notas = bloque("NOTAS")

    def set_filtro_dim(self, dim, refrescar=True):
        self.filtro_dim = dim
        for d, b in self.chips.items():
            b.configure(style="ChipOn.TButton" if d == dim else "Chip.TButton")
        if refrescar:
            self.refrescar_coords()

    def campos_coord(self):
        cats = sorted(set(CATEGORIAS) | {r["categoria"] for r in self.db.q(
            "SELECT DISTINCT categoria FROM coordenadas WHERE categoria != ''")})
        return [("nombre", "Nombre", "text", None),
                [("x", "X", "int", None), ("y", "Y", "int", None), ("z", "Z", "int", None)],
                [("dimension", "Dimensión", "combo", DIMENSIONES),
                 ("categoria", "Categoría", "combo_libre", cats)],
                ("notas", "Notas", "multiline", None)]

    def enviar_a_minecraft(self, elegir=False):
        """Genera el datapack /trigger coordenadas en la carpeta del mundo de Minecraft."""
        if self.mundo_id is None:
            return
        clave = f"carpeta_mc_{self.mundo_id}"
        carpeta = self.db.ajuste(clave)
        if elegir or not carpeta or not datapack.es_mundo(carpeta):
            saves = datapack.carpeta_saves()
            messagebox.showinfo(
                "Elegí tu mundo",
                "Ahora elegí la carpeta de tu mundo de Minecraft (la que tiene adentro «level.dat»).\n\n"
                f"Normalmente está en:\n{saves}\n\nLa app la recuerda para la próxima vez.",
                parent=self)
            carpeta = filedialog.askdirectory(
                parent=self, title="Carpeta de tu mundo de Minecraft",
                initialdir=str(saves) if saves.exists() else str(Path.home()))
            if not carpeta:
                return
            if not datapack.es_mundo(carpeta):
                messagebox.showerror(
                    "No es un mundo",
                    "Esa carpeta no tiene «level.dat», así que no es un mundo de Minecraft.\n"
                    "Entrá a la carpeta «saves» y elegí la carpeta con el nombre de tu mundo.",
                    parent=self)
                return
            self.db.set_ajuste(clave, carpeta)
        lugares = [dict(r) for r in self.db.q(
            "SELECT * FROM coordenadas WHERE mundo_id=? ORDER BY orden, id", (self.mundo_id,))]
        mundo = self.db.uno("SELECT nombre FROM mundos WHERE id=?", (self.mundo_id,))
        try:
            datapack.generar(carpeta, lugares, mundo["nombre"] if mundo else "")
        except OSError as ex:
            messagebox.showerror("No se pudo escribir", f"No pude crear el datapack:\n{ex}", parent=self)
            return
        messagebox.showinfo(
            "Listo",
            f"Envié {len(lugares)} lugar{'es' if len(lugares) != 1 else ''} al mundo «{Path(carpeta).name}».\n\n"
            "En Minecraft:\n"
            "  1. Si el mundo está abierto, salí al menú y volvé a entrar.\n"
            "  2. Escribí en el chat:  /trigger coordenadas\n"
            "  3. Hacé clic en un lugar para ver sus coordenadas.\n\n"
            "Cada vez que cambies tus lugares, tocá de nuevo «Enviar a Minecraft».\n"
            "Para elegir otro mundo: clic derecho sobre el botón.",
            parent=self)

    def orden_manual(self):
        self.orden_coords = ("orden", False)
        self.refrescar_coords()

    def _en_orden_manual(self):
        return self.orden_coords[0] == "orden"

    def _guardar_orden_visible(self, ids_visibles):
        """Coloca los lugares visibles en el orden dado, sin mover los que están ocultos por filtros."""
        todos = [r["id"] for r in self.db.q(
            "SELECT id FROM coordenadas WHERE mundo_id=? ORDER BY orden, id", (self.mundo_id,))]
        vis = {int(i) for i in ids_visibles}
        nuevo_visible = iter(int(i) for i in ids_visibles)
        resultado = [next(nuevo_visible) if i in vis else i for i in todos]
        for pos, cid in enumerate(resultado, 1):
            self.db.ex("UPDATE coordenadas SET orden=? WHERE id=?", (pos, cid))

    def mover_coord(self, delta):
        if not self._en_orden_manual():
            self.toast("Tocá «Mi orden» para mover los lugares")
            return
        sel = self.tv_coords.selection()
        if not sel:
            return
        ids = list(self.tv_coords.get_children())
        i = ids.index(sel[0])
        j = i + delta
        if not 0 <= j < len(ids):
            return
        ids[i], ids[j] = ids[j], ids[i]
        self._guardar_orden_visible(ids)
        self.refrescar_coords()
        self.tv_coords.selection_set(sel[0])
        self.tv_coords.see(sel[0])

    def _drag_inicio(self, e):
        tv = self.tv_coords
        self._drag = None
        if not self._en_orden_manual() or tv.identify_region(e.x, e.y) not in ("tree", "cell"):
            return
        self._drag = tv.identify_row(e.y) or None

    def _drag_mover(self, e):
        if not getattr(self, "_drag", None):
            return
        tv = self.tv_coords
        destino = tv.identify_row(e.y)
        if destino and destino != self._drag:
            tv.move(self._drag, "", tv.index(destino))

    def _drag_fin(self, e):
        if not getattr(self, "_drag", None):
            return
        self._drag = None
        ids = list(self.tv_coords.get_children())
        self._guardar_orden_visible(ids)
        self.refrescar_coords()

    def ordenar_coords(self, col):
        actual, desc = self.orden_coords
        self.orden_coords = (col, not desc if col == actual else False)
        self.refrescar_coords()

    def refrescar_coords(self):
        if self.mundo_id is None:
            return
        todas = self.db.q("SELECT * FROM coordenadas WHERE mundo_id=? ORDER BY orden, id",
                          (self.mundo_id,))
        cats = sorted({f["categoria"] for f in todas if f["categoria"]})
        self.cb_fcat["values"] = ["Todas las categorías"] + cats
        if self.cb_fcat.get() not in self.cb_fcat["values"]:
            self.cb_fcat.set("Todas las categorías")

        texto = self.ent_buscar.get().lower().strip()
        dim, cat = self.filtro_dim, self.cb_fcat.get()
        filas = [f for f in todas
                 if (dim == "Todas" or f["dimension"] == dim)
                 and (cat == "Todas las categorías" or f["categoria"] == cat)
                 and (not texto or texto in f"{f['nombre']} {f['notas']} {f['categoria']}".lower())]
        col, desc = self.orden_coords
        if col == "orden":
            pass  # ya viene ordenado por la posición manual
        elif col in ("x", "y", "z"):
            filas.sort(key=lambda f: f[col], reverse=desc)
        else:
            filas.sort(key=lambda f: str(f[col]).lower(), reverse=desc)
        for clave, titulo, *_ in self.COLS_COORDS:
            flecha = (" ↓" if desc else " ↑") if clave == col else ""
            self.tv_coords.heading(clave, text=titulo + flecha)

        tv = self.tv_coords
        sel = tv.selection()
        tv.delete(*tv.get_children())
        for f in filas:
            tv.insert("", "end", iid=str(f["id"]), tags=(f["dimension"],),
                      values=(f"  {f['nombre']}", f["x"], f["y"], f["z"],
                              f["dimension"], f["categoria"]))
        if sel and tv.exists(sel[0]):
            tv.selection_set(sel[0])

        n = len(todas)
        self.sub_coords.config(
            text=f"{len(filas)} de {n} lugares" if len(filas) != n
            else f"{n} lugar{'es' if n != 1 else ''} guardado{'s' if n != 1 else ''}")
        if self._en_orden_manual() and filas:
            self.sub_coords.config(text=self.sub_coords.cget("text") + "  ·  arrastrá las filas o usá ▲ ▼ para ordenar")
        if filas:
            self.vacio_coords.place_forget()
        else:
            self.vacio_coords.config(
                text="Nada coincide con el filtro." if todas else
                "Todavía no guardaste lugares.\n\nUsa «+ Nueva», o en Minecraft pulsa F3+C\n"
                "y luego «Pegar F3+C».")
            self.vacio_coords.place(relx=0.5, rely=0.42, anchor="center")
        self.detalle_coord()
        self.refrescar_combos_herr()
        self.actualizar_estado()

    def coord_sel(self, avisar=True):
        sel = self.tv_coords.selection()
        if not sel:
            if avisar:
                messagebox.showinfo("Sin selección", "Primero selecciona una coordenada.")
            return None
        return self.db.uno("SELECT * FROM coordenadas WHERE id=?", (int(sel[0]),))

    def detalle_coord(self):
        c = self.coord_sel(avisar=False)
        if not c:
            self.det.pack_forget()
            self.det_vacio.pack(expand=True)
            return
        self.det_vacio.pack_forget()
        self.det.pack(fill="both", expand=True)
        x, y, z = c["x"], c["y"], c["z"]
        self.d_nombre.config(text=c["nombre"])
        self.d_dot.config(style=f"Card.Dot{c['dimension']}.TLabel")
        self.d_meta.config(text=f"{c['dimension']}  ·  {c['categoria']}")
        for lbl, v in zip(self.d_xyz, (x, y, z)):
            lbl.config(text=str(v))
        if c["dimension"] == "Overworld":
            nx, nz = a_nether(x, z)
            self.d_eq_t.config(text="EN EL NETHER")
            self.d_eq.config(text=f"{nx}, {nz}")
        elif c["dimension"] == "Nether":
            ox, oz = a_overworld(x, z)
            self.d_eq_t.config(text="EN EL OVERWORLD")
            self.d_eq.config(text=f"{ox}, {oz}")
        else:
            self.d_eq_t.config(text="EQUIVALENCIA")
            self.d_eq.config(text="—")
        self.d_chunk.config(text=f"{x >> 4}, {z >> 4}  ·  r.{x >> 9}.{z >> 9}.mca")
        proys = self.db.q("SELECT nombre FROM proyectos WHERE coord_id=?", (c["id"],))
        self.d_proy.config(text=", ".join(p["nombre"] for p in proys) or "—")
        self.d_notas.config(text=c["notas"] or "—")

    def nueva_coord(self, valores=None):
        f = Formulario(self, "Nueva coordenada", self.campos_coord(),
                       valores or {"dimension": "Overworld", "categoria": "Base", "y": 64})
        if f.resultado:
            r = f.resultado
            cid = self.db.ex(
                "INSERT INTO coordenadas(mundo_id,nombre,x,y,z,dimension,categoria,notas)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (self.mundo_id, r["nombre"], r["x"], r["y"], r["z"],
                 r["dimension"], r["categoria"] or "Otro", r["notas"]))
            self.ent_buscar.limpiar()
            self.refrescar_coords()
            if self.tv_coords.exists(str(cid)):
                self.tv_coords.selection_set(str(cid))
                self.tv_coords.see(str(cid))
            self.toast("Lugar guardado")

    def desde_f3c(self):
        try:
            texto = self.clipboard_get()
        except tk.TclError:
            texto = ""
        datos = parsear_f3c(texto)
        if not datos:
            messagebox.showinfo(
                "Nada que pegar",
                "No encontré coordenadas en el portapapeles.\n\n"
                "En Minecraft Java pulsa F3 + C (copia tu posición) y luego este botón.\n"
                "También sirve copiar un texto como «120 64 -340».")
            return
        dim, x, y, z = datos
        self.nueva_coord({"x": x, "y": y, "z": z,
                          "dimension": dim or "Overworld", "categoria": "Base"})

    def editar_coord(self):
        c = self.coord_sel()
        if not c:
            return
        f = Formulario(self, "Editar coordenada", self.campos_coord(), dict(c))
        if f.resultado:
            r = f.resultado
            self.db.ex("UPDATE coordenadas SET nombre=?,x=?,y=?,z=?,dimension=?,categoria=?,notas=?"
                       " WHERE id=?",
                       (r["nombre"], r["x"], r["y"], r["z"], r["dimension"],
                        r["categoria"] or "Otro", r["notas"], c["id"]))
            self.refrescar_coords()
            self.refrescar_proyectos()

    def eliminar_coord(self):
        c = self.coord_sel()
        if c and messagebox.askyesno("Eliminar", f"¿Eliminar «{c['nombre']}»?"):
            self.db.ex("DELETE FROM coordenadas WHERE id=?", (c["id"],))
            self.refrescar_coords()
            self.refrescar_proyectos()

    def _copiar(self, texto, aviso):
        self.clipboard_clear()
        self.clipboard_append(texto)
        self.toast(f"Copiado: {aviso}")

    def copiar_tp(self):
        c = self.coord_sel()
        if c:
            self._copiar(f"/execute in minecraft:{DIM_CMD[c['dimension']]} run tp @s "
                         f"{c['x']} {c['y']} {c['z']}", "comando /tp")

    def copiar_xyz(self):
        c = self.coord_sel()
        if c:
            self._copiar(f"{c['x']} {c['y']} {c['z']}", f"{c['x']} {c['y']} {c['z']}")

    # ════════════════════════════════════════════ página: proyectos
    def _pag_proyectos(self, p):
        self.sub_proy, acc = self.encabezado(p, "Proyectos")
        self.cb_festado = self.combo(acc, ["Sin terminar", "Todos"] + ESTADOS, 14)
        self.cb_festado.set("Sin terminar")
        self.cb_festado.pack(side="left", padx=(0, 8))
        self.cb_festado.bind("<<ComboboxSelected>>", lambda e: self.refrescar_proyectos())
        self.btn(acc, "+  Nuevo", self.nuevo_proyecto, "Primary.TButton").pack(side="left")

        cuerpo = ttk.Frame(p)
        cuerpo.pack(fill="both", expand=True)
        cuerpo.columnconfigure(0, weight=2, uniform="p")
        cuerpo.columnconfigure(1, weight=3, uniform="p")
        cuerpo.rowconfigure(0, weight=1)

        lista = self.tarjeta(cuerpo, padding=8)
        lista.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        self.tv_proy = self.tabla(lista, [("nombre", "  PROYECTO", 140, "w", True),
                                          ("estado", "ESTADO", 92, "w", False),
                                          ("prioridad", "PRIORIDAD", 72, "w", False),
                                          ("progreso", "%  ", 46, "e", False)])
        self.tv_proy.bind("<<TreeviewSelect>>", lambda e: self._sel_proyecto())
        self.tv_proy.bind("<Double-1>", lambda e: self.editar_proyecto())
        self.vacio_proy = ttk.Label(lista, style="Card.Muted.TLabel", justify="center")

        der = ttk.Frame(cuerpo)
        der.grid(row=0, column=1, sticky="nsew")
        der.columnconfigure(0, weight=1)
        der.rowconfigure(1, weight=2)
        der.rowconfigure(2, weight=3)

        cab = self.tarjeta(der, padding=22)
        cab.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        top = ttk.Frame(cab, style="Card.TFrame")
        top.pack(fill="x")
        self.p_titulo = ttk.Label(top, style="Card.H2.TLabel")
        self.p_titulo.pack(side="left")
        self.p_btns = [self.btn(top, "Eliminar", self.eliminar_proyecto, "Danger.TButton"),
                       self.btn(top, "Editar", self.editar_proyecto, "CardGhost.TButton")]
        for b in self.p_btns:
            b.pack(side="right", padx=(4, 0))
        self.p_meta = ttk.Label(cab, style="Card.Muted.TLabel")
        self.p_meta.pack(anchor="w", pady=(4, 0))
        self.p_desc = ttk.Label(cab, style="Card.TLabel", wraplength=560, justify="left")
        self.p_desc.pack(anchor="w", pady=(10, 0))
        prog = ttk.Frame(cab, style="Card.TFrame")
        prog.pack(fill="x", pady=(16, 0))
        self.pb_proy = ttk.Progressbar(prog, maximum=100)
        self.pb_proy.pack(side="left", fill="x", expand=True)
        self.lbl_pct = ttk.Label(prog, style="Card.Bold.TLabel", width=5, anchor="e")
        self.lbl_pct.pack(side="right", padx=(12, 0))

        # tareas
        ct = self.tarjeta(der, "Tareas", padding=18)
        ct.grid(row=1, column=0, sticky="nsew", pady=(0, 14))
        self.sec_tareas = ct.sec
        fila = ttk.Frame(ct, style="Card.TFrame")
        fila.pack(fill="x", pady=(0, 8))
        self.ent_tarea = PhEntry(fila, "Nueva tarea y Enter…")
        self.ent_tarea.pack(side="left", fill="x", expand=True)
        self.ent_tarea.bind("<Return>", lambda e: self.agregar_tarea())
        self.b_tarea = [self.btn(fila, "Añadir", self.agregar_tarea),
                        self.btn(fila, "Quitar", self.eliminar_tarea, "Danger.TButton")]
        for b in self.b_tarea:
            b.pack(side="left", padx=(6, 0))
        self.tv_tareas = self.tabla(ct, [("h", "", 40, "center", False),
                                         ("texto", "", 300, "w", True)], show="", height=3)
        self.tv_tareas.bind("<Double-1>", lambda e: self.toggle_tarea())
        self.tv_tareas.bind("<space>", lambda e: self.toggle_tarea())
        self.tv_tareas.bind("<Delete>", lambda e: self.eliminar_tarea())

        # materiales
        cm = self.tarjeta(der, "Materiales", padding=18)
        cm.grid(row=2, column=0, sticky="nsew")
        self.sec_mat = cm.sec
        fila = ttk.Frame(cm, style="Card.TFrame")
        fila.pack(fill="x", pady=(0, 8))
        self.ent_item = PhEntry(fila, "Ítem…", width=10)
        self.ent_item.pack(side="left", fill="x", expand=True)
        self.ent_cant = PhEntry(fila, "Cantidad: 64, 3st, 1sh", width=19)
        self.ent_cant.pack(side="left", padx=(6, 0))
        for w in (self.ent_item, self.ent_cant):
            w.bind("<Return>", lambda e: self.agregar_material())
        self.b_mat = [self.btn(fila, "Añadir", self.agregar_material),
                      self.btn(fila, "Editar", self.editar_material, "CardGhost.TButton"),
                      self.btn(fila, "Quitar", self.eliminar_material, "Danger.TButton")]
        for b in self.b_mat:
            b.pack(side="left", padx=(6, 0))
        self.tv_mat = self.tabla(cm, [("item", "  ÍTEM", 140, "w", True),
                                      ("necesario", "NECESITO", 100, "e", False),
                                      ("conseguido", "TENGO", 100, "e", False),
                                      ("falta", "FALTA  ", 100, "e", False)], height=3)
        self.tv_mat.bind("<Double-1>", lambda e: self.actualizar_conseguido())
        self.tv_mat.bind("<Delete>", lambda e: self.eliminar_material())

        self.widgets_detalle = [self.ent_tarea, self.ent_item, self.ent_cant,
                                *self.p_btns, *self.b_tarea, *self.b_mat]

    def opciones_coords(self):
        filas = self.db.q("SELECT id,nombre,x,y,z,dimension FROM coordenadas WHERE mundo_id=?"
                          " ORDER BY nombre COLLATE NOCASE", (self.mundo_id,))
        mapa = {"(ninguna)": None}
        for c in filas:
            mapa[f"{c['nombre']}  ({c['x']}, {c['y']}, {c['z']}) {c['dimension']}  #{c['id']}"] = c["id"]
        return mapa

    def campos_proyecto(self, mapa):
        return [("nombre", "Nombre", "text", None),
                [("estado", "Estado", "combo", ESTADOS),
                 ("prioridad", "Prioridad", "combo", PRIORIDADES)],
                ("coord", "Ubicación", "combo", list(mapa)),
                ("descripcion", "Descripción", "multiline", None)]

    def refrescar_proyectos(self):
        if self.mundo_id is None:
            return
        filtro = self.cb_festado.get()
        todos = self.db.q("SELECT * FROM proyectos WHERE mundo_id=?", (self.mundo_id,))
        filas = todos
        if filtro == "Sin terminar":
            filas = [p for p in todos if p["estado"] != "Terminado"]
        elif filtro != "Todos":
            filas = [p for p in todos if p["estado"] == filtro]
        orden_p = {p: i for i, p in enumerate(PRIORIDADES)}
        orden_e = {"En progreso": 0, "Planificado": 1, "Idea": 2, "Pausado": 3, "Terminado": 4}
        filas.sort(key=lambda p: (p["estado"] == "Terminado", orden_p.get(p["prioridad"], 9),
                                  orden_e.get(p["estado"], 9), p["nombre"].lower()))
        tv = self.tv_proy
        tv.delete(*tv.get_children())
        for p in filas:
            pct = 100 if p["estado"] == "Terminado" else self.db.progreso(p["id"])
            tv.insert("", "end", iid=str(p["id"]),
                      tags=("Terminado",) if p["estado"] == "Terminado" else (),
                      values=(f"  {p['nombre']}", p["estado"], p["prioridad"], f"{pct}%  "))
        if self.proyecto_id and tv.exists(str(self.proyecto_id)):
            tv.selection_set(str(self.proyecto_id))
        else:
            self.proyecto_id = None

        activos = sum(1 for p in todos if p["estado"] == "En progreso")
        self.sub_proy.config(text=f"{len(todos)} proyecto{'s' if len(todos) != 1 else ''}"
                                  f"  ·  {activos} en progreso")
        if filas:
            self.vacio_proy.place_forget()
        else:
            self.vacio_proy.config(text="No hay proyectos aquí todavía.\n\nCrea uno con «+ Nuevo»."
                                   if not todos else "Ningún proyecto con este filtro.")
            self.vacio_proy.place(relx=0.5, rely=0.42, anchor="center")
        self.mostrar_proyecto()
        self.actualizar_estado()

    def _sel_proyecto(self):
        sel = self.tv_proy.selection()
        nuevo = int(sel[0]) if sel else None
        if nuevo != self.proyecto_id:
            self.proyecto_id = nuevo
            self.mostrar_proyecto()

    def mostrar_proyecto(self):
        p = self.db.uno("SELECT * FROM proyectos WHERE id=?", (self.proyecto_id,)) \
            if self.proyecto_id else None
        self.tv_tareas.delete(*self.tv_tareas.get_children())
        self.tv_mat.delete(*self.tv_mat.get_children())
        for w in self.widgets_detalle:
            w.state(["!disabled"] if p else ["disabled"])
        if not p:
            self.p_titulo.config(text="Ningún proyecto seleccionado")
            self.p_meta.config(text="Elige uno de la lista o crea uno nuevo.")
            self.p_desc.config(text="")
            self.pb_proy["value"] = 0
            self.lbl_pct.config(text="")
            self.sec_tareas.config(text="TAREAS")
            self.sec_mat.config(text="MATERIALES")
            return
        self.p_titulo.config(text=p["nombre"])
        meta = [p["estado"], f"Prioridad {p['prioridad'].lower()}"]
        if p["coord_id"]:
            c = self.db.uno("SELECT * FROM coordenadas WHERE id=?", (p["coord_id"],))
            if c:
                meta.append(f"{c['nombre']} ({c['x']}, {c['y']}, {c['z']})")
        self.p_meta.config(text="  ·  ".join(meta))
        self.p_desc.config(text=p["descripcion"] or "")

        tareas = self.db.q("SELECT * FROM tareas WHERE proyecto_id=? ORDER BY hecha, id", (p["id"],))
        for t in tareas:
            self.tv_tareas.insert("", "end", iid=str(t["id"]),
                                  values=("✓" if t["hecha"] else "○", t["texto"]),
                                  tags=("hecha",) if t["hecha"] else ())
        hechas = sum(t["hecha"] for t in tareas)
        self.sec_tareas.config(text=f"TAREAS  ·  {hechas}/{len(tareas)}" if tareas else "TAREAS")

        mats = self.db.q("SELECT * FROM materiales WHERE proyecto_id=? ORDER BY item COLLATE NOCASE",
                         (p["id"],))
        listos = 0
        for m in mats:
            falta = max(0, m["necesario"] - m["conseguido"])
            listos += falta == 0
            self.tv_mat.insert("", "end", iid=str(m["id"]),
                               values=(f"  {m['item']}", fmt_stacks(m["necesario"]),
                                       fmt_stacks(m["conseguido"]),
                                       ("✓" if falta == 0 else fmt_stacks(falta)) + "  "),
                               tags=("completo",) if falta == 0 else ())
        self.sec_mat.config(text=f"MATERIALES  ·  {listos}/{len(mats)}" if mats else "MATERIALES")
        pct = 100 if p["estado"] == "Terminado" else self.db.progreso(p["id"])
        self.pb_proy["value"] = pct
        self.lbl_pct.config(text=f"{pct}%")

    def nuevo_proyecto(self):
        mapa = self.opciones_coords()
        f = Formulario(self, "Nuevo proyecto", self.campos_proyecto(mapa),
                       {"estado": "Idea", "prioridad": "Media"}, boton="Crear")
        if f.resultado:
            r = f.resultado
            self.proyecto_id = self.db.ex(
                "INSERT INTO proyectos(mundo_id,nombre,estado,prioridad,descripcion,coord_id)"
                " VALUES (?,?,?,?,?,?)",
                (self.mundo_id, r["nombre"], r["estado"], r["prioridad"],
                 r["descripcion"], mapa.get(r["coord"])))
            if self.cb_festado.get() not in ("Todos", "Sin terminar"):
                self.cb_festado.set("Todos")
            self.refrescar_proyectos()

    def editar_proyecto(self):
        if not self.proyecto_id:
            return
        p = dict(self.db.uno("SELECT * FROM proyectos WHERE id=?", (self.proyecto_id,)))
        mapa = self.opciones_coords()
        p["coord"] = next((k for k, v in mapa.items() if v == p["coord_id"]), "(ninguna)")
        f = Formulario(self, "Editar proyecto", self.campos_proyecto(mapa), p)
        if f.resultado:
            r = f.resultado
            self.db.ex("UPDATE proyectos SET nombre=?,estado=?,prioridad=?,descripcion=?,coord_id=?"
                       " WHERE id=?",
                       (r["nombre"], r["estado"], r["prioridad"], r["descripcion"],
                        mapa.get(r["coord"]), self.proyecto_id))
            self.refrescar_proyectos()
            self.detalle_coord()

    def eliminar_proyecto(self):
        if not self.proyecto_id:
            return
        p = self.db.uno("SELECT nombre FROM proyectos WHERE id=?", (self.proyecto_id,))
        if messagebox.askyesno("Eliminar proyecto",
                               f"¿Eliminar «{p['nombre']}» con sus tareas y materiales?"):
            self.db.ex("DELETE FROM proyectos WHERE id=?", (self.proyecto_id,))
            self.proyecto_id = None
            self.refrescar_proyectos()

    def agregar_tarea(self):
        texto = self.ent_tarea.get().strip()
        if not (texto and self.proyecto_id):
            return
        self.db.ex("INSERT INTO tareas(proyecto_id,texto) VALUES (?,?)", (self.proyecto_id, texto))
        self.ent_tarea.limpiar()
        self.refrescar_proyectos()

    def toggle_tarea(self):
        sel = self.tv_tareas.selection()
        if sel:
            self.db.ex("UPDATE tareas SET hecha = 1 - hecha WHERE id=?", (int(sel[0]),))
            self.refrescar_proyectos()

    def eliminar_tarea(self):
        sel = self.tv_tareas.selection()
        if sel:
            self.db.ex("DELETE FROM tareas WHERE id=?", (int(sel[0]),))
            self.refrescar_proyectos()

    def agregar_material(self):
        if not self.proyecto_id:
            return
        item = self.ent_item.get().strip()
        if not item:
            self.ent_item.focus_set()
            return
        try:
            cant = parse_cantidad(self.ent_cant.get() or "1")
        except ValueError:
            messagebox.showerror("Cantidad inválida", "Ejemplos válidos: 200, 3st, 1sh+5st")
            return
        existente = self.db.uno("SELECT id FROM materiales WHERE proyecto_id=? AND item=? "
                                "COLLATE NOCASE", (self.proyecto_id, item))
        if existente:
            self.db.ex("UPDATE materiales SET necesario = necesario + ? WHERE id=?",
                       (cant, existente["id"]))
        else:
            self.db.ex("INSERT INTO materiales(proyecto_id,item,necesario) VALUES (?,?,?)",
                       (self.proyecto_id, item, cant))
        self.ent_cant.limpiar()
        self.ent_item.limpiar()
        self.refrescar_proyectos()
        self.ent_item.focus_set()

    def _material_sel(self):
        sel = self.tv_mat.selection()
        return self.db.uno("SELECT * FROM materiales WHERE id=?", (int(sel[0]),)) if sel else None

    def actualizar_conseguido(self):
        m = self._material_sel()
        if not m:
            return
        f = Formulario(self, m["item"],
                       [("valor", f"Tienes {fmt_stacks(m['conseguido'])} de "
                                  f"{fmt_stacks(m['necesario'])}.  Escribe el total, o +N para sumar",
                         "text", None)], {"valor": "+"}, boton="Actualizar")
        if not f.resultado:
            return
        r = f.resultado["valor"].strip()
        if r in ("", "+"):
            return
        try:
            nuevo = m["conseguido"] + parse_cantidad(r[1:]) if r.startswith("+") else parse_cantidad(r)
        except ValueError:
            messagebox.showerror("Cantidad inválida", "Ejemplos válidos: 200, 3st, +64, +1sh")
            return
        self.db.ex("UPDATE materiales SET conseguido=? WHERE id=?", (nuevo, m["id"]))
        self.refrescar_proyectos()

    def editar_material(self):
        m = self._material_sel()
        if not m:
            return
        f = Formulario(self, "Editar material",
                       [("item", "Ítem", "text", None),
                        [("necesario", "Necesito", "cantidad", None),
                         ("conseguido", "Tengo", "cantidad", None)]], dict(m))
        if f.resultado:
            r = f.resultado
            self.db.ex("UPDATE materiales SET item=?, necesario=?, conseguido=? WHERE id=?",
                       (r["item"], r["necesario"], r["conseguido"], m["id"]))
            self.refrescar_proyectos()

    def eliminar_material(self):
        m = self._material_sel()
        if m:
            self.db.ex("DELETE FROM materiales WHERE id=?", (m["id"],))
            self.refrescar_proyectos()

    # ════════════════════════════════════════════ página: listas de materiales
    UNIDADES = {"stacks": 64, "shulkers": 1728, "unidades": 1}

    def _pag_listas(self, p):
        self.sub_listas, acc = self.encabezado(p, "Listas de materiales",
                                               "Arma tu lista y tilda lo que ya conseguiste")
        self.btn(acc, "+  Nueva lista", self.nueva_lista, "Primary.TButton").pack(side="left")

        cuerpo = ttk.Frame(p)
        cuerpo.pack(fill="both", expand=True)
        cuerpo.columnconfigure(0, weight=2, uniform="l")
        cuerpo.columnconfigure(1, weight=3, uniform="l")
        cuerpo.rowconfigure(0, weight=1)

        izq = self.tarjeta(cuerpo, padding=8)
        izq.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        self.tv_listas = self.tabla(izq, [("nombre", "  LISTA", 150, "w", True),
                                          ("progreso", "TILDADOS  ", 96, "e", False)])
        self.tv_listas.bind("<<TreeviewSelect>>", lambda e: self._sel_lista())
        self.tv_listas.bind("<Double-1>", lambda e: self.renombrar_lista())
        self.tv_listas.bind("<Delete>", lambda e: self.eliminar_lista())
        self.vacio_listas = ttk.Label(izq, style="Card.Muted.TLabel", justify="center")

        der = ttk.Frame(cuerpo)
        der.grid(row=0, column=1, sticky="nsew")
        der.columnconfigure(0, weight=1)
        der.rowconfigure(2, weight=1)

        cab = self.tarjeta(der, padding=22)
        cab.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        top = ttk.Frame(cab, style="Card.TFrame")
        top.pack(fill="x")
        self.l_titulo = ttk.Label(top, style="Card.H2.TLabel")
        self.l_titulo.pack(side="left")
        self.l_btns = [self.btn(top, "Eliminar", self.eliminar_lista, "Danger.TButton"),
                       self.btn(top, "Renombrar", self.renombrar_lista, "CardGhost.TButton")]
        for b in self.l_btns:
            b.pack(side="right", padx=(4, 0))
        prog = ttk.Frame(cab, style="Card.TFrame")
        prog.pack(fill="x", pady=(14, 0))
        self.pb_lista = ttk.Progressbar(prog, maximum=100)
        self.pb_lista.pack(side="left", fill="x", expand=True)
        self.l_pct = ttk.Label(prog, style="Card.Bold.TLabel", width=18, anchor="e")
        self.l_pct.pack(side="right", padx=(12, 0))

        alta = self.tarjeta(der, "Agregar material", padding=18)
        alta.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        fila = ttk.Frame(alta, style="Card.TFrame")
        fila.pack(fill="x")
        self.l_mat = self.combo(fila, [], 30, readonly=False)
        self.l_mat.pack(side="left", fill="x", expand=True)
        self.l_cant = PhEntry(fila, "Cantidad", width=9)
        self.l_cant.pack(side="left", padx=(6, 0))
        self.l_unidad = self.combo(fila, list(self.UNIDADES), 10)
        self.l_unidad.set("stacks")
        self.l_unidad.pack(side="left", padx=(6, 0))
        self.l_add = self.btn(fila, "Añadir", self.agregar_linea, "Primary.TButton")
        self.l_add.pack(side="left", padx=(6, 0))
        previa = ttk.Frame(alta, style="Card.TFrame")
        previa.pack(fill="x", pady=(10, 0))
        # Imagen vacía de 32x32: sin imagen, Tk mediría width/height en líneas de texto
        # y el recuadro taparía toda la lista.
        self._foto_vacia = tk.PhotoImage(width=32, height=32)
        self.l_foto = tk.Label(previa, image=self._foto_vacia, bg=self.c["surface"], bd=0)
        self.l_foto.pack(side="left", padx=(0, 10))
        self.l_vista = ttk.Label(previa, style="Card.Muted.TLabel", wraplength=600, justify="left")
        self.l_vista.pack(side="left", anchor="w")
        self.l_mat.bind("<KeyRelease>", self._teclear_material)
        self.l_mat.bind("<<ComboboxSelected>>", lambda e: self._vista_previa())
        self.l_mat.bind("<Return>", lambda e: self.l_cant.focus_set())
        self.l_cant.bind("<KeyRelease>", lambda e: self._vista_previa())
        self.l_cant.bind("<Return>", lambda e: self.agregar_linea())
        self.l_unidad.bind("<<ComboboxSelected>>", lambda e: self._vista_previa())

        lista = self.tarjeta(der, padding=0)
        lista.grid(row=2, column=0, sticky="nsew")
        self.canvas_lista = tk.Canvas(lista, highlightthickness=0, bd=0, bg=self.c["surface"])
        self.canvas_lista.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(lista, orient="vertical", command=self.canvas_lista.yview)
        self.canvas_lista.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.filas = ttk.Frame(self.canvas_lista, style="Card.TFrame")
        self._win_filas = self.canvas_lista.create_window(0, 0, window=self.filas, anchor="nw")
        self.filas.bind("<Configure>", lambda e: self.canvas_lista.configure(
            scrollregion=self.canvas_lista.bbox("all")))
        self.canvas_lista.bind("<Configure>", lambda e: self.canvas_lista.itemconfigure(
            self._win_filas, width=e.width))
        self.vacio_items = ttk.Label(lista, style="Card.Muted.TLabel", justify="center")

    def _rueda(self, e):
        if not hasattr(self, "canvas_lista") or getattr(self, "pagina", "") != "listas":
            return
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return
        if w is not None and str(w).startswith(str(self.canvas_lista)):
            self.canvas_lista.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def _sondear_iconos(self):
        self.iconos.sondear()
        self.after(250, self._sondear_iconos)

    def _conteo(self, lid):
        r = self.db.uno("SELECT COUNT(*) AS t, COALESCE(SUM(hecha),0) AS h"
                        " FROM lista_items WHERE lista_id=?", (lid,))
        return r["h"], r["t"]

    def refrescar_listas(self):
        if self.mundo_id is None or not hasattr(self, "tv_listas"):
            return
        listas = self.db.q("SELECT * FROM listas WHERE mundo_id=? ORDER BY id", (self.mundo_id,))
        if self.lista_id and not any(l["id"] == self.lista_id for l in listas):
            self.lista_id = None
        if self.lista_id is None and listas:
            self.lista_id = listas[0]["id"]
        tv = self.tv_listas
        tv.delete(*tv.get_children())
        for l in listas:
            h, t = self._conteo(l["id"])
            tv.insert("", "end", iid=str(l["id"]),
                      values=(f"  {l['nombre']}", f"{h}/{t}  " if t else "—  "))
        if self.lista_id:
            tv.selection_set(str(self.lista_id))
        n = len(listas)
        self.sub_listas.config(text=f"{n} lista{'s' if n != 1 else ''}" if n
                               else "Todavía no tienes listas")
        if listas:
            self.vacio_listas.place_forget()
        else:
            self.vacio_listas.config(text="Todavía no hay listas.\n\nCrea una con «+ Nueva lista».\n"
                                          "Ej.: «Granja de hierro», «Portal al Nether»")
            self.vacio_listas.place(relx=0.5, rely=0.42, anchor="center")
        self._mostrar_lista()

    def _sel_lista(self):
        sel = self.tv_listas.selection()
        nuevo = int(sel[0]) if sel else None
        if nuevo != self.lista_id:
            self.lista_id = nuevo
            self._mostrar_lista()

    def _mostrar_lista(self):
        l = self.db.uno("SELECT * FROM listas WHERE id=?", (self.lista_id,)) \
            if self.lista_id else None
        for w in [*self.l_btns, self.l_mat, self.l_cant, self.l_unidad, self.l_add]:
            w.state(["!disabled"] if l else ["disabled"])
        if not l:
            self.l_titulo.config(text="Ninguna lista seleccionada")
            self.pb_lista["value"] = 0
            self.l_pct.config(text="")
            self.l_vista.config(text="")
        else:
            self.l_titulo.config(text=l["nombre"])
            h, t = self._conteo(l["id"])
            pct = round(100 * h / t) if t else 0
            self.pb_lista["value"] = pct
            self.l_pct.config(text=f"{h} de {t}  ·  {pct}%" if t else "Sin materiales")
            self._vista_previa()
        self.refrescar_items()

    def refrescar_items(self):
        if not hasattr(self, "filas"):
            return
        c = self.c
        for w in self.filas.winfo_children():
            w.destroy()
        self.canvas_lista.configure(bg=c["surface"])
        items = self.db.q("SELECT * FROM lista_items WHERE lista_id=? ORDER BY hecha, id",
                          (self.lista_id or -1,))
        if not items:
            self.vacio_items.config(text="Esta lista está vacía.\n\nEscribe un material arriba y «Añadir»."
                                    if self.lista_id else "Crea o elige una lista para empezar.")
            self.vacio_items.place(relx=0.5, rely=0.42, anchor="center")
            return
        self.vacio_items.place_forget()
        for it in items:
            self._fila_item(it)

    def _imagen_item(self, clave):
        if not clave:
            return None
        return self.iconos.obtener(clave, catalogo.rutas_textura(clave))

    @staticmethod
    def _bloque_de(it):
        """Bloque del catálogo para un renglón: por su id o, si es viejo/libre, por su nombre."""
        return (catalogo.entrada(it["clave"]) if it["clave"] else None) or catalogo.resolver(it["texto"])

    def _fila_item(self, it):
        c = self.c
        hecha = bool(it["hecha"])
        ent = self._bloque_de(it)
        fila = ttk.Frame(self.filas, style="Card.TFrame", padding=(16, 9))
        fila.pack(fill="x")

        chk = tk.Label(fila, text="☑" if hecha else "☐", bg=c["surface"],
                       fg=c["accent"] if hecha else c["muted"], font=self.F(15), cursor="hand2")
        chk.pack(side="left", padx=(0, 14))
        chk.bind("<Button-1>", lambda e, i=it["id"]: self.alternar_linea(i))

        # a la derecha: imagen (al final del renglón), quitar y cantidad
        caja = tk.Frame(fila, width=44, height=44, bg=c["surface"])
        caja.pack(side="right", padx=(10, 0))
        caja.pack_propagate(False)
        img = self._imagen_item(it["clave"]) or self._imagen_item(ent[0] if ent else "")
        if img is not None:
            tk.Label(caja, image=img, bg=c["surface"], bd=0).place(relx=0.5, rely=0.5,
                                                                   anchor="center")
        else:  # renglón viejo con un nombre que no es ningún bloque
            tk.Label(caja, text="?", bg=c["surface"], fg=c["muted"],
                     font=self.F(14, "bold")).place(relx=0.5, rely=0.5, anchor="center")
        quitar = tk.Label(fila, text="✕", bg=c["surface"], fg=c["muted"], font=self.F(10),
                          cursor="hand2")
        quitar.pack(side="right", padx=(12, 0))
        quitar.bind("<Button-1>", lambda e, i=it["id"]: self.eliminar_linea(i))
        qty = ttk.Label(fila, text=fmt_stacks(it["necesario"]), style="Card.MonoSm.TLabel")
        qty.pack(side="right", padx=(14, 0))

        txt = ttk.Frame(fila, style="Card.TFrame")
        txt.pack(side="left", fill="x", expand=True)
        nombre = ttk.Label(txt, text=it["texto"], style="Card.TLabel",
                           font=self.f_tachado if hecha else self.F(10, "bold"),
                           foreground=c["muted"] if hecha else c["text"])
        nombre.pack(anchor="w")
        if ent:
            sub_txt = ent[2]
        else:
            sub_txt = "Material libre"
        sub = ttk.Label(txt, text=sub_txt, style="Card.Muted.TLabel")
        sub.pack(anchor="w")

        for w in (fila, txt, nombre, sub, qty):
            w.bind("<Double-1>", lambda e, i=it["id"]: self.editar_linea(i))
        ttk.Separator(self.filas).pack(fill="x")

    def _teclear_material(self, e):
        if e.keysym in ("Return", "Tab", "Escape", "Up", "Down", "Left", "Right", "Shift_L",
                        "Shift_R", "Control_L", "Control_R"):
            return
        cands = catalogo.buscar(self.l_mat.get(), 10)
        self.l_mat["values"] = [x[1] for x in cands]
        self._vista_previa()

    def _vista_previa(self):
        texto = self.l_mat.get().strip()
        partes = []
        ent = catalogo.resolver(texto) if texto else None
        if texto:
            if ent:
                partes.append(ent[1] if ent[1] == ent[2] else f"{ent[1]}  ·  {ent[2]}")
            else:
                partes.append("No encuentro ese bloque: probá con otro nombre")
        foto = self._imagen_item(ent[0]) if ent else None
        self.l_foto.configure(image=foto or self._foto_vacia, bg=self.c["surface"])
        self.l_foto.image = foto
        try:
            n = math.floor(float(self.l_cant.get().replace(",", ".") or "0"))
            total = n * self.UNIDADES.get(self.l_unidad.get(), 1)
        except (ValueError, OverflowError):
            total = 0
        if total > 0:
            partes.append(f"{fmt_stacks(total)}  ({total:,} ítems)".replace(",", "."))
        self.l_vista.config(text="   →   ".join(partes))

    def agregar_linea(self):
        if not self.lista_id:
            messagebox.showinfo("Sin lista", "Primero crea una lista con «+ Nueva lista».", parent=self)
            return
        texto = self.l_mat.get().strip()
        if not texto:
            self.l_mat.focus_set()
            return
        try:
            n = math.floor(float(self.l_cant.get().replace(",", ".") or "0"))
        except (ValueError, OverflowError):
            messagebox.showerror("Cantidad inválida", "Escribe un número, por ejemplo 3, 1 o 12.",
                                 parent=self)
            return
        total = n * self.UNIDADES.get(self.l_unidad.get(), 1)
        if total <= 0:
            messagebox.showerror("Cantidad inválida", "La cantidad tiene que ser mayor que cero.",
                                 parent=self)
            return
        ent = catalogo.resolver(texto)
        if not ent:
            messagebox.showerror("Bloque no encontrado",
                                 f"No encontré «{texto}» entre los bloques.\n"
                                 "Probá con otro nombre (en español o en inglés).", parent=self)
            self.l_mat.focus_set()
            return
        nombre, clave = ent[1], ent[0]
        existente = self.db.uno("SELECT id FROM lista_items WHERE lista_id=? AND clave=?",
                                (self.lista_id, clave))
        if existente:
            self.db.ex("UPDATE lista_items SET necesario = necesario + ? WHERE id=?",
                       (total, existente["id"]))
        else:
            self.db.ex("INSERT INTO lista_items(lista_id,texto,clave,necesario) VALUES (?,?,?,?)",
                       (self.lista_id, nombre, clave, total))
        self.l_mat.set("")
        self.l_cant.limpiar()
        self.l_mat.focus_set()
        self.refrescar_listas()
        self.toast(f"Añadido: {nombre}")

    def alternar_linea(self, lid):
        self.db.ex("UPDATE lista_items SET hecha = 1 - hecha WHERE id=?", (lid,))
        self.refrescar_listas()

    def eliminar_linea(self, lid):
        self.db.ex("DELETE FROM lista_items WHERE id=?", (lid,))
        self.refrescar_listas()

    def editar_linea(self, lid):
        it = self.db.uno("SELECT * FROM lista_items WHERE id=?", (lid,))
        if not it:
            return
        f = Formulario(self, "Editar material",
                       [("item", "Material", "text", None),
                        ("necesario", "Cantidad", "cantidad", None)],
                       {"item": it["texto"], "necesario": it["necesario"]})
        if f.resultado:
            r = f.resultado
            ent = catalogo.resolver(r["item"])
            if not ent:
                messagebox.showerror("Bloque no encontrado",
                                     f"No encontré «{r['item']}» entre los bloques.", parent=self)
                return
            nombre, clave = ent[1], ent[0]
            self.db.ex("UPDATE lista_items SET texto=?, clave=?, necesario=? WHERE id=?",
                       (nombre, clave, r["necesario"], lid))
            self.refrescar_listas()

    def nueva_lista(self):
        if self.mundo_id is None:
            return
        f = Formulario(self, "Nueva lista", [("nombre", "Nombre", "text", None)],
                       {"nombre": ""}, boton="Crear")
        if f.resultado:
            self.lista_id = self.db.ex("INSERT INTO listas(mundo_id,nombre) VALUES (?,?)",
                                       (self.mundo_id, f.resultado["nombre"]))
            self.refrescar_listas()

    def renombrar_lista(self):
        if not self.lista_id:
            return
        l = self.db.uno("SELECT * FROM listas WHERE id=?", (self.lista_id,))
        f = Formulario(self, "Renombrar lista", [("nombre", "Nombre", "text", None)],
                       {"nombre": l["nombre"]})
        if f.resultado:
            self.db.ex("UPDATE listas SET nombre=? WHERE id=?",
                       (f.resultado["nombre"], self.lista_id))
            self.refrescar_listas()

    def eliminar_lista(self):
        if not self.lista_id:
            return
        l = self.db.uno("SELECT nombre FROM listas WHERE id=?", (self.lista_id,))
        if messagebox.askyesno("Eliminar lista", f"¿Eliminar «{l['nombre']}» con todos sus materiales?"):
            self.db.ex("DELETE FROM listas WHERE id=?", (self.lista_id,))
            self.lista_id = None
            self.refrescar_listas()

    # ════════════════════════════════════════════ página: ruta Nether
    def _pag_nether(self, p):
        self.encabezado(p, "Ruta Nether", "Trazá el camino entre dos puntos, bloque por bloque")
        g = ttk.Frame(p)
        g.pack(fill="both", expand=True)
        g.columnconfigure(0, weight=2, uniform="n")
        g.columnconfigure(1, weight=3, uniform="n")
        g.rowconfigure(0, weight=1)

        izq = self.tarjeta(g, "Puntos", padding=22)
        izq.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        ttk.Label(izq, text="Punto A (inicio)", style="Card.Muted.TLabel").pack(anchor="w")
        fa = ttk.Frame(izq, style="Card.TFrame")
        fa.pack(fill="x", pady=(4, 14))
        self.nt_ax = self.campo(fa, "X", 10, 0)
        self.nt_az = self.campo(fa, "Z", 10, 1)
        ttk.Label(izq, text="Punto B (destino)", style="Card.Muted.TLabel").pack(anchor="w")
        fb = ttk.Frame(izq, style="Card.TFrame")
        fb.pack(fill="x", pady=(4, 14))
        self.nt_bx = self.campo(fb, "X", 10, 0)
        self.nt_bz = self.campo(fb, "Z", 10, 1)
        self.nt_ow = tk.BooleanVar(value=False)
        tk.Checkbutton(izq, text="Son del Overworld (÷ 8)", variable=self.nt_ow,
                       bg=self.c["surface"], fg=self.c["text"], activebackground=self.c["surface"],
                       activeforeground=self.c["text"], selectcolor=self.c["surface"],
                       highlightthickness=0, bd=0, font=self.F(10)).pack(anchor="w")
        ttk.Label(izq, text="Tipo de camino", style="Card.Muted.TLabel").pack(anchor="w", pady=(14, 4))
        self.nt_modo = self.combo(izq, ["Recta", "Diagonal primero"], 24)
        self.nt_modo.set("Recta")
        self.nt_modo.pack(fill="x")
        self.btn(izq, "Trazar ruta", self.trazar_ruta, "Primary.TButton").pack(anchor="w", pady=(18, 0))

        der = ttk.Frame(g)
        der.grid(row=0, column=1, sticky="nsew")
        der.columnconfigure(0, weight=1)
        der.rowconfigure(0, weight=3)
        der.rowconfigure(1, weight=2)
        mapa = self.tarjeta(der, "Mapa", padding=12)
        mapa.grid(row=0, column=0, sticky="nsew", pady=(0, 14))
        self.cv_nether = tk.Canvas(mapa, highlightthickness=0, bd=0, bg=self.c["surface"], height=300)
        self.cv_nether.pack(fill="both", expand=True)
        self.cv_nether.bind("<Configure>", lambda e: self._dibujar_nether())
        guia = self.tarjeta(der, "Guía paso a paso", padding=16)
        guia.grid(row=1, column=0, sticky="nsew")
        self.tx_guia = tk.Text(guia, height=8, wrap="word", bd=0, highlightthickness=0,
                               bg=self.c["surface"], fg=self.c["text"], font=self.F(10),
                               padx=4, pady=4)
        self.tx_guia.pack(fill="both", expand=True)
        self._nt_path, self._nt_pasos = [], []
        self._escribir_guia()

    def trazar_ruta(self):
        try:
            a = (int(self.nt_ax.get()), int(self.nt_az.get()))
            b = (int(self.nt_bx.get()), int(self.nt_bz.get()))
        except ValueError:
            messagebox.showerror("Coordenadas", "Completá X y Z de A y de B con números enteros.",
                                 parent=self)
            return
        origen = ""
        if self.nt_ow.get():
            a = (a[0] // 8, a[1] // 8)
            b = (b[0] // 8, b[1] // 8)
            origen = " (convertido desde Overworld, ÷ 8)"
        self._nt_a, self._nt_b, self._nt_origen = a, b, origen
        if self.nt_modo.get().startswith("Diag"):
            self._nt_path = ruta_diagonal(a, b)
        else:
            self._nt_path = ruta_recta(a, b)
        self._nt_pasos = instrucciones(self._nt_path)
        self._dibujar_nether()
        self._escribir_guia()

    def _escribir_guia(self):
        if not hasattr(self, "tx_guia"):
            return
        t = self.tx_guia
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not self._nt_path:
            t.insert("1.0", "Ingresá los puntos A y B y tocá «Trazar ruta». "
                            "La guía te va a decir cuántos bloques avanzar en cada dirección.")
        else:
            a, b = self._nt_a, self._nt_b
            lineas = [f"Nether: A ({a[0]}, {a[1]}) → B ({b[0]}, {b[1]}){self._nt_origen}"]
            if not self._nt_pasos:
                lineas.append("A y B son el mismo punto.")
            for i, (direccion, n, fin) in enumerate(self._nt_pasos, 1):
                bloques = "bloque" if n == 1 else "bloques"
                lineas.append(f"{i}. Avanzá {n} {bloques} hacia el {direccion}"
                              f" → llegás a ({fin[0]}, {fin[1]})")
            lineas.append(f"Total: {len(self._nt_path) - 1} movimientos.")
            t.insert("1.0", "\n".join(lineas))
        t.configure(state="disabled")

    def _dibujar_nether(self):
        if not hasattr(self, "cv_nether"):
            return
        cv, c = self.cv_nether, self.c
        cv.delete("all")
        cv.configure(bg=c["surface"])
        W, H = cv.winfo_width(), cv.winfo_height()
        if W < 80 or H < 80:
            return
        path = self._nt_path
        if not path:
            cv.create_text(W / 2, H / 2, text="Todavía no hay ruta trazada",
                           fill=c["muted"], font=self.F(11))
            return
        xs = [p[0] for p in path]
        zs = [p[1] for p in path]
        pad = 2
        minx, minz = min(xs) - pad, min(zs) - pad
        cols = max(xs) - min(xs) + 1 + 2 * pad
        rows = max(zs) - min(zs) + 1 + 2 * pad
        cell = max(3, min((W - 60) // cols, (H - 60) // rows, 40))
        ox = (W - cols * cell) // 2
        oy = (H - rows * cell) // 2
        linea = c.get("border", c["muted"])

        def px(x, z):
            return ox + (x - minx) * cell, oy + (z - minz) * cell

        if cell >= 6:  # con celdas más chicas la cuadrícula sólo ensucia el dibujo
            for i in range(cols + 1):
                cv.create_line(ox + i * cell, oy, ox + i * cell, oy + rows * cell, fill=linea)
            for j in range(rows + 1):
                cv.create_line(ox, oy + j * cell, ox + cols * cell, oy + j * cell, fill=linea)
        for x, z in path:
            x0, y0 = px(x, z)
            cv.create_rectangle(x0, y0, x0 + cell, y0 + cell, fill=c["accent"], outline="")
        for punto, color, letra in ((self._nt_a, "#22c55e", "A"), (self._nt_b, "#ef4444", "B")):
            x0, y0 = px(*punto)
            cv.create_rectangle(x0, y0, x0 + cell, y0 + cell, fill=color, outline="")
            if cell >= 12:
                cv.create_text(x0 + cell / 2, y0 + cell / 2, text=letra, fill="white",
                               font=self.F(max(8, cell // 2), "bold"))
        paso = max(1, -(-cols // 8))
        for x in range(minx, minx + cols, paso):
            x0, _ = px(x, minz)
            cv.create_text(x0 + cell / 2, oy - 10, text=str(x), fill=c["muted"], font=self.F(8))
        for z in range(minz, minz + rows, paso):
            _, y0 = px(minx, z)
            cv.create_text(ox - 8, y0 + cell / 2, text=str(z), fill=c["muted"], anchor="e",
                           font=self.F(8))

    # ════════════════════════════════════════════ actualizaciones
    def buscar_actualizaciones(self):
        if sys.platform != "win32":
            messagebox.showinfo("Actualizaciones",
                                "Las actualizaciones automáticas funcionan en Windows.", parent=self)
            return
        self.toast("Buscando actualizaciones…")
        q = queue.Queue()

        def tarea():
            try:
                q.put(("ok", consultar_actualizacion()))
            except Exception as ex:
                q.put(("error", str(ex)))
        threading.Thread(target=tarea, daemon=True).start()

        def esperar():
            try:
                res = q.get_nowait()
            except queue.Empty:
                self.after(200, esperar)
                return
            self._resultado_actualizacion(res)
        esperar()

    def _resultado_actualizacion(self, res):
        if res[0] == "error":
            messagebox.showerror("Actualizaciones",
                                 f"No pude consultar GitHub. Revisá la conexión.\n\n{res[1]}",
                                 parent=self)
            return
        tag, url = res[1]
        if version_tupla(tag) <= version_tupla(APP_VERSION):
            messagebox.showinfo("Actualizaciones", f"Ya tenés la última versión ({APP_VERSION}).",
                                parent=self)
            return
        if not url:
            messagebox.showinfo("Actualizaciones",
                                f"Hay una versión nueva ({tag}), pero todavía no tiene instalador.",
                                parent=self)
            return
        if messagebox.askyesno("Nueva versión",
                               f"Hay una versión nueva: {tag} (tenés {APP_VERSION}).\n\n"
                               "¿Descargar e instalar ahora? La app se cierra, se actualiza "
                               "y se vuelve a abrir sola."):
            self._descargar_actualizacion(url)

    @staticmethod
    def _instalar_y_reiniciar(instalador, log):
        """Espera a que se cierren todas las ventanas de MC Gestor y recién después instala.
        Así el instalador nunca reemplaza archivos que todavía están en uso."""
        def ps(texto):  # cadena literal para PowerShell (comillas simples)
            return "'" + str(texto).replace("'", "''") + "'"
        args_inst = ps('/LOG="' + str(log) + '"')
        script = (
            "$n = 0; "
            "while ((Get-Process -Name 'MC Gestor' -ErrorAction SilentlyContinue) -and $n -lt 300) "
            "{ Start-Sleep -Milliseconds 200; $n++ }; "
            f"Start-Process -FilePath {ps(instalador)} -ArgumentList "
            f"'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',{args_inst} -Wait"
        )
        # Si el instalador (y la app que vuelve a abrir) heredan las variables _PYI*/_MEIPASS2 de
        # esta app, el .exe nuevo busca python312.dll en la carpeta temporal de la vieja, que ya
        # no existe: ese es el cartel «Failed to load Python DLL». Se lanza con entorno limpio.
        temp = getattr(sys, "_MEIPASS", None)
        env = {}
        for k, v in os.environ.items():
            if k.upper().startswith(("_PYI", "_MEIPASS")):
                continue
            if temp and temp in v:  # p. ej. PATH, TCL_LIBRARY: quitar solo los tramos viejos
                v = os.pathsep.join(x for x in v.split(os.pathsep) if temp not in x)
                if not v:
                    continue
            env[k] = v
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                          "-Command", script], creationflags=0x08000000, env=env)  # sin ventana

    def _descargar_actualizacion(self, url):
        destino = Path(tempfile.gettempdir()) / "MC_Gestor_Setup.exe"
        self.toast("Descargando actualización…")
        q = queue.Queue()

        def tarea():
            try:
                with urllib.request.urlopen(url, timeout=120) as r, open(destino, "wb") as f:
                    shutil.copyfileobj(r, f)
                q.put(None)
            except Exception as ex:
                q.put(str(ex))
        threading.Thread(target=tarea, daemon=True).start()

        def esperar():
            try:
                err = q.get_nowait()
            except queue.Empty:
                self.after(300, esperar)
                return
            if err:
                messagebox.showerror("Actualizaciones", f"No se pudo descargar.\n\n{err}", parent=self)
                return
            # Espera 3 s a que cierre esta app, y después instala en silencio y vuelve a abrir.
            self._instalar_y_reiniciar(destino, APP_DIR / "actualizacion.log")
            self.destroy()
        esperar()

    # ════════════════════════════════════════════ página: herramientas
    def _pag_herramientas(self, p):
        self.encabezado(p, "Herramientas", "Cálculos rápidos para moverte por tu mundo")
        g = ttk.Frame(p)
        g.pack(fill="both", expand=True)
        g.columnconfigure((0, 1), weight=1, uniform="h")

        # Conversor
        c1 = self.tarjeta(g, "Overworld ↔ Nether", padding=24)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 16))
        ttk.Label(c1, text="Cargar lugar guardado", style="Card.Muted.TLabel").pack(anchor="w", pady=(0, 5))
        self.cb_conv = self.combo(c1, [], 30)
        self.cb_conv.pack(fill="x")
        self.cb_conv.bind("<<ComboboxSelected>>", lambda e: self._cargar_conv())
        fila = ttk.Frame(c1, style="Card.TFrame")
        fila.pack(fill="x", pady=(14, 0))
        self.ent_cx = self.campo(fila, "X", 10, 0)
        self.ent_cz = self.campo(fila, "Z", 10, 1)
        b1 = self.btn(fila, "→ Nether", lambda: self.convertir(True))
        b1.grid(row=0, column=2, sticky="s", padx=(0, 6))
        b2 = self.btn(fila, "→ Overworld", lambda: self.convertir(False))
        b2.grid(row=0, column=3, sticky="s")
        self.lbl_conv_t = ttk.Label(c1, text="RESULTADO", style="Card.Sec.TLabel")
        self.lbl_conv_t.pack(anchor="w", pady=(20, 0))
        self.lbl_conv = ttk.Label(c1, text="—", style="Card.MonoAccent.TLabel")
        self.lbl_conv.pack(anchor="w", pady=(3, 0))
        ttk.Label(c1, text="Nether = Overworld ÷ 8. La altura no cambia.",
                  style="Card.Muted.TLabel").pack(anchor="w", pady=(12, 0))

        # Chunks
        c2 = self.tarjeta(g, "Chunk · región · slime", padding=24)
        c2.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 16))
        fila = ttk.Frame(c2, style="Card.TFrame")
        fila.pack(fill="x")
        self.ent_kx = self.campo(fila, "X", 10, 0)
        self.ent_kz = self.campo(fila, "Z", 10, 1)
        self.btn(fila, "Calcular", self.calc_chunk).grid(row=0, column=2, sticky="s")
        for w in (self.ent_kx, self.ent_kz):
            w.bind("<Return>", lambda e: self.calc_chunk())
        tiles = ttk.Frame(c2, style="Card.TFrame")
        tiles.pack(fill="x", pady=(20, 0))
        self.t_chunk = self.tile(tiles, "Chunk", 0)
        self.t_region = self.tile(tiles, "Región", 1)
        self.t_slime = self.tile(tiles, "Slime chunk", 2)
        self.lbl_chunk_extra = ttk.Label(c2, style="Card.Muted.TLabel", wraplength=420, justify="left")
        self.lbl_chunk_extra.pack(anchor="w", pady=(4, 0))

        # Distancia
        c3 = self.tarjeta(g, "Distancia y rumbo", padding=24)
        c3.grid(row=1, column=0, columnspan=2, sticky="nsew")
        form = ttk.Frame(c3, style="Card.TFrame")
        form.pack(fill="x")
        for j, t in enumerate(("", "Lugar guardado", "X", "Y", "Z", "Dimensión")):
            ttk.Label(form, text=t, style="Card.Muted.TLabel").grid(row=0, column=j, sticky="w",
                                                                    padx=(0, 10), pady=(0, 5))
        self.dist = {}
        for fila_n, clave in enumerate(("A", "B"), start=1):
            ttk.Label(form, text=clave, style="Card.Bold.TLabel").grid(row=fila_n, column=0, padx=(0, 12))
            cb = self.combo(form, [], 34)
            cb.grid(row=fila_n, column=1, padx=(0, 10), pady=3)
            cb.bind("<<ComboboxSelected>>", lambda e, k=clave: self._cargar_dist(k))
            ents = []
            for j in range(3):
                en = ttk.Entry(form, width=8)
                en.grid(row=fila_n, column=2 + j, padx=(0, 10), pady=3)
                ents.append(en)
            cd = self.combo(form, DIMENSIONES, 11)
            cd.set("Overworld")
            cd.grid(row=fila_n, column=5, padx=(0, 10), pady=3)
            self.dist[clave] = (cb, ents, cd)
        self.btn(form, "Calcular", self.calc_distancia, "Primary.TButton").grid(
            row=1, column=6, rowspan=2, padx=(8, 0))
        tiles = ttk.Frame(c3, style="Card.TFrame")
        tiles.pack(fill="x", pady=(22, 0))
        self.t_horiz = self.tile(tiles, "Horizontal", 0)
        self.t_3d = self.tile(tiles, "3D", 1)
        self.t_rumbo = self.tile(tiles, "Rumbo", 2)
        self.t_facing = self.tile(tiles, "Facing (F3)", 3)
        self.t_tiempo = self.tile(tiles, "Caminando · corriendo", 4)
        self.lbl_dist_nota = ttk.Label(c3, style="Card.Muted.TLabel")
        self.lbl_dist_nota.pack(anchor="w", pady=(2, 0))

    def refrescar_combos_herr(self):
        if not hasattr(self, "cb_conv"):
            return
        self._coords_herr = self.db.q(
            "SELECT * FROM coordenadas WHERE mundo_id=? ORDER BY nombre COLLATE NOCASE",
            (self.mundo_id,))
        etiquetas = [f"{c['nombre']}  ({c['x']}, {c['y']}, {c['z']}) {c['dimension']}"
                     for c in self._coords_herr]
        for cb in (self.cb_conv, self.dist["A"][0], self.dist["B"][0]):
            cb["values"] = etiquetas
            cb.set("")

    @staticmethod
    def _poner(entry, valor):
        entry.delete(0, "end")
        entry.insert(0, str(valor))

    def _cargar_conv(self):
        c = self._coords_herr[self.cb_conv.current()]
        self._poner(self.ent_cx, c["x"])
        self._poner(self.ent_cz, c["z"])
        if c["dimension"] in ("Overworld", "Nether"):
            self.convertir(c["dimension"] == "Overworld")

    def _leer_int(self, *entries):
        try:
            return [math.floor(float(e.get().replace(",", "."))) for e in entries]
        except ValueError:
            messagebox.showerror("Dato inválido", "Escribe números válidos.")
            return None

    def convertir(self, a_neth):
        v = self._leer_int(self.ent_cx, self.ent_cz)
        if not v:
            return
        x, z = v
        if a_neth:
            rx, rz = a_nether(x, z)
            self.lbl_conv_t.config(text="EN EL NETHER")
        else:
            rx, rz = a_overworld(x, z)
            self.lbl_conv_t.config(text="EN EL OVERWORLD")
        self.lbl_conv.config(text=f"X {rx}    Z {rz}")

    def calc_chunk(self):
        v = self._leer_int(self.ent_kx, self.ent_kz)
        if not v:
            return
        x, z = v
        cx, cz = x >> 4, z >> 4
        self.t_chunk.config(text=f"{cx}, {cz}")
        self.t_region.config(text=f"r.{x >> 9}.{z >> 9}")
        extra = [f"Bloques X {cx * 16}…{cx * 16 + 15},  Z {cz * 16}…{cz * 16 + 15}"]
        seed = semilla_a_int(self.mundo["semilla"] if self.mundo else "")
        if seed is None:
            self.t_slime.config(text="?")
            extra.append("Agrega la semilla del mundo (Editar, en la barra lateral) "
                         "para detectar slime chunks.")
        else:
            es = es_slime_chunk(seed, cx, cz)
            self.t_slime.config(text="Sí" if es else "No")
            cerca = [(dx, dz) for dx in range(-4, 5) for dz in range(-4, 5)
                     if (dx or dz) and es_slime_chunk(seed, cx + dx, cz + dz)]
            if not es and cerca:
                dx, dz = min(cerca, key=lambda d: d[0] ** 2 + d[1] ** 2)
                extra.append(f"El slime chunk más cercano: {cx + dx}, {cz + dz}  "
                             f"(centro en X {(cx + dx) * 16 + 8}, Z {(cz + dz) * 16 + 8})")
            extra.append("Java Edition · los slimes aparecen bajo Y 40.")
        self.lbl_chunk_extra.config(text="\n".join(extra))

    def _cargar_dist(self, clave):
        cb, ents, cd = self.dist[clave]
        c = self._coords_herr[cb.current()]
        for en, val in zip(ents, (c["x"], c["y"], c["z"])):
            self._poner(en, val)
        cd.set(c["dimension"])

    def calc_distancia(self):
        puntos = []
        for clave in ("A", "B"):
            _, ents, cd = self.dist[clave]
            v = self._leer_int(*ents)
            if not v:
                return
            puntos.append((v, cd.get()))
        (a, da), (b, db) = puntos
        nota = []
        if da != db:
            if "End" in (da, db):
                self.lbl_dist_nota.config(text="El End no tiene equivalencia con otras dimensiones.")
                return
            if da == "Nether":
                a = [a[0] * 8, a[1], a[2] * 8]
            else:
                b = [b[0] * 8, b[1], b[2] * 8]
            nota.append("Calculado en escala Overworld.")
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        horiz = math.hypot(dx, dz)
        total = math.sqrt(dx * dx + dy * dy + dz * dz)

        def mmss(s):
            m, s = divmod(int(s), 60)
            return f"{m}:{s:02d}"

        def bl(n):
            return f"{n:,.0f}".replace(",", ".")

        self.t_horiz.config(text=bl(horiz))
        self.t_3d.config(text=bl(total))
        self.t_rumbo.config(text=direccion(dx, dz))
        self.t_facing.config(text=f"{yaw_hacia(dx, dz):.0f}°")
        self.t_tiempo.config(text=f"{mmss(horiz / 4.317)} · {mmss(horiz / 5.612)}")
        nota.append(f"ΔX {dx:+}   ΔY {dy:+}   ΔZ {dz:+}  (bloques; tiempos en min:seg)")
        if da == db == "Overworld" and horiz > 200:
            nota.append(f"Por el Nether serían solo ~{bl(horiz / 8)} bloques.")
        self.lbl_dist_nota.config(text="   ·   ".join(nota))

    # ════════════════════════════════════════════ varios
    def actualizar_estado(self):
        if self.mundo_id is None or not hasattr(self, "tv_proy"):
            return
        nc = self.db.uno("SELECT COUNT(*) n FROM coordenadas WHERE mundo_id=?", (self.mundo_id,))["n"]
        np_ = self.db.uno("SELECT COUNT(*) n FROM proyectos WHERE mundo_id=?", (self.mundo_id,))["n"]
        self.lbl_stats.config(text=f"{nc} lugares  ·  {np_} proyectos")

    def exportar(self):
        ids = [m["id"] for m in self.mundos]
        ruta = filedialog.asksaveasfilename(defaultextension=".json",
                                            initialfile="mc_gestor_copia.json",
                                            filetypes=[("JSON", "*.json")])
        if ruta:
            Path(ruta).write_text(json.dumps(self.db.exportar(ids), ensure_ascii=False, indent=2),
                                  encoding="utf-8")
            self.toast("Copia exportada")

    def importar(self):
        ruta = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not ruta:
            return
        try:
            datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
            nuevos = self.db.importar(datos)
        except (OSError, ValueError, KeyError, TypeError) as e:
            messagebox.showerror("Error al importar", f"El archivo no es válido:\n{e}")
            return
        if nuevos:
            self.cargar_mundos(nuevos[0])
            self.toast(f"{len(nuevos)} mundo(s) importado(s)")

    def ayuda(self):
        messagebox.showinfo("Atajos y consejos", (
            "ATAJOS\n"
            "  Ctrl+N        nuevo (lugar o proyecto)\n"
            "  Ctrl+F        buscar lugares\n"
            "  Ctrl+1 a 5  cambiar de sección\n"
            "  Supr          eliminar lo seleccionado\n"
            "  Doble clic    editar · marcar tarea · sumar material\n\n"
            "CONSEJOS\n"
            "  • En Minecraft Java pulsa F3+C y luego «Pegar F3+C».\n"
            "  • «Copiar /tp» deja el comando listo para el chat.\n"
            "  • Clic en los encabezados de la tabla para ordenar.\n"
            "  • Con la semilla del mundo se detectan slime chunks.\n"
            "  • Exporta una copia de vez en cuando.\n\n"
            f"Tus datos están en:\n{DB_PATH}"))


def main():
    try:  # texto nítido en pantallas con escalado (Windows)
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    App().mainloop()


if __name__ == "__main__":
    main()
