"""
Tests for the atomicity guarantee of transfers and the transaction
status-transition state machine.
"""
from decimal import Decimal
from unittest import mock

from django.test import TestCase

from wallets.exceptions import InvalidStatusTransitionError
from wallets.models import Transaction
from wallets.repositories.transaction_repository import TransactionRepository
from wallets.services.transfer_service import TransferService
from wallets.tests.base import WalletTestBase


class StatusTransitionTests(WalletTestBase):
    def test_only_pending_can_move_to_completed_failed_cancelled(self):
        repo = TransactionRepository()
        wallet = self.create_wallet(self.create_user('st@example.com'), balance=0)
        tx = repo.create_transaction(
            type=Transaction.Type.DEPOSIT,
            amount=Decimal('10'),
            currency='USD',
            destination_wallet=wallet,
        )
        # Valid transitions from PENDING.
        repo.mark_completed(tx)
        tx.refresh_from_db()
        self.assertEqual(tx.status, Transaction.Status.COMPLETED)

        # COMPLETED -> PENDING must be rejected.
        with self.assertRaises(InvalidStatusTransitionError):
            tx.set_status(Transaction.Status.PENDING)

        # COMPLETED -> FAILED / CANCELLED must also be rejected.
        with self.assertRaises(InvalidStatusTransitionError):
            tx.set_status(Transaction.Status.FAILED)
        with self.assertRaises(InvalidStatusTransitionError):
            tx.set_status(Transaction.Status.CANCELLED)


class TransferAtomicityTests(WalletTestBase):
    def setUp(self):
        super().setUp()
        self.sender_user = self.create_user('atomic-sender@example.com')
        self.recipient_user = self.create_user('atomic-recipient@example.com')
        self.sender = self.create_wallet(self.sender_user, balance=1000)
        self.recipient = self.create_wallet(self.recipient_user, balance=0)

    def test_transfer_rolls_back_everything_when_credit_fails(self):
        """
        If the credit (second write) fails, the debit and the transaction
        record must roll back with it — money must never disappear.
        """
        service = TransferService()

        def failing_credit(wallet, new_balance):
            if wallet.id == self.recipient.id:
                raise RuntimeError('simulated credit failure')
            wallet.balance = new_balance
            wallet.save(update_fields=['balance', 'updated_at'])

        with mock.patch.object(
            service.wallet_repository, 'update_balance', side_effect=failing_credit
        ):
            with self.assertRaises(RuntimeError):
                service.transfer(
                    source_wallet_id=self.sender.id,
                    destination_wallet_id=self.recipient.id,
                    amount=Decimal('500'),
                )

        self.sender.refresh_from_db()
        self.recipient.refresh_from_db()
        self.assertEqual(self.sender.balance, Decimal('1000'))
        self.assertEqual(self.recipient.balance, Decimal('0'))
        self.assertEqual(Transaction.objects.count(), 0)
