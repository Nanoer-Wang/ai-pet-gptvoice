"""Explicit, session-only pairing on a private network. No account or discovery."""
import base64
import hashlib
import ipaddress
import json
import secrets
import socket
import socketserver
import struct
import threading
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def local_addresses():
    result = []
    for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
        if private(ip) and not ip.startswith('127.') and ip not in result:
            result.append(ip)
    return result


def private(ip):
    return any(ipaddress.ip_address(ip) in ipaddress.ip_network(n)
               for n in ('192.168.0.0/16', '172.16.0.0/12', '10.0.0.0/8', '127.0.0.0/8'))


def receive(sock, size):
    data = bytearray()
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            raise EOFError
        data.extend(part)
    return bytes(data)


class Pairing(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, address, exchange, port=38571):
        if not private(address):
            raise ValueError("请选择本机局域网地址")
        self.code = base64.b32encode(secrets.token_bytes(12)).decode().rstrip("=")
        self.cipher = AESGCM(hashlib.sha256(self.code.encode("ascii")).digest())
        self.exchange = exchange
        self.until = time.monotonic() + 3600
        self.slots = threading.BoundedSemaphore(4)
        self.active = True
        super().__init__((address, port), Peer)
        threading.Thread(target=self.serve_forever, daemon=True).start()
        self.expiry = threading.Timer(3600, self.close)
        self.expiry.daemon = True
        self.expiry.start()

    def close(self):
        self.active = False
        self.expiry.cancel()
        self.shutdown()
        self.server_close()

    def verify_request(self, request, client_address):
        return self.active and private(client_address[0]) and self.slots.acquire(False)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Peer(socketserver.BaseRequestHandler):
    def handle(self):
        sock, host = self.request, self.server
        sock.settimeout(6)
        challenge = secrets.token_bytes(24)
        try:
            sock.sendall(challenge)
            size, = struct.unpack(">I", receive(sock, 4))
            if not 28 <= size <= 2_000_000:
                return
            packet = receive(sock, size)
            data = json.loads(host.cipher.decrypt(packet[:12], packet[12:], b'phone'+challenge))
            if not host.active or time.monotonic() >= host.until:
                return
            out = host.exchange(data)
            raw = json.dumps(out, ensure_ascii=False).encode()
            iv = secrets.token_bytes(12)
            packet = iv + host.cipher.encrypt(iv, raw, b'pc'+challenge)
            sock.sendall(struct.pack(">I",len(packet)) + packet)
        except (OSError, EOFError, ValueError, KeyError, TypeError):
            return
        except Exception as exc:
            from cryptography.exceptions import InvalidTag
            if not isinstance(exc, InvalidTag):
                raise
