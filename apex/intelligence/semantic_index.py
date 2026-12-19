from apex.intelligence.query_parser import QueryParser
from collections import defaultdict

from apex.execution.workspace import WorkspaceManager
from apex.intelligence.project_scanner import ProjectScanner
from apex.intelligence.symbol_indexer import SymbolIndexer
from apex.intelligence.symbol_relationship_analyzer import SymbolRelationshipAnalyzer


class SemanticIndex:
    def __init__(
        self,
        workspace=None,
        max_files=10000,
        max_file_size=512 * 1024,
        max_symbols=50000,
    ):
        self.workspace = workspace or WorkspaceManager()
        self.max_files = max(1, int(max_files))
        self.max_file_size = max(1, int(max_file_size))
        self.max_symbols = max(1, int(max_symbols))
        self.query_parser = QueryParser()

        self.scanner = ProjectScanner(
            workspace=self.workspace,
            max_files=self.max_files,
            max_file_size=self.max_file_size,
            extensions={".py"},
        )

        self.indexer = SymbolIndexer(
            workspace=self.workspace,
            max_file_size=self.max_file_size,
        )
        self.relationship_analyzer = SymbolRelationshipAnalyzer(
            workspace=self.workspace,
            max_file_size=self.max_file_size,
        )
        self.relationships = []
        self.relationship_errors = []

    def build(self, project_root="."):
        root = self.workspace.resolve(
            project_root,
            must_exist=True,
        )

        if not root.is_dir():
            raise ValueError("Project root must be a directory")

        scan = self.scanner.scan(
            self.workspace.relative(root)
        )

        symbols = []
        errors = []
        by_name = defaultdict(list)

        for file_info in scan["files"]:
            relative_path = file_info["path"]

            try:
                result = self.indexer.index_file(relative_path)
            except (ValueError, OSError) as exc:
                errors.append({
                    "path": relative_path,
                    "error": str(exc),
                })
                continue

            if result.get("error"):
                errors.append({
                    "path": relative_path,
                    "error": result["error"],
                })
                continue

            for symbol in result.get("symbols", []):
                if len(symbols) >= self.max_symbols:
                    break

                entry = {
                    **symbol,
                    "path": relative_path,
                }

                symbols.append(entry)
                by_name[entry["name"]].append(entry)

            if len(symbols) >= self.max_symbols:
                break

        self.symbols = symbols
        self.by_name = dict(by_name)

        try:
            relationship_result = self.relationship_analyzer.analyze(
                symbols
            )
            self.relationships = relationship_result["relations"]
            self.relationship_errors = relationship_result["errors"]
        except Exception as exc:
            self.relationships = []
            self.relationship_errors = [{
                "path": None,
                "error": str(exc),
            }]

        return {
            "project_root": self.workspace.relative(root),
            "total_files": scan["total_files"],
            "total_symbols": len(symbols),
            "relationship_count": len(self.relationships),
            "relationship_error_count": len(self.relationship_errors),
            "error_count": len(errors),
            "errors": errors,
            "truncated": (
                scan["truncated"]
                or len(symbols) >= self.max_symbols
            ),
        }

    def search(
        self,
        query,
        symbol_type=None,
        limit=20,
        case_sensitive=False,
    ):
        if not isinstance(query, str):
            raise ValueError("Query must be a string")

        query = query.strip()

        if not query:
            raise ValueError("Query cannot be empty")

        limit = max(1, min(int(limit), 100))

        needle = query if case_sensitive else query.lower()
        results = []

        for symbol in self.symbols:
            name = symbol["name"]
            qualified = symbol["qualified_name"]
            path = symbol["path"]

            compare_name = name if case_sensitive else name.lower()
            compare_qualified = (
                qualified if case_sensitive
                else qualified.lower()
            )
            compare_path = path if case_sensitive else path.lower()

            if symbol_type and symbol["type"] != symbol_type:
                continue

            if (
                needle not in compare_name
                and needle not in compare_qualified
                and needle not in compare_path
            ):
                continue

            score = 0

            if compare_name == needle:
                score += 100
            elif compare_qualified == needle:
                score += 90
            elif compare_name.startswith(needle):
                score += 60
            elif needle in compare_name:
                score += 40
            elif needle in compare_qualified:
                score += 30
            else:
                score += 10

            results.append({
                **symbol,
                "score": score,
            })

        results.sort(
            key=lambda item: (
                -item["score"],
                item["path"],
                item["line"],
            )
        )

        return {
            "query": query,
            "total_matches": len(results),
            "results": results[:limit],
        }

    def search_query(self, query, limit=20, case_sensitive=False):
        parsed = self.query_parser.parse(query)

        search_text = parsed["query"]
        filters = parsed["filters"]

        symbol_type = filters.get("type")
        file_filter = filters.get("file")
        path_filter = filters.get("path")

        candidates = []

        for symbol in self.symbols:
            if symbol_type and symbol["type"] != symbol_type:
                continue

            path = symbol["path"]
            normalized_path = path.replace("\\", "/")

            if file_filter:
                file_value = file_filter.replace("\\", "/")

                if "/" in file_value:
                    if normalized_path != file_value:
                        continue
                elif normalized_path.split("/")[-1] != file_value:
                    continue

            if path_filter:
                prefix = path_filter.replace("\\", "/").strip("/")

                if prefix:
                    if not (
                        normalized_path == prefix
                        or normalized_path.startswith(prefix + "/")
                    ):
                        continue

            candidates.append(symbol)

        if not search_text:
            results = [
                {**symbol, "score": 0}
                for symbol in candidates
            ]
        else:
            needle = (
                search_text if case_sensitive
                else search_text.lower()
            )

            results = []

            for symbol in candidates:
                name = symbol["name"]
                qualified = symbol["qualified_name"]
                path = symbol["path"]

                compare_name = (
                    name if case_sensitive else name.lower()
                )
                compare_qualified = (
                    qualified if case_sensitive
                    else qualified.lower()
                )
                compare_path = (
                    path if case_sensitive else path.lower()
                )

                if (
                    needle not in compare_name
                    and needle not in compare_qualified
                    and needle not in compare_path
                ):
                    continue

                if compare_name == needle:
                    score = 100
                elif compare_qualified == needle:
                    score = 90
                elif compare_name.startswith(needle):
                    score = 60
                elif needle in compare_name:
                    score = 40
                elif needle in compare_qualified:
                    score = 30
                else:
                    score = 10

                results.append({
                    **symbol,
                    "score": score,
                })

        results.sort(
            key=lambda item: (
                -item["score"],
                item["path"],
                item["line"],
            )
        )

        limit = max(1, min(int(limit), 100))

        return {
            "query": query,
            "parsed_query": search_text,
            "filters": filters,
            "total_matches": len(results),
            "results": results[:limit],
        }


    def get_file_symbols(self, relative_path):
        path = self.workspace.resolve(
            relative_path,
            must_exist=True,
        )

        relative = self.workspace.relative(path)

        return [
            symbol
            for symbol in self.symbols
            if symbol["path"] == relative
        ]

    def get_symbol(self, qualified_name):
        matches = [
            symbol
            for symbol in self.symbols
            if symbol["qualified_name"] == qualified_name
        ]

        if not matches:
            return None

        return matches[0]

    def get_relationships(
        self,
        qualified_name,
        relation_type=None,
        direction="both",
        limit=100,
    ):
        if not isinstance(qualified_name, str) or not qualified_name.strip():
            raise ValueError("Qualified name must be a non-empty string")

        if direction not in {"both", "outgoing", "incoming"}:
            raise ValueError("Invalid relationship direction")

        limit = max(1, min(int(limit), 500))
        qualified_name = qualified_name.strip()
        results = []

        for relation in self.relationships:
            if relation_type and relation["type"] != relation_type:
                continue

            source = relation["source"]
            target = relation["target"]

            if direction in {"both", "outgoing"}:
                if source["qualified_name"] == qualified_name:
                    results.append({**relation, "direction": "outgoing"})
                    continue

            if direction in {"both", "incoming"}:
                if target["qualified_name"] == qualified_name:
                    results.append({**relation, "direction": "incoming"})

        return {
            "qualified_name": qualified_name,
            "total_matches": len(results),
            "results": results[:limit],
        }

    def summary(self):
        types = defaultdict(int)

        for symbol in self.symbols:
            types[symbol["type"]] += 1

        return {
            "total_symbols": len(self.symbols),
            "total_relationships": len(self.relationships),
            "relationship_errors": len(self.relationship_errors),
            "symbol_types": dict(types),
            "unique_names": len(self.by_name),
        }
