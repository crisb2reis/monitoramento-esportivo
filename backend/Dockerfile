FROM python:3.13-slim-bookworm
RUN pip install --no-cache-dir uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY alembic.ini ./
COPY migracoes ./migracoes
COPY app ./app
RUN useradd --create-home painel
USER painel
# Carrega os dados fictícios e abre a API. O banco é criado e atualizado antes, pelo serviço migracao.
CMD ["sh", "-c", "python -m app.ficticios.carregar && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
