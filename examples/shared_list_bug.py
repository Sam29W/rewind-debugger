"""A classic mutable default argument bug.

The default list ``items=[]`` is created once at function definition time and
shared across every call that omits the argument. Adding to it in one call
leaks into the next, so the cart keeps growing unexpectedly.
"""


def add_to_cart(item, items=[]):
    """Add *item* to *items* and return the list."""
    items.append(item)
    return items


if __name__ == "__main__":
    first = add_to_cart("apple")
    second = add_to_cart("banana")
    print(first)
    print(second)
