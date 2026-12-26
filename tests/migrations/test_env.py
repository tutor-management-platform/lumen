# GIVEN an environment without the settings of the application
# WHEN the migrations run
# THEN they succeed, because they need only the database settings
def test_runs_without_the_application_settings(alembic):
    alembic("upgrade", "head", JWT_SECRET="", EMAIL_BACKEND="")
