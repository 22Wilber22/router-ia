import os
import re
import tempfile
from pathlib import Path

GENERAL = "General"


def project_key(path):
    return GENERAL if not path or path == GENERAL else str(Path(path).resolve())


def destination(text):
    # Las rutas con espacios se aceptan entre comillas o solas en su propia línea.
    match = re.search(
        r'(?im)^[ \t]*(?:(?:trabaja|trabajar|trabajemos|abre|usa|utiliza|quiero que trabajes|proyecto|ruta)\b'
        r'(?:[ \t]+(?:en|con|sobre|desde|la|el|esta|este|carpeta|ruta|proyecto|directamente))*[ \t]*:?[ \t]*)?'
        r'(?:"((?:~/|/)[^"\n]+)"|\x27((?:~/|/)[^\x27\n]+)\x27|`((?:~/|/)[^`\n]+)`|((?:~/|/)[^\n]+))', text)
    if not match:
        return None
    raw = next(value for value in match.groups() if value).strip()
    path = Path(raw).expanduser()
    if match.group(4) and not path.is_dir():
        raw = raw.split()[0].rstrip(".,;:")
        path = Path(raw).expanduser()
    if not path.is_dir():
        raise ValueError(f"No encuentro la carpeta {path}. Si contiene espacios, usa comillas.")
    return str(path.resolve())


def projects_dir():
    configured = os.environ.get("ROUTER_IA_PROJECTS_DIR", "").strip()
    return Path(configured).expanduser() if configured else Path.home() / "Documents" / "Codex"


def new_project():
    parent = projects_dir()
    parent.mkdir(parents=True, exist_ok=True)
    return tempfile.mkdtemp(prefix="proyecto-", dir=parent)


def _is_safe_project_file(root_resolved, rel_name):
    candidate = root_resolved / rel_name
    if candidate.is_symlink() or not candidate.is_file():
        return False
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        return False
    return resolved.is_relative_to(root_resolved)


def mentioned_files(path, text):
    if path == GENERAL:
        return []
    root_resolved = Path(path).resolve()
    names = re.findall(r'(?<![\w./-])([\w-]+(?:/[\w-]+)*\.[a-zA-Z0-9]+)(?![\w/-])',text)
    if re.search(r'(?i)\breadme\b',text):
        names.append("README.md")
    allowed = {".md",".txt",".py",".go",".js",".jsx",".ts",".tsx",".css",".html",".rs",".java",".swift"}
    return [name for name in dict.fromkeys(names)
            if Path(name).suffix.lower() in allowed and _is_safe_project_file(root_resolved, name)]
