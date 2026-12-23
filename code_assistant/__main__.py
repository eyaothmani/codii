import sys

from code_assistant.cli import app

try:
    app()
except ModuleNotFoundError as exc:
    print(f"Dépendance manquante ({exc.name}) : pip install -r requirements.txt", file=sys.stderr)
    sys.exit(1)
