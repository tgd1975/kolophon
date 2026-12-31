"""Alle Versionen der lokalen Umgebung an einer Stelle. Die Java-Pakete stehen mit Prüfsumme in jars.lock.

pyspark steht zusätzlich in pyproject.toml, weil uv es von dort installiert; ein Test hält beides gleich.
"""
SPARK = "4.1.0"
DELTA = "4.3.0"
UNITY_CATALOG = "0.5.0"
JAVA = 17
# Mit dem Digest der Manifestliste: Ein Tag kann neu vergeben werden, der Inhalt hinter dem Digest nicht.
# Neu ermitteln: docker buildx imagetools inspect <name>:<tag>
UNITY_CATALOG_IMAGE = ("eclipse-temurin:17-jre-alpine"
                       "@sha256:2b4113ae80e31f103b284dd3bc3e008add670cf8555417b5b289fa1128f2f0a3")
POSTGRES_IMAGE = "postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325"
MAVEN = "https://repo1.maven.org/maven2"
