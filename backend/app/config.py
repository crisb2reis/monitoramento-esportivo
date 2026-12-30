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
    # Cliente OAuth criado no Google Cloud. Veja docs/google.md
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    # Endereço em que o painel é aberto no navegador. O Google devolve a pessoa para ele.
    endereco_do_painel: str = "http://localhost:3003"
    # Publicados em https://accounts.google.com/.well-known/openid-configuration. Só os testes trocam.
    google_url_de_entrada: str = "https://accounts.google.com/o/oauth2/v2/auth"
    google_url_do_token: str = "https://oauth2.googleapis.com/token"
    # Conta do Mercado Pago que recebe as assinaturas. Vazio: a cobrança fica desligada. Veja docs/pagamentos.md
    mercado_pago_access_token: SecretStr = SecretStr("")
    # Confere se um aviso de pagamento veio mesmo do Mercado Pago
    mercado_pago_assinatura_secreta: SecretStr = SecretStr("")
    # Só os testes trocam.
    mercado_pago_url: str = "https://api.mercadopago.com"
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

    @property
    def google_configurado(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret.get_secret_value())

    @property
    def cobranca_ligada(self) -> bool:
        return bool(self.mercado_pago_access_token.get_secret_value())


config = Config()
