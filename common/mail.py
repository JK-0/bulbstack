import logging
import smtplib
import ssl
from email.message import EmailMessage

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from .config import settings

log = logging.getLogger("uvicorn.error")


def send(to, subject, text):
    """Runs as a background task, so a failure is logged instead of raised."""
    if settings.ses_region:
        send_ses(to, subject, text)
        return
    if not settings.smtp_host:
        log.info("Email to %s: %s\n%s", to, subject, text)
        return
    message = EmailMessage()
    message["From"] = settings.mail_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    tls = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, 465, timeout=15, context=tls)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
        with server:
            if settings.smtp_port != 465:
                server.starttls(context=tls)
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException):
        log.exception("Could not send an email: %s", subject)


def send_ses(to, subject, text):
    try:
        boto3.client("sesv2", region_name=settings.ses_region).send_email(
            FromEmailAddress=settings.mail_from,
            Destination={"ToAddresses": [to]},
            Content={"Simple": {"Subject": {"Data": subject}, "Body": {"Text": {"Data": text}}}},
        )
    except (BotoCoreError, ClientError):
        log.exception("Could not send an email: %s", subject)
