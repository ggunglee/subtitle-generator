class SubtitleAlignerError(Exception):
    """Base application error."""


class ValidationError(SubtitleAlignerError):
    """Raised when user input or internal data is invalid."""


class ExportError(SubtitleAlignerError):
    """Raised when export cannot be completed."""


class FetchError(SubtitleAlignerError):
    """Raised when subtitle tracks or transcript data cannot be retrieved."""


class TranslationError(SubtitleAlignerError):
    """Raised when translation cannot be completed."""


class OperationCancelledError(SubtitleAlignerError):
    """Raised when the current operation is cancelled by the user."""
