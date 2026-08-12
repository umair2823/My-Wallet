"""
Admin wallet service.

Direct balance edits are forbidden. Every balance change must go through
adjust_balance(), which records an auditable transaction and refuses to move
the balance negative. The DB CheckConstraint is the final backstop.
"""
from decimal import Decimal

from django.db import transaction

from wallets.exceptions import BusinessRuleError
from wallets.models import Transaction, Wallet
from wallets.repositories.transaction_repository import TransactionRepository
from wallets.repositories.wallet_repository import WalletRepository


class InvalidAdjustmentError(BusinessRuleError):
    pass


class AdminWalletService:
    def __init__(self, wallet_repository=None, transaction_repository=None):
        self.wallet_repository = wallet_repository or WalletRepository()
        self.transaction_repository = transaction_repository or TransactionRepository()

    def freeze_wallet(self, wallet_id):
        return self.wallet_repository.set_status(wallet_id, Wallet.Status.FROZEN)

    def unfreeze_wallet(self, wallet_id):
        return self.wallet_repository.set_status(wallet_id, Wallet.Status.ACTIVE)

    @transaction.atomic
    def adjust_balance(self, wallet_id, delta, reason='', admin=None):
        delta = Decimal(delta)
        if delta == 0:
            raise InvalidAdjustmentError('Adjustment delta cannot be zero.')

        wallet = self.wallet_repository.get_wallet(wallet_id)
        if wallet is None:
            raise InvalidAdjustmentError(f'Wallet {wallet_id} does not exist.')

        if delta < 0 and wallet.balance + delta < 0:
            raise InvalidAdjustmentError(
                f'Adjustment would make the balance negative (current '
                f'{wallet.balance}, delta {delta}).'
            )

        # F() update is atomic at the DB level; if it would violate the
        # non-negative CheckConstraint, the DB raises and we roll back.
        self.wallet_repository.adjust_balance(wallet_id, delta)

        # Always create an audit trail for every balance adjustment.
        tx_type = Transaction.Type.DEPOSIT if delta > 0 else Transaction.Type.WITHDRAWAL
        if delta > 0:
            tx = self.transaction_repository.create_transaction(
                type=tx_type,
                amount=abs(delta),
                currency=wallet.currency,
                destination_wallet=wallet,
                description=f'Admin adjustment: {reason or "manual adjustment"}',
            )
        else:
            tx = self.transaction_repository.create_transaction(
                type=tx_type,
                amount=abs(delta),
                currency=wallet.currency,
                source_wallet=wallet,
                description=f'Admin adjustment: {reason or "manual adjustment"}',
            )
        return self.transaction_repository.mark_completed(tx)
