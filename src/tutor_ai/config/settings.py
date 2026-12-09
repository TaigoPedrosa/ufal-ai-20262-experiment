from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=RAIZ / ".env", extra="ignore")

    openai_api_key: str = ""
    openai_base_url: str | None = None
    openai_model: str = "gpt-6-luna"
    openai_judge_model: str = "gpt-6.1-terra"
    tutor_raciocinio: str = ""
    tutor_dados: Path = RAIZ / "data"
    tutor_resultados: Path = RAIZ / "results"
    tutor_timeout_s: float = 60.0
    tutor_replay_latencia: bool = False
    tutor_cache_llm: Path | None = None
