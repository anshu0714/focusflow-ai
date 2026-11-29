import pytest
from pydantic import ValidationError

from app.config import Settings


def test_production_defaults_to_secure_cookies() -> None:
    production = Settings(
        _env_file=None,
        environment="production",
        planning_token_secret="x" * 32,
    )

    assert production.secure_cookies is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"environment": "production", "cookie_secure": False},
        {"environment": "production", "planning_token_secret": None},
        {"cookie_samesite": "none", "cookie_secure": False},
        {"cors_origins": "*"},
    ],
)
def test_insecure_browser_configuration_is_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)
