"""guarda o sexo que a pessoa informou, para as cores do painel

Revision ID: 0019
Revises: 0018
Create Date: 2027-01-01 10:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

PAPEL = "painel_conta"


def upgrade() -> None:
    op.add_column("usuario", sa.Column("sexo", sa.String(), nullable=True))
    op.create_check_constraint("ck_usuario_sexo", "usuario", "sexo IN ('feminino', 'masculino', 'outro')")
    op.execute(f"GRANT UPDATE (sexo) ON usuario TO {PAPEL}")


def downgrade() -> None:
    """Perde a resposta. A permissão sai junto com a coluna."""
    op.drop_column("usuario", "sexo")
