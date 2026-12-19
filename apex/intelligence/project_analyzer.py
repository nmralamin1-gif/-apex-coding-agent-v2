"""Unified project intelligence facade with stat-based cache invalidation."""
from apex.intelligence.semantic_index import SemanticIndex
from apex.intelligence.code_quality import CodeQualityAnalyzer
from apex.intelligence.context_retriever import ContextRetriever
from apex.intelligence.impact_analyzer import ImpactAnalyzer
from apex.intelligence.dependency_graph import DependencyGraph
from apex.intelligence.import_mapper import map_imports

class ProjectAnalyzer:
    def __init__(self, workspace):
        self.workspace=workspace
        self.index=SemanticIndex(workspace)
        self.quality=CodeQualityAnalyzer()
        self.context=ContextRetriever(workspace)
        self._cache={}

    def _signature(self, root):
        entries=[]
        ignored={'.git','.venv','venv','node_modules','__pycache__','dist','build','.apex_backups'}
        for path in root.rglob('*'):
            if path.is_symlink() or not path.is_file() or any(x in ignored for x in path.parts): continue
            try:
                stat=path.stat(); entries.append((path.relative_to(root).as_posix(),stat.st_size,stat.st_mtime_ns))
            except OSError: continue
        return tuple(sorted(entries))

    def analyze(self, project_root, force=False):
        root=self.workspace.resolve(project_root,must_exist=True)
        if not root.is_dir(): raise ValueError('Project root must be a directory')
        key=self.workspace.relative(root); signature=self._signature(root)
        if not force and key in self._cache and self._cache[key][0] == signature:
            return {**self._cache[key][1], 'cached':True}
        index_report=self.index.build(project_root)
        quality=self.quality.analyze(root)
        graph=DependencyGraph(map_imports(root))
        report={'project_root':key,'index':index_report,'quality':quality,'dependency_graph':graph.summary(),'analyzed':True,'cached':False}
        self._cache[key]=(signature,report)
        return report

    def invalidate(self, project_root):
        root=self.workspace.resolve(project_root,must_exist=True)
        return self._cache.pop(self.workspace.relative(root),None) is not None

    def impact(self, project_root, relative_path):
        root=self.workspace.resolve(project_root,must_exist=True)
        graph=DependencyGraph(map_imports(root))
        return ImpactAnalyzer(graph).analyze(relative_path)
