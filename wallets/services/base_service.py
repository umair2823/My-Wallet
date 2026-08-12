"""
Shared idempotency handling for money-movement services.

If an Idempotency-Key header was already processed, return the existing
transaction instead of executing the operation again. A conflict between the
stored key's payload and the incoming request is raised as an error.
"""
from decimal import Decimal

from ..exceptions import IdempotencyConflictError


def _handle_idempotency(transaction_repository, idempotency_key, expected_type):
    if not idempotency_key:
        return None
    existing = transaction_repository.get_by_idempotency_key(idempotency_key)
    if existing is None:
        return None
    if existing.type != expected_type:
        raise IdempotencyConflictError(
            f'Idempotency key {idempotency_key} was already used for a '
            f'{existing.type} transaction.'
        )
    return existing


def _same_request(existing, amount, source_id, destination_id):
    """Check that the stored idempotency key belongs to this exact request."""
    amount_matches = Decimal(existing.amount) == Decimal(amount)
    src_matches = (
        str(existing.source_wallet_id or '') == str(source_id or '')
    )
    dst_matches = (
        str(existing.destination_wallet_id or '') == str(destination_id or '')
    )
    return amount_matches and src_matches and dst_matches
