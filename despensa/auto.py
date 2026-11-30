# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "mcp>=1.9,<2",
#   "cookidoo-api>=0.19",
#   "python-dotenv>=1.0",
# ]
# ///
"""Tarea nocturna de la despensa: importa compras de ./bandeja y descuenta el plan de Cookidoo de hoy.
Uso: uv run --script auto.py [YYYY-MM-DD]"""
import asyncio
import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server as S  # noqa: E402


async def main() -> None:
    dia = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
    res = {"cuando": datetime.now().isoformat(timespec="seconds"), "bandeja": S.importar_bandeja()}
    try:
        res["plan"] = await S.descontar_plan(dia)
    except Exception as e:  # noqa: BLE001
        res["error_plan"] = str(e)
    finally:
        if S._session is not None:
            await S._session.close()
    print(json.dumps(res, ensure_ascii=False))


asyncio.run(main())
