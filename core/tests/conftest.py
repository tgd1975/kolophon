import tomllib
from pathlib import Path

import pytest
from hypothesis import settings

settings.register_profile("kolophon", database=None, deadline=None, max_examples=60)
settings.load_profile("kolophon")

CONFIG = Path(__file__).resolve().parents[2] / "config"


def lade(name):
    with (CONFIG / name).open("rb") as datei:
        return tomllib.load(datei)


@pytest.fixture(scope="session")
def schwellen():
    from kolophon_core.schwellen import schwellen_lesen

    return schwellen_lesen(lade("schwellen.toml"))


@pytest.fixture(scope="session")
def verkaufsregeln():
    from kolophon_core.verkaufsregeln import verkaufsregeln_lesen

    return verkaufsregeln_lesen(lade("verkaufsregeln.toml"))


@pytest.fixture(scope="session")
def besondere_regeln():
    from kolophon_core.besondere import besondere_regeln_lesen

    return besondere_regeln_lesen(lade("besondere.toml"), None)


@pytest.fixture(scope="session")
def grenzen():
    from kolophon_core.schwellen import grenzen_lesen

    return grenzen_lesen(lade("grenzen.toml"))
