"""Rend importables les scripts numérotés de code/ (01_scrape_boc.py, etc.)."""

import importlib.util
import sys
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parent.parent / "code"
sys.path.insert(0, str(CODE))


def charger(nom: str):
    spec = importlib.util.spec_from_file_location(nom.replace(".", "_"), CODE / f"{nom}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def script():
    return charger
