"""
Wallet repository — pure database access. No business rules live here.

Services call these methods; the repository never validates amounts or statuses.
"""
from ..models import Wallet


class WalletRepository:
    def get_wallet(self, wallet_id):
        try:
            return Wallet.objects.get(id=wallet_id)
        except Wallet.DoesNotExist:
            return None

    def get_wallet_for_update(self, wallet_id):
        """
        Lock the wallet row for the duration of the surrounding transaction.

        Used inside transaction.atomic() so concurrent requests serialize on
        the same wallet instead of producing lost updates on the balance.
        """
        return Wallet.objects.select_for_update().filter(id=wallet_id).first()

    def get_wallet_by_user(self, user_id):
        try:
            return Wallet.objects.get(user_id=user_id)
        except Wallet.DoesNotExist:
            return None

    def create_wallet(self, user, balance, currency, status):
        return Wallet.objects.create(
            user=user, balance=balance, currency=currency, status=status
        )

    def update_balance(self, wallet, new_balance):
        wallet.balance = new_balance
        wallet.save(update_fields=['balance', 'updated_at'])
        return wallet

    def adjust_balance(self, wallet_id, delta):
        """
        Atomic arithmetic update. Used for auditable admin adjustments.

        The CheckConstraint on Wallet.balance >= 0 still prevents a negative
        balance at the database level.
        """
        from django.db.models import F
        Wallet.objects.filter(id=wallet_id).update(balance=F('balance') + delta)

    def set_status(self, wallet_id, status):
        return Wallet.objects.filter(id=wallet_id).update(status=status)

    def list_wallets(self, user_id=None, status=None):
        qs = Wallet.objects.select_related('user').all()
        if user_id:
            qs = qs.filter(user_id=user_id)
        if status:
            qs = qs.filter(status=status)
        return qs
