"""Settings, read from environment variables. See compose.yaml."""
from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    mqtt_host: str = "broker"
    mqtt_port: int = 8884
    cert_dir: str = "/certs"
    # Used instead of cert_dir when set, for example from AWS Secrets Manager.
    # The broker is then checked against public certificate authorities.
    mqtt_cert: str = ""
    mqtt_key: str = ""
    public_url: str = "http://localhost:8081"

    # Amazon SES region. Used instead of SMTP when set.
    ses_region: str = ""
    # Without SES or an SMTP server, emails are written to the log. For development only.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "Smart Bulb <no-reply@localhost>"

    @model_validator(mode="after")
    def check(self):
        self.public_url = self.public_url.rstrip("/")
        if self.public_url.startswith("https://") and not (self.smtp_host or self.ses_region):
            raise ValueError("Set SMTP_HOST or SES_REGION: a public server must not write sign-in links to its log")
        return self


settings = Settings()
