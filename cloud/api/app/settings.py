"""Settings, read from environment variables. See compose.yaml."""
from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    mqtt_host: str = "broker"
    mqtt_port: int = 8884
    cert_dir: str = "/certs"
    public_url: str = "http://localhost:8081"

    # Without an SMTP server, emails are written to the log. For development only.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "Smart Bulb <no-reply@localhost>"

    @model_validator(mode="after")
    def check(self):
        self.public_url = self.public_url.rstrip("/")
        if self.public_url.startswith("https://") and not self.smtp_host:
            raise ValueError("Set SMTP_HOST: a public server must not write sign-in links to its log")
        return self


settings = Settings()
