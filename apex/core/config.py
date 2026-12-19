import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _env_int(name, default, minimum=1, maximum=100000):
    try:
        value = int(os.getenv(name, str(default)))
        return max(minimum, min(value, maximum))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = "Apex Coding Agent"
    version: str = "2.0.0"

    host: str = "127.0.0.1"
    port: int = 8765
    debug: bool = False

    database_path: Path = PROJECT_ROOT / "data" / "apex.db"
    log_dir: Path = PROJECT_ROOT / "logs"
    workspace_dir: Path = PROJECT_ROOT / "workspace"

    log_level: str = "INFO"

    max_task_iterations: int = 15
    task_timeout_seconds: int = 600
    max_output_chars: int = 20000

    api_token: str = ""
    api_key: str = ""
    api_base_url: str = ""
    model_name: str = ""

    provider_timeout: int = 120
    provider_retries: int = 2

    @classmethod
    def from_env(cls):
        return cls(
            host=os.getenv("APEX_HOST", "127.0.0.1"),
            port=_env_int("APEX_PORT", 8765, 1, 65535),
            debug=os.getenv("APEX_DEBUG", "false").lower() == "true",

            database_path=Path(os.getenv(
                "APEX_DATABASE",
                str(PROJECT_ROOT / "data" / "apex.db")
            )),
            log_dir=Path(os.getenv(
                "APEX_LOG_DIR",
                str(PROJECT_ROOT / "logs")
            )),
            workspace_dir=Path(os.getenv(
                "APEX_WORKSPACE",
                str(PROJECT_ROOT / "workspace")
            )),

            log_level=os.getenv("APEX_LOG_LEVEL", "INFO").upper(),

            max_task_iterations=_env_int(
                "APEX_MAX_ITERATIONS", 15
            ),
            task_timeout_seconds=_env_int(
                "APEX_TASK_TIMEOUT", 600
            ),
            max_output_chars=_env_int(
                "APEX_MAX_OUTPUT", 20000
            ),

            api_token=os.getenv("APEX_API_TOKEN", ""),
            api_key=os.getenv("APEX_API_KEY", ""),
            api_base_url=os.getenv("APEX_API_BASE_URL", ""),
            model_name=os.getenv("APEX_MODEL", ""),

            provider_timeout=_env_int(
                "APEX_PROVIDER_TIMEOUT", 120, 5, 3600
            ),
            provider_retries=_env_int(
                "APEX_PROVIDER_RETRIES", 2, 0, 5
            ),
        )

    def validate_provider_url(self):
        if not self.api_base_url:
            return False

        try:
            parsed = urlsplit(self.api_base_url)

            return (
                parsed.scheme in ("http", "https")
                and bool(parsed.hostname)
                and not parsed.username
                and not parsed.password
            )
        except ValueError:
            return False

    def prepare_directories(self):
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.workspace_dir.mkdir(parents=True, exist_ok=True)


settings = Settings.from_env()
