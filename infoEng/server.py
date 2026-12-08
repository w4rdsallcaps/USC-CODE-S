"""SERVER  (self-contained, standard library only)

Usage:
  python server_2.py genkeys   # once: creates server_private.key / server_public.key
  python server_2.py           # chat (needs server_private.key + client_public.key)

Security properties and where they are implemented (search for the tags):
  [CONFIDENTIALITY]  X25519 key exchange + HMAC-SHA256 counter-mode stream
                     cipher, separate keys per direction
  [INTEGRITY]        HMAC-SHA256 (encrypt-then-MAC) over counter || ciphertext || hash;
                     also stops replay, reordering and dropped messages
  [AUTHENTICATION]   Mutual Ed25519-signed handshake bound to fresh nonces
  [NON-REPUDIATION]  Each message carries the sender's own Ed25519 signature,
                     verified by the receiver and kept as evidence

Standard library only (no pip installs needed)."""

import hashlib
import hmac
import os
import secrets
import socket
import struct
import sys
from threading import Thread

PORT = 8000

MAX_FRAME = 1 << 20          # refuse absurd frame sizes
SIG_LEN = 64                 # Ed25519 signature size
MAC_LEN = 32                 # HMAC-SHA256 tag size
HASH_LEN = 32                # SHA-256 digest size


class SecurityError(Exception):
    pass


# ====================================================================== #
#  Ed25519 signatures (RFC 8032), pure Python.                            #
#  [AUTHENTICATION / NON-REPUDIATION] primitive: only the holder of the   #
#  32-byte secret can sign; anyone with the 32-byte public key can verify.#
# ====================================================================== #
_P = 2**255 - 19
_Q = 2**252 + 27742317777372353535851937790883648493


def _sha512(s: bytes) -> bytes:
    return hashlib.sha512(s).digest()


def _inv(x):
    return pow(x, _P - 2, _P)


_D = -121665 * _inv(121666) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _pt_add(P, Q):
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % _P
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % _P
    C = 2 * P[3] * Q[3] * _D % _P
    D = 2 * P[2] * Q[2] % _P
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % _P, G * H % _P, F * G % _P, E * H % _P)


def _pt_mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _pt_add(Q, P)
        P = _pt_add(P, P)
        s >>= 1
    return Q


def _pt_equal(P, Q):
    if (P[0] * Q[2] - Q[0] * P[2]) % _P != 0:
        return False
    return (P[1] * Q[2] - Q[1] * P[2]) % _P == 0


def _recover_x(y, sign):
    if y >= _P:
        return None
    x2 = (y * y - 1) * _inv(_D * y * y + 1)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _SQRT_M1 % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


_GY = 4 * _inv(5) % _P
_GX = _recover_x(_GY, 0)
_G = (_GX, _GY, 1, _GX * _GY % _P)


def _compress(P):
    zinv = _inv(P[2])
    x, y = P[0] * zinv % _P, P[1] * zinv % _P
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    return None if x is None else (x, y, 1, x * y % _P)


def _expand(secret: bytes):
    h = _sha512(secret)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= (1 << 254)
    return a, h[32:]


def _h_modq(s: bytes) -> int:
    return int.from_bytes(_sha512(s), "little") % _Q


def ed_public(secret: bytes) -> bytes:
    a, _ = _expand(secret)
    return _compress(_pt_mul(a, _G))


def ed_sign(secret: bytes, msg: bytes) -> bytes:
    a, prefix = _expand(secret)
    A = _compress(_pt_mul(a, _G))
    r = _h_modq(prefix + msg)
    Rs = _compress(_pt_mul(r, _G))
    h = _h_modq(Rs + A + msg)
    s = (r + h * a) % _Q
    return Rs + int.to_bytes(s, 32, "little")


def ed_verify(public: bytes, msg: bytes, sig: bytes) -> bool:
    if len(public) != 32 or len(sig) != 64:
        return False
    A = _decompress(public)
    R = _decompress(sig[:32])
    if A is None or R is None:
        return False
    s = int.from_bytes(sig[32:], "little")
    if s >= _Q:
        return False
    h = _h_modq(sig[:32] + public + msg)
    return _pt_equal(_pt_mul(s, _G), _pt_add(R, _pt_mul(h, A)))


# ====================================================================== #
#  X25519 key exchange (RFC 7748), pure Python.                           #
#  [CONFIDENTIALITY] primitive: both sides compute the same secret without#
#  ever sending it.                                                       #
# ====================================================================== #
X25519_BASE = (9).to_bytes(32, "little")


def x25519(k: bytes, u: bytes) -> bytes:
    p = _P
    kb = bytearray(k)
    kb[0] &= 248
    kb[31] &= 127
    kb[31] |= 64
    k_int = int.from_bytes(kb, "little")
    x1 = int.from_bytes(u, "little") & ((1 << 255) - 1)
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in reversed(range(255)):
        kt = (k_int >> t) & 1
        swap ^= kt
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = kt
        A = (x2 + z2) % p
        AA = A * A % p
        B = (x2 - z2) % p
        BB = B * B % p
        E = (AA - BB) % p
        C = (x3 + z3) % p
        D = (x3 - z3) % p
        DA = D * A % p
        CB = C * B % p
        x3 = (DA + CB) ** 2 % p
        z3 = x1 * (DA - CB) ** 2 % p
        x2 = AA * BB % p
        z2 = E * (AA + 121665 * E) % p
    if swap:
        x2, x3, z2, z3 = x3, x2, z3, z2
    return int.to_bytes(x2 * pow(z2, p - 2, p) % p, 32, "little")


# ====================================================================== #
#  Symmetric toolkit built only from HMAC-SHA256 (standard library)       #
# ====================================================================== #
def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def hkdf(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    """HKDF-SHA256 (RFC 5869). Turns one secret into independent keys."""
    prk = hmac.new(salt, secret, hashlib.sha256).digest()
    okm, block, i = b"", b"", 1
    while len(okm) < length:
        block = hmac.new(prk, block + info + bytes([i]), hashlib.sha256).digest()
        okm += block
        i += 1
    return okm[:length]


def keystream_xor(key: bytes, ctr_b: bytes, data: bytes) -> bytes:
    """[CONFIDENTIALITY] Stream cipher: HMAC-SHA256 used as a PRF in counter
    mode. Keystream block i = HMAC(key, "ENC" || message counter || i).
    Each message counter is used once per key, so keystreams never repeat."""
    out = bytearray()
    for i in range(0, len(data), 32):
        block = hmac.new(key, b"ENC" + ctr_b + struct.pack(">I", i // 32),
                         hashlib.sha256).digest()
        out += bytes(a ^ b for a, b in zip(data[i:i + 32], block))
    return bytes(out)


# ================================================================ helpers ===
def load_private(path: str) -> bytes:
    with open(path, "r") as f:
        return bytes.fromhex(f.read().strip())


def load_public(path: str) -> bytes:
    with open(path, "r") as f:
        return bytes.fromhex(f.read().strip())


def generate_identity(name: str):
    """[AUTHENTICATION / NON-REPUDIATION] Create this party's long-term
    Ed25519 key pair. The private key never leaves this machine; the public
    key is copied to the peer out of band (pinned), so a man-in-the-middle
    cannot substitute its own key."""
    secret = secrets.token_bytes(32)
    with open(f"{name}_private.key", "w") as f:
        f.write(secret.hex())
    try:
        os.chmod(f"{name}_private.key", 0o600)
    except OSError:
        pass
    with open(f"{name}_public.key", "w") as f:
        f.write(ed_public(secret).hex())
    print(f"Created {name}_private.key (keep secret) and {name}_public.key "
          f"(give to the peer).")


def recv_exact(conn, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Disconnected")
        buf += chunk
    return buf


def send_frame(conn, data: bytes):
    conn.sendall(struct.pack(">I", len(data)) + data)


def recv_frame(conn) -> bytes:
    (n,) = struct.unpack(">I", recv_exact(conn, 4))
    if n > MAX_FRAME:
        raise SecurityError("Frame too large")
    return recv_exact(conn, n)


def derive_session(eph_priv, peer_eph_pub, transcript):
    # [CONFIDENTIALITY] Shared secret from X25519; reject degenerate output.
    shared = x25519(eph_priv, peer_eph_pub)
    if shared == bytes(32):
        raise SecurityError("Invalid peer key")
    session_id = sha256(transcript)
    okm = hkdf(shared, session_id, b"netsec-chat-v2", 160)
    keys = {"c2s_enc": okm[0:32], "c2s_mac": okm[32:64],
            "s2c_enc": okm[64:96], "s2c_mac": okm[96:128]}
    return keys, okm[128:], session_id


# ================================================================ channel ===
class Channel:
    def __init__(self, conn, role, send_keys, recv_keys, sign_secret,
                 verify_pub, session_id, final_secret):
        self.conn, self.role = conn, role
        self.send_enc, self.send_mac = send_keys
        self.recv_enc, self.recv_mac = recv_keys
        self.sign_secret, self.verify_pub = sign_secret, verify_pub
        self.session_id, self.final_secret = session_id, final_secret
        self.send_label = b"C2S" if role == "client" else b"S2C"
        self.recv_label = b"S2C" if role == "client" else b"C2S"
        self.send_ctr = 0
        self.recv_ctr = 0
        self.frames_digest = 0     # order-independent digest of all frames
        self.evidence = []         # [NON-REPUDIATION] signed messages received

    def _log_frame(self, frame: bytes):
        self.frames_digest ^= int.from_bytes(sha256(frame), "big")

    def send(self, msg: bytes):
        if len(msg) > MAX_FRAME - 256:
            raise ValueError("Message too long")
        ctr = struct.pack(">Q", self.send_ctr)

        # 1) Hash of the plaintext message
        msg_hash = sha256(msg)

        # [NON-REPUDIATION] Sign (session || direction || counter || message)
        # with OUR private key.
        sig = ed_sign(self.sign_secret,
                      self.session_id + self.send_label + ctr + msg)

        # 2) [CONFIDENTIALITY] Encrypt signature || message.
        ct = keystream_xor(self.send_enc, ctr, sig + msg)

        # 3) Encryption + Hash combined, then [INTEGRITY] HMAC over counter || ct || msg_hash.
        enc_and_hash = ct + msg_hash
        tag = hmac.new(self.send_mac, ctr + enc_and_hash, hashlib.sha256).digest()

        print(f"\n[SEND ctr={self.send_ctr}]")
        print(f"  1) Hash            : {msg_hash.hex()}")
        print(f"  2) Encryption      : {ct.hex()}")
        print(f"  3) Encryption+Hash : {enc_and_hash.hex()}")
        print("You (Server): ", end="", flush=True)

        frame = enc_and_hash + tag
        send_frame(self.conn, frame)
        self.send_ctr += 1
        self._log_frame(frame)

    def recv(self) -> bytes:
        frame = recv_frame(self.conn)
        if len(frame) < MAC_LEN + HASH_LEN + SIG_LEN:
            raise SecurityError("Malformed message")
        ctr = struct.pack(">Q", self.recv_ctr)
        enc_and_hash, tag = frame[:-MAC_LEN], frame[-MAC_LEN:]

        # Reverse step 1: verify MAC over Encryption + Hash first
        expected = hmac.new(self.recv_mac, ctr + enc_and_hash, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            raise SecurityError("Integrity check failed (tampered, replayed "
                                "or out-of-order message)")

        ct, msg_hash = enc_and_hash[:-HASH_LEN], enc_and_hash[-HASH_LEN:]

        # Reverse step 2: decrypt ciphertext and verify sender signature
        plain = keystream_xor(self.recv_enc, ctr, ct)
        sig, msg = plain[:SIG_LEN], plain[SIG_LEN:]

        if not ed_verify(self.verify_pub,
                         self.session_id + self.recv_label + ctr + msg, sig):
            raise SecurityError("Invalid sender signature")

        # Reverse step 3: recompute hash of decrypted message and compare
        recomputed_hash = sha256(msg)
        hash_ok = hmac.compare_digest(msg_hash, recomputed_hash)

        print(f"\n[RECV ctr={self.recv_ctr}] (Reversed)")
        print(f"  1) Split Encryption+Hash & MAC verified : OK")
        print(f"  2) Decrypted & Signature verified       : {msg.decode('utf-8', errors='replace')}")
        print(f"  3) Hash verified                        : {'OK' if hash_ok else 'MISMATCH'}")

        if not hash_ok:
            raise SecurityError("Message hash mismatch")

        # [NON-REPUDIATION] Keep the signed proof; the sender cannot deny it.
        self.evidence.append((self.recv_ctr, msg, sig))
        self.recv_ctr += 1
        self._log_frame(frame)
        return msg

    def final_key(self) -> str:
        c2s = self.send_ctr if self.role == "client" else self.recv_ctr
        s2c = self.recv_ctr if self.role == "client" else self.send_ctr
        info = (b"final" + struct.pack(">QQ", c2s, s2c)
                + self.frames_digest.to_bytes(32, "big"))
        return hkdf(self.final_secret, b"", info, 16).hex().upper()


# ============================================================= chat loops ===
def run_chat(ch: Channel, me: str, peer: str):
    state = {"run": True}

    def receive_loop():
        while state["run"]:
            try:
                msg = ch.recv().decode("utf-8", errors="replace")
                if msg.lower() == "exit":
                    print(f"\n[{peer} ended the chat]")
                    state["run"] = False
                    break
                print(f"{peer}: {msg}\nYou ({me}): ", end="", flush=True)
            except SecurityError as e:
                print(f"\n[SECURITY] {e}. Closing session.")
                state["run"] = False
            except Exception:
                if state["run"]:
                    print(f"\n[{peer} disconnected]")
                state["run"] = False

    Thread(target=receive_loop, daemon=True).start()

    while state["run"]:
        try:
            msg = input(f"You ({me}): ")
            if not state["run"]:
                break
            ch.send(msg.encode())
            if msg.lower() == "exit":
                state["run"] = False
        except Exception:
            state["run"] = False

    print("\n" + "=" * 50)
    print(f"[SESSION ENDED] Final Shared Encryption Key: {ch.final_key()}")
    print(f"[NON-REPUDIATION] {len(ch.evidence)} signed messages from "
          f"{peer} retained as evidence.")
    print("=" * 50)


# ========================================================= server handshake ===
def authenticate_server(conn, my_secret, client_pub) -> "Channel":
    print("[AUTH] Starting mutual authentication...")
    try:
        client_hello = recv_frame(conn)
        if len(client_hello) != 64:
            raise SecurityError("Bad client hello")

        eph_priv = secrets.token_bytes(32)
        my_hello = x25519(eph_priv, X25519_BASE) + secrets.token_bytes(32)
        transcript = client_hello + my_hello

        send_frame(conn, my_hello + ed_sign(my_secret, b"S-AUTH" + transcript))

        sig_c = recv_frame(conn)
        if not ed_verify(client_pub, b"C-AUTH" + transcript, sig_c):
            raise SecurityError("Client signature invalid")

        keys, k_final, session_id = derive_session(
            eph_priv, client_hello[:32], transcript)
    except (SecurityError, ConnectionError, ValueError, struct.error) as e:
        print(f"[AUTH] FAILED: {type(e).__name__}: {e}")
        return None

    print("[AUTH] SUCCESS: Both parties verified! Chat is now open.\n")
    return Channel(conn, "server",
                   (keys["s2c_enc"], keys["s2c_mac"]),
                   (keys["c2s_enc"], keys["c2s_mac"]),
                   my_secret, client_pub, session_id, k_final)


# ==================================================================== main ===
if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == "genkeys":
        generate_identity("server")
        sys.exit(0)

    SERVER_PRIVATE_KEY = load_private("server_private.key")
    CLIENT_PUBLIC_KEY = load_public("client_public.key")

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('0.0.0.0', PORT))
    s.listen(1)
    print(f"Server listening on port {PORT}...")

    conn, addr = s.accept()
    print(f"Connection from {addr}")

    channel = authenticate_server(conn, SERVER_PRIVATE_KEY, CLIENT_PUBLIC_KEY)
    if channel:
        run_chat(channel, me="Server", peer="Client")

    conn.close()
    s.close()