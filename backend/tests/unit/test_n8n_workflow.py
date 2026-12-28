"""Checks of the n8n workflow file that do not need n8n."""

import json
import re
from pathlib import Path

import pytest

from app.schemas.chat import AnswerOut, AskRequest, CitationOut

FILE = Path(__file__).parents[3] / "integrations/n8n/specsage-telegram-alert.json"


@pytest.fixture
def text():
    return FILE.read_text()


@pytest.fixture
def nodes(text):
    return {node["name"]: node for node in json.loads(text)["nodes"]}


def test_credentials_are_only_placeholders(text, nodes):
    chosen = [c for node in nodes.values() for c in node.get("credentials", {}).values()]
    assert len(chosen) == 3
    assert all(c["id"].startswith("TODO") and c["name"].startswith("TODO") for c in chosen)
    assert nodes["Settings"]["parameters"]["assignments"]["assignments"][1]["value"] == "TODO"
    assert not re.search(
        r"specsage_[A-Za-z0-9_-]{20}|\d{6,}:[A-Za-z0-9_-]{20}|Bearer (?!Auth)[\w-]", text
    )


def test_callers_must_send_a_secret(nodes):
    assert nodes["Question received"]["parameters"]["authentication"] == "headerAuth"


def test_connections_and_references_use_existing_nodes(text, nodes):
    connections = json.loads(text)["connections"]
    targets = {
        link["node"] for c in connections.values() for output in c["main"] for link in output
    }
    references = set(re.findall(r'\$\(\\"(.+?)\\"\)', text))
    assert references
    assert connections.keys() | targets | references <= nodes.keys()
    assert targets | {"Question received", "Read me"} == nodes.keys()


def test_fields_match_the_api(text):
    answer = set(re.findall(r"\$json\.body\.(\w+)", text))
    assert answer == {"status", "answer", "citations"}
    assert answer <= AnswerOut.model_fields.keys()
    citation = set(re.findall(r"\bc\.(\w+)", text))
    assert citation == {"number", "document_name", "page", "section"}
    assert citation <= CitationOut.model_fields.keys()
    assert "question" in AskRequest.model_fields
