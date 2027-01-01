from common.mail import send

from .settings import settings


# Tokens go after the # so that they never reach server or proxy logs.
def send_verify(to, token):
    send(to, "Confirm your email", f"""Open this link to finish creating your Smart Bulb account:

{settings.public_url}/#verify={token}

It works for 24 hours. If you did not ask for this, ignore this email.
""")


def send_exists(to):
    send(to, "You already have an account", f"""Someone tried to create a Smart Bulb account with this email, but it already has one.

Sign in, or reset your password, at {settings.public_url}/

If this was not you, ignore this email.
""")


def send_reset(to, token):
    send(to, "Reset your password", f"""Open this link to choose a new Smart Bulb password:

{settings.public_url}/#reset={token}

It works for 1 hour. If you did not ask for this, ignore this email.
""")
