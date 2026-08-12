import uuid
from decimal import Decimal

from django.db import models

from wallets.exceptions import InvalidStatusTransitionError


class Wallet(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        FROZEN = 'FROZEN', 'Frozen'
        CLOSED = 'CLOSED', 'Closed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.CASCADE,
        related_name='wallets',
        db_column='user_id',
    )
    balance = models.DecimalField(max_digits=20, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default='USD')
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # DB-level guarantee that balance can never go negative.
            models.CheckConstraint(
                condition=models.Q(balance__gte=0),
                name='wallet_balance_non_negative',
            ),
        ]

    def __str__(self):
        return f'{self.id} ({self.currency})'


class Transaction(models.Model):
    class Type(models.TextChoices):
        DEPOSIT = 'DEPOSIT', 'Deposit'
        WITHDRAWAL = 'WITHDRAWAL', 'Withdrawal'
        TRANSFER = 'TRANSFER', 'Transfer'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        COMPLETED = 'COMPLETED', 'Completed'
        FAILED = 'FAILED', 'Failed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    # Allowed transitions. Reject anything else (e.g. COMPLETED -> PENDING).
    ALLOWED_STATUS_TRANSITIONS = {
        Status.PENDING: {Status.COMPLETED, Status.FAILED, Status.CANCELLED},
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=32, unique=True)
    type = models.CharField(max_length=20, choices=Type.choices)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    currency = models.CharField(max_length=3, default='USD')
    source_wallet = models.ForeignKey(
        Wallet,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='outgoing_transactions',
        db_column='source_wallet_id',
    )
    destination_wallet = models.ForeignKey(
        Wallet,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='incoming_transactions',
        db_column='destination_wallet_id',
    )
    description = models.CharField(max_length=255, blank=True)
    # Idempotency-Key header value, unique so a retried request is detected.
    idempotency_key = models.CharField(
        max_length=128, unique=True, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name='transaction_amount_positive',
            ),
        ]

    def set_status(self, new_status):
        """Enforce the allowed status transitions on this entity."""
        allowed = self.ALLOWED_STATUS_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise InvalidStatusTransitionError(
                f'Cannot transition transaction {self.reference} from '
                f'{self.status} to {new_status}.'
            )
        self.status = new_status

    def __str__(self):
        return f'{self.reference}'


class WalletConfiguration(models.Model):
    max_deposit = models.DecimalField(max_digits=20, decimal_places=2, default=10000)
    max_single_withdrawal = models.DecimalField(max_digits=20, decimal_places=2, default=5000)
    max_daily_withdrawal = models.DecimalField(max_digits=20, decimal_places=2, default=10000)
    max_single_transfer = models.DecimalField(max_digits=20, decimal_places=2, default=5000)
    max_daily_transfer = models.DecimalField(max_digits=20, decimal_places=2, default=10000)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Wallet Configuration'
        verbose_name_plural = 'Wallet Configurations'

    @classmethod
    def get_singleton(cls):
        """Return the single configuration row, creating defaults if needed."""
        return cls.objects.first() or cls.objects.create()

    def __str__(self):
        return 'Wallet Configuration'

    @staticmethod
    def allowed_transfer_statuses():
        return (Transaction.Status.PENDING, Transaction.Status.COMPLETED)
