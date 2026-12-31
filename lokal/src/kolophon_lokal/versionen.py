"""Alle Versionen der lokalen Umgebung an einer Stelle. Die Java-Pakete stehen mit Prüfsumme in jars.lock.

pyspark steht zusätzlich in pyproject.toml, weil uv es von dort installiert; ein Test hält beides gleich.
"""
SPARK = "4.1.0"
DELTA = "4.3.0"
UNITY_CATALOG = "0.5.0"
JAVA = 17
UNITY_CATALOG_IMAGE = "eclipse-temurin:17-jre-alpine"
POSTGRES_IMAGE = "postgres:17-alpine"
MAVEN = "https://repo1.maven.org/maven2"
