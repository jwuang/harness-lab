import unittest
from src.chunking import chunked


class ChunkingTests(unittest.TestCase):
    def test_exact_chunks(self):
        self.assertEqual(chunked([1, 2, 3, 4], 2), [[1, 2], [3, 4]])

    def test_remainder_is_preserved(self):
        self.assertEqual(chunked([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])

    def test_empty(self):
        self.assertEqual(chunked([], 2), [])

    def test_singleton(self):
        self.assertEqual(chunked([1], 2), [[1]])

    def test_size_one(self):
        self.assertEqual(chunked([1, 2], 1), [[1], [2]])

    def test_invalid_sizes(self):
        for size in (0, -1, -100):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):
                    chunked([1, 2], size)


if __name__ == "__main__":
    unittest.main()
