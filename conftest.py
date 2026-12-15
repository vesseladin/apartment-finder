"""Shared test helpers. Tests never call the LLM, WordPress or Propstack."""
import copy
import json
import os

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))


def load_example(name):
    with open(os.path.join(ROOT, "examples", name), encoding="utf-8") as f:
        return json.load(f)


class FakeLLM:
    """Returns prepared responses in order (the last one repeats) and counts the calls."""

    def __init__(self, *responses):
        self.responses = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in responses]
        self.calls = []

    def __call__(self, description, furnishing_text):
        self.calls.append((description, furnishing_text))
        return self.responses[min(len(self.calls), len(self.responses)) - 1]


@pytest.fixture
def valid_record():
    return load_example("input_valid.json")


@pytest.fixture
def invalid_record():
    return load_example("input_invalid.json")


@pytest.fixture
def good_response():
    return load_example("llm_response.json")


@pytest.fixture
def ledger():
    from ledger import Ledger
    return Ledger()  # in memory: the tests write no files


@pytest.fixture
def changed():
    """changed(response, feature, **fields): a copy of the response with one feature altered."""
    def _changed(response, feature, **fields):
        new = copy.deepcopy(response)
        for item in new["features"]:
            if item["feature"] == feature:
                item.update(fields)
        return new
    return _changed
