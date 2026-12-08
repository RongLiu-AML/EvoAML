"""Public error messages for the demonstration UI."""

ANALYSIS_ERROR_MESSAGE = (
    "Analysis could not be completed. Verify the input format and try again."
)


def public_analysis_error(_error: BaseException) -> str:
    """Return a fixed message without exposing exception or input details."""
    return ANALYSIS_ERROR_MESSAGE
