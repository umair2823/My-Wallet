from django.urls import path

from .views import (
    DepositView,
    MyWalletView,
    TransactionHistoryView,
    TransferView,
    WithdrawView,
)

urlpatterns = [
    path('', MyWalletView.as_view(), name='my-wallet'),
    path('deposit/', DepositView.as_view(), name='deposit'),
    path('withdraw/', WithdrawView.as_view(), name='withdraw'),
    path('transfer/', TransferView.as_view(), name='transfer'),
    path('transactions/', TransactionHistoryView.as_view(), name='transactions'),
]
