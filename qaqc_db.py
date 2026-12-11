# -*- coding: utf-8 -*-
"""
Base de datos SQLite del proyecto (05_Base_de_datos/qaqc.db).

Guarda los datos de los archivos que se actualizan periodicamente (batch, leyes del laboratorio,
densidad, Round Robin; en mina la BD de leyes, el reporte QAQC y el control externo), el historial de
importaciones (quien, cuando, de que archivo) y una copia de la configuracion (parametros, leyendas,
bitacora, estandares) para poder abrir el proyecto con solo el archivo .db.

Pensada para una carpeta compartida por red:
  * una conexion corta por operacion, escrituras en transacciones breves (BEGIN IMMEDIATE),
  * modo de diario clasico (no WAL, que no es fiable en carpetas de red) y espera de hasta 30 s
    si otro usuario esta escribiendo.

@author: frecines
"""
import contextlib
import getpass
import hashlib
import json
import os
import platform
import sqlite3
import time
from datetime import datetime

import numpy as np
import pandas as pd

ESQUEMA = 1
ESPERA = 30                  # segundos esperando que otro usuario termine de escribir
NOMBRE_DB = "qaqc.db"


def hash_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _usuario():
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001
        return "usuario"


def _ahora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _q(nombre):
    return '"' + str(nombre).replace('"', '""') + '"'


class BaseDatos:
    def __init__(self, ruta):
        self.ruta = os.path.abspath(ruta)
        os.makedirs(os.path.dirname(self.ruta), exist_ok=True)
        self._crear_esquema()

    # ------------------------------------------------------------- conexion
    def _conectar(self):
        con = sqlite3.connect(self.ruta, timeout=ESPERA)
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("PRAGMA synchronous=FULL")
        return con

    @contextlib.contextmanager
    def _escritura(self):
        """Transaccion de escritura: reintenta si la base esta ocupada por otro usuario."""
        con = None
        for intento in range(6):
            con = self._conectar()
            try:
                con.execute("BEGIN IMMEDIATE")
                break
            except sqlite3.OperationalError as e:
                con.close()
                con = None
                if "locked" not in str(e).lower() and "busy" not in str(e).lower():
                    raise
                time.sleep(0.5 * (intento + 1))
        if con is None:
            raise sqlite3.OperationalError("La base de datos esta ocupada por otro usuario; intente de nuevo en unos segundos.")
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    @contextlib.contextmanager
    def _lectura(self):
        con = self._conectar()
        try:
            yield con
        finally:
            con.close()

    # ---------------------------------------------------------- consultas SQL libres (solo lectura)
    LIMITE_SQL = 5000

    def consulta_sql(self, texto, limite=None):
        """Ejecuta UNA sentencia SELECT (o WITH ... SELECT) de solo lectura. Devuelve (columnas, filas, truncado)."""
        limite = limite or self.LIMITE_SQL
        t = str(texto or "").strip().rstrip(";").strip()
        if not t:
            raise ValueError("Escriba una consulta, por ejemplo: SELECT * FROM archivos")
        if ";" in t:
            raise ValueError("Escriba una sola sentencia (sin «;» en medio).")
        if t.split(None, 1)[0].upper() not in ("SELECT", "WITH"):
            raise ValueError("Solo se permiten consultas de lectura: la sentencia debe empezar con SELECT (o WITH).")
        permitidas = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
        with self._lectura() as con:
            con.execute("PRAGMA query_only=ON")
            con.set_authorizer(lambda accion, a, b, c, d: sqlite3.SQLITE_OK if accion in permitidas else sqlite3.SQLITE_DENY)
            try:
                cur = con.execute(t)
                filas = cur.fetchmany(limite + 1)
                cols = [d[0] for d in (cur.description or [])]
            except sqlite3.Error as e:
                raise ValueError(f"No se pudo ejecutar la consulta: {e}") from None
        return cols, [list(f) for f in filas[:limite]], len(filas) > limite

    def esquema(self):
        """{tabla: [(columna, tipo)]} de las tablas de datos del proyecto (sin las internas de SQLite)."""
        with self._lectura() as con:
            tablas = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            return {t: [(r[1], r[2]) for r in con.execute(f"PRAGMA table_info({_q(t)})")] for t in tablas}

    def _crear_esquema(self):
        with self._escritura() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS meta(clave TEXT PRIMARY KEY, valor TEXT);
            CREATE TABLE IF NOT EXISTS archivos(
                id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, nombre TEXT NOT NULL, hash TEXT, bytes INTEGER,
                filas INTEGER, clase TEXT DEFAULT '', meta TEXT DEFAULT '{}', importado_en TEXT, usuario TEXT, equipo TEXT,
                activo INTEGER DEFAULT 1);
            CREATE INDEX IF NOT EXISTS ix_archivos ON archivos(tipo, nombre, activo);
            CREATE TABLE IF NOT EXISTS config(clave TEXT PRIMARY KEY, valor TEXT, actualizado TEXT, usuario TEXT);
            CREATE TABLE IF NOT EXISTS lab_valores(
                archivo_id INTEGER NOT NULL, fila INTEGER NOT NULL, cod_lab TEXT, variable TEXT, metodo TEXT, valor TEXT);
            CREATE INDEX IF NOT EXISTS ix_lab ON lab_valores(archivo_id);
            """)
            con.execute("INSERT OR IGNORE INTO meta(clave, valor) VALUES('esquema', ?)", (str(ESQUEMA),))

    # ----------------------------------------------------------------- meta
    def meta(self, clave, defecto=None):
        with self._lectura() as con:
            r = con.execute("SELECT valor FROM meta WHERE clave=?", (clave,)).fetchone()
        return r[0] if r else defecto

    def poner_meta(self, **kw):
        with self._escritura() as con:
            for k, v in kw.items():
                con.execute("INSERT INTO meta(clave, valor) VALUES(?, ?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                            (k, "" if v is None else str(v)))

    # ------------------------------------------------------------- archivos
    def archivos(self, tipo=None, activos=True):
        sql = "SELECT id, tipo, nombre, filas, clase, meta, importado_en, usuario, equipo, activo, bytes FROM archivos"
        cond, par = [], []
        if tipo:
            cond.append("tipo=?")
            par.append(tipo)
        if activos:
            cond.append("activo=1")
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        with self._lectura() as con:
            return pd.read_sql_query(sql + " ORDER BY id", con, params=par)

    def nombres(self, tipo):
        return list(self.archivos(tipo)["nombre"])

    def activo_igual(self, tipo, nombre, hash_):
        with self._lectura() as con:
            r = con.execute("SELECT 1 FROM archivos WHERE tipo=? AND nombre=? AND hash=? AND activo=1", (tipo, nombre, hash_)).fetchone()
        return r is not None

    def conocido(self, tipo, nombre, hash_):
        """True si este archivo (mismo nombre y contenido) ya paso por la base, este vigente o no."""
        with self._lectura() as con:
            return con.execute("SELECT 1 FROM archivos WHERE tipo=? AND nombre=? AND hash=?", (tipo, nombre, hash_)).fetchone() is not None

    def registrar_ignorado(self, tipo, nombre, hash_, tamano, motivo):
        with self._escritura() as con:
            con.execute("INSERT INTO archivos(tipo, nombre, hash, bytes, filas, clase, meta, importado_en, usuario, equipo, activo) "
                        "VALUES(?,?,?,?,0,'ignorado',?,?,?,?,0)",
                        (tipo, nombre, hash_, tamano, json.dumps({"motivo": motivo}), _ahora(), _usuario(), platform.node()))

    def _desactivar(self, con, filtro, par):
        ids = [r[0] for r in con.execute(f"SELECT id FROM archivos WHERE activo=1 AND {filtro}", par)]
        for i in ids:
            con.execute("DELETE FROM lab_valores WHERE archivo_id=?", (i,))
            con.execute("UPDATE archivos SET activo=0 WHERE id=?", (i,))
        return ids

    def _tablas_de(self, con, tipo):
        return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ? ESCAPE '\\'", (f"datos\\_{tipo.lower()}%",)).fetchall()]

    def _vaciar_tablas(self, con, tipo):
        for t in self._tablas_de(con, tipo):
            con.execute(f"DROP TABLE IF EXISTS {_q(t)}")

    def desactivar(self, tipo, nombre):
        """Quita un archivo de la base (sus datos se borran; queda el registro en el historial)."""
        with self._escritura() as con:
            ids = self._desactivar(con, "tipo=? AND nombre=?", (tipo, nombre))
            if ids and tipo.lower() not in ("leyes", "labsec_resultados", "labsec_informe", "densresultados"):
                self._vaciar_tablas(con, tipo)
            self._historial(con, tipo, nombre, "quitado")
        return bool(ids)

    def _historial(self, con, tipo, nombre, accion):
        con.execute("INSERT INTO archivos(tipo, nombre, filas, clase, meta, importado_en, usuario, equipo, activo) VALUES(?,?,?,?,?,?,?,?,0)",
                    (tipo, nombre, 0, "evento", json.dumps({"accion": accion}), _ahora(), _usuario(), platform.node()))

    # ------------------------------------------------- tablas de un solo archivo activo
    @staticmethod
    def _tipo_sql(serie):
        if pd.api.types.is_bool_dtype(serie) or pd.api.types.is_integer_dtype(serie):
            return "INTEGER"
        if pd.api.types.is_float_dtype(serie):
            return "REAL"
        return ""                       # sin afinidad: conserva numeros y textos tal como vienen

    @staticmethod
    def _valor(v):
        if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NaT or v is pd.NA:
            return None
        if isinstance(v, (np.integer,)):
            return int(v)
        if isinstance(v, (np.floating,)):
            return None if np.isnan(v) else float(v)
        if isinstance(v, (np.bool_, bool)):
            return int(v)
        if isinstance(v, (int, float, str)):
            return v
        if isinstance(v, (pd.Timestamp, datetime)):
            return v.strftime("%Y-%m-%d %H:%M:%S")
        return str(v)

    def _escribir_df(self, con, tabla, df, archivo_id):
        """Crea `tabla` (reemplazandola) con las filas del DataFrame. Devuelve las columnas de fecha."""
        df = df.copy()
        nombres, usados = [], set()
        for c in df.columns:
            n = str(c)
            while n in usados or n == "":
                n += "_"
            usados.add(n)
            nombres.append(n)
        df.columns = nombres
        fechas = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]
        defs = ", ".join(f"{_q(c)} {self._tipo_sql(df[c])}".strip() for c in df.columns)
        con.execute(f"DROP TABLE IF EXISTS {_q(tabla)}")
        con.execute(f"CREATE TABLE {_q(tabla)}(archivo_id INTEGER, {defs})")
        filas = ([archivo_id] + [self._valor(v) for v in fila] for fila in df.itertuples(index=False, name=None))
        marcas = ",".join("?" * (len(df.columns) + 1))
        con.executemany(f"INSERT INTO {_q(tabla)} VALUES({marcas})", filas)
        return fechas

    def importar_tabla(self, tipo, nombre, df, hash_, tamano, *, extras=None, clase="datos", meta=None):
        """Guarda un archivo de un tipo que solo tiene una version vigente (batch, densidad, Round Robin, BD de mina...).
        La version anterior se reemplaza (queda en el historial). `extras`: {sufijo: DataFrame} para hojas adicionales."""
        with self._escritura() as con:
            self._desactivar(con, "tipo=?", (tipo,))
            self._vaciar_tablas(con, tipo)
            cur = con.execute("INSERT INTO archivos(tipo, nombre, hash, bytes, filas, clase, importado_en, usuario, equipo, activo) "
                              "VALUES(?,?,?,?,?,?,?,?,?,1)", (tipo, nombre, hash_, tamano, len(df), clase, _ahora(), _usuario(), platform.node()))
            aid = cur.lastrowid
            fechas = {"": self._escribir_df(con, f"datos_{tipo.lower()}", df, aid)}
            for suf, d in (extras or {}).items():
                fechas[suf] = self._escribir_df(con, f"datos_{tipo.lower()}_{suf}", d, aid)
            info = dict(meta or {}, fechas=fechas)
            con.execute("UPDATE archivos SET meta=? WHERE id=?", (json.dumps(info), aid))
        return {"id": aid, "filas": len(df)}

    def leer_tabla(self, tipo, extra=""):
        """DataFrame del archivo vigente de ese tipo (o None si no hay)."""
        a = self.archivos(tipo)
        a = a[~a.clase.isin(["evento", "ignorado", "error"])]
        if a.empty:
            return None
        info = json.loads(a.iloc[-1]["meta"] or "{}")
        tabla = f"datos_{tipo.lower()}" + (f"_{extra}" if extra else "")
        with self._lectura() as con:
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabla,)).fetchone():
                return None
            df = pd.read_sql_query(f"SELECT * FROM {_q(tabla)}", con)
        df = df.drop(columns=["archivo_id"])
        for c in info.get("fechas", {}).get(extra, []):
            df[c] = pd.to_datetime(df[c], errors="coerce")
        return df

    def info_archivo(self, tipo):
        a = self.archivos(tipo)
        a = a[~a.clase.isin(["evento", "ignorado", "error"])]
        return None if a.empty else a.iloc[-1].to_dict()

    # ----------------------------------------------------------- leyes del laboratorio
    def importar_lab(self, nombre, hash_, tamano, meta, df, clase, tipo="Leyes"):
        """Una entrega del laboratorio (CSV/Excel ya leido). Si ya habia una con el mismo nombre se reemplaza.
        Solo las entregas de clase 'leyes' guardan los valores; las demas (reanalisis, resumenes) quedan registradas."""
        df = df.reset_index(drop=True)
        n8 = int(df["COD_LAB"].astype(str).str.fullmatch(r"\d{8}").sum()) if len(df) and tipo != "DensResultados" else len(df)
        with self._escritura() as con:
            self._desactivar(con, "tipo=? AND nombre=?", (tipo, nombre))
            cur = con.execute("INSERT INTO archivos(tipo, nombre, hash, bytes, filas, clase, meta, importado_en, usuario, equipo, activo) "
                              "VALUES(?,?,?,?,?,?,?,?,?,?,1)",
                              (tipo, nombre, hash_, tamano, n8, clase, json.dumps({"meta": meta}), _ahora(), _usuario(), platform.node()))
            aid = cur.lastrowid
            if clase == "leyes" and len(df):
                cols = [c for c in df.columns if c not in ("COD_LAB", "ARCHIVO")]
                filas = []
                for i in range(len(df)):
                    cod = str(df.at[i, "COD_LAB"])
                    for c in cols:
                        v = df.at[i, c]
                        var, _, met = str(c).partition("|")
                        filas.append((aid, i, cod, var, met, None if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)))
                con.executemany("INSERT INTO lab_valores VALUES(?,?,?,?,?,?)", filas)
        return {"id": aid, "filas": n8}

    def importar_documento(self, tipo, nombre, hash_, tamano, meta):
        """Un documento que solo aporta datos descriptivos (por ejemplo el informe de ensayo en PDF): vigente por nombre."""
        with self._escritura() as con:
            self._desactivar(con, "tipo=? AND nombre=?", (tipo, nombre))
            cur = con.execute("INSERT INTO archivos(tipo, nombre, hash, bytes, filas, clase, meta, importado_en, usuario, equipo, activo) "
                              "VALUES(?,?,?,?,0,'documento',?,?,?,?,1)", (tipo, nombre, hash_, tamano, json.dumps(meta), _ahora(), _usuario(), platform.node()))
        return {"id": cur.lastrowid}

    def leer_documentos(self, tipo):
        a = self.archivos(tipo)
        a = a[a.clase == "documento"]
        return [(r.nombre, json.loads(r.meta or "{}")) for r in a.itertuples()]

    def leer_lab(self, tipo="Leyes"):
        """[(nombre, meta, DataFrame ancho 'COD_LAB, ARCHIVO, Var|Metodo...')] de las entregas vigentes de clase 'leyes'."""
        a = self.archivos(tipo)
        a = a[a.clase == "leyes"]
        salida = []
        if a.empty:
            return salida
        with self._lectura() as con:
            vals = pd.read_sql_query("SELECT archivo_id, fila, cod_lab, variable, metodo, valor FROM lab_valores WHERE archivo_id IN (%s)"
                                     % ",".join(str(int(i)) for i in a["id"]), con)
        for r in a.itertuples():
            v = vals[vals.archivo_id == r.id]
            if v.empty:
                continue
            v = v.assign(col=v.variable + "|" + v.metodo)
            ancho = v.pivot_table(index="fila", columns="col", values="valor", aggfunc="first", dropna=False)
            ancho = ancho.where(ancho.notna(), "")
            cod = v.drop_duplicates("fila").set_index("fila").cod_lab
            ancho.insert(0, "ARCHIVO", r.nombre)
            ancho.insert(0, "COD_LAB", cod.reindex(ancho.index).values)
            ancho = ancho.reset_index(drop=True)
            ancho.columns.name = None
            salida.append((r.nombre, json.loads(r.meta or "{}").get("meta", {}), ancho))
        salida.sort(key=lambda t: t[0].lower())
        return salida

    # ------------------------------------------------------------------ configuracion
    def guardar_config(self, clave, texto):
        with self._escritura() as con:
            con.execute("INSERT INTO config(clave, valor, actualizado, usuario) VALUES(?,?,?,?) "
                        "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor, actualizado=excluded.actualizado, usuario=excluded.usuario",
                        (clave, texto, _ahora(), _usuario()))

    def borrar_config(self, clave):
        with self._escritura() as con:
            con.execute("DELETE FROM config WHERE clave=?", (clave,))

    def leer_config(self, clave):
        with self._lectura() as con:
            r = con.execute("SELECT valor FROM config WHERE clave=?", (clave,)).fetchone()
        return r[0] if r else None

    # ------------------------------------------------------------------- informacion
    def resumen(self):
        """Tablas de datos con su numero de filas, tamano del archivo y numero de importaciones."""
        with self._lectura() as con:
            tablas = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE 'datos\\_%' ESCAPE '\\' OR name='lab_valores') ORDER BY name")]
            filas = {t: con.execute(f"SELECT COUNT(*) FROM {_q(t)}").fetchone()[0] for t in tablas}
            n = con.execute("SELECT COUNT(*) FROM archivos WHERE clase != 'evento'").fetchone()[0]
        return {"ruta": self.ruta, "bytes": os.path.getsize(self.ruta), "tablas": filas, "importaciones": n}

    def historial(self, limite=200):
        with self._lectura() as con:
            h = pd.read_sql_query("SELECT importado_en AS fecha, usuario, equipo, tipo, nombre AS archivo, filas, clase, meta, activo "
                                  "FROM archivos ORDER BY id DESC LIMIT ?", con, params=[limite])
        h["estado"] = [json.loads(m or "{}").get("accion", "") if c == "evento" else
                       "ignorado" if c == "ignorado" else ("vigente" if a == 1 else "reemplazado")
                       for c, m, a in zip(h["clase"], h["meta"], h["activo"])]
        return h[["fecha", "usuario", "equipo", "tipo", "archivo", "filas", "estado"]]
