"""Statische Prüfung: Aufrufe, die Databricks Serverless nicht kann, sind auch lokal verboten.

Quellen (Stand Dezember 2026):
https://docs.databricks.com/aws/en/compute/serverless/limitations
https://docs.databricks.com/aws/en/spark/conf

Aufruf: python -m kolophon_lokal.serverless pipeline/
Eine Zeile lässt sich mit `# serverless-ok: Grund` ausnehmen (in SQL mit `-- serverless-ok: Grund`).
"""
import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path

AUSNAHME = "serverless-ok:"

ERLAUBTE_EINSTELLUNGEN = {
    "spark.databricks.execution.timeout",
    "spark.sql.legacy.timeParserPolicy",
    "spark.sql.session.timeZone",
    "spark.sql.shuffle.partitions",
    "spark.sql.ansi.enabled",
    "spark.sql.files.maxPartitionBytes",
}

_RDD = "Serverless kennt nur Spark Connect, keine RDDs und keinen SparkContext"
_CACHE = "Zwischenspeichern gibt es dort nicht verlässlich (cache/persist ist erst eine Vorschau)"
_CHECKPOINT = "checkpoint gibt es dort nicht"
_GLOBAL = "globale temporäre Views gibt es dort nicht"
_CONF = "diese Spark-Einstellung lässt sich dort nicht setzen"
_TRIGGER = "Streams brauchen dort trigger(availableNow=True)"
_ONCE = "trigger(once=True) ist dort veraltet; availableNow=True nehmen"

ATTRIBUTE = dict.fromkeys(("sparkContext", "rdd", "_jvm", "_jsc", "_jdf", "_sc", "_jsparkSession",
                           "SparkContext", "SparkConf", "SQLContext", "HiveContext"), _RDD)
IMPORTE = dict.fromkeys(("SparkContext", "SparkConf", "SQLContext", "HiveContext", "RDD"), _RDD)
AUFRUFE = {
    **dict.fromkeys(("persist", "unpersist", "cacheTable", "uncacheTable", "clearCache"), _CACHE),
    **dict.fromkeys(("checkpoint", "localCheckpoint"), _CHECKPOINT),
    **dict.fromkeys(("createGlobalTempView", "createOrReplaceGlobalTempView"), _GLOBAL),
    "refreshTable": "REFRESH TABLE gibt es dort nicht",
}
SQL = [(re.compile(muster, re.IGNORECASE), grund) for muster, grund in (
    (r"\b(?:UN)?CACHE\s+(?:LAZY\s+)?TABLE\b", _CACHE),
    (r"\bCLEAR\s+CACHE\b", _CACHE),
    (r"\bREFRESH\s+TABLE\b", "REFRESH TABLE gibt es dort nicht"),
    (r"\bGLOBAL\s+TEMP(?:ORARY)?\s+VIEW\b", _GLOBAL),
)]
# Außerhalb von spark.sql(...) nur in Großschreibung, damit gewöhnliche Texte nicht auffallen.
SQL_IN_TEXTEN = [(re.compile(m.pattern), grund) for m, grund in SQL]
HIVE_VARIABLE = re.compile(r"\$\{[^}]*\}")
SET_BEFEHL = re.compile(r"(?:\A|;)\s*(SET)\s+(spark\.[\w.]+)", re.IGNORECASE)
GLOBAL_TEMP = re.compile(r"\bglobal_temp\.", re.IGNORECASE)
# Zeichenketten zuerst, damit "--" und "/*" darin nicht als Kommentar gelten.
SQL_TEILE = re.compile(
    r"""'(?:''|\\.|[^'\\])*'|"(?:""|\\.|[^"\\])*"|`[^`]*`|(--[^\n]*|/\*.*?\*/)""", re.DOTALL
)


@dataclass(frozen=True, order=True)
class Befund:
    datei: str
    zeile: int
    grund: str

    def __str__(self):
        return f"{self.datei}:{self.zeile}: {self.grund}"


def _ohne_kommentare(sql):
    """Ersetzt Kommentare durch ihre Zeilenumbrüche, damit die Zeilennummern stimmen."""
    return SQL_TEILE.sub(lambda t: "\n" * t[1].count("\n") + " " if t[1] else t[0], sql)


def _sql_funde(sql):
    """(Stelle, Grund) je Fundstelle in SQL ohne Kommentare, auch über Zeilen und Anweisungen hinweg."""
    for muster, grund in [*SQL, (GLOBAL_TEMP, _GLOBAL), (HIVE_VARIABLE, "Hive-Variablen ${...} gibt es dort nicht")]:
        for treffer in muster.finditer(sql):
            yield treffer.start(), grund
    for treffer in SET_BEFEHL.finditer(sql):
        if treffer[2] not in ERLAUBTE_EINSTELLUNGEN:
            yield treffer.start(1), _CONF


def _text_gruende(text):
    gruende = [grund for muster, grund in SQL_IN_TEXTEN if muster.search(text)]
    if "global_temp." in text:
        gruende.append(_GLOBAL)
    if text.startswith(("dbfs:", "/dbfs/")):
        gruende.append("DBFS ist dort eingeschränkt; Dateien liegen im Volume")
    return gruende


def _text(knoten):
    if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
        return knoten.value
    if isinstance(knoten, ast.JoinedStr):
        return "".join(_text(t) if isinstance(t, ast.Constant) else "x" for t in knoten.values)
    return None


def _zuweisungen(baum):
    """Name -> alle Werte, die ihm irgendwo in der Datei zugewiesen werden."""
    werte = {}
    for knoten in ast.walk(baum):
        ziele = knoten.targets if isinstance(knoten, ast.Assign) else \
            [knoten.target] if isinstance(knoten, ast.AnnAssign | ast.NamedExpr) and knoten.value else []
        for ziel in ziele:
            if isinstance(ziel, ast.Name):
                werte.setdefault(ziel.id, []).append(knoten.value)
    return werte


def _moegliche_texte(knoten, werte, gesehen=frozenset()):
    """Was an dieser Stelle als Text stehen kann; Unbekanntes innerhalb eines Textes wird zu "x"."""
    if (text := _text(knoten)) is not None:
        return [text]
    if isinstance(knoten, ast.Name) and knoten.id not in gesehen:
        return [t for w in werte.get(knoten.id, []) for t in _moegliche_texte(w, werte, gesehen | {knoten.id})]
    if isinstance(knoten, ast.BinOp) and isinstance(knoten.op, ast.Add):
        links = _moegliche_texte(knoten.left, werte, gesehen)
        rechts = _moegliche_texte(knoten.right, werte, gesehen)
        return [a + b for a in links or ["x"] for b in rechts or ["x"]] if links or rechts else []
    if isinstance(knoten, ast.BinOp) and isinstance(knoten.op, ast.Mod):
        return _moegliche_texte(knoten.left, werte, gesehen)
    if isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute):
        if knoten.func.attr == "dedent" and knoten.args:
            return _moegliche_texte(knoten.args[0], werte, gesehen)
        if knoten.func.attr in ("format", "format_map", "strip", "lstrip", "rstrip"):
            return _moegliche_texte(knoten.func.value, werte, gesehen)
    return []


class _Datei:
    """Was eine Datei über ihre Variablen verrät. Geltungsbereiche werden nicht unterschieden."""

    def __init__(self, baum):
        self.werte = _zuweisungen(baum)
        self.mit_trigger = {
            wurzel.id for k in ast.walk(baum)
            if isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute) and k.func.attr == "trigger"
            and isinstance(wurzel := self._wurzel(k.func.value), ast.Name)
        }

    @staticmethod
    def _wurzel(knoten):
        while isinstance(knoten, ast.Call | ast.Attribute):
            knoten = knoten.func if isinstance(knoten, ast.Call) else knoten.value
        return knoten

    def kette(self, knoten, gesehen=None):
        """Die Namen und Aufrufe links vom letzten Aufruf, z. B. df.writeStream.option(...), auch über Variablen."""
        gesehen = set() if gesehen is None else gesehen  # je Variable einmal, sonst wächst die Laufzeit sprunghaft
        while True:
            if isinstance(knoten, ast.Call):
                knoten = knoten.func
            elif isinstance(knoten, ast.Attribute):
                yield knoten.attr
                knoten = knoten.value
            elif isinstance(knoten, ast.Name) and knoten.id not in gesehen:
                if knoten.id in self.mit_trigger:
                    yield "trigger"
                gesehen.add(knoten.id)
                for wert in self.werte.get(knoten.id, []):
                    yield from self.kette(wert, gesehen)
                return
            else:
                return

    def texte(self, knoten):
        return _moegliche_texte(knoten, self.werte)


def _schluessel(knoten, datei):
    """Die Einstellungen, die conf.set(...) oder builder.config(...) setzen."""
    stellen = knoten.args[:1] + [k.value for k in knoten.keywords if k.arg == "key"]
    for k in knoten.keywords:
        if k.arg == "map" and isinstance(k.value, ast.Dict):
            stellen += [s for s in k.value.keys if s is not None]
    return [t for stelle in stellen for t in datei.texte(stelle)]


def _aufruf_gruende(knoten, datei):
    if not isinstance(knoten.func, ast.Attribute):
        return
    name, davor = knoten.func.attr, list(datei.kette(knoten.func.value))
    if name in AUFRUFE:
        yield AUFRUFE[name]
    if name == "cache" and not knoten.args and not knoten.keywords:
        yield _CACHE
    verboten = any(s not in ERLAUBTE_EINSTELLUNGEN for s in _schluessel(knoten, datei)) \
        if name in ("set", "config") else False
    if name == "set" and davor[:1] == ["conf"] and verboten:
        yield _CONF
    if "builder" in davor:
        if name == "master":
            yield "die Sitzung stellt dort Databricks bereit; kein master()"
        if name == "config" and verboten:
            yield _CONF
    ausloeser = {k.arg for k in knoten.keywords}
    if name == "trigger" and ausloeser & {"processingTime", "continuous"}:
        yield _TRIGGER
    if name == "trigger" and "once" in ausloeser:
        yield _ONCE
    if name in ("start", "toTable") and "writeStream" in davor and "trigger" not in davor:
        yield _TRIGGER


def _sql_argumente(knoten):
    """Die Argumente von spark.sql(...), expr(...) und selectExpr(...)."""
    if not isinstance(knoten, ast.Call):
        return []
    name = getattr(knoten.func, "attr", getattr(knoten.func, "id", None))
    if name not in ("sql", "expr", "selectExpr"):
        return []
    return knoten.args + [k.value for k in knoten.keywords if k.arg == "sqlQuery"]


def _python(quelle):
    """(Zeile, letzte Zeile, Grund) je Fundstelle."""
    baum = ast.parse(quelle)
    datei = _Datei(baum)
    # Alleinstehende Texte sind Erklärungen, kein Code. SQL-Argumente werden beim Aufruf geprüft.
    erledigt = {id(k.value) for k in ast.walk(baum) if isinstance(k, ast.Expr) and _text(k.value) is not None}
    erledigt |= {id(a) for k in ast.walk(baum) for a in _sql_argumente(k)}
    erledigt |= {id(t) for k in ast.walk(baum) if isinstance(k, ast.JoinedStr) for t in k.values}
    for knoten in ast.walk(baum):
        gruende = []
        if isinstance(knoten, ast.Attribute) and knoten.attr in ATTRIBUTE:
            gruende = [ATTRIBUTE[knoten.attr]]
        elif isinstance(knoten, ast.Import | ast.ImportFrom):
            modul = getattr(knoten, "module", None) or ""
            namen = [a.name for a in knoten.names]
            if modul.startswith("pyspark.rdd") or any(n.startswith("pyspark.rdd") for n in namen):
                gruende = [_RDD]
            elif modul.startswith("pyspark"):
                gruende = [IMPORTE[n] for n in namen if n in IMPORTE]
        elif isinstance(knoten, ast.Call):
            gruende = list(_aufruf_gruende(knoten, datei))
            for argument in _sql_argumente(knoten):
                for text in datei.texte(argument):
                    gruende += [grund for _, grund in _sql_funde(_ohne_kommentare(text))]
        elif id(knoten) not in erledigt and (text := _text(knoten)) is not None:
            gruende = _text_gruende(text)
        for grund in gruende:
            yield knoten.lineno, knoten.end_lineno, grund


def _sql(quelle):
    sql = _ohne_kommentare(quelle)
    for stelle, grund in _sql_funde(sql):
        zeile = sql.count("\n", 0, stelle) + 1
        yield zeile, zeile, grund


def pruefe_datei(datei):
    quelle = datei.read_text(encoding="utf-8")
    zeilen = quelle.splitlines()
    try:
        funde = list(_python(quelle) if datei.suffix == ".py" else _sql(quelle))
    except SyntaxError as fehler:
        return [Befund(str(datei), fehler.lineno or 1, "lässt sich nicht lesen und daher nicht prüfen")]
    return sorted({
        Befund(str(datei), von, grund) for von, bis, grund in funde
        if not any(AUSNAHME in z for z in zeilen[von - 1:bis])
    })


def pruefe(pfade):
    befunde = []
    for pfad in map(Path, pfade):
        dateien = [pfad] if pfad.is_file() else sorted(pfad.rglob("*"))
        for datei in dateien:
            if datei.suffix in (".py", ".sql") and datei.is_file() and not any(
                t.startswith(".") or t == "__pycache__" for t in datei.relative_to(pfad).parts
            ):
                befunde += pruefe_datei(datei)
    return befunde


def main(argumente=None):
    pfade = [Path(p) for p in (sys.argv[1:] if argumente is None else argumente)]
    if not pfade or not all(p.exists() for p in pfade):
        print("Aufruf: python -m kolophon_lokal.serverless <vorhandene Dateien oder Ordner>", file=sys.stderr)
        return 2
    befunde = pruefe(pfade)
    for befund in befunde:
        print(befund)
    return 1 if befunde else 0


if __name__ == "__main__":
    sys.exit(main())
