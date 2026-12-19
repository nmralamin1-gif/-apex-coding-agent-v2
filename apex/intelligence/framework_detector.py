from pathlib import Path

FRAMEWORK_RULES = {
    "FastAPI": {
        "files": ["requirements.txt", "pyproject.toml"],
        "markers": ["fastapi"],
    },
    "Django": {
        "files": ["requirements.txt", "pyproject.toml"],
        "markers": ["django"],
    },
    "Flask": {
        "files": ["requirements.txt", "pyproject.toml"],
        "markers": ["flask"],
    },
    "React": {
        "files": ["package.json"],
        "markers": ["react"],
    },
    "Next.js": {
        "files": ["package.json"],
        "markers": ["next"],
    },
    "Vue": {
        "files": ["package.json"],
        "markers": ["vue"],
    },
    "Svelte": {
        "files": ["package.json"],
        "markers": ["svelte"],
    },
    "Flutter": {
        "files": ["pubspec.yaml"],
        "markers": ["flutter"],
    },
}

MANIFESTS = [
    "requirements.txt",
    "pyproject.toml",
    "setup.py",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "pubspec.yaml",
]


def detect_frameworks(root: Path) -> dict:
    root = Path(root).resolve()
    evidence = []

    for manifest in MANIFESTS:
        path = root / manifest
        if not path.is_file() or path.is_symlink():
            continue

        try:
            content = path.read_text(
                encoding="utf-8",
                errors="replace"
            ).lower()
        except OSError:
            continue

        for framework, rule in FRAMEWORK_RULES.items():
            if manifest not in rule["files"]:
                continue

            for marker in rule["markers"]:
                if marker in content:
                    evidence.append({
                        "name": framework,
                        "manifest": manifest,
                        "marker": marker,
                    })
                    break

    detected = sorted({item["name"] for item in evidence})

    return {
        "frameworks": detected,
        "evidence": evidence,
        "manifest_files": [
            name for name in MANIFESTS
            if (root / name).is_file()
            and not (root / name).is_symlink()
        ],
    }
