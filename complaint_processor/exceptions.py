"""Custom exceptions so each failure type can be handled explicitly."""


class ProcessingError(Exception):
    """Base class for all application errors."""


class DocumentReadError(ProcessingError):
    """A document could not be read or contained no usable text."""


class UnsupportedFormatError(DocumentReadError):
    """The file extension is not supported."""


class FileTooLargeError(DocumentReadError):
    """An uploaded file is larger than the configured limit."""


class LLMError(ProcessingError):
    """The LLM provider failed after all retries."""


class StructuredOutputError(ProcessingError):
    """The LLM output could not be parsed/validated against the schema."""
