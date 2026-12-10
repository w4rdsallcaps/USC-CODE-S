import socket
from threading import Thread

from rsa_utils import generate_keypair, encrypt, decrypt

# Small on purpose: this RSA implementation finds primes by trial
# division, so a large keysize will hang for a very long time.
KEY_SIZE = 32

run = True
private_key = None
peer_public_key = None


def send_line(conn, text):
    conn.sendall((text + '\n').encode())


def recv_line(conn, buffer):
    """Read from conn until a full newline-terminated line is available.
    `buffer` is a 1-item list used as a mutable byte-buffer across calls."""
    while b'\n' not in buffer[0]:
        chunk = conn.recv(4096)
        if not chunk:
            return None
        buffer[0] += chunk
    line, _, rest = buffer[0].partition(b'\n')
    buffer[0] = rest
    return line.decode()


def receiveMsg(conn, buffer):
    global run
    while run:
        try:
            line = recv_line(conn, buffer)
            if line is None:
                print("\nConnection closed by peer.")
                run = False
                break
            cipher_nums = [int(x) for x in line.split(',') if x]
            plaintext = decrypt(cipher_nums, private_key)
            print(f"\nPeer: {plaintext}\nType Message: ", end='', flush=True)
        except (socket.error, ValueError):
            run = False
            break
    conn.close()


def sendMessage(conn):
    global run
    while run:
        try:
            msg = input("Type Message: ")
        except (EOFError, KeyboardInterrupt):
            run = False
            break

        if not msg:
            continue

        ciphertext = encrypt(msg, peer_public_key)
        line = ','.join(map(str, ciphertext))
        try:
            send_line(conn, line)
        except socket.error:
            run = False
            break

        if msg.strip().lower() in ('quit', 'exit'):
            run = False
            break


def listenConnection():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('127.0.0.1', 8000))
    s.listen(1)
    conn, addr = s.accept()
    print('Server accepted client connection...')
    return conn, addr, s


if __name__ == '__main__':
    conn, addr, s = listenConnection()

    print("Generating RSA key pair...")
    public_key, private_key = generate_keypair(KEY_SIZE)
    print(f"  Public Key:  {public_key}")

    buffer = [b'']

    # Exchange public keys before any messages are sent.
    send_line(conn, f"{public_key[0]},{public_key[1]}")
    key_line = recv_line(conn, buffer)
    if key_line is None:
        print("Client disconnected during key exchange.")
        conn.close()
        s.close()
        raise SystemExit

    e_str, n_str = key_line.split(',')
    peer_public_key = (int(e_str), int(n_str))
    print(f"  Received peer public key: {peer_public_key}")

    rcv = Thread(target=receiveMsg, args=(conn, buffer), daemon=True)
    rcv.start()

    sendMessage(conn)

    conn.close()
    s.close()
