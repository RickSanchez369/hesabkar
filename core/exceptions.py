class BusinessRuleError(Exception):
    """A user-facing rule violation (shown as an error message, never a 500)."""
