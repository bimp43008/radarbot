from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    openai_api_key: str
    openai_base_url: str | None = None
    openai_model: str = "deepseek-chat"
    database_url: str = "postgresql://postgres:radar@localhost:5432/radar"
    redis_url: str = "redis://localhost:6379/0"
    resume_path: str = "resume.md"
    model_config = {"env_file": ".env"}
    sources: str = "fixture"
    fixture_path: str = "data/vacancies_sample.json"
    sj_secret_key: str = ""
    sj_keyword: str = "python стажер, ml инженер python"
    sj_limit: int = 20 
    sj_days: int = 3
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

settings = Settings()