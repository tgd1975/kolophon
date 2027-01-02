"""Die Tests sehen nichts aus der Shell, was geheim sein könnte."""
import os


def test_keine_schluessel_aus_der_shell():
    fremd = sorted(n for n in os.environ if n.startswith(("MISTRAL_", "KOLOPHON_", "SPARK_", "PG")))
    assert not fremd  # nur die Namen, nie die Werte
