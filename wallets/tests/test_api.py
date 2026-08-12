"""
Integration tests for the wallet HTTP API.

These exercise the full Client -> View -> Service -> Repository -> DB stack
using DRF's APIClient with token authentication.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from wallets.models import Transaction, Wallet
from wallets.tests.base import WalletTestBase


class WalletApiTests(WalletTestBase, APITestCase):
    def setUp(self):
        WalletTestBase.setUp(self)
        self.user = self.create_user('api-user@example.com')
        self.token, _ = Token.objects.get_or_create(user=self.user)
        self.wallet = self.create_wallet(self.user, balance=1000)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')

    def test_my_wallet_endpoint(self):
        resp = self.client.get('/api/wallet/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['balance'], '1000.00')

    def test_deposit_endpoint(self):
        resp = self.client.post('/api/wallet/deposit/', {'amount': '250.50'})
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['type'], Transaction.Type.DEPOSIT)
        self.assertEqual(resp.data['status'], Transaction.Status.COMPLETED)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal('1250.50'))

    def test_withdraw_endpoint(self):
        resp = self.client.post('/api/wallet/withdraw/', {'amount': '400'})
        self.assertEqual(resp.status_code, 201)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal('600'))

    def test_withdraw_insufficient_balance_returns_400(self):
        resp = self.client.post('/api/wallet/withdraw/', {'amount': '5000'})
        self.assertEqual(resp.status_code, 400)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal('1000'))

    def test_transfer_endpoint(self):
        recipient_user = self.create_user('other@example.com')
        recipient = self.create_wallet(recipient_user, balance=0)
        resp = self.client.post('/api/wallet/transfer/', {
            'destination_wallet_id': str(recipient.id),
            'amount': '300',
        })
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['type'], Transaction.Type.TRANSFER)
        self.wallet.refresh_from_db()
        recipient.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal('700'))
        self.assertEqual(recipient.balance, Decimal('300'))

    def test_transfer_self_transfer_returns_400(self):
        resp = self.client.post('/api/wallet/transfer/', {
            'destination_wallet_id': str(self.wallet.id),
            'amount': '10',
        })
        self.assertEqual(resp.status_code, 400)

    def test_transfer_to_frozen_wallet_returns_400(self):
        recipient_user = self.create_user('frozen@example.com')
        recipient = self.create_wallet(recipient_user, balance=0, status=Wallet.Status.FROZEN)
        resp = self.client.post('/api/wallet/transfer/', {
            'destination_wallet_id': str(recipient.id),
            'amount': '10',
        })
        self.assertEqual(resp.status_code, 400)

    def test_unauthenticated_requests_are_rejected(self):
        self.client.credentials()
        resp = self.client.get('/api/wallet/')
        self.assertEqual(resp.status_code, 401)

    def test_transaction_history_pagination_and_filtering(self):
        self.client.post('/api/wallet/deposit/', {'amount': '100'})
        self.client.post('/api/wallet/withdraw/', {'amount': '50'})
        self.client.post('/api/wallet/deposit/', {'amount': '25'})

        # Filter by type.
        resp = self.client.get('/api/wallet/transactions/', {'type': 'DEPOSIT'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['count'], 2)

        # Filter by reference search.
        resp = self.client.get('/api/wallet/transactions/', {'page_size': 1})
        self.assertEqual(resp.data['count'], 3)
        self.assertEqual(len(resp.data['results']), 1)
        self.assertTrue(resp.data['next'])

        reference = resp.data['results'][0]['reference']
        resp = self.client.get(
            '/api/wallet/transactions/', {'reference': reference}
        )
        self.assertEqual(resp.data['count'], 1)

        # Filter by status.
        resp = self.client.get('/api/wallet/transactions/', {'status': 'COMPLETED'})
        self.assertEqual(resp.data['count'], 3)

    def test_deposit_idempotency_header(self):
        resp1 = self.client.post(
            '/api/wallet/deposit/',
            {'amount': '100'},
            HTTP_IDEMPOTENCY_KEY='idem-dep-1',
        )
        resp2 = self.client.post(
            '/api/wallet/deposit/',
            {'amount': '100'},
            HTTP_IDEMPOTENCY_KEY='idem-dep-1',
        )
        self.assertEqual(resp1.status_code, 201)
        self.assertEqual(resp2.status_code, 201)
        self.assertEqual(resp1.data['reference'], resp2.data['reference'])
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal('1100'))
