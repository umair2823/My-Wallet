"""
Shared test factories.
"""
import uuid

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from wallets.models import Wallet, WalletConfiguration


class WalletTestBase(TestCase):
    def setUp(self):
        WalletConfiguration.objects.all().delete()
        self.config = WalletConfiguration.objects.create(
            max_deposit=10000,
            max_single_withdrawal=5000,
            max_daily_withdrawal=10000,
            max_single_transfer=5000,
            max_daily_transfer=10000,
        )

    def create_user(self, email=None, name='Test User'):
        User = get_user_model()
        email = email or f'user-{uuid.uuid4().hex[:8]}@example.com'
        return User.objects.create_user(email=email, name=name, password='testpass123')

    def create_wallet(self, user, balance=0, status=Wallet.Status.ACTIVE):
        return Wallet.objects.create(
            user=user, balance=Decimal(balance), currency='USD', status=status
        )
