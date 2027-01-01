"""Shuts blocked bulbs out of the broker."""
import os

import boto3
from botocore.exceptions import ClientError
from cryptography import x509
from cryptography.hazmat.primitives import hashes

from . import ca
from .settings import settings


def block(c, certificate):
    """Called inside the database transaction that marks the bulb as blocked."""
    if settings.iot_region:
        _block_aws(certificate)
    if settings.crl_file:
        rows = c.execute("SELECT certificate FROM devices WHERE status = 'blocked' AND certificate IS NOT NULL")
        new = settings.crl_file + ".new"
        with open(new, "wb") as f:
            f.write(ca.revocation_list(ca.load(), [r["certificate"] for r in rows]))
        os.replace(new, settings.crl_file)


def _block_aws(certificate):
    iot = boto3.client("iot", region_name=settings.iot_region)
    # AWS IoT uses the SHA-256 of the certificate as its ID.
    cert_id = x509.load_pem_x509_certificate(certificate.encode()).fingerprint(hashes.SHA256()).hex()
    try:
        iot.describe_certificate(certificateId=cert_id)
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        # It never connected. Register it, or it could still join later.
        iot.register_certificate_without_ca(certificatePem=certificate, status="INACTIVE")
    iot.update_certificate(certificateId=cert_id, newStatus="REVOKED")
