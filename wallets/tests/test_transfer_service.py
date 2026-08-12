"""
Unit tests for the TransferService business rules.

These hit the service layer directly (not through HTTP), exercising the
validators: insufficient balance, frozen wallet, self-transfer, duplicate
idempotency key, and daily transfer limit.
"""
from decimal import Decimal

from django.test import TestCase

from wallets.exceptions import (
    DailyLimitExceededError,
    IdempotencyConflictError,
    InsufficientBalanceError,
    SelfTransferError,
    WalletClosedError,
    WalletFrozenError,
)
from wallets.models import Transaction, Wallet, WalletConfiguration
from wallets.services.transfer_service import TransferService
from wallets.tests.base import WalletTestBase


class TransferServiceTests(WalletTestBase):
    def setUp(self):
        super().setUp()
        self.sender_user = self.create_user('sender@example.com')
        self.recipient_user = self.create_user('recipient@example.com')
        self.sender = self.create_wallet(self.sender_user, balance=1000)
        self.recipient = self.create_wallet(self.recipient_user, balance=0)
        self.service = TransferService()

    def _transfer(self, **kwargs):
        defaults = dict(
            source_wallet_id=self.sender.id,
            destination_wallet_id=self.recipient.id,
            amount=Decimal('100'),
        )
        defaults.update(kwargs)
        return self.service.transfer(**defaults)

    def test_successful_transfer_updates_both_balances(self):
        tx = self._transfer()
        self.sender.refresh_from_db()
        self.recipient.refresh_from_db()
        self.assertEqual(self.sender.balance, Decimal('900'))
        self.assertEqual(self.recipient.balance, Decimal('100'))
        self.assertEqual(tx.status, Transaction.Status.COMPLETED)
        self.assertEqual(tx.type, Transaction.Type.TRANSFER)
        self.assertTrue(tx.reference.startswith('TXN-'))

    def test_insufficient_balance_is_rejected(self):
        with self.assertRaises(InsufficientBalanceError):
            self._transfer(amount=Decimal('5000'))
        # Nothing should have changed.
        self.sender.refresh_from_db()
        self.recipient.refresh_from_db()
        self.assertEqual(self.sender.balance, Decimal('1000'))
        self.assertEqual(self.recipient.balance, Decimal('0'))
        self.assertEqual(Transaction.objects.count(), 0)

    def test_frozen_sender_wallet_is_rejected(self):
        self.sender.status = Wallet.Status.FROZEN
        self.sender.save()
        with self.assertRaises(WalletFrozenError):
            self._transfer()

    def test_frozen_recipient_wallet_is_rejected(self):
        self.recipient.status = Wallet.Status.FROZEN
        self.recipient.save()
        with self.assertRaises(WalletFrozenError):
            self._transfer()

    def test_closed_wallet_is_rejected(self):
        self.sender.status = Wallet.Status.CLOSED
        self.sender.save()
        with self.assertRaises(WalletClosedError):
            self._transfer()

    def test_self_transfer_is_rejected(self):
        with self.assertRaises(SelfTransferError):
            self._transfer(destination_wallet_id=self.sender.id)

    def test_non_positive_amount_is_rejected(self):
        from wallets.exceptions import InvalidAmountError
        with self.assertRaises(InvalidAmountError):
            self._transfer(amount=Decimal('0'))
        with self.assertRaises(InvalidAmountError):
            self._transfer(amount=Decimal('-10'))

    def test_duplicate_idempotency_key_returns_original_transaction(self):
        first = self._transfer(idempotency_key='key-transfer-1')
        second = self._transfer(idempotency_key='key-transfer-1')

        self.assertEqual(first.id, second.id)
        self.assertEqual(first.reference, second.reference)
        # Money moved exactly once.
        self.sender.refresh_from_db()
        self.recipient.refresh_from_db()
        self.assertEqual(self.sender.balance, Decimal('900'))
        self.assertEqual(self.recipient.balance, Decimal('100'))
        self.assertEqual(Transaction.objects.count(), 1)

    def test_idempotency_key_with_different_payload_conflicts(self):
        self._transfer(idempotency_key='key-conflict')
        with self.assertRaises(IdempotencyConflictError):
            self._transfer(amount=Decimal('200'), idempotency_key='key-conflict')

    def test_daily_transfer_limit_is_enforced(self):
        self.config.max_daily_transfer = Decimal('150')
        self.config.save()

        self._transfer(amount=Decimal('100'))
        # Next transfer would push the daily total to 100 + 51 > 150.
        with self.assertRaises(DailyLimitExceededError):
            self._transfer(amount=Decimal('51'))

    def test_single_transfer_limit_is_enforced(self):
        from wallets.exceptions import SingleLimitExceededError
        self.config.max_single_transfer = Decimal('200')
        self.config.save()
        with self.assertRaises(SingleLimitExceededError):
            self._transfer(amount=Decimal('250'))

    def test_nonexistent_wallet_is_rejected(self):
        from wallets.exceptions import WalletNotFoundError
        with self.assertRaises(WalletNotFoundError):
            self._transfer(destination_wallet_id='00000000-0000-0000-0000-000000000000')
