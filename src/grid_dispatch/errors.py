"""Error types for the dispatch service.

Every public entry point raises a subclass of ValueError so callers
that already guard against bad input keep working, while operators can
still tell an ingestion problem apart from a settlement refusal in
logs and audit records.
"""


class DispatchError(ValueError):
    """Base class for dispatch domain errors."""

    code = "dispatch_error"

    def __init__(self, message, code=None):
        super().__init__(message)
        if code is not None:
            self.code = code


class IngestError(DispatchError):
    """A forecast day could not be normalized."""

    code = "ingest_error"


class ConfigError(DispatchError):
    """Site configuration is internally inconsistent."""

    code = "config_error"


class PlanError(DispatchError):
    """A dispatch plan could not be built or accepted."""

    code = "plan_error"


class SettlementError(DispatchError):
    """Settlement was refused for a plan that does not reconcile."""

    code = "settlement_error"


class ReplayError(DispatchError):
    """A stored checkpoint could not be replayed."""

    code = "replay_error"


class StorageError(DispatchError):
    """Battery state moved outside its physical envelope."""

    code = "storage_error"


class AuditError(DispatchError):
    """An audit chain failed verification."""

    code = "audit_error"


_KINDS = {
    "ingest": IngestError,
    "config": ConfigError,
    "plan": PlanError,
    "settlement": SettlementError,
    "replay": ReplayError,
    "storage": StorageError,
    "audit": AuditError,
}


def fail(kind, message):
    """Raise the domain error registered for one pipeline stage."""
    error_type = _KINDS.get(kind, DispatchError)
    raise error_type(message)


def error_record(error):
    """Render an exception as a JSON friendly audit record."""
    return {
        "error_type": type(error).__name__,
        "code": getattr(error, "code", "dispatch_error"),
        "message": str(error),
    }
