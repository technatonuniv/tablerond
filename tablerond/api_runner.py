"""API turn accounting. Do not hold chat or settings locks while waiting for a provider."""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from . import api_client, providers
from .catalog import ENDPOINTS
from .config import CFG
from .i18n import tr
from .registry import base_of

if TYPE_CHECKING:
    from .chat import Chat


def ask_api(chat: Chat, prompt: str, who: str, *, test=False) -> str:
    ident = base_of(who)
    p = providers.profile(ident)
    if not p or CFG.get("demo") or not providers.ready(p):
        raise ValueError(tr(chat.lang, "apiLocked"))
    maximum = min(512, p["max_output"]) if test else p["max_output"]
    # No provider tokenizer is bundled. Reserve one token per UTF-8 byte plus message framing.
    inputs = len(prompt.encode("utf-8")) + 256
    reserved = providers.cost(p, inputs, maximum)
    access = chat.extras.get(who, {}).get("access")
    with chat.lock:
        budget = chat.state["budget"].get("usd", 0)
        if budget and not reserved and not ENDPOINTS[p["provider"]].local:
            raise ValueError(tr(chat.lang, "apiPrices"))
        available = Decimal(str(budget)) - Decimal(str(chat.state["spent"].get("usd", 0)))
        if budget and chat.api_reserved + reserved > int(available * providers.UNIT):
            raise ValueError(tr(chat.lang, "apiBudget"))
        if chat.stopped:
            raise ValueError(tr(chat.lang, "stopped"))
        try:
            date, key = providers.reserve(p, reserved, project=chat.project, access=access)
        except (ValueError, OSError, RecursionError) as error:
            code = str(error) if str(error) in ("apiLocked", "apiLimit", "apiChanged") else "apiLedger"
            raise ValueError(tr(chat.lang, code)) from None
        chat.api_reserved += reserved
    actual, tokens = reserved, inputs + maximum

    def cancelled():
        return (chat.stopped or not providers.authorized(p, key)
                or (access is not None and providers.rule(chat.project, ident) != access))

    def before_send():
        try:
            return not cancelled() and providers.confirm_dispatch(p, chat.project, access)
        except (ValueError, OSError, RecursionError):
            return False

    try:
        try:
            result = api_client.request(p, key, prompt, maximum, cancelled, before_send)
        except api_client.RequestError as error:
            if error.unbilled:
                actual, tokens = 0, 0
            raise RuntimeError(tr(chat.lang, error.code, status=error.status)) from None
        counts = result.counts or (inputs, maximum)
        tokens = sum(counts)
        actual = providers.cost(p, *counts)
        chat.set_usage(who, {"model": p["model"], "used": tokens, "estimated": result.counts is None,
                             "cost": actual / providers.UNIT if reserved else None})
        return result.text + ("\n\n" + tr(chat.lang, "apiTruncated") if result.truncated else "")
    finally:
        with chat.lock:
            chat.api_reserved -= reserved
            chat.add_spend(who, tokens, actual / providers.UNIT)
            if chat.stopped and not test:
                # The stopped chat exits without apply(), which normally persists the debit.
                chat.save()
        try:
            providers.settle(ident, date, reserved, actual)
        except (ValueError, OSError, RecursionError):
            raise RuntimeError(tr(chat.lang, "apiLedger")) from None
