"""Creates the certificates, and a unique identity for every bulb.

python factory.py init --host mqtt.example.com
python factory.py make --count 10 --host mqtt.example.com
python factory.py revoke b-0123456789ab

Needs the "cryptography" package. Keep out/ca.key offline: whoever has it can
create bulbs that your cloud trusts.
"""
import argparse
import base64
import csv
import hashlib
import ipaddress
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

OUT = Path(__file__).resolve().parent / "out"
CERTS = Path(__file__).resolve().parent.parent / "api" / "certs"
YEAR = timedelta(days=365)
NOW = datetime.now(timezone.utc) - timedelta(hours=1)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(data)


def pem(obj):
    if isinstance(obj, ec.EllipticCurvePrivateKey):
        return obj.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption())
    return obj.public_bytes(serialization.Encoding.PEM)


def name(cn):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def load_ca():
    key = serialization.load_pem_private_key((OUT / "ca.key").read_bytes(), None)
    return key, x509.load_pem_x509_certificate((OUT / "ca.pem").read_bytes())


def issue(ca_key, ca, cn, usage, years, host=None):
    key = ec.generate_private_key(ec.SECP256R1())
    builder = (x509.CertificateBuilder().subject_name(name(cn)).issuer_name(ca.subject)
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(NOW).not_valid_after(NOW + years * YEAR)
               .add_extension(x509.BasicConstraints(False, None), True)
               .add_extension(x509.ExtendedKeyUsage([usage]), False))
    if host:
        try:
            names = [x509.IPAddress(ipaddress.ip_address(host))]
        except ValueError:
            names = [x509.DNSName(host)]
        builder = builder.add_extension(
            x509.SubjectAlternativeName(names + [x509.DNSName("broker")]), False)
    return key, builder.sign(ca_key, hashes.SHA256())


def write_crl(ca_key, ca, serials):
    # Long-lived on purpose: when a CRL expires, the broker rejects every bulb.
    builder = x509.CertificateRevocationListBuilder().issuer_name(ca.subject).last_update(NOW).next_update(NOW + 20 * YEAR)
    for serial in serials:
        builder = builder.add_revoked_certificate(
            x509.RevokedCertificateBuilder().serial_number(serial).revocation_date(NOW).build())
    data = pem(builder.sign(ca_key, hashes.SHA256()))
    write(OUT / "crl.pem", data)
    write(CERTS / "broker" / "crl.pem", data)


def init(host):
    if (OUT / "ca.key").exists():
        ca_key, ca = load_ca()
        print("Using the existing certificate authority")
    else:
        ca_key = ec.generate_private_key(ec.SECP256R1())
        ca = (x509.CertificateBuilder().subject_name(name("Smart Bulb CA")).issuer_name(name("Smart Bulb CA"))
              .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(NOW).not_valid_after(NOW + 30 * YEAR)
              .add_extension(x509.BasicConstraints(True, 0), True)
              .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), True)
              .sign(ca_key, hashes.SHA256()))
        write(OUT / "ca.key", pem(ca_key))
        write(OUT / "ca.pem", pem(ca))
        write_crl(ca_key, ca, [])
    for folder, file, cn, usage, h in (
        ("broker", "server", host, ExtendedKeyUsageOID.SERVER_AUTH, host),
        ("api", "api", "api", ExtendedKeyUsageOID.CLIENT_AUTH, None),
    ):
        key, cert = issue(ca_key, ca, cn, usage, 2, h)
        write(CERTS / folder / f"{file}.key", pem(key))
        write(CERTS / folder / f"{file}.pem", pem(cert))
        write(CERTS / folder / "ca.pem", pem(ca))
    print("Certificates created for", host)


def make(count, host, server_ca):
    ca_key, ca = load_ca()
    # What the bulb uses to check the broker. On AWS that is Amazon's CA, not ours.
    trusted = Path(server_ca).read_bytes() if server_ca else pem(ca)
    table = OUT / "devices.csv"
    is_new = not table.exists()
    with open(table, "a", newline="") as f:
        os.chmod(table, 0o600)
        rows = csv.writer(f)
        if is_new:
            rows.writerow(["id", "claim_hash"])
        for _ in range(count):
            device = "b-" + secrets.token_hex(6)
            claim = base64.b32encode(secrets.token_bytes(10)).decode()
            setup_code = secrets.token_hex(4)
            key, cert = issue(ca_key, ca, device, ExtendedKeyUsageOID.CLIENT_AUTH, 20)
            folder = OUT / device
            for file, data in (("device.key", pem(key)), ("device.pem", pem(cert)), ("ca.pem", trusted)):
                write(folder / file, data)
            write(folder / "label.txt", f"ID: {device}\nClaim code: {claim}\nWi-Fi setup code: {setup_code}\n".encode())
            write(folder / "nvs.csv", "\n".join([
                "key,type,encoding,value",
                "factory,namespace,,",
                f"id,data,string,{device}",
                f"uri,data,string,mqtts://{host}:8883",
                f"pop,data,string,{setup_code}",
                "ca,file,string,ca.pem",
                "cert,file,string,device.pem",
                "key,file,string,device.key",
                "",
            ]).encode())
            rows.writerow([device, hashlib.sha256(claim.encode()).hexdigest()])
            print(device)


def revoke(device):
    ca_key, ca = load_ca()
    serials = [r.serial_number for r in x509.load_pem_x509_crl((OUT / "crl.pem").read_bytes())]
    serials.append(x509.load_pem_x509_certificate((OUT / device / "device.pem").read_bytes()).serial_number)
    write_crl(ca_key, ca, serials)
    print("Revoked. Restart the broker to apply it.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("init", "make"):
        p = commands.add_parser(command)
        p.add_argument("--host", required=True, help="public name of the MQTT broker")
        if command == "make":
            p.add_argument("--count", type=int, default=1)
            p.add_argument("--server-ca", help="CA file of the broker, if it is not our own")
    commands.add_parser("revoke").add_argument("device")
    args = vars(parser.parse_args())
    {"init": init, "make": make, "revoke": revoke}[args.pop("command")](**args)
