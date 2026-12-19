import unittest
from apex.verification.benchmark import benchmark_callable
class BenchmarkSmokeTests(unittest.TestCase):
 def test_benchmark_returns_distribution(self):
  result=benchmark_callable(lambda: 1+1,5)
  self.assertEqual(result['iterations'],5)
  self.assertIn('median_ms',result)
