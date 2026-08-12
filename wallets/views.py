"""
Thin API views — no business logic here.

Each view only: parses the request, delegates to a service, serializes the
result. All business rules live in wallets/services and wallets/validators.
"""
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from wallets.repositories.transaction_repository import TransactionRepository
from wallets.services.transfer_service import TransferService
from wallets.services.wallet_service import WalletService

from .serializers import (
    DepositSerializer,
    TransactionHistoryQuerySerializer,
    TransactionSerializer,
    TransferSerializer,
    WalletSerializer,
    WithdrawSerializer,
)


def _get_user_wallet_id(request, requested_id=None):
    """Resolve which wallet to operate on (defaults to the caller's wallet)."""
    if requested_id:
        return requested_id
    return WalletService().get_or_create_wallet(request.user).id


class MyWalletView(APIView):
    def get(self, request):
        wallet = WalletService().get_or_create_wallet(request.user)
        return Response(WalletSerializer(wallet).data)


class DepositView(APIView):
    def post(self, request):
        serializer = DepositSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        wallet_id = _get_user_wallet_id(request, serializer.validated_data.get('wallet_id'))
        tx = WalletService().deposit(
            wallet_id=wallet_id,
            amount=serializer.validated_data['amount'],
            currency=serializer.validated_data.get('currency', 'USD'),
            description=serializer.validated_data.get('description', ''),
            idempotency_key=request.headers.get('Idempotency-Key')
            or serializer.validated_data.get('idempotency_key'),
        )
        return Response(TransactionSerializer(tx).data,
                        status=status.HTTP_201_CREATED)


class WithdrawView(APIView):
    def post(self, request):
        serializer = WithdrawSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        wallet_id = _get_user_wallet_id(request, serializer.validated_data.get('wallet_id'))
        tx = WalletService().withdraw(
            wallet_id=wallet_id,
            amount=serializer.validated_data['amount'],
            currency=serializer.validated_data.get('currency', 'USD'),
            description=serializer.validated_data.get('description', ''),
            idempotency_key=request.headers.get('Idempotency-Key')
            or serializer.validated_data.get('idempotency_key'),
        )
        return Response(TransactionSerializer(tx).data,
                        status=status.HTTP_201_CREATED)


class TransferView(APIView):
    def post(self, request):
        serializer = TransferSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        source_wallet_id = _get_user_wallet_id(request)
        tx = TransferService().transfer(
            source_wallet_id=source_wallet_id,
            destination_wallet_id=serializer.validated_data['destination_wallet_id'],
            amount=serializer.validated_data['amount'],
            currency=serializer.validated_data.get('currency', 'USD'),
            description=serializer.validated_data.get('description', ''),
            idempotency_key=request.headers.get('Idempotency-Key')
            or serializer.validated_data.get('idempotency_key'),
        )
        return Response(TransactionSerializer(tx).data,
                        status=status.HTTP_201_CREATED)


class TransactionHistoryView(APIView):
    def get(self, request):
        query = TransactionHistoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data

        qs = TransactionRepository().list_transactions(
            user_id=request.user.id,
            type=params.get('type'),
            status=params.get('status'),
            date_from=params.get('date_from'),
            date_to=params.get('date_to'),
            amount_min=params.get('amount_min'),
            amount_max=params.get('amount_max'),
            reference=params.get('reference'),
        )

        page = params.get('page', 1)
        page_size = params.get('page_size', 20)
        start = (page - 1) * page_size
        end = start + page_size
        total = qs.count()
        items = qs[start:end]

        return Response({
            'count': total,
            'page': page,
            'page_size': page_size,
            'next': page * page_size < total,
            'previous': page > 1,
            'results': TransactionSerializer(items, many=True).data,
        })
