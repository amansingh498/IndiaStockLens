"""Quick script to verify env settings are loading correctly."""

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    print(f"CACHE_TTL_SECONDS={settings.cache_ttl_seconds}")
    print(f"REQUEST_TIMEOUT_SECONDS={settings.request_timeout_seconds}")
    print(f"ENABLE_GEMINI={settings.enable_gemini}")
    print(f"CORS_ORIGINS={settings.cors_origins}")
    print("Environment loaded OK.")


if __name__ == "__main__":
    main()
