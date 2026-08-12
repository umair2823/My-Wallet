from decimal import Decimal

from rest_framework import serializers

from .models import Transaction, Wallet


class WalletSerializer(serializers.ModelSerializer):
    class Meta:
        model = Wallet
        fields = ['id', 'user', 'balance', 'currency', 'status', 'created_at']
        read_only_fields = ['id', 'user', 'balance', 'created_at']


class TransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = [
            'id', 'reference', 'type', 'status', 'amount', 'currency',
            'source_wallet_id', 'destination_wallet_id', 'description',
            'created_at', 'updated_at',
        ]


class DepositSerializer(serializers.Serializer):
    wallet_id = serializers.UUIDField(required=False)
    amount = serializers.DecimalField(
        max_digits=20, decimal_places=2, min_value=Decimal("0.01")
    )
    currency = serializers.CharField(max_length=3, required=False, default='USD')
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    idempotency_key = serializers.CharField(
        max_length=128, required=False, allow_null=True, allow_blank=True
    )


class WithdrawSerializer(serializers.Serializer):
    wallet_id = serializers.UUIDField(required=False)
    amount = serializers.DecimalField(
        max_digits=20, decimal_places=2, min_value=Decimal("0.01")
    )
    currency = serializers.CharField(max_length=3, required=False, default='USD')
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    idempotency_key = serializers.CharField(
        max_length=128, required=False, allow_null=True, allow_blank=True
    )


class TransferSerializer(serializers.Serializer):
    destination_wallet_id = serializers.UUIDField()
    amount = serializers.DecimalField(
        max_digits=20, decimal_places=2, min_value=Decimal("0.01")
    )
    currency = serializers.CharField(max_length=3, required=False, default='USD')
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    idempotency_key = serializers.CharField(
        max_length=128, required=False, allow_null=True, allow_blank=True
    )


class TransactionHistoryQuerySerializer(serializers.Serializer):
    type = serializers.ChoiceField(
        choices=Transaction.Type.choices, required=False, allow_blank=True
    )
    status = serializers.ChoiceField(
        choices=Transaction.Status.choices, required=False, allow_blank=True
    )
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    amount_min = serializers.DecimalField(
        max_digits=20, decimal_places=2, required=False, min_value=0
    )
    amount_max = serializers.DecimalField(
        max_digits=20, decimal_places=2, required=False, min_value=0
    )
    reference = serializers.CharField(required=False, allow_blank=True)
    page = serializers.IntegerField(required=False, min_value=1, default=1)
    page_size = serializers.IntegerField(
        required=False, min_value=1, max_value=100, default=20
    )
