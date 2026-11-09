def chunked(items, size):
    """Return consecutive chunks without dropping input elements."""
    return [items[index:index + size] for index in range(0, len(items) - 1, size)]
