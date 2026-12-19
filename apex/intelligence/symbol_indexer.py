
import ast

from apex.execution.workspace import WorkspaceManager


class SymbolIndexer:
    def __init__(
        self,
        workspace=None,
        max_file_size=512 * 1024,
    ):
        self.workspace = workspace or WorkspaceManager()
        self.max_file_size = max_file_size

    @staticmethod
    def _annotation(node):
        if node is None:
            return None

        return ast.unparse(node)

    @staticmethod
    def _decorators(node):
        return [
            ast.unparse(decorator)
            for decorator in node.decorator_list
        ]

    @classmethod
    def _parameters(cls, node):
        args = node.args
        positional = list(args.posonlyargs) + list(args.args)

        defaults = [None] * (
            len(positional) - len(args.defaults)
        ) + list(args.defaults)

        parameters = []

        for index, arg in enumerate(positional):
            parameters.append({
                "name": arg.arg,
                "kind": (
                    "positional_only"
                    if index < len(args.posonlyargs)
                    else "positional_or_keyword"
                ),
                "annotation": cls._annotation(arg.annotation),
                "default": (
                    ast.unparse(defaults[index])
                    if defaults[index] is not None
                    else None
                ),
            })

        if args.vararg:
            parameters.append({
                "name": args.vararg.arg,
                "kind": "var_positional",
                "annotation": cls._annotation(args.vararg.annotation),
                "default": None,
            })

        for arg, default in zip(args.kwonlyargs, args.kw_defaults):
            parameters.append({
                "name": arg.arg,
                "kind": "keyword_only",
                "annotation": cls._annotation(arg.annotation),
                "default": (
                    ast.unparse(default)
                    if default is not None
                    else None
                ),
            })

        if args.kwarg:
            parameters.append({
                "name": args.kwarg.arg,
                "kind": "var_keyword",
                "annotation": cls._annotation(args.kwarg.annotation),
                "default": None,
            })

        return parameters

    def index_file(self, relative_path):
        path = self.workspace.resolve(
            relative_path,
            must_exist=True,
        )

        if not path.is_file() or path.suffix != ".py":
            raise ValueError("Expected a Python source file")

        if path.is_symlink():
            raise ValueError("Symbol indexing does not allow symlinks")

        if path.stat().st_size > self.max_file_size:
            raise ValueError("File exceeds indexing size limit")

        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
        except (UnicodeDecodeError, SyntaxError) as exc:
            return {
                "path": relative_path,
                "symbols": [],
                "total_symbols": 0,
                "error": str(exc),
            }

        symbols = []

        def visit(node, scope="", parent_class=None):
            for child in ast.iter_child_nodes(node):

                if isinstance(child, ast.ClassDef):
                    qualified = (
                        f"{scope}.{child.name}"
                        if scope else child.name
                    )

                    symbols.append({
                        "name": child.name,
                        "qualified_name": qualified,
                        "type": "class",
                        "line": child.lineno,
                        "end_line": child.end_lineno,
                        "parameters": [],
                        "return_annotation": None,
                        "docstring": ast.get_docstring(
                            child,
                            clean=False,
                        ),
                        "decorators": self._decorators(child),
                        "parent_class": parent_class,
                    })

                    visit(
                        child,
                        qualified,
                        child.name,
                    )

                elif isinstance(
                    child,
                    (ast.FunctionDef, ast.AsyncFunctionDef),
                ):
                    qualified = (
                        f"{scope}.{child.name}"
                        if scope else child.name
                    )

                    is_async = isinstance(
                        child,
                        ast.AsyncFunctionDef,
                    )

                    symbol_type = (
                        "async_function"
                        if is_async
                        else "function"
                    )

                    symbols.append({
                        "name": child.name,
                        "qualified_name": qualified,
                        "type": symbol_type,
                        "line": child.lineno,
                        "end_line": child.end_lineno,
                        "is_method": parent_class is not None,
                        "parameters": self._parameters(child),
                        "return_annotation": self._annotation(
                            child.returns
                        ),
                        "docstring": ast.get_docstring(
                            child,
                            clean=False,
                        ),
                        "decorators": self._decorators(child),
                        "parent_class": parent_class,
                    })

                    visit(
                        child,
                        qualified,
                        parent_class,
                    )

                else:
                    visit(child, scope, parent_class)

        visit(tree)

        return {
            "path": relative_path,
            "symbols": symbols,
            "total_symbols": len(symbols),
            "error": None,
        }
