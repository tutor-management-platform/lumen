def test_runs_without_the_application_settings(alembic):
    alembic("upgrade", "head", JWT_SECRET="", EMAIL_BACKEND="")
