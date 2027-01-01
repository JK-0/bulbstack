"""Setup commands. Run inside the factory app container.

python manage.py invite boss@example.com    prints a link for the first admin
python manage.py local-certs --host HOST    certificates for running on one machine
python manage.py kms-authority KEY REGION   prints a certificate for a key in AWS KMS
"""
import argparse
import os
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import TypeAdapter, ValidationError

from app import auth, ca
from app.schemas import Email
from common import db


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(data)


def invite(email):
    try:
        email = TypeAdapter(Email).validate_python(email)
    except ValidationError:
        sys.exit("That is not an email address")
    db.start()
    try:
        with db.pool.connection() as c:
            link = auth.invite(c, email)
            auth.audit(c, "command line", "invited", email)
    finally:
        db.pool.close()
    print(f"Open this within {auth.INVITE_HOURS} hours, and do not share it:\n{link}")


def local_certs(folder, host):
    """Keeps an existing authority and renews the other certificates."""
    key_file, cert_file = folder / "ca/ca.key", folder / "ca/ca.pem"
    if key_file.exists():
        key = serialization.load_pem_private_key(key_file.read_bytes(), None)
        cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
        print("Using the existing certificate authority")
    else:
        key = ec.generate_private_key(ec.SECP256R1())
        cert = ca.create_authority(key)
        write(key_file, ca.pem(key))
        write(cert_file, ca.pem(cert))
        write(folder / "broker/crl.pem", ca.revocation_list((key, cert), []))
    for place, name, server in (("broker/server", host, host), ("customer/api", "api", None)):
        own_key, own_cert = ca.issue((key, cert), name, 2, server)
        write(folder / f"{place}.key", ca.pem(own_key))
        write(folder / f"{place}.pem", ca.pem(own_cert))
        write((folder / place).parent / "ca.pem", ca.pem(cert))
    print("Certificates created for", host)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("invite").add_argument("email")
    p = commands.add_parser("local-certs")
    p.add_argument("--host", required=True)
    p.add_argument("--folder", type=Path, default=Path("/certs"))
    p = commands.add_parser("kms-authority")
    p.add_argument("key")
    p.add_argument("region")
    args = parser.parse_args()
    if args.command == "invite":
        invite(args.email)
    elif args.command == "local-certs":
        local_certs(args.folder, args.host)
    else:
        print(ca.pem(ca.create_authority(ca.KmsKey(args.key, args.region))).decode(), end="")
