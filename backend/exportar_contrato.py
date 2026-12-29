"""Escreve o contrato OpenAPI na saída padrão. Usado por npm run tipos:gerar."""

import json

from app.main import app

print(json.dumps(app.openapi(), ensure_ascii=False, indent=2))
