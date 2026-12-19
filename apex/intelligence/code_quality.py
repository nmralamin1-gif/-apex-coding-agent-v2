"""Dependency-free static diagnostics; deliberately conservative."""
import ast, importlib.util, math
from pathlib import Path

class CodeQualityAnalyzer:
    def __init__(self, max_file_size=512*1024, max_files=5000):
        self.max_file_size=max_file_size; self.max_files=max_files

    def analyze(self, root):
        root=Path(root).resolve(); findings=[]; metrics=[]; count=0
        for path in root.rglob('*.py'):
            if any(x in {'.git','.venv','venv','node_modules','__pycache__','dist','build','.apex_backups'} for x in path.parts): continue
            if path.is_symlink(): continue
            count+=1
            if count>self.max_files: break
            try:
                if path.stat().st_size>self.max_file_size: continue
                source=path.read_text(encoding='utf-8'); tree=ast.parse(source,filename=str(path))
            except SyntaxError as e:
                findings.append(self._finding('error','syntax_error',path, e.lineno or 1, f'Syntax error: {e.msg}')); continue
            except (OSError,UnicodeDecodeError):
                findings.append(self._finding('warning','unreadable_file',path,1,'File could not be decoded as UTF-8 or read')); continue
            imports=[]; functions=0; classes=0; complexity=1
            for node in ast.walk(tree):
                if isinstance(node,(ast.Import,ast.ImportFrom)):
                    names=[a.name for a in node.names] if isinstance(node,ast.Import) else [node.module or '']
                    for name in names:
                        top=name.split('.')[0]
                        if top:
                            try: found=importlib.util.find_spec(top) is not None
                            except (ImportError, ValueError, ModuleNotFoundError): found=False
                            if not found: imports.append((getattr(node,'lineno',1),name))
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    functions+=1
                    branches=sum(isinstance(n,(ast.If,ast.For,ast.AsyncFor,ast.While,ast.Try,ast.ExceptHandler,ast.IfExp,ast.Match)) for n in ast.walk(node))
                    complexity=max(complexity,branches+1)
                    if (node.end_lineno or node.lineno)-node.lineno+1>80:
                        findings.append(self._finding('warning','long_function',path,node.lineno,f'Function {node.name} spans more than 80 lines'))
                if isinstance(node,ast.ClassDef): classes+=1
            for line,name in imports:
                findings.append(self._finding('warning','possibly_missing_import',path,line,f'Import {name!r} was not found in current interpreter; may be project-local or optional'))
            metrics.append({'path':str(path.relative_to(root)),'lines':len(source.splitlines()),'functions':functions,'classes':classes,'max_branch_complexity_estimate':complexity})
        return {'root':str(root),'files_analyzed':len(metrics),'findings':findings,'metrics':metrics,'summary':{'errors':sum(x['severity']=='error' for x in findings),'warnings':sum(x['severity']=='warning' for x in findings)}}

    @staticmethod
    def _finding(severity,code,path,line,message):
        return {'severity':severity,'code':code,'path':str(path),'line':line,'message':message}
