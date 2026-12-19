import ast
from collections import defaultdict

from apex.execution.workspace import WorkspaceManager


class SymbolRelationshipAnalyzer:
    def __init__(self, workspace=None, max_file_size=512 * 1024):
        self.workspace = workspace or WorkspaceManager()
        self.max_file_size = max(1, int(max_file_size))

    @staticmethod
    def _name(node):
        if isinstance(node, ast.Name):
            return node.id

        if isinstance(node, ast.Attribute):
            return node.attr

        return None

    def analyze(self, symbols):
        if not isinstance(symbols, list):
            raise ValueError("Symbols must be a list")

        by_name = defaultdict(list)

        for symbol in symbols:
            if not isinstance(symbol, dict):
                continue

            name = symbol.get("name")
            if name:
                by_name[name].append(symbol)

        relations = []
        errors = []
        seen = set()

        def add_relation(source, target, relation_type):
            if not source or not target:
                return

            source_id = (
                source.get("path"),
                source.get("qualified_name"),
            )
            target_id = (
                target.get("path"),
                target.get("qualified_name"),
            )

            key = (source_id, target_id, relation_type)

            if key in seen:
                return

            seen.add(key)

            relations.append({
                "source": {
                    "path": source_id[0],
                    "qualified_name": source_id[1],
                },
                "target": {
                    "path": target_id[0],
                    "qualified_name": target_id[1],
                },
                "type": relation_type,
            })

        def resolve_symbol(name):
            candidates = by_name.get(name, [])

            if len(candidates) == 1:
                return candidates[0]

            return None

        files = defaultdict(list)

        for symbol in symbols:
            if not isinstance(symbol, dict):
                continue

            path = symbol.get("path")
            if path:
                files[path].append(symbol)

        for relative_path, file_symbols in files.items():
            try:
                path = self.workspace.resolve(
                    relative_path,
                    must_exist=True,
                )

                if not path.is_file() or path.is_symlink():
                    raise ValueError("Invalid source file")

                if path.suffix != ".py":
                    continue

                if path.stat().st_size > self.max_file_size:
                    raise ValueError("File exceeds size limit")

                source = path.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=str(path))

                # Attach parent references for AST relationship checks.
                for parent in ast.walk(tree):
                    for child in ast.iter_child_nodes(parent):
                        child._parent = parent

            except (
                ValueError,
                OSError,
                UnicodeDecodeError,
                SyntaxError,
                RecursionError,
            ) as exc:
                errors.append({
                    "path": relative_path,
                    "error": str(exc),
                })
                continue

            symbol_map = {
                item.get("qualified_name"): item
                for item in file_symbols
                if item.get("qualified_name")
            }

            class_stack = []
            function_stack = []

            def visit(node):
                if isinstance(node, ast.ClassDef):
                    qualified = ".".join(
                        class_stack + [node.name]
                    )
                    current = symbol_map.get(qualified)

                    if current:
                        # Only the immediate parent contains this class.
                        if class_stack:
                            parent_symbol = symbol_map.get(
                                ".".join(class_stack)
                            )

                            if parent_symbol:
                                add_relation(
                                    parent_symbol,
                                    current,
                                    "contains",
                                )

                        for base in node.bases:
                            base_name = self._name(base)
                            target = (
                                resolve_symbol(base_name)
                                if base_name else None
                            )

                            if target and target.get("type") == "class":
                                add_relation(
                                    current,
                                    target,
                                    "inherits",
                                )

                        for decorator in node.decorator_list:
                            decorator_name = self._name(decorator)

                            if decorator_name:
                                add_relation(
                                    current,
                                    {
                                        "path": relative_path,
                                        "qualified_name": decorator_name,
                                    },
                                    "decorates",
                                )

                    class_stack.append(node.name)

                    for child in node.body:
                        visit(child)

                    class_stack.pop()
                    return

                if isinstance(node, (
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                )):
                    qualified_parts = (
                        class_stack
                        + function_stack
                        + [node.name]
                    )
                    qualified = ".".join(qualified_parts)
                    current = symbol_map.get(qualified)

                    if current:
                        if class_stack and not function_stack:
                            parent = symbol_map.get(
                                ".".join(class_stack)
                            )

                            if parent:
                                add_relation(
                                    parent,
                                    current,
                                    "contains",
                                )

                        for decorator in node.decorator_list:
                            decorator_name = self._name(decorator)

                            if decorator_name:
                                add_relation(
                                    current,
                                    {
                                        "path": relative_path,
                                        "qualified_name": decorator_name,
                                    },
                                    "decorates",
                                )

                    function_stack.append(node.name)

                    for child in node.body:
                        visit(child)

                    function_stack.pop()
                    return

                if isinstance(node, ast.Call):
                    call_name = self._name(node.func)

                    if call_name and function_stack:
                        target = resolve_symbol(call_name)

                        caller_name = ".".join(
                            class_stack + function_stack
                        )
                        caller = symbol_map.get(caller_name)

                        if caller and target:
                            add_relation(
                                caller,
                                target,
                                "calls",
                            )

                if isinstance(node, ast.Name):
                    parent = getattr(node, "_parent", None)

                    is_call_target = (
                        isinstance(parent, ast.Call)
                        and parent.func is node
                    )

                    if (
                        isinstance(node.ctx, ast.Load)
                        and not is_call_target
                        and function_stack
                    ):
                        target = resolve_symbol(node.id)

                        caller_name = ".".join(
                            class_stack + function_stack
                        )
                        caller = symbol_map.get(caller_name)

                        if caller and target and caller != target:
                            add_relation(
                                caller,
                                target,
                                "references",
                            )

                for child in ast.iter_child_nodes(node):
                    visit(child)

            try:
                visit(tree)
            except RecursionError as exc:
                errors.append({
                    "path": relative_path,
                    "error": f"AST traversal recursion limit: {exc}",
                })

        return {
            "total_relations": len(relations),
            "relations": relations,
            "error_count": len(errors),
            "errors": errors,
        }
