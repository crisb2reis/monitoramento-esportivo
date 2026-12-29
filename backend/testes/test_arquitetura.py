"""As telas não podem depender do Garmin: só o módulo próprio conhece a API dele."""

import subprocess
import sys


def test_api_do_painel_nao_carrega_o_garmin():
    codigo = "import sys, app.main; print([m for m in sys.modules if 'garmin' in m])"
    saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True)
    assert saida.stdout.strip() == "[]"
