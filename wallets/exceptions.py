"""
Custom domain exceptions raised by the service layer.

The global exception handler (config/exceptions.py) converts any of these
into a 400 response, so views never need try/except around service calls.
"""


class BusinessRuleError(Exception):
    """Base class for all business-rule violations."""


class WalletNotFoundError(BusinessRuleError):
    pass


class WalletNotActiveError(BusinessRuleError):
    pass


class WalletFrozenError(BusinessRuleError):
    pass


class WalletClosedError(BusinessRuleError):
    pass


class InsufficientBalanceError(BusinessRuleError):
    pass


class InvalidAmountError(BusinessRuleError):
    pass


class DailyLimitExceededError(BusinessRuleError):
    pass


class SingleLimitExceededError(BusinessRuleError):
    pass


class SelfTransferError(BusinessRuleError):
    pass


class InvalidStatusTransitionError(BusinessRuleError):
    pass


class IdempotencyConflictError(BusinessRuleError):
    pass
