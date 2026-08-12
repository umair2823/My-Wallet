from django.urls import path

from .views import (
    AdjustBalanceView,
    AllTransactionsView,
    FreezeWalletView,
    ListUsersView,
    ListWalletsView,
)

urlpatterns = [
    path('users/', ListUsersView.as_view(), name='admin-users'),
    path('wallets/', ListWalletsView.as_view(), name='admin-wallets'),
    path('wallets/status/', FreezeWalletView.as_view(), name='admin-wallet-status'),
    path('wallets/adjust-balance/', AdjustBalanceView.as_view(), name='admin-adjust-balance'),
    path('transactions/', AllTransactionsView.as_view(), name='admin-transactions'),
]
