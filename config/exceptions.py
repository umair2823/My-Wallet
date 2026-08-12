"""
Global exception handler.

Business rule violations raised in the service layer are translated into
HTTP 400 responses here so that views stay thin and never catch business
logic errors themselves.
"""
from rest_framework.views import exception_handler

from wallets.exceptions import BusinessRuleError


def custom_exception_handler(exc, context):
    if isinstance(exc, BusinessRuleError):
        from rest_framework.response import Response
        from rest_framework import status
        return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return exception_handler(exc, context)
