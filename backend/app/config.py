from zoneinfo import ZoneInfo

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Lida das variáveis de ambiente ou do arquivo .env na raiz do projeto."""

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://painel:painel-local@localhost:5434/painel"
    # SecretStr não aparece em logs nem em mensagens de erro.
    garmin_personal_api_key: SecretStr = SecretStr("")
    # Define que dia é hoje. Treinos e sono já vêm com a data local de onde aconteceram.
    fuso_horario: ZoneInfo = ZoneInfo("America/Sao_Paulo")


config = Config()
