"""A shopping cart with a bug: the discount is applied twice, so the total is
wrong without crashing. Rewind can trace why ``total`` ends up too low."""

DISCOUNT = 0.10


def apply_discount(price):
    """Return the price after a single discount."""
    return price * (1 - DISCOUNT)


def cart_total(items):
    subtotal = 0
    for price in items:
        subtotal += price
    # BUG: the discount is applied twice.
    discounted = apply_discount(subtotal)
    total = apply_discount(discounted)
    return total


if __name__ == "__main__":
    items = [100, 50, 25]
    total = cart_total(items)
    print(total)
