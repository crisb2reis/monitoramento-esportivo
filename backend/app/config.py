from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Lida das variáveis de ambiente ou do arquivo .env na raiz do projeto."""

    # Variável vazia vale o mesmo que não informada.
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_ignore_empty=True, extra="ignore")

    database_url: str = "postgresql+psycopg://painel:painel-local@localhost:5434/painel"
    # Só o app.acesso lê. É a senha que a DATABASE_URL da API usa.
    postgres_password_api: SecretStr = SecretStr("")
    # Cifra a chave do Garmin guardada no banco. Crie uma com python -m app.cofre
    # SecretStr não aparece em logs nem em mensagens de erro.
    chave_de_cifragem: SecretStr = SecretStr("")
    # Define que dia é hoje. Treinos e sono já vêm com a data local de onde aconteceram.
    fuso_horario: ZoneInfo = ZoneInfo("America/Sao_Paulo")

    # Mostra dados de exemplo até a conta receber os primeiros dados reais
    dados_ficticios: bool = True

    # De quanto em quanto tempo buscar dados novos no Garmin
    sincronizar_a_cada_min: Annotated[int, Field(ge=15)] = 60
    # Backup: onde guardar e quantos dias manter
    pasta_das_copias: Path = Path(__file__).parents[2] / "copias"
    guardar_copias: Annotated[int, Field(ge=1)] = 14


config = Config()
