import unittest
from src.chunking import chunked


class ChunkingTests(unittest.TestCase):
    def test_exact_chunks(self):
        self.assertEqual(chunked([1, 2, 3, 4], 2), [[1, 2], [3, 4]])

    def test_remainder_is_preserved(self):
        self.assertEqual(chunked([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])


if __name__ == "__main__":
    unittest.main()
