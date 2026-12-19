from collections import Counter


LANGUAGES = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".go": "Go",
    ".rs": "Rust",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".hpp": "C++",
    ".cs": "C#",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".dart": "Dart",
    ".lua": "Lua",
    ".sh": "Shell",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".md": "Markdown",
    ".txt": "Text",
}


def detect_language(path):
    from pathlib import Path

    return LANGUAGES.get(
        Path(path).suffix.lower(),
        "Unknown",
    )


def analyze_languages(files):
    counts = Counter()

    for item in files:
        language = detect_language(item["path"])
        counts[language] += 1

    total = sum(counts.values())

    return {
        "total_files": total,
        "languages": [
            {
                "name": name,
                "files": count,
                "percentage": round(
                    count / total * 100, 2
                ) if total else 0,
            }
            for name, count in counts.most_common()
        ],
    }
