"""
Wallet service — holds the business rules for deposit and withdraw.

Layering: this service calls only repositories and validators. It contains
the orchestration (validations -> mutate state -> record transaction) but no
raw ORM / DB access of its own.
"""
from decimal import Decimal

from django.db import transaction

from ..exceptions import InsufficientBalanceError
from ..models import Transaction, Wallet, WalletConfiguration
from ..repositories.transaction_repository import TransactionRepository
from ..repositories.wallet_repository import WalletRepository
from ..validators import (
    validate_daily_withdrawal_limit,
    validate_deposit_limit,
    validate_positive_amount,
    validate_single_withdrawal_limit,
    validate_sufficient_balance,
    validate_wallet_active,
    validate_wallet_exists,
)
from .base_service import _handle_idempotency


class WalletService:
    def __init__(self, wallet_repository=None, transaction_repository=None):
        self.wallet_repository = wallet_repository or WalletRepository()
        self.transaction_repository = transaction_repository or TransactionRepository()

    def get_or_create_wallet(self, user):
        """
        Every user must always have exactly one wallet.

        Users created outside registration (e.g. createsuperuser) have none;
        give them a default wallet lazily so transfers never fail with a
        missing wallet.
        """
        wallet = self.wallet_repository.get_wallet_by_user(user.id)
        if wallet is None:
            wallet = self.wallet_repository.create_wallet(
                user=user,
                balance=0,
                currency='USD',
                status=Wallet.Status.ACTIVE,
            )
        return wallet

    @transaction.atomic
    def deposit(self, wallet_id, amount, currency='USD', description='',
                idempotency_key=None):
        """
        Add funds to a wallet.

        The whole operation runs inside transaction.atomic() so that the
        balance update and the transaction record either both commit or both
        roll back — a deposit can never be half applied.
        """
        existing = _handle_idempotency(
            self.transaction_repository, idempotency_key, Transaction.Type.DEPOSIT
        )
        if existing:
            return existing

        # Fresh validations are required — this is where the business rules
        # live, never in the views.
        validate_positive_amount(amount)

        wallet = self.wallet_repository.get_wallet_for_update(wallet_id)
        validate_wallet_exists(wallet, wallet_id)
        validate_wallet_active(wallet)

        config = WalletConfiguration.get_singleton()
        validate_deposit_limit(amount, config)

        # After the row lock is held, the balance cannot change underneath us.
        new_balance = wallet.balance + Decimal(amount)
        self.wallet_repository.update_balance(wallet, new_balance)

        tx = self.transaction_repository.create_transaction(
            type=Transaction.Type.DEPOSIT,
            amount=amount,
            currency=currency or wallet.currency,
            destination_wallet=wallet,
            description=description or 'Deposit',
            idempotency_key=idempotency_key,
        )
        return self.transaction_repository.mark_completed(tx)

    @transaction.atomic
    def withdraw(self, wallet_id, amount, currency='USD', description='',
                 idempotency_key=None):
        """
        Remove funds from a wallet.

        Atomic like deposit: the debit and the transaction record either both
        commit or both roll back.
        """
        existing = _handle_idempotency(
            self.transaction_repository, idempotency_key, Transaction.Type.WITHDRAWAL
        )
        if existing:
            return existing

        validate_positive_amount(amount)

        wallet = self.wallet_repository.get_wallet_for_update(wallet_id)
        validate_wallet_exists(wallet, wallet_id)
        validate_wallet_active(wallet)

        config = WalletConfiguration.get_singleton()
        validate_single_withdrawal_limit(amount, config)
        validate_daily_withdrawal_limit(
            wallet, amount, config, self.transaction_repository
        )
        # Final balance check after acquiring the row lock.
        validate_sufficient_balance(wallet, amount)

        new_balance = wallet.balance - Decimal(amount)
        # Business rule: balance must never go negative (double protection —
        # this guard plus the DB CheckConstraint).
        if new_balance < 0:
            raise InsufficientBalanceError('Insufficient balance.')

        self.wallet_repository.update_balance(wallet, new_balance)

        tx = self.transaction_repository.create_transaction(
            type=Transaction.Type.WITHDRAWAL,
            amount=amount,
            currency=currency or wallet.currency,
            source_wallet=wallet,
            description=description or 'Withdrawal',
            idempotency_key=idempotency_key,
        )
        return self.transaction_repository.mark_completed(tx)
