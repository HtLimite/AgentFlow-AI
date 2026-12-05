from app.core import config


def test_checkout_defaults_and_api_override_are_loaded_independently_of_cwd(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    api = repo / "apps" / "api"
    api.mkdir(parents=True)
    (repo / "pnpm-workspace.yaml").touch()
    (repo / ".env").write_text("DEFAULT_CHAT_MODEL=repo-model\nDEFAULT_EMBEDDING_MODEL=repo-embed\n")
    (api / ".env").write_text("DEFAULT_CHAT_MODEL=api-model\n")
    monkeypatch.setattr(config, "__file__", str(api / "app" / "core" / "config.py"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DEFAULT_CHAT_MODEL", raising=False)
    monkeypatch.delenv("DEFAULT_EMBEDDING_MODEL", raising=False)

    assert config._dotenv_files() == (repo / ".env", api / ".env")
    settings = config.Settings(_env_file=config._dotenv_files())
    assert settings.default_chat_model == "api-model"
    assert settings.default_embedding_model == "repo-embed"

    monkeypatch.setenv("DEFAULT_CHAT_MODEL", "env-model")
    assert config.Settings(_env_file=config._dotenv_files()).default_chat_model == "env-model"


def test_standalone_image_resolves_only_its_api_env(tmp_path, monkeypatch):
    api = tmp_path / "image" / "app"
    monkeypatch.setattr(config, "__file__", str(api / "app" / "core" / "config.py"))
    assert config._dotenv_files() == (api / ".env",)
