import os

MIN_ADMIN_PASSWORD_LENGTH = 12


def required_admin_password() -> str:
    """Return ADMIN_PASSWORD, or raise ValueError. There is no default on purpose."""
    password = os.getenv("ADMIN_PASSWORD", "")
    if len(password) < MIN_ADMIN_PASSWORD_LENGTH:
        raise ValueError(
            "Set ADMIN_PASSWORD to at least "
            f"{MIN_ADMIN_PASSWORD_LENGTH} characters to create the admin user."
        )
    return password
