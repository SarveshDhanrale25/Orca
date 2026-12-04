from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    use_mocks: bool = True          # flip to False when A's tools are ready
    frontend_origin: str = "http://localhost:3000"
    llm_api_key: str = ""

settings = Settings()