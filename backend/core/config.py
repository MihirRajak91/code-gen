from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    backend_host: str = Field(default="0.0.0.0", alias="BACKEND_HOST")
    backend_port: int = Field(default=8000, alias="BACKEND_PORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_format: str = Field(default="json", alias="LOG_FORMAT")
    log_file: str = Field(default="backend/logs/app.log", alias="LOG_FILE")
    log_max_bytes: int = Field(default=5_242_880, alias="LOG_MAX_BYTES")
    log_backup_count: int = Field(default=5, alias="LOG_BACKUP_COUNT")
    llm_provider: str = Field(default="openai", alias="LLM_PROVIDER")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_base_url: str = Field(default="", alias="OPENAI_BASE_URL")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    default_model: str = Field(default="gpt-4.1-mini", alias="DEFAULT_MODEL")
    orchestrator_model: str = Field(default="gpt-4.1-mini", alias="ORCHESTRATOR_MODEL")
    schema_analyst_model: str = Field(default="gpt-4.1-mini", alias="SCHEMA_ANALYST_MODEL")
    design_conversation_model: str = Field(default="gpt-4.1-mini", alias="DESIGN_CONVERSATION_MODEL")
    planner_model: str = Field(default="gpt-4.1-mini", alias="PLANNER_MODEL")
    critic_model: str = Field(default="gpt-4.1-mini", alias="CRITIC_MODEL")
    ir_compiler_model: str = Field(default="gpt-4.1-mini", alias="IR_COMPILER_MODEL")
    emitter_model: str = Field(default="gpt-4.1-mini", alias="EMITTER_MODEL")
    patch_classifier_model: str = Field(
        default="gpt-4.1-mini", alias="PATCH_CLASSIFIER_MODEL"
    )
    ir_builder_max_attempts: int = Field(default=3, alias="IR_BUILDER_MAX_ATTEMPTS")


settings = Settings()
