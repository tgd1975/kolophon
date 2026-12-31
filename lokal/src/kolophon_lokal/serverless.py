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

ATTRIBUTE = dict.fromkeys(("sparkContext", "rdd", "_jvm", "_jsc", "_jdf", "_sc", "_jsparkSession"), _RDD)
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
SET_BEFEHL = re.compile(r"^\s*SET\s+(spark\.[\w.]+)", re.IGNORECASE)


@dataclass(frozen=True, order=True)
class Befund:
    datei: str
    zeile: int
    grund: str

    def __str__(self):
        return f"{self.datei}:{self.zeile}: {self.grund}"


def _sql_gruende(text):
    gruende = [grund for muster, grund in SQL if muster.search(text)]
    if "global_temp." in text.lower():
        gruende.append(_GLOBAL)
    if HIVE_VARIABLE.search(text):
        gruende.append("Hive-Variablen ${...} gibt es dort nicht")
    if (treffer := SET_BEFEHL.match(text)) and treffer[1] not in ERLAUBTE_EINSTELLUNGEN:
        gruende.append(_CONF)
    return gruende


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


def _kette(knoten):
    """Die Namen und Aufrufe links vom letzten Aufruf, z. B. df.writeStream.option(...)."""
    while True:
        if isinstance(knoten, ast.Call):
            knoten = knoten.func
        elif isinstance(knoten, ast.Attribute):
            yield knoten.attr
            knoten = knoten.value
        else:
            return


def _aufruf_gruende(knoten):
    if not isinstance(knoten.func, ast.Attribute):
        return
    name, davor = knoten.func.attr, list(_kette(knoten.func.value))
    erstes = _text(knoten.args[0]) if knoten.args else None
    if name in AUFRUFE:
        yield AUFRUFE[name]
    if name == "cache" and not knoten.args and not knoten.keywords:
        yield _CACHE
    if name == "set" and davor[:1] == ["conf"] and erstes and erstes not in ERLAUBTE_EINSTELLUNGEN:
        yield _CONF
    if "builder" in davor:
        if name == "master":
            yield "die Sitzung stellt dort Databricks bereit; kein master()"
        if name == "config" and erstes and erstes not in ERLAUBTE_EINSTELLUNGEN:
            yield _CONF
    if name == "trigger" and {k.arg for k in knoten.keywords} & {"processingTime", "continuous"}:
        yield _TRIGGER
    if name in ("start", "toTable") and "writeStream" in davor and "trigger" not in davor:
        yield _TRIGGER


def _python(quelle):
    """(Zeile, letzte Zeile, Grund) je Fundstelle."""
    baum = ast.parse(quelle)
    # Alleinstehende Texte sind Erklärungen, kein Code.
    erklaerungen = {id(k.value) for k in ast.walk(baum) if isinstance(k, ast.Expr) and _text(k.value) is not None}
    sql_texte = {
        id(k.args[0]) for k in ast.walk(baum)
        if isinstance(k, ast.Call) and k.args and isinstance(k.func, ast.Attribute | ast.Name)
        and (k.func.attr if isinstance(k.func, ast.Attribute) else k.func.id) in ("sql", "expr", "selectExpr")
    }
    teile = {id(t) for k in ast.walk(baum) if isinstance(k, ast.JoinedStr) for t in k.values}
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
            gruende = list(_aufruf_gruende(knoten))
        elif id(knoten) not in teile | erklaerungen and (text := _text(knoten)) is not None:
            gruende = _sql_gruende(text) if id(knoten) in sql_texte else _text_gruende(text)
        for grund in gruende:
            yield knoten.lineno, knoten.end_lineno, grund


def _sql(quelle):
    def leeren(treffer):
        return "\n" * treffer[0].count("\n")

    ohne_kommentare = re.sub(r"(?s:/\*.*?\*/)|--[^\n]*", leeren, quelle)
    for nummer, zeile in enumerate(ohne_kommentare.splitlines(), 1):
        for grund in _sql_gruende(zeile):
            yield nummer, nummer, grund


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
