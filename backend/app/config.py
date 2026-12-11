from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables (and `.env` in development)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    yoto_client_id: str = ""
    public_url: str = "http://localhost:8080"
    # Callback URL registered at Yoto. Empty = PUBLIC_URL/auth/callback. Set it to
    # http://localhost:8080/auth/callback when Yotube runs on another machine (e.g. Home
    # Assistant): after the Yoto login you paste the address you land on into Yotube.
    yoto_redirect_uri: str = ""
    # Extra host names the app answers to, comma-separated ("*" turns the check off).
    # Local names (*.local, *.lan, *.home, *.internal), localhost and IP addresses always work.
    allowed_hosts: str = ""
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"
    # "library": icons from Yoto's icon library; "album_art": 16x16 icons made from each
    # song's album art (falls back to the library when a song has no usable thumbnail).
    icon_source: Literal["library", "album_art"] = "library"
    sync_cron: str = "0 3 * * *"
    tz: str = "Europe/Paris"
    data_dir: Path = Path("/data")
    static_dir: Path | None = None
    log_level: str = "INFO"
    yoto_api_url: str = "https://api.yotoplay.com"
    yoto_auth_url: str = "https://login.yotoplay.com"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'yotube.db'}"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @property
    def redirect_uri(self) -> str:
        return self.yoto_redirect_uri or f"{self.public_url.rstrip('/')}/auth/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()
