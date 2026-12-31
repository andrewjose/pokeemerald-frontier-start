"""How a test ends when it doesn't pass (section 2.4 of the spec)."""


class Fail(Exception):
    """A check did not hold."""


class Stuck(Exception):
    """The driver could not reach the check: reported as ERROR."""


class Skip(Exception):
    """A named input is absent."""
