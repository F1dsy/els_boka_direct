import os

from els_boka_direct.core.config import get_settings


def test_get_settings_loads_dotenv_and_preserves_process_environment(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "\n".join(
            (
                "ELS_BOKA_BASE_URL=https://els.example.test/",
                "ELS_BOKA_USERNAME=file-user",
                "ELS_BOKA_PASSWORD=file-password",
            )
        ),
        encoding="utf-8",
    )

    keys = (
        "ELS_BOKA_BASE_URL",
        "ELS_BOKA_USERNAME",
        "ELS_BOKA_PASSWORD",
    )
    previous_values = {key: os.environ.get(key) for key in keys}
    try:
        for key in keys:
            os.environ.pop(key, None)
        os.environ["ELS_BOKA_USERNAME"] = "process-user"

        settings = get_settings()

        assert settings.els_boka_base_url == "https://els.example.test"
        assert settings.els_boka_username == "process-user"
        assert settings.els_boka_password == "file-password"
    finally:
        for key, value in previous_values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
