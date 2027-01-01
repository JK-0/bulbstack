"""Certificate authority. Every bulb gets a certificate signed here."""
import ipaddress
from datetime import datetime, timedelta, timezone
from functools import cache
from pathlib import Path

import boto3
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from .settings import settings

YEAR = timedelta(days=365)


class KmsKey(ec.EllipticCurvePrivateKey):
    """A signing key inside AWS KMS. AWS signs for us and never shows the key."""

    def __init__(self, key_id, region):
        self.key_id = key_id
        self.kms = boto3.client("kms", region_name=region)
        self._public = serialization.load_der_public_key(self.kms.get_public_key(KeyId=key_id)["PublicKey"])

    curve = property(lambda self: self._public.curve)
    key_size = property(lambda self: self._public.key_size)

    def public_key(self):
        return self._public

    def sign(self, data, signature_algorithm):
        # KMS does the hashing. It takes up to 4096 bytes; our certificates are about 400.
        return self.kms.sign(KeyId=self.key_id, Message=data, MessageType="RAW",
                             SigningAlgorithm="ECDSA_SHA_256")["Signature"]

    def _unavailable(self, *args, **kwargs):
        raise NotImplementedError("The key stays in AWS KMS")

    exchange = private_numbers = private_bytes = _unavailable

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


def pem(obj):
    if isinstance(obj, ec.EllipticCurvePrivateKey):
        return obj.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption())
    return obj.public_bytes(serialization.Encoding.PEM)


@cache
def load():
    """Returns the authority's key and certificate."""
    if settings.ca_kms_key:
        key = KmsKey(settings.ca_kms_key, settings.aws_region)
    else:
        key = serialization.load_pem_private_key(Path(settings.ca_key_file).read_bytes(), None)
    cert = x509.load_pem_x509_certificate(settings.ca_cert.encode() or Path(settings.ca_cert_file).read_bytes())
    if cert.public_key() != key.public_key():
        raise RuntimeError("The certificate authority's key and certificate do not belong together")
    return key, cert


def _name(text):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])


def _start():
    return datetime.now(timezone.utc) - timedelta(hours=1)


def create_authority(key):
    """Returns a self-signed certificate. Create it once: bulbs depend on it for life."""
    name = _name("Smart Bulb CA")
    return (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(_start()).not_valid_after(_start() + 30 * YEAR)
            .add_extension(x509.BasicConstraints(True, 0), True)
            .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), True)
            .sign(key, hashes.SHA256()))


def issue(authority, name, years, server_host=None):
    """Returns a new key and its certificate, for a client or for the broker."""
    ca_key, ca_cert = authority
    key = ec.generate_private_key(ec.SECP256R1())
    usage = ExtendedKeyUsageOID.SERVER_AUTH if server_host else ExtendedKeyUsageOID.CLIENT_AUTH
    builder = (x509.CertificateBuilder().subject_name(_name(name)).issuer_name(ca_cert.subject)
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(_start()).not_valid_after(_start() + years * YEAR)
               .add_extension(x509.BasicConstraints(False, None), True)
               .add_extension(x509.ExtendedKeyUsage([usage]), False))
    if server_host:
        try:
            host = x509.IPAddress(ipaddress.ip_address(server_host))
        except ValueError:
            host = x509.DNSName(server_host)
        builder = builder.add_extension(x509.SubjectAlternativeName([host, x509.DNSName("broker")]), False)
    return key, builder.sign(ca_key, hashes.SHA256())


def revocation_list(authority, certificates):
    """The list of blocked certificates that Mosquitto reads."""
    ca_key, ca_cert = authority
    # Long-lived on purpose: when the list expires, the broker rejects every bulb.
    builder = (x509.CertificateRevocationListBuilder().issuer_name(ca_cert.subject)
               .last_update(_start()).next_update(_start() + 20 * YEAR))
    for text in certificates:
        serial = x509.load_pem_x509_certificate(text.encode()).serial_number
        builder = builder.add_revoked_certificate(
            x509.RevokedCertificateBuilder().serial_number(serial).revocation_date(_start()).build())
    return pem(builder.sign(ca_key, hashes.SHA256()))
