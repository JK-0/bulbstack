"""What a secure upload needs: check the signed firmware, and encrypt one identity."""
import hashlib
import os
import struct
import zlib

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa, utils
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

SECTOR = 4096
SIGNATURE = 1216  # bytes of one signature block; see "Secure Boot v2" in the ESP-IDF guide


def signed_by(image, start, end):
    """Returns the fingerprint of the key that signed the program at this address, or None."""
    for at in range(start + SECTOR, min(end, len(image)), SECTOR):
        block = image[at:at + SIGNATURE]
        if len(block) < SIGNATURE or block[:4] != b"\xe7\x02\0\0":
            continue
        if struct.unpack_from("<I", block, 1196)[0] != zlib.crc32(block[:1196]):
            continue
        digest = hashlib.sha256(image[start:at]).digest()
        if digest != block[4:36]:
            continue
        number = lambda a, b: int.from_bytes(block[a:b], "little")
        key = rsa.RSAPublicNumbers(number(420, 424), number(36, 420)).public_key()
        try:
            key.verify(block[812:1196][::-1], digest, padding.PSS(padding.MGF1(hashes.SHA256()), 32),
                       utils.Prehashed(hashes.SHA256()))
        except InvalidSignature:
            continue
        return hashlib.sha256(block[36:812]).hexdigest()
    return None


def encrypt_identity(identity):
    """Encrypts nvs.bin with a new random key. Returns it with the content of the nvs_keys partition."""
    key = os.urandom(64)
    data = bytearray(identity)
    for page in range(0, len(data), SECTOR):
        states = int.from_bytes(data[page + 32:page + 64], "little")
        for entry in range(126):
            if states >> (2 * entry) & 3 != 2:  # only entries in use are encrypted
                continue
            at = page + 64 + 32 * entry
            xts = Cipher(algorithms.AES(key), modes.XTS(at.to_bytes(16, "little"))).encryptor()
            data[at:at + 32] = xts.update(bytes(data[at:at + 32])) + xts.finalize()
    return bytes(data), (key + struct.pack("<I", zlib.crc32(key, 0xFFFFFFFF))).ljust(SECTOR, b"\xff")
