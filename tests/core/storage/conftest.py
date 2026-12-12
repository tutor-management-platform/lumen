from lumen.core.config import Settings

SETTINGS_BASE = {
    "postgres_db": "lumen",
    "postgres_user": "lumen",
    "postgres_password": "s3cr3t",
    "jwt_secret": "jwt-secret-long-enough-for-hs256-x",
    "session_secret": "session-secret-long-enough-for-signing",
    "google_client_id": "client-id",
    "google_client_secret": "client-secret",
    "zoom_client_id": "zoom-client-id",
    "zoom_client_secret": "zoom-client-secret",
    "oauth_token_encryption_key": "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI=",
    "s3_access_key_id": "key",
    "s3_secret_access_key": "secret",
    "s3_bucket": "lumen",
    "email_backend": "log",
    "email_from": "Lumen <no-reply@localhost>",
    "frontend_url": "http://localhost:5173",
}


def build_settings(**overrides) -> Settings:
    return Settings(_env_file=None, **(SETTINGS_BASE | overrides))
