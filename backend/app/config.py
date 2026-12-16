from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    use_mocks: bool = True
    frontend_origin: str = "http://localhost:3000"

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_fallback_model: str = "llama-3.1-8b-instant"   # verify it still exists on Groq
    llm_timeout_s: float = 15.0
    llm_retries: int = 1

    demo_now_ist: str = ""   # ISO-8601 IST; when set, used as the reference "now" for intent parsing

settings = Settings()