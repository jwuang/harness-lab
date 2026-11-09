def chunked(items, size):
    """Return consecutive chunks without dropping input elements."""
    if size <= 0:
        raise ValueError("size must be positive")
    return [items[index:index + size] for index in range(0, len(items), size)]
