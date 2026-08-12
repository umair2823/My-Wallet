"""
Transaction repository — pure database access. No business rules live here.

Guarantees a unique, concurrent-safe reference: the reference is generated
from the day's running counter, then the insert is attempted. If two requests
race, the second insert fails the DB unique constraint and the loop retries
with an incremented counter. The unique constraint on `reference` is the final
authority, not the app-side counter.
"""
from django.db import IntegrityError
from django.db.models import Q, Sum
from django.utils import timezone

from ..exceptions import InvalidStatusTransitionError
from ..models import Transaction


class TransactionRepository:
    def generate_reference(self):
        today = timezone.localdate()
        prefix = today.strftime('TXN-%Y%m%d-')
        count = Transaction.objects.filter(reference__startswith=prefix).count()
        return f'{prefix}{count + 1:06d}'

    def create_transaction(
        self,
        type,
        amount,
        currency,
        source_wallet=None,
        destination_wallet=None,
        description='',
        idempotency_key=None,
        status=Transaction.Status.PENDING,
    ):
        while True:
            reference = self.generate_reference()
            try:
                return Transaction.objects.create(
                    reference=reference,
                    type=type,
                    status=status,
                    amount=amount,
                    currency=currency,
                    source_wallet=source_wallet,
                    destination_wallet=destination_wallet,
                    description=description,
                    idempotency_key=idempotency_key,
                )
            except IntegrityError:
                # Reference collision under concurrency — recompute and retry.
                if Transaction.objects.filter(reference=reference).exists():
                    continue
                raise

    def get_by_idempotency_key(self, idempotency_key):
        if not idempotency_key:
            return None
        try:
            return Transaction.objects.get(idempotency_key=idempotency_key)
        except Transaction.DoesNotExist:
            return None

    def get_by_reference(self, reference):
        try:
            return Transaction.objects.get(reference=reference)
        except Transaction.DoesNotExist:
            return None

    def get_transaction(self, transaction_id):
        try:
            return Transaction.objects.get(id=transaction_id)
        except Transaction.DoesNotExist:
            return None

    def update_status(self, transaction, new_status):
        """Persist a state change; the model enforces allowed transitions."""
        try:
            transaction.set_status(new_status)
            transaction.save(update_fields=['status', 'updated_at'])
        except InvalidStatusTransitionError:
            raise
        return transaction

    def mark_completed(self, transaction):
        return self.update_status(transaction, Transaction.Status.COMPLETED)

    def mark_failed(self, transaction):
        return self.update_status(transaction, Transaction.Status.FAILED)

    def mark_cancelled(self, transaction):
        return self.update_status(transaction, Transaction.Status.CANCELLED)

    def sum_withdrawals_today(self, wallet_id):
        today_start = timezone.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        agg = Transaction.objects.filter(
            source_wallet_id=wallet_id,
            type=Transaction.Type.WITHDRAWAL,
            status__in=[Transaction.Status.PENDING, Transaction.Status.COMPLETED],
            created_at__gte=today_start,
        ).aggregate(total=Sum('amount'))
        return agg['total'] or 0

    def sum_transfers_today(self, wallet_id):
        today_start = timezone.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        agg = Transaction.objects.filter(
            source_wallet_id=wallet_id,
            type=Transaction.Type.TRANSFER,
            status__in=[Transaction.Status.PENDING, Transaction.Status.COMPLETED],
            created_at__gte=today_start,
        ).aggregate(total=Sum('amount'))
        return agg['total'] or 0

    def list_transactions(
        self,
        user_id=None,
        type=None,
        status=None,
        date_from=None,
        date_to=None,
        amount_min=None,
        amount_max=None,
        reference=None,
    ):
        qs = Transaction.objects.select_related('source_wallet', 'destination_wallet')
        if user_id:
            qs = qs.filter(
                Q(source_wallet__user_id=user_id)
                | Q(destination_wallet__user_id=user_id)
            )
        if type:
            qs = qs.filter(type=type)
        if status:
            qs = qs.filter(status=status)
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)
        if amount_min is not None:
            qs = qs.filter(amount__gte=amount_min)
        if amount_max is not None:
            qs = qs.filter(amount__lte=amount_max)
        if reference:
            qs = qs.filter(reference__icontains=reference)
        return qs
