"""
Thin admin API views — parse request, delegate to service, serialize result.
"""
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from wallets.models import Wallet
from wallets.repositories.transaction_repository import TransactionRepository
from wallets.repositories.wallet_repository import WalletRepository
from wallets.serializers import TransactionSerializer, WalletSerializer
from wallets.views import TransactionHistoryQuerySerializer

from .services.wallet_admin_service import AdminWalletService


class AdminPermissionMixin:
    def check_permissions(self, request):
        super().check_permissions(request)
        if not (request.user and request.user.is_staff):
            self.permission_denied(
                request,
                message='Admin access required.',
                code='not_admin',
            )


class ListUsersView(AdminPermissionMixin, APIView):
    def get(self, request):
        users = User.objects.all()
        from rest_framework.pagination import PageNumberPagination
        paginator = PageNumberPagination()
        paginator.page_size = 20
        page = paginator.paginate_queryset(users, request)
        return paginator.get_paginated_response(
            [{'id': u.id, 'name': u.name, 'email': u.email,
              'status': u.status, 'created_at': u.created_at} for u in page]
        )


class ListWalletsView(AdminPermissionMixin, APIView):
    def get(self, request):
        qs = WalletRepository().list_wallets(
            status=request.query_params.get('status')
        )
        from rest_framework.pagination import PageNumberPagination
        paginator = PageNumberPagination()
        paginator.page_size = 20
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(
            WalletSerializer(page, many=True).data
        )


class FreezeWalletView(AdminPermissionMixin, APIView):
    def post(self, request):
        wallet_id = request.data.get('wallet_id')
        action = request.data.get('action')  # freeze | unfreeze
        if action == 'freeze':
            AdminWalletService().freeze_wallet(wallet_id)
            message = f'Wallet {wallet_id} frozen.'
        elif action == 'unfreeze':
            AdminWalletService().unfreeze_wallet(wallet_id)
            message = f'Wallet {wallet_id} unfrozen.'
        else:
            return Response(
                {'detail': 'action must be "freeze" or "unfreeze".'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        wallet = WalletRepository().get_wallet(wallet_id)
        return Response(
            {'message': message, 'wallet': WalletSerializer(wallet).data}
        )


class AllTransactionsView(AdminPermissionMixin, APIView):
    def get(self, request):
        query = TransactionHistoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data

        qs = TransactionRepository().list_transactions(
            type=params.get('type'),
            status=params.get('status'),
            date_from=params.get('date_from'),
            date_to=params.get('date_to'),
            amount_min=params.get('amount_min'),
            amount_max=params.get('amount_max'),
            reference=params.get('reference'),
        )
        from rest_framework.pagination import PageNumberPagination
        paginator = PageNumberPagination()
        paginator.page_size = 20
        page = paginator.paginate_queryset(qs, request)
        return paginator.get_paginated_response(
            TransactionSerializer(page, many=True).data
        )


class AdjustBalanceView(AdminPermissionMixin, APIView):
    def post(self, request):
        wallet_id = request.data.get('wallet_id')
        delta = request.data.get('delta')
        reason = request.data.get('reason', '')
        if delta is None:
            return Response(
                {'detail': 'delta is required.'}, status=status.HTTP_400_BAD_REQUEST
            )
        tx = AdminWalletService().adjust_balance(
            wallet_id, delta, reason, admin=request.user
        )
        return Response(TransactionSerializer(tx).data, status=status.HTTP_201_CREATED)
