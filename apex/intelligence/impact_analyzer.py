
from apex.intelligence.dependency_graph import DependencyGraph


class ImpactAnalyzer:
    def __init__(self, graph):
        if not isinstance(graph, DependencyGraph):
            raise TypeError("graph must be DependencyGraph")

        self.graph = graph

    def analyze(self, path):
        if path not in self.graph.nodes:
            raise ValueError(f"Unknown project file: {path}")

        direct = self.graph.dependents_of(path)
        indirect = self.graph.transitive_dependents(path)

        affected = sorted(set(indirect) | set(direct))

        count = len(affected)

        if count == 0:
            risk = "low"
        elif count <= 3:
            risk = "medium"
        elif count <= 10:
            risk = "high"
        else:
            risk = "critical"

        return {
            "target": path,
            "direct_dependents": direct,
            "transitive_dependents": indirect,
            "affected_files": affected,
            "affected_count": count,
            "risk": risk,
            "cycles": [
                cycle
                for cycle in self.graph.cycles()
                if path in cycle
            ],
        }
