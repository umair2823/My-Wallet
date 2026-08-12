# Digital Wallet & Money Transfer System

A complete Django + Django REST Framework backend for a digital wallet and
money transfer system — fully built, tested, and working. This README explains
**how to run it**, **what works**, and **how every security requirement from the
original specification was met**.

---

## 1. How To Run

```bash
# Create & activate a virtual environment (already set up in this project)
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run migrations (creates the SQLite database: db.sqlite3)
python3 manage.py migrate

# Create an admin user (for /admin/ and the /api/admin/* endpoints)
python3 manage.py createsuperuser

# Start the server
python3 manage.py runserver
```

Open **http://127.0.0.1:8000/**.

- `/register/` — create an account (you get a wallet automatically)
- `/login/` — log in
- `/` — dashboard: see balance, deposit, withdraw, transfer to another wallet by
  ID, and browse a filterable, paginated transaction history

> Tip: to test transfers between two users, use one normal browser window and
> one **incognito** window (two accounts). Do NOT run two Django servers on the
> same SQLite file — it works, but SQLite can report "database is locked"
> under concurrent writes.

---

## 2. What Is Working (verified)

| Feature | How it works | Verified |
|---------|--------------|----------|
| Register / Login | Token-based auth (`Authorization: Token <key>`) | ✔ live-tested |
| Deposit / Withdraw | Balance updates + transaction record, atomic | ✔ live-tested |
| Transfer A → B | Debit sender, credit receiver, one audit record | ✔ live-tested |
| Transaction history | Pagination + filters (type, status, date range, amount range, reference) | ✔ live-tested |
| Idempotency-Key | Repeated key returns the original transaction | ✔ live-tested |
| Freeze / unfreeze wallet | Admin endpoint flips wallet status | ✔ unit-tested |
| Admin balance adjustment | Auditable, never a direct balance edit | ✔ unit-tested |
| Auto wallet creation | Every user (even superusers) always has a wallet | ✔ live-tested |
| Test suite | 24 unit + integration tests, all passing | ✔ `python3 manage.py test wallets` |

---

## 3. How The Original Requirements Were Met

### 3.1 Architecture (strict, no skipped layers)

```
Client → API/Views (thin, no business logic)
       → Service Layer (all business rules)
       → Repository Layer (pure DB access)
       → Database
```

- **Views** (`wallets/views.py`, `accounts/views.py`, `admin_panel/views.py`)
  only parse the request, call a service, and serialize the result. There is
  **no** `if balance < amount` or any business rule inside any view.
- **Services** (`wallets/services/wallet_service.py`,
  `wallets/services/transfer_service.py`) hold every business rule and
  orchestrate validations → mutations → audit records.
- **Repositories** (`wallets/repositories/*.py`) are pure DB access — no
  business logic. They add no validation; they only query and mutate.
- **Validators** (`wallets/validators.py`) are the reusable rule checks
  (wallet active, positive amount, sufficient balance, daily/single limits).

### 3.2 Project structure (built in the specified order)

```
config/                     # settings, urls, wsgi, custom auth + exception handler
accounts/                   # custom User model, register/login, serializers
wallets/
  models.py                 # Wallet, Transaction, WalletConfiguration
  repositories/             # wallet_repository.py, transaction_repository.py
  exceptions.py             # BusinessRuleError hierarchy
  validators.py             # reusable business-rule checks
  services/                 # wallet_service.py (deposit/withdraw),
                            # transfer_service.py (atomic transfer)
  serializers.py, views.py, urls.py
admin_panel/                # users, wallets, freeze/unfreeze, transactions,
                            # auditable adjust-balance
templates/                  # dashboard, login, register pages
```

### 3.3 Unique transaction references

`TXN-YYYYMMDD-000001` (e.g. `TXN-20260812-000001`).

- A running daily counter is used, **but** the real guarantee is a DB-level
  `unique` constraint on `Transaction.reference`.
- If two concurrent requests ever generate the same reference, one insert
  fails the constraint and the repository retries with the next number —
  the DB, not the app-side counter, is the final authority.

### 3.4 Transaction status transitions (enforced)

Only these are allowed:

```
PENDING → COMPLETED
PENDING → FAILED
PENDING → CANCELLED
```

Everything else (e.g. `COMPLETED → PENDING`) raises
`InvalidStatusTransitionError`. Enforced in `Transaction.set_status()` and
covered by a dedicated test.

### 3.5 Transaction history endpoint

`GET /api/wallet/transactions/` supports:
- pagination (`page`, `page_size`)
- filter by `type`, `status`
- date range (`date_from`, `date_to`)
- amount range (`amount_min`, `amount_max`)
- search by `reference`

A user only ever sees transactions where they are the source **or** the
destination wallet. Admin can view all transactions.

### 3.6 Idempotency-Key support

Send `Idempotency-Key: <key>` on deposit/withdraw/transfer. If that key was
already processed, the API returns the **existing transaction** instead of
executing the operation again. Keys are unique at the DB level, and the check
is re-done inside the atomic block to survive concurrent retries.

### 3.7 Atomic transfers (with the required explanation)

The transfer service wraps debit + credit + transaction-create in a single
`transaction.atomic()` block with `select_for_update()` row locks on both
wallets. The full reasoning is documented as a comment in
`wallets/services/transfer_service.py` — in short:

> A transfer is three writes (debit A, credit B, insert audit record). Without
> atomicity, a crash between them leaves money lost (A debited, B not
> credited) or created out of thin air (B credited, A not debited), or a
> movement with no audit trail. The atomic block makes all three commit or all
> three roll back together, so the ledger is always consistent.

### 3.8 Balance can never go negative

Triple protection:
1. Service-level check before debiting (`validate_sufficient_balance`).
2. Explicit guard in `withdraw` / admin adjustment before the write.
3. **DB `CheckConstraint`** (`wallet_balance_non_negative`) — the database
   itself refuses a negative balance.

### 3.9 Admin panel (auditable adjustments)

- List users, list wallets, freeze/unfreeze a wallet, view all transactions.
- **Direct balance edits are impossible** — there is no "set balance" endpoint.
  The only path is `AdminWalletService.adjust_balance()`, which:
  - rejects zero deltas and negative-balance outcomes,
  - uses an atomic DB-side update,
  - **always creates a transaction record** (audit trail).

### 3.10 Frontend

A clean single-page dashboard with separate login and register pages:
- Register → auto-creates a wallet
- Login → dashboard
- Deposit / withdraw / transfer forms
- Filterable transaction history table with pagination
- Auto-redirect to `/login/` when not authenticated

---

## 4. Security Measures (matching the specification)

| Security requirement | Implementation |
|----------------------|----------------|
| Passwords never stored in plain text | Django `set_password()` stores a salted **hash** in `password_hash`; the hash is one-way and cannot be recovered |
| Authentication | Token-based auth (DRF `TokenAuthentication`); API endpoints require a valid token |
| Public endpoints are safe | Register/login are `authentication_classes = []` (no session/CSRF interference) |
| No CSRF friction on the token API | `CsrfExemptSessionAuthentication` — token-first API never depends on session cookies; Django `/admin/` keeps full CSRF protection |
| Money integrity | Atomic transactions, DB unique constraints, `CheckConstraint` on balance ≥ 0 and amount > 0 |
| Replay protection | `Idempotency-Key` with a DB-unique column |
| Auditability | Every balance movement creates a `Transaction` row; admin changes require a reason and are recorded |
| Isolation of users | History endpoint scopes to the requesting user; admin endpoints require `is_staff` |
| Concurrency | `select_for_update()` row locks serialize concurrent transfers on the same wallets |

---

## 5. API Reference

Authentication: `Authorization: Token <token>`

| Method | URL | Body / Notes |
|--------|-----|--------------|
| POST | `/api/auth/register/` | `{"name", "email", "password"}` → user + token |
| POST | `/api/auth/login/` | `{"email", "password"}` → user + token |
| GET | `/api/wallet/` | own wallet + balance |
| POST | `/api/wallet/deposit/` | `{"amount"}` |
| POST | `/api/wallet/withdraw/` | `{"amount"}` |
| POST | `/api/wallet/transfer/` | `{"destination_wallet_id", "amount"}` |
| GET | `/api/wallet/transactions/` | `page`, `page_size`, `type`, `status`, `date_from`, `date_to`, `amount_min`, `amount_max`, `reference` |

Admin only (`is_staff`):

| Method | URL | Notes |
|--------|-----|-------|
| GET | `/api/admin/users/` | list users |
| GET | `/api/admin/wallets/` | list wallets (`?status=FROZEN`) |
| POST | `/api/admin/wallets/status/` | `{"wallet_id", "action": "freeze"\|"unfreeze"}` |
| GET | `/api/admin/transactions/` | all transactions |
| POST | `/api/admin/wallets/adjust-balance/` | `{"wallet_id", "delta", "reason"}` — auditable |

---

## 6. Tests

```bash
python3 manage.py test wallets
```

**24 tests, all passing**, including:
- Unit (service-level): insufficient balance, frozen wallet, closed wallet,
  self-transfer, non-positive amount, duplicate idempotency key,
  idempotency-key conflict, daily transfer limit, single transfer limit,
  nonexistent wallet, **atomic rollback when credit fails**,
  **status-transition enforcement**.
- Integration (API-level): deposit, withdraw, transfer, insufficient-balance
  rejection, self-transfer rejection, frozen-recipient rejection,
  unauthenticated rejection, pagination + filtering, idempotency header.
