"""Settings of the factory app. The shared ones are in common/config.py."""
from common.config import CommonSettings


class Settings(CommonSettings):
    customer_url: str = "http://localhost:8081"  # opened by the QR code on each bulb
    mqtt_public_host: str = "localhost"  # the broker, as bulbs reach it

    # Certificate authority: a key file, or a key that never leaves AWS KMS
    ca_cert_file: str = "/ca/ca.pem"
    ca_cert: str = ""  # used instead of ca_cert_file when set
    ca_key_file: str = "/ca/ca.key"
    ca_kms_key: str = ""  # used instead of ca_key_file when set
    aws_region: str = ""

    # What bulbs use to check the broker. Empty means our own authority.
    broker_ca_file: str = ""

    # How blocked bulbs are shut out of the broker
    crl_file: str = ""  # Mosquitto
    iot_region: str = ""  # AWS IoT Core


settings = Settings()
