"""OmniDesk: AI-менеджер и единый инбокс для мессенджеров."""
import os
from pathlib import Path


def _load_dotenv() -> None:
    """Подхватить .env из корня проекта или папки backend (переменные окружения важнее)."""
    here = Path(__file__).resolve().parent
    for p in (here.parent.parent / ".env", here.parent / ".env", Path.cwd() / ".env"):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        break


_load_dotenv()
