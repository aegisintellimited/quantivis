from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Central configuration, loaded from environment variables (see
    docker-compose.yml). Nothing sensitive is hardcoded here — the defaults
    below are for local development only and are overridden in any real
    deployment.
    """

    database_url: str = "postgresql+psycopg://aeg8:aeg8_dev_password@localhost:5432/aeg8"

    jwt_secret_key: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    cors_origins: str = "http://localhost:5173"

    # Analytical Provenance (QUAN-71)
    engine_contract_version: str = "1.0.0"
    git_commit_sha: str = "unknown"

    # Runtime Protection & Rate Limiting (QUAN-70)
    simulation_lock_ttl_seconds: int = 60
    rate_limit_persistent_user: int = 5
    rate_limit_persistent_org: int = 15
    rate_limit_whatif_user: int = 30
    rate_limit_whatif_org: int = 60
    rate_limit_window_seconds: int = 60
    rate_limiting_enabled: bool = True
    simulation_lock_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
