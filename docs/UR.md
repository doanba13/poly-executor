🧠 UNIFIED REQUIREMENT (UR)

Polymarket Trade Executor Service

1. Goal

Build a secure, minimal, fast Python service that:

Executes Polymarket trades on Polygon

Is callable from Go services

Persists all trade intent & execution to PostgreSQL

Supports paper trade mode

Enforces strict BUY / SELL semantics

Never produces noisy or ambiguous on-chain behavior

2. Tech Stack

Language: Python (>= 3.10)

Framework: FastAPI

DB: PostgreSQL

Client: py_clob_client

Chain: Polygon (chain_id = 137)

3. Security (Hard Rules)

All secrets via ENV

PRIVATE_KEY

POLYMARKET_API_KEY

POLYMARKET_API_SECRET

POLYMARKET_API_PASSPHRASE

DATABASE_URL

PAPER_TRADE=true|false

No secrets

Hardcoded

Logged

Returned in API responses

Single-wallet model

One wallet only

Wallet address derived from PRIVATE_KEY

No multi-user logic

4. API Contract
   Endpoint
   POST /place_trade

Request Body
{
"title": "Hawks vs Raptors O/U 236.5",
"token_id": "0xTOKEN_ID",
"action": "BUY" | "SELL",
"token_side": "YES" | "NO",
"price": 0.52
}

5. Core Trading Rules (CRITICAL)
   BUY Logic

Query DB:

Sum total BUY value for token_id

If total_spent < 10 USDC:

Place BUY market order for $1

Else:

Do nothing

Record trade with status:

SKIPPED_LIMIT_REACHED

SELL Logic (Authoritative)

SELL = liquidate entire position if exists, otherwise no-op

Steps:

Query DB for token_id

Compute:

net_shares = total_bought_shares - total_sold_shares

If net_shares > 0:

Place market SELL for ALL net_shares

If net_shares == 0:

Do nothing

Record trade with status:

SKIPPED_NO_POSITION

❌ Do NOT:

Blindly submit SELL

Rely on Polymarket client errors for control flow

Sell partial shares

6. Paper Trade Mode

If PAPER_TRADE=true:

❌ No Polymarket API calls

✅ Still:

Apply all BUY/SELL rules

Save trade to DB

Mark trade as:

SIMULATED

7. Polymarket Client Usage
   Initialization
   client = ClobClient(
   host="https://clob.polymarket.com",
   chain_id=137,
   key=PRIVATE_KEY
   )

creds = await client.createOrDeriveApiKey()

Order Type

Use market orders

BUY → amount = USD

SELL → amount = shares

8. Database Requirements
   trades table (minimum)

Fields:

id

title

token_id

action (BUY/SELL)

token_side (YES/NO)

price

size

status (PLACED | SIMULATED | SKIPPED\_\* | FAILED)

tx_hash (nullable)

created_at

DB is the source of truth for:

Position size

Risk limits

SELL eligibility

9. Error Handling

All failures must:

Be caught

Persisted to DB with FAILED

Include error reason

API must never crash

Response must always be JSON

10. Response Contract
    {
    "status": "PLACED | SIMULATED | SKIPPED\_\* | FAILED",
    "action": "BUY | SELL",
    "token_id": "0x...",
    "details": "human readable message"
    }

11. Design Principles (Non-Negotiable)

Deterministic

Idempotent

No hidden side effects

DB-first logic

Wallet ≠ Strategy (DB decides)
