"""Isolated desktop, memory and LAN handoff regression tests."""
import hashlib
import json
import socket
import struct

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from src.config import config
from src.desktop import Garden
from src.relay import Pairing, receive


@pytest.fixture
def app():
    config.llm.api_key = ""
    return Garden()


def test_life_and_edit_memory(app):
    assert "担心" in app.request("chat", {"text":"明天要汇报论文，有点紧张"})["reply"]
    app.request("chat", {"text":"记住我喜欢薄荷"})
    life = {"kind":"bunny", "mode":"quiet", "wear":"bow", "secret":"omit",
            "events":[{"text":"汇报论文", "at":12345}]}
    saved = app.request("life", {"life":life})
    assert "secret" not in saved["life"]
    assert app.request("memory", {"old":"我喜欢薄荷", "text":"我喜欢香草"})["memories"] == ["我喜欢香草"]
    assert not app.request("memory", {"old":"我喜欢香草", "text":""})["memories"]
    reloaded = Garden().request("init", {})
    assert reloaded["life"] == saved["life"]
    assert not reloaded["memories"]


def test_conflict_and_roundtrip(app):
    app.request("chat", {"text":"记住我喜欢薄荷"})
    before = app._exchange({"op":"pull"})
    assert "endpoint" not in before["pet"] and "model" not in before["pet"]
    app.request("action", {"action":"feed"})
    assert not app._exchange({"op":"push","expected":before["rev"],"pet":before["pet"]}).get("ok")
    current = app._exchange({"op":"status"})
    assert not current["extended"]
    pet = before["pet"]
    pet.update(name="橘子",owner="小白", life={"kind":"pup"},endpoint="ignore")
    response = app._exchange({"op":"push","expected":current["rev"],"pet":pet})
    assert response["ok"] and response["rev"] != current["rev"]
    other = Garden().request("init", {})
    assert other["name"] == "橘子" and other["life"]["kind"] == "pup"
    assert other["owner"] == "小白" and other["memories"] == ["我喜欢薄荷"]
    assert other["history"] == pet["history"] and other["endpoint"] != "ignore"
    stale = app.request("life", {"life":{}, "rev":current["rev"]})
    assert stale["life"]["kind"] == "pup"


def test_import_rollback(app):
    app.request("chat", {"text":"记住喜欢绿色"})
    before = app._exchange({"op":"pull"})
    broken = dict(before["pet"], memories=["", "蓝色"])
    with pytest.raises(ValueError):
        app._exchange({"op":"push", "expected":before["rev"],"pet":broken})
    assert before == app._exchange({"op":"pull"})
    assert Garden().request("init", {})["memories"] == ["喜欢绿色"]


def test_pairing(app):
    assert app._pair is None
    host = Pairing("127.0.0.1", app._exchange, 0)
    try:
        assert len(host.code) == 20
        cipher = AESGCM(hashlib.sha256(host.code.encode()).digest())
        with socket.create_connection(host.server_address, timeout=3) as peer:
            nonce = receive(peer, 24)
            iv = b"test-message"
            body = iv + cipher.encrypt(iv,b'{"op":"pull"}',b"phone"+nonce)
            peer.sendall(struct.pack(">I",len(body))+body)
            packet = receive(peer,struct.unpack(">I",receive(peer,4))[0])
            result = json.loads(cipher.decrypt(packet[:12],packet[12:],b"pc"+nonce))
            assert result == app._exchange({"op":"pull"})
    finally:
        host.close()
    assert not host.active
