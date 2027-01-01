"""Settings used by both apps, read from environment variables."""
from pydantic import model_validator
from pydantic_settings import BaseSettings


class CommonSettings(BaseSettings):
    database_url: str = ""
    public_url: str = "http://localhost"  # where people open this app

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


settings = CommonSettings()
