import sqlite3
import tempfile
import unittest
from pathlib import Path
from backup_db import ensure_pre_optimization_backup

class BackupTests(unittest.TestCase):
    def test_snapshot_includes_wal_and_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/"bot.db"
            with sqlite3.connect(source) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("CREATE TABLE test_data(x)")
                db.execute("INSERT INTO test_data VALUES (42)")
                db.commit()
                target=ensure_pre_optimization_backup(source)
                self.assertEqual(target.parent,source.parent)
                with sqlite3.connect(target) as copy:
                    self.assertEqual(copy.execute("SELECT x FROM test_data").fetchall(),[(42,)])
                db.execute("INSERT INTO test_data VALUES (43)")
                db.commit()
                self.assertEqual(ensure_pre_optimization_backup(source),target)
                self.assertEqual(db.execute("SELECT x FROM test_data").fetchall(),[(42,),(43,)])
                with sqlite3.connect(target) as copy:
                    self.assertEqual(copy.execute("SELECT x FROM test_data").fetchall(),[(42,)])

    def test_memory_db_is_skipped(self):
        self.assertIsNone(ensure_pre_optimization_backup(":memory:"))
