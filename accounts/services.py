from django.db import transaction

from wallets.models import Wallet
from wallets.repositories.wallet_repository import WalletRepository

from .models import User

wallet_repository = WalletRepository()


class RegistrationService:
    """Holds the business rule 'every new user gets a default wallet'."""

    @staticmethod
    @transaction.atomic
    def register(email, name, password):
        user = User.objects.create_user(email=email, name=name, password=password)
        wallet_repository.create_wallet(
            user=user,
            balance=0,
            currency='USD',
            status=Wallet.Status.ACTIVE,
        )
        return user
