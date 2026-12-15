import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import storage
from app.schemas import QueryRequest, DocumentRequest, CompareRequest


class Documents(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        override = patch.object(storage, "DATA_DIR", Path(folder.name))
        override.start()
        self.addCleanup(override.stop)
        self.path = storage.DATA_DIR / "documents.json"
        self.path.write_text("[]")
        self.item = dict(title="Title", source="test", text="x"*40, document_id="one")

    def test_retries(self):
        storage.append_document(self.item)
        self.assertEqual(storage.append_document(dict(self.item, document_id="two")), (self.item, 1, False))

    def test_parallel(self):
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(storage.append_document, [dict(self.item, title=str(i), document_id=str(i)) for i in range(25)]))
        self.assertEqual(len(storage.load_documents()), 25)

    def test_corruption(self):
        for value in ("{", "{}", "[null]"):
            self.path.write_text(value)
            with self.assertRaises(ValueError):
                storage.append_document(self.item)
            self.assertEqual(self.path.read_text(), value)

    def test_blank(self):
        for cls in (QueryRequest, CompareRequest):
            with self.assertRaises(ValueError):
                cls(question=" "*12)
        with self.assertRaises(ValueError):
            DocumentRequest(title="Title", text=" "*40)
