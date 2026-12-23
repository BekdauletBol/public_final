"""Runtime configuration for public.safe.

Every environment variable the application reads is declared here as a field of
:class:`Settings` and mirrored, with a comment, in ``<root>/.env.example``.
Keep the two in sync in the same milestone.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

#: Repository root (``<root>`` in the specification).
ROOT_DIR: Path = Path(__file__).resolve().parents[2]
#: Directory holding the Markdown docs (served rendered at ``/help/...``).
DOCS_DIR: Path = ROOT_DIR / "docs"
#: Command the operator must run to create the admin password hash.
SET_PASSWORD_COMMAND = "publicsafe admin set-password"


class ConfigError(RuntimeError):
    """The configuration cannot support starting the server (human-readable message)."""


class Settings(BaseSettings):
    """All configuration, read from the environment and ``<root>/.env``."""

    model_config = SettingsConfigDict(
        hide_input_in_errors=True,  # a rejected value may be a secret
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- application ---------------------------------------------------------
    app_env: Literal["development", "production", "test"] = "development"
    host: str = "0.0.0.0"
    port: int = Field(default=8443, ge=1, le=65535)
    ssl_certfile: Path = ROOT_DIR / "certs" / "dev.pem"
    ssl_keyfile: Path = ROOT_DIR / "certs" / "dev-key.pem"
    public_url: str | None = None
    frontend_dist: Path = ROOT_DIR / "frontend" / "dist"
    data_dir: Path = ROOT_DIR / "data"
    log_level: str = "INFO"
    log_json: bool = True

    # --- admin ---------------------------------------------------------------
    admin_username: str = Field(default="admin", min_length=1, max_length=80)
    admin_password_hash: str | None = None
    session_idle_hours: float = Field(default=12.0, gt=0)

    # --- database ------------------------------------------------------------
    database_url: str = "sqlite+pysqlite:///data/publicsafe.db"
    auto_migrate: bool = True

    # --- pairing (Section G) -------------------------------------------------
    pin_alphabet: Literal["letters", "digits"] = "letters"
    pin_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    pin_max_attempts: int = Field(default=5, ge=1, le=20)

    # --- inference and scheduling (Section H) --------------------------------
    model_path: str = "yolov8n.pt"
    inference_device: str | None = None
    inference_half: bool = False
    inference_imgsz: int = Field(default=640, ge=160, le=1920)
    scheduler_strategy: Literal["latest", "fifo"] = "latest"
    max_frame_bytes: int = Field(default=1_500_000, ge=10_000)
    detector: Literal["none", "fake", "yolo"] = "yolo"
    fake_detector_sleep_ms: float = Field(default=0.0, ge=0, le=5000)
    rate_abuse_seconds: float = Field(default=10.0, gt=0, le=600)
    metric_sample_interval_s: float = Field(default=5.0, gt=0, le=600)

    # --- alerts (F-ALERT-1, ADR 0012) ----------------------------------------
    alert_webhook_url: str | None = None
    alert_webhook_secret: str | None = None
    alert_timeout_s: float = Field(default=2.0, gt=0, le=30)
    alert_max_attempts: int = Field(default=3, ge=1, le=10)
    alert_queue_size: int = Field(default=100, ge=1, le=10_000)

    # --- websockets and liveness (E.3, F.7, F-CAM-1) -------------------------
    ws_auth_timeout_s: float = Field(default=5.0, gt=0, le=60)
    offline_after_s: float = Field(default=10.0, gt=0, le=600)
    sweep_interval_s: float = Field(default=2.0, gt=0, le=60)
    metrics_interval_s: float = Field(default=2.0, gt=0, le=60)
    ack_every: int = Field(default=10, ge=1, le=1000)

    # --- modes ---------------------------------------------------------------
    eval_record: bool = False
    test_mode: bool = False

    @field_validator("ssl_certfile", "ssl_keyfile", "frontend_dist", "data_dir", mode="after")
    @classmethod
    def _anchor_to_root(cls, value: Path) -> Path:
        """Relative paths in .env are relative to ``<root>``, whatever the working directory."""
        return value if value.is_absolute() else ROOT_DIR / value

    @field_validator(
        "admin_password_hash",
        "public_url",
        "inference_device",
        "alert_webhook_url",
        "alert_webhook_secret",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        """Treat an empty value in ``.env`` (``KEY=``) as unset."""
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("alert_webhook_url", mode="after")
    @classmethod
    def _http_url(cls, value: str | None) -> str | None:
        """Only http(s) with a host, and no ``user:password@``.

        urllib would also open ``file:`` URLs, and it treats credentials as part
        of the host name, so they would end up in a DNS query.
        """
        if value is not None:
            parts = urlsplit(value)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ValueError("ALERT_WEBHOOK_URL must be an http:// or https:// URL")
            if parts.username is not None or parts.password is not None:
                raise ValueError(
                    "ALERT_WEBHOOK_URL must not contain user:password@; use ALERT_WEBHOOK_SECRET"
                )
        return value

    @property
    def log_level_name(self) -> str:
        return self.log_level.upper()

    @property
    def resolved_model_path(self) -> Path:
        """``MODEL_PATH`` relative paths live under ``<data_dir>/models``."""
        path = Path(self.model_path)
        return path if path.is_absolute() else self.data_dir / "models" / path

    @property
    def recordings_dir(self) -> Path:
        return self.data_dir / "recordings"


def startup_checks(settings: Settings, *, require_tls: bool = True) -> list[str]:
    """Validate that the server may start.

    Returns a list of warnings to print. Raises :class:`ConfigError` with a
    message that tells the operator exactly what to do when the server must
    refuse to start (F-ADM-1, TEST_MODE in production, missing certificates).
    """
    problems: list[str] = []
    warnings: list[str] = []

    if not settings.admin_password_hash:
        problems.append(
            "ADMIN_PASSWORD_HASH is not set. "
            f"Run `{SET_PASSWORD_COMMAND}` to choose the admin password; "
            "it writes the argon2id hash to .env."
        )
    if settings.test_mode and settings.app_env == "production":
        problems.append("TEST_MODE=1 is refused when APP_ENV=production.")
    if require_tls:
        for name, path in (
            ("SSL_CERTFILE", settings.ssl_certfile),
            ("SSL_KEYFILE", settings.ssl_keyfile),
        ):
            if not path.is_file():
                problems.append(f"{name} not found at {path}. Run `make certs` to create it.")

    if settings.test_mode:
        warnings.append("TEST_MODE=1: test-only endpoints (/api/test/*) are enabled.")
    if settings.scheduler_strategy == "fifo":
        warnings.append(
            "SCHEDULER_STRATEGY=fifo is for experiments only (unbounded shared queue); "
            "use `latest` for normal operation."
        )
    if settings.eval_record:
        warnings.append("EVAL_RECORD=1: every processed frame is written to data/recordings/.")

    if problems:
        raise ConfigError("\n".join(problems))
    return warnings


def write_env_value(env_file: Path, key: str, value: str, template: Path | None = None) -> None:
    """Set ``KEY='value'`` in a dotenv file, replacing an existing line or appending.

    The file is created from ``template`` (``.env.example``) when missing. The
    value is single-quoted so that ``$`` (as in argon2 hashes) is never expanded.
    """
    if "'" in value or "\n" in value:
        raise ValueError("value must not contain quotes or newlines")
    if not env_file.exists():
        source = template if template is not None else env_file.with_name(".env.example")
        env_file.write_text(source.read_text(encoding="utf-8") if source.exists() else "")
    lines = env_file.read_text(encoding="utf-8").splitlines()
    new_line = f"{key}='{value}'"
    replaced = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(f"{key}=") or stripped.startswith(f"export {key}="):
            lines[index] = new_line
            replaced = True
    if not replaced:
        lines.append(new_line)
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings instance (cached)."""
    return Settings()
