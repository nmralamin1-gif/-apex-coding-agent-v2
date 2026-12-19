from collections import Counter, defaultdict

from apex.intelligence.language_detector import (
    analyze_languages,
)


def map_project(scan_result):
    files = scan_result["files"]

    directories = defaultdict(list)

    for item in files:
        path = item["path"]
        parent = path.rpartition("/")[0] or "."
        directories[parent].append(item["name"])

    return {
        "root": scan_result["root"],
        "total_files": scan_result["total_files"],
        "skipped_files": scan_result["skipped_files"],
        "truncated": scan_result["truncated"],
        "languages": analyze_languages(files),
        "directories": [
            {
                "path": directory,
                "file_count": len(names),
                "files": sorted(names),
            }
            for directory, names in sorted(directories.items())
        ],
    }
