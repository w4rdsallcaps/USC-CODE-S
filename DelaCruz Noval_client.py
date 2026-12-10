import socket, struct, hashlib

SERVER_IP, PORT = '192.168.50.192', 8000

CLIENT_PRIVATE_KEY = 0b1111   # PR-D
SERVER_PUBLIC_KEY  = 0b1010   # PU-K

def xor_crypt(data: bytes, key4: int) -> bytes:
    k = (key4 << 4) | key4            # repeat the nibble to fill a byte: 1111 -> 0xFF, 1010 -> 0xAA
    return bytes(b ^ k for b in data)

def generate_hash(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()   # 32 bytes

client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
client_socket.connect((SERVER_IP, PORT))

network_is_active = True
while network_is_active:
    try:
        # 1. Capture user input
        original_message = input("Type Message: ").encode()

        # 2. First encryption with sender's private key
        encrypted_message = xor_crypt(original_message, CLIENT_PRIVATE_KEY)
        print("Encrypted Message:" + str(encrypted_message))
        # 3. Hash of the encrypted message
        message_hash = generate_hash(encrypted_message)
        print("Hash key: " + str(message_hash))
        # 4. Concatenate ciphertext || hash
        combined_payload = encrypted_message + message_hash
        print("Concatenated (enc message + Hash Key): " + str(combined_payload))
        # 5. Second encryption with receiver's public key
        final_packet = xor_crypt(combined_payload, SERVER_PUBLIC_KEY)
        print("final packet  == encrypted(concatenated)= " + str(final_packet))

        # 6. Send with a length prefix so the server knows where the packet ends
        client_socket.sendall(struct.pack(">I", len(final_packet)) + final_packet)

    except socket.error:
        network_is_active = False
    except KeyboardInterrupt:
        network_is_active = False

client_socket.close()