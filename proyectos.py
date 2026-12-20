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


def new_project():
    parent = Path.home() / "Documents" / "Codex"
    parent.mkdir(parents=True,exist_ok=True)
    return tempfile.mkdtemp(prefix="proyecto-",dir=parent)


def mentioned_files(path, text):
    if path == GENERAL:
        return []
    names = re.findall(r'(?<![\w./-])([\w-]+(?:/[\w-]+)*\.[a-zA-Z0-9]+)(?![\w/-])',text)
    if re.search(r'(?i)\breadme\b',text):
        names.append("README.md")
    allowed = {".md",".txt",".py",".go",".js",".jsx",".ts",".tsx",".css",".html",".rs",".java",".swift"}
    return [name for name in dict.fromkeys(names)
            if Path(name).suffix.lower() in allowed and (Path(path)/name).is_file()]
