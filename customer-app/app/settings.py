"""Settings of the customer app. The shared ones are in common/config.py."""
from common.config import CommonSettings


class Settings(CommonSettings):
    mqtt_host: str = "broker"
    mqtt_port: int = 8884
    cert_dir: str = "/certs"
    # Used instead of cert_dir when set, for example from AWS Secrets Manager.
    # The broker is then checked against public certificate authorities.
    mqtt_cert: str = ""
    mqtt_key: str = ""


settings = Settings()
