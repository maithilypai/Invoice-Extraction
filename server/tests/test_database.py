import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import database


class DatabaseConfigurationTests(unittest.TestCase):
    def tearDown(self) -> None:
        database.reset_engine()

    def test_mysql_url_uses_pymysql_and_ca_verified_ssl(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            ca_path = Path(temporary_directory) / "ca.pem"
            ca_path.write_text("test CA", encoding="ascii")
            engine = Mock()
            with (
                patch.dict(
                    os.environ,
                    {
                        "DATABASE_URL": "mysql://db-user:db-password@db.example:3306/invoices",
                        "APP_ENV": "production",
                    },
                    clear=True,
                ),
                patch.object(database, "CA_CERT_PATH", ca_path),
                patch.object(database, "create_engine", return_value=engine) as create_engine,
            ):
                self.assertIs(database.get_engine(), engine)

            create_engine.assert_called_once_with(
                "mysql+pymysql://db-user:db-password@db.example:3306/invoices",
                pool_pre_ping=True,
                connect_args={
                    "ssl": {
                        "ca": str(ca_path),
                        "check_hostname": True,
                    }
                },
            )

    def test_sqlite_remains_restricted_to_test_mode(self) -> None:
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "sqlite:///not-for-production.db", "APP_ENV": "production"},
            clear=True,
        ):
            with self.assertRaisesRegex(RuntimeError, "SQLite is restricted to tests"):
                database.get_engine()


if __name__ == "__main__":
    unittest.main()
