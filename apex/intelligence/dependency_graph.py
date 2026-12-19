
from collections import defaultdict, deque


class DependencyGraph:
    def __init__(self, import_data):
        self.import_data = import_data
        self.nodes = set()
        self.forward = defaultdict(set)
        self.reverse = defaultdict(set)

        self._build()

    def _build(self):
        for module in self.import_data.get("modules", []):
            self.nodes.add(module["path"])

        for edge in self.import_data.get("edges", []):
            source = edge["source"]
            target = edge["target"]

            self.nodes.add(source)
            self.nodes.add(target)

            self.forward[source].add(target)
            self.reverse[target].add(source)

    def dependencies_of(self, path):
        return sorted(self.forward.get(path, set()))

    def dependents_of(self, path):
        return sorted(self.reverse.get(path, set()))

    def transitive_dependencies(self, path):
        return self._traverse(path, self.forward)

    def transitive_dependents(self, path):
        return self._traverse(path, self.reverse)

    def _traverse(self, start, graph):
        visited = set()
        queue = deque(graph.get(start, set()))

        while queue:
            current = queue.popleft()

            if current == start or current in visited:
                continue

            visited.add(current)

            for neighbor in graph.get(current, set()):
                if neighbor not in visited:
                    queue.append(neighbor)

        return sorted(visited)

    def cycles(self):
        cycles = []
        visited = set()
        active = set()
        stack = []

        def visit(node):
            visited.add(node)
            active.add(node)
            stack.append(node)

            for neighbor in sorted(self.forward.get(node, set())):
                if neighbor not in visited:
                    visit(neighbor)
                elif neighbor in active:
                    index = stack.index(neighbor)
                    cycle = stack[index:] + [neighbor]

                    normalized = tuple(cycle[:-1])

                    if normalized not in seen:
                        seen.add(normalized)
                        cycles.append(cycle)

            stack.pop()
            active.remove(node)

        seen = set()

        for node in sorted(self.nodes):
            if node not in visited:
                visit(node)

        return cycles

    def summary(self):
        return {
            "total_nodes": len(self.nodes),
            "total_edges": sum(
                len(targets)
                for targets in self.forward.values()
            ),
            "total_cycles": len(self.cycles()),
            "nodes": sorted(self.nodes),
        }
