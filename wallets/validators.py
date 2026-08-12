"""
Reusable business-rule checks.

These functions are pure and side-effect free: they inspect a wallet and an
amount and raise a BusinessRuleError subclass when a rule is violated.
The service layer composes them before mutating any state.
"""
from decimal import Decimal

from .exceptions import (
    DailyLimitExceededError,
    InsufficientBalanceError,
    InvalidAmountError,
    SelfTransferError,
    SingleLimitExceededError,
    WalletClosedError,
    WalletFrozenError,
    WalletNotActiveError,
    WalletNotFoundError,
)
from .models import Transaction, Wallet


def validate_positive_amount(amount, field_name='amount'):
    if amount is None or not isinstance(amount, (Decimal, int, float)) \
            or Decimal(amount) <= 0:
        raise InvalidAmountError(f'{field_name} must be greater than zero.')


def validate_wallet_active(wallet):
    if wallet.status != Wallet.Status.ACTIVE:
        if wallet.status == Wallet.Status.FROZEN:
            raise WalletFrozenError(
                f'Wallet {wallet.id} is frozen. Unfreeze it before using it.'
            )
        if wallet.status == Wallet.Status.CLOSED:
            raise WalletClosedError(
                f'Wallet {wallet.id} is closed and can no longer be used.'
            )
        raise WalletNotActiveError(f'Wallet {wallet.id} is not active.')


def validate_wallet_exists(wallet, wallet_id):
    if wallet is None:
        raise WalletNotFoundError(f'Wallet {wallet_id} does not exist.')


def validate_sufficient_balance(wallet, amount):
    if wallet.balance < Decimal(amount):
        raise InsufficientBalanceError(
            f'Insufficient balance. Available: {wallet.balance}, '
            f'required: {amount}.'
        )


def validate_single_withdrawal_limit(amount, config):
    if Decimal(amount) > config.max_single_withdrawal:
        raise SingleLimitExceededError(
            f'Amount exceeds the single-withdrawal limit of '
            f'{config.max_single_withdrawal}.'
        )


def validate_daily_withdrawal_limit(wallet, amount, config, repository):
    today_total = repository.sum_withdrawals_today(wallet.id)
    if today_total + Decimal(amount) > config.max_daily_withdrawal:
        raise DailyLimitExceededError(
            f'Daily withdrawal limit of {config.max_daily_withdrawal} would '
            f'be exceeded (already withdrawn {today_total} today).'
        )


def validate_single_transfer_limit(amount, config):
    if Decimal(amount) > config.max_single_transfer:
        raise SingleLimitExceededError(
            f'Amount exceeds the single-transfer limit of '
            f'{config.max_single_transfer}.'
        )


def validate_daily_transfer_limit(wallet, amount, config, repository):
    today_total = repository.sum_transfers_today(wallet.id)
    if today_total + Decimal(amount) > config.max_daily_transfer:
        raise DailyLimitExceededError(
            f'Daily transfer limit of {config.max_daily_transfer} would be '
            f'exceeded (already transferred {today_total} today).'
        )


def validate_deposit_limit(amount, config):
    if Decimal(amount) > config.max_deposit:
        raise SingleLimitExceededError(
            f'Amount exceeds the deposit limit of {config.max_deposit}.'
        )


def validate_no_self_transfer(source_wallet_id, destination_wallet_id):
    if source_wallet_id == destination_wallet_id:
        raise SelfTransferError('Cannot transfer to your own wallet.')
