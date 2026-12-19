
import unittest

from apex.intelligence.dependency_graph import DependencyGraph
from apex.intelligence.impact_analyzer import ImpactAnalyzer


class DependencyGraphTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "modules": [
                {"name": "a", "path": "a.py"},
                {"name": "b", "path": "b.py"},
                {"name": "c", "path": "c.py"},
                {"name": "d", "path": "d.py"},
            ],
            "edges": [
                {"source": "b.py", "target": "a.py"},
                {"source": "c.py", "target": "b.py"},
                {"source": "d.py", "target": "c.py"},
            ],
        }

        self.graph = DependencyGraph(self.data)

    def test_direct_dependencies(self):
        self.assertEqual(
            self.graph.dependencies_of("b.py"),
            ["a.py"],
        )

    def test_direct_dependents(self):
        self.assertEqual(
            self.graph.dependents_of("a.py"),
            ["b.py"],
        )

    def test_transitive_dependencies(self):
        self.assertEqual(
            self.graph.transitive_dependencies("d.py"),
            ["a.py", "b.py", "c.py"],
        )

    def test_transitive_dependents(self):
        self.assertEqual(
            self.graph.transitive_dependents("a.py"),
            ["b.py", "c.py", "d.py"],
        )

    def test_graph_summary(self):
        result = self.graph.summary()

        self.assertEqual(result["total_nodes"], 4)
        self.assertEqual(result["total_edges"], 3)
        self.assertEqual(result["total_cycles"], 0)

    def test_impact_analysis(self):
        result = ImpactAnalyzer(self.graph).analyze("a.py")

        self.assertEqual(result["affected_count"], 3)
        self.assertEqual(result["risk"], "medium")

    def test_unknown_target(self):
        with self.assertRaises(ValueError):
            ImpactAnalyzer(self.graph).analyze("missing.py")

    def test_cycle_detection(self):
        data = {
            "modules": [
                {"name": "a", "path": "a.py"},
                {"name": "b", "path": "b.py"},
            ],
            "edges": [
                {"source": "a.py", "target": "b.py"},
                {"source": "b.py", "target": "a.py"},
            ],
        }

        graph = DependencyGraph(data)

        self.assertEqual(len(graph.cycles()), 1)


if __name__ == "__main__":
    unittest.main()
