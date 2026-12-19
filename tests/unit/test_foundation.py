import unittest

from apex.providers.router import ProviderRouter
from apex.core.errors import ConfigurationError
from apex.memory.database import (
    get_connection,
    initialize_database,
    database_health,
)


class FoundationTests(unittest.TestCase):

    def test_database_initialization(self):
        initialize_database()

        health = database_health()

        self.assertEqual(health["status"], "ok")

    def test_required_tables(self):
        connection = get_connection()

        try:
            rows = connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table'
                """
            ).fetchall()

            tables = {row["name"] for row in rows}

            self.assertTrue({
                "projects",
                "tasks",
                "task_events",
                "project_knowledge",
            }.issubset(tables))

        finally:
            connection.close()

    def test_provider_router_empty(self):
        router = ProviderRouter()

        with self.assertRaises(ConfigurationError):
            router.get()

    def test_provider_registration(self):
        class FakeProvider:
            pass

        router = ProviderRouter()
        fake = FakeProvider()

        router.register("test", fake, default=True)

        self.assertIs(router.get(), fake)
        self.assertEqual(router.available(), ["test"])


if __name__ == "__main__":
    unittest.main()
