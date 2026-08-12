"""
Transfer service — orchestrates a transfer between two wallets.

Business rules:
  - sender and receiver must exist
  - self-transfer is rejected
  - both wallets must be ACTIVE
  - amount must be positive
  - sender must have sufficient balance
  - daily transfer limit must not be exceeded
  - Idempotency-Key support: a repeated key returns the original transaction
  - debit + credit + transaction-create happen in ONE atomic DB transaction

WHY THE ATOMIC BLOCK IS REQUIRED:
A transfer moves money from wallet A to wallet B. That is really three writes:
  1. debit A (A.balance -= amount)
  2. credit B (B.balance += amount)
  3. insert the Transaction row so the movement is auditable.

If these writes are not atomic, a crash or an exception between them leaves
money in an inconsistent state:
  - A debited but B never credited  -> money vanishes from the system.
  - B credited but A never debited  -> money is created out of thin air.
  - balances changed but no audit record  -> the movement is untraceable.

Wrapping the three writes in Django's transaction.atomic() means they either
all commit together or all roll back together, so the ledger is always
consistent. The balance updates also lock both wallet rows with
select_for_update(), which serializes concurrent transfers touching the same
wallets and prevents lost updates.
"""
from decimal import Decimal

from django.db import transaction

from ..exceptions import IdempotencyConflictError
from ..models import Transaction, WalletConfiguration
from ..repositories.transaction_repository import TransactionRepository
from ..repositories.wallet_repository import WalletRepository
from ..validators import (
    validate_daily_transfer_limit,
    validate_no_self_transfer,
    validate_positive_amount,
    validate_single_transfer_limit,
    validate_sufficient_balance,
    validate_wallet_active,
    validate_wallet_exists,
)
from .base_service import _same_request


class TransferService:
    def __init__(self, wallet_repository=None, transaction_repository=None):
        self.wallet_repository = wallet_repository or WalletRepository()
        self.transaction_repository = transaction_repository or TransactionRepository()

    @transaction.atomic
    def transfer(self, source_wallet_id, destination_wallet_id, amount,
                 currency='USD', description='', idempotency_key=None):
        # --- Idempotency fast path ---------------------------------------
        if idempotency_key:
            existing = self.transaction_repository.get_by_idempotency_key(
                idempotency_key
            )
            if existing:
                if existing.type != Transaction.Type.TRANSFER or not _same_request(
                    existing, amount, source_wallet_id, destination_wallet_id
                ):
                    raise IdempotencyConflictError(
                        f'Idempotency key {idempotency_key} was already used '
                        'for a different request.'
                    )
                return existing

        # --- Pure validations (no state changes yet) ---------------------
        validate_no_self_transfer(source_wallet_id, destination_wallet_id)
        validate_positive_amount(amount)

        source = self.wallet_repository.get_wallet(source_wallet_id)
        destination = self.wallet_repository.get_wallet(destination_wallet_id)
        validate_wallet_exists(source, source_wallet_id)
        validate_wallet_exists(destination, destination_wallet_id)

        validate_wallet_active(source)
        validate_wallet_active(destination)

        config = WalletConfiguration.get_singleton()
        validate_single_transfer_limit(amount, config)
        validate_daily_transfer_limit(
            source, amount, config, self.transaction_repository
        )

        # --- The atomic block ---------------------------------------------
        # See the module docstring: debit + credit + audit row must commit
        # or roll back together, never partially. The wallet row locks taken
        # below are only held until this block commits.
        source = self.wallet_repository.get_wallet_for_update(source_wallet_id)
        destination = self.wallet_repository.get_wallet_for_update(destination_wallet_id)

        # Re-check inside the lock: status or balance may have changed between
        # the earlier validation and now.
        validate_wallet_active(source)
        validate_wallet_active(destination)
        validate_sufficient_balance(source, amount)

        if idempotency_key:
            existing = self.transaction_repository.get_by_idempotency_key(
                idempotency_key
            )
            if existing:
                return existing

        # Debit sender.
        self.wallet_repository.update_balance(
            source, source.balance - Decimal(amount)
        )
        # Credit receiver.
        self.wallet_repository.update_balance(
            destination, destination.balance + Decimal(amount)
        )

        tx = self.transaction_repository.create_transaction(
            type=Transaction.Type.TRANSFER,
            amount=amount,
            currency=currency or source.currency,
            source_wallet=source,
            destination_wallet=destination,
            description=description or 'Transfer',
            idempotency_key=idempotency_key,
        )
        return self.transaction_repository.mark_completed(tx)
