from django.contrib import admin

from .models import Transaction, Wallet, WalletConfiguration


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'balance', 'currency', 'status', 'created_at')
    list_filter = ('status', 'currency')


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('reference', 'type', 'status', 'amount', 'created_at')
    list_filter = ('type', 'status')


admin.site.register(WalletConfiguration)
