from alembic import context

from app.banco import motor
from app.modelos import Base

with motor.connect() as conexao:
    context.configure(connection=conexao, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
