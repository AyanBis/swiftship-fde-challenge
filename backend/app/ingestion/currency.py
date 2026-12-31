"""Deterministic Decimal currency parsing and FX normalization to USD."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.policy import FxRate

FX_EFFECTIVE_DATE = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
FX_SOURCE_LABEL = "ILLUSTRATIVE_FIXED_FX_2026"

# Illustrative fixed FX rates for deterministic local/synthetic conversion.
ILLUSTRATIVE_FX_RATES: dict[str, Decimal] = {
    "USD": Decimal("1.000000"),
    "EUR": Decimal("1.085000"),
    "GBP": Decimal("1.270000"),
    "CAD": Decimal("0.735000"),
    "INR": Decimal("0.012000"),
}

SYMBOL_TO_CURRENCY: dict[str, str] = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
}


class CurrencyNormalizationError(ValueError):
    """Raised when amount or currency code cannot be safely normalized."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class NormalizedMoney:
    original_currency: str
    original_amount: Decimal
    usd_amount: Decimal
    fx_rate_used: Decimal
    fx_effective_date: datetime
    fx_source: str


def ensure_illustrative_fx_rates(session: Session) -> int:
    """Seed illustrative FX rates idempotently into fx_rates."""
    inserted = 0
    for base_ccy, rate in ILLUSTRATIVE_FX_RATES.items():
        existing = session.scalar(
            select(FxRate).where(
                FxRate.base_currency == base_ccy,
                FxRate.quote_currency == "USD",
                FxRate.effective_date == FX_EFFECTIVE_DATE,
            )
        )
        if existing is None:
            session.add(
                FxRate(
                    base_currency=base_ccy,
                    quote_currency="USD",
                    rate_to_usd=rate,
                    effective_date=FX_EFFECTIVE_DATE,
                    source=FX_SOURCE_LABEL,
                    is_illustrative_demo=True,
                )
            )
            inserted += 1
    session.flush()
    return inserted


def parse_money_amount(
    raw_value: Any,
    raw_currency: Any = None,
    *,
    non_negative: bool = True,
) -> tuple[Decimal, str]:
    """Parse monetary value + optional currency symbol/prefix into (Decimal, ISO_CURRENCY)."""
    if raw_value is None or str(raw_value).strip() == "":
        raise CurrencyNormalizationError("INVALID_AMOUNT", "Missing monetary amount.")

    text_val = str(raw_value).strip()
    inferred_ccy: str | None = None

    for symbol, ccy in SYMBOL_TO_CURRENCY.items():
        if text_val.startswith(symbol):
            inferred_ccy = ccy
            text_val = text_val[len(symbol) :].strip()
            break

    if inferred_ccy is None:
        parts = text_val.split(None, 1)
        if len(parts) == 2 and parts[0].isalpha() and len(parts[0]) == 3:
            inferred_ccy = parts[0].upper()
            text_val = parts[1].strip()

    text_val = text_val.replace(",", "")
    try:
        dec = Decimal(text_val)
    except (InvalidOperation, ValueError) as exc:
        raise CurrencyNormalizationError(
            "INVALID_AMOUNT", f"Invalid monetary amount: {raw_value!r}"
        ) from exc

    if not dec.is_finite():
        raise CurrencyNormalizationError(
            "INVALID_AMOUNT", f"Non-finite monetary amount: {raw_value!r}"
        )
    if non_negative and dec < Decimal("0"):
        raise CurrencyNormalizationError(
            "INVALID_AMOUNT", f"Monetary amount cannot be negative: {dec}"
        )

    explicit_ccy: str | None = None
    if raw_currency is not None and str(raw_currency).strip() != "":
        explicit_ccy = str(raw_currency).strip().upper()
        if len(explicit_ccy) != 3 or not explicit_ccy.isalpha():
            raise CurrencyNormalizationError(
                "UNSUPPORTED_CURRENCY", f"Invalid currency code: {raw_currency!r}"
            )

    if explicit_ccy and inferred_ccy and explicit_ccy != inferred_ccy:
        raise CurrencyNormalizationError(
            "CURRENCY_MISMATCH",
            f"Currency symbol/prefix '{inferred_ccy}' conflicts with currency field '{explicit_ccy}'.",
        )

    final_ccy = explicit_ccy or inferred_ccy or "USD"
    return dec.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP), final_ccy


def load_fx_rate_cache(session: Session) -> dict[str, FxRate]:
    """Load the latest USD FX rate per base currency in a single query."""
    rows = session.scalars(
        select(FxRate)
        .where(FxRate.quote_currency == "USD")
        .order_by(FxRate.base_currency.asc(), FxRate.effective_date.desc())
    ).all()
    cache: dict[str, FxRate] = {}
    for row in rows:
        cache.setdefault(row.base_currency, row)
    return cache


def normalize_to_usd(
    session: Session,
    *,
    raw_value: Any,
    raw_currency: Any = None,
    non_negative: bool = True,
    fx_cache: dict[str, FxRate] | None = None,
) -> NormalizedMoney:
    """Parse and convert a monetary amount to USD using persisted or illustrative FX rates."""
    amount, currency = parse_money_amount(
        raw_value, raw_currency, non_negative=non_negative
    )

    if fx_cache is not None:
        fx_row = fx_cache.get(currency)
    else:
        fx_row = session.scalar(
            select(FxRate)
            .where(FxRate.base_currency == currency, FxRate.quote_currency == "USD")
            .order_by(FxRate.effective_date.desc())
        )
    if fx_row is not None:
        rate = fx_row.rate_to_usd
        eff_date = fx_row.effective_date
        source = fx_row.source
    elif currency in ILLUSTRATIVE_FX_RATES:
        rate = ILLUSTRATIVE_FX_RATES[currency]
        eff_date = FX_EFFECTIVE_DATE
        source = FX_SOURCE_LABEL
    else:
        raise CurrencyNormalizationError(
            "UNSUPPORTED_CURRENCY",
            f"Unsupported currency '{currency}'. No FX rate configured for {currency}/USD.",
        )

    usd_amount = (amount * rate).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return NormalizedMoney(
        original_currency=currency,
        original_amount=amount,
        usd_amount=usd_amount,
        fx_rate_used=rate,
        fx_effective_date=eff_date,
        fx_source=source,
    )
