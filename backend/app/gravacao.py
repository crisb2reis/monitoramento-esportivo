"""Gravação de dados importados. Gravar de novo atualiza a linha, sem duplicar."""

from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .modelos import Atividade, Hrv, Marca, Mes, Noite, ResumoDiario, Volta

# O que identifica cada linha. O banco garante que ela seja única e preenche a conta sozinho.
CHAVES = {
    Atividade: ("usuario_id", "origem", "id_origem"),
    Noite: ("usuario_id", "data"),
    Hrv: ("usuario_id", "data"),
    ResumoDiario: ("usuario_id", "data"),
    Mes: ("usuario_id", "mes"),
    Volta: ("atividade_id", "numero"),
    Marca: ("atividade_id", "medida", "referencia"),
}


def gravar(s: Session, tabela: type, linhas: list[dict]) -> None:
    """Todas as linhas precisam ter as mesmas colunas. Uma coluna que não vier mantém o valor já gravado."""
    if not linhas:
        return
    if any(linha.keys() != linhas[0].keys() for linha in linhas):
        raise ValueError("As linhas gravadas juntas precisam ter as mesmas colunas")
    chave = CHAVES[tabela]
    comando = insert(tabela)
    novos = {c: comando.excluded[c] for c in linhas[0] if c not in chave}
    if tabela is Atividade:
        # Quem troca o esporte no Garmin perde o tipo escolhido, que não existe na outra modalidade.
        mesma = Atividade.modalidade == comando.excluded.modalidade
        novos["tipo_manual"] = case((mesma, Atividade.tipo_manual))
    s.execute(comando.on_conflict_do_update(index_elements=chave, set_=novos), linhas)
