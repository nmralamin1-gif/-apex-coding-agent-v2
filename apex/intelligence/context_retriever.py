
from pathlib import Path

from apex.execution.workspace import WorkspaceManager
from apex.intelligence.symbol_indexer import SymbolIndexer
from apex.intelligence.import_mapper import map_imports
from apex.intelligence.context_packer import ContextPacker


class ContextRetriever:
    def __init__(
        self,
        workspace=None,
        max_files=12,
        max_file_size=512 * 1024,
        max_total_chars=30000,
        max_related_files=5,
    ):
        self.workspace = workspace or WorkspaceManager()
        self.max_files = max(1, int(max_files))
        self.max_file_size = max(1, int(max_file_size))
        self.max_total_chars = max(1000, int(max_total_chars))
        self.max_related_files = max(0, int(max_related_files))

        self.context_packer = ContextPacker(max_chars=self.max_total_chars, max_chunks=self.max_files)

        self.symbol_indexer = SymbolIndexer(
            workspace=self.workspace,
            max_file_size=self.max_file_size,
        )

    def _read_source(self, relative_path):
        path = self.workspace.resolve(
            relative_path,
            must_exist=True,
        )

        if not path.is_file() or path.is_symlink():
            return None

        try:
            if path.stat().st_size > self.max_file_size:
                return None

            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def _find_related_files(self, target, import_data):
        related = []

        for edge in import_data["edges"]:
            if edge["source"] == target:
                related.append(edge["target"])
            elif edge["target"] == target:
                related.append(edge["source"])

        return list(dict.fromkeys(related))[:self.max_related_files]

    def retrieve(
        self,
        relative_path,
        symbol_name=None,
        project_root=None,
    ):
        target = self.workspace.resolve(
            relative_path,
            must_exist=True,
        )

        if not target.is_file():
            raise ValueError("Target must be a file")

        if target.is_symlink():
            raise ValueError("Symlinks are not allowed")

        if target.suffix != ".py":
            raise ValueError(
                "Context retrieval currently supports Python files only"
            )

        target_relative = self.workspace.relative(target)

        source = self._read_source(target_relative)

        if source is None:
            raise ValueError("Unable to read target source file")

        symbol_result = self.symbol_indexer.index_file(
            target_relative
        )

        selected_symbols = symbol_result.get("symbols", [])

        if symbol_name:
            selected_symbols = [
                item for item in selected_symbols
                if item["name"] == symbol_name
                or item["qualified_name"] == symbol_name
            ]

            if not selected_symbols:
                raise ValueError(
                    f"Symbol not found: {symbol_name}"
                )

        if project_root is not None:
            root = self.workspace.resolve(
                project_root,
                must_exist=True,
            )

            if not root.is_dir():
                raise ValueError("Project root must be a directory")

            try:
                target.relative_to(root)
            except ValueError:
                raise ValueError(
                    "Target is outside the selected project root"
                )
        else:
            root = target.parent

        import_data = map_imports(
            root,
            max_file_size=self.max_file_size,
        )
        target_project_relative = target.relative_to(root).as_posix()

        project_related = self._find_related_files(
            target_project_relative,
            import_data,
        )

        related_files = [
            self.workspace.relative(root / item)
           for item in project_related
        ]


        candidates = [target_relative] + related_files
        candidates = list(dict.fromkeys(candidates))
        candidates = candidates[:self.max_files]

        contexts = []
        total_chars = 0
        truncated = False

        for relative in candidates:
            content = self._read_source(relative)

            if content is None:
                continue

            original_length = len(content)
            remaining = self.max_total_chars - total_chars

            if remaining <= 0:
                truncated = True
                break

            if original_length > remaining:
                content = content[:remaining]
                truncated = True

            contexts.append({
                "path": relative,
                "content": content,
                "truncated": len(content) < original_length,
            })

            total_chars += len(content)

            if truncated:
                break

        return {
            "target": target_relative,
            "symbol_query": symbol_name,
            "symbols": selected_symbols,
            "related_files": related_files,
            "contexts": contexts,
            "total_context_files": len(contexts),
            "total_chars": total_chars,
            "truncated": truncated,
        }


    def retrieve_packed(self, relative_path, symbol_name=None, project_root=None, query=None):
        result = self.retrieve(relative_path, symbol_name, project_root)
        chunks = []
        for item in result['contexts']:
            lines = item['content'].splitlines()
            chunks.append({'path': item['path'], 'start_line': 1, 'end_line': max(1, len(lines)), 'text': item['content'], 'score': 100 if item['path'] == result['target'] else 10})
        packed = self.context_packer.pack(chunks, query=query or symbol_name)
        return {**result, 'packed_context': packed}
