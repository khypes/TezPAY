from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import Message

from bot.filters.admin import IsAdmin
from bot.handlers.admin.broadcast import router as broadcast_router
from bot.handlers.admin.orders import router as admin_orders_router
from bot.handlers.balance import show_balance_menu
from bot.handlers.referral import show_referral, withdraw_referral_bonus
from bot.middlewares.i18n import I18nMiddleware
from core.emoji import remove_emoji, reply_btn, set_emoji


@pytest.mark.asyncio
async def test_withdraw_referral_bonus_credits_old_balance(monkeypatch):
    """Referral yechib olishda PostgreSQL RETURNING 0 xatosi takrorlanmasligini tekshirish."""
    credited = {}

    async def fake_credit(session, user_id, amount, type_, ref_type=None, ref_id=None):
        credited["user_id"] = user_id
        credited["amount"] = amount

    async def fake_show_referral(target, session, db_user):
        return None

    monkeypatch.setattr("bot.handlers.referral.credit", fake_credit)
    monkeypatch.setattr("bot.handlers.referral.show_referral", fake_show_referral)

    session = AsyncMock()
    setting_res = MagicMock()
    setting_res.scalar_one_or_none.return_value = SimpleNamespace(value="10000")
    lock_res = MagicMock()
    lock_res.fetchone.return_value = (Decimal("25000"),)
    session.execute = AsyncMock(side_effect=[setting_res, lock_res, MagicMock()])

    callback = AsyncMock()
    db_user = SimpleNamespace(id=7, ref_balance=Decimal("25000"))

    await withdraw_referral_bonus(callback, session, db_user)

    assert credited["user_id"] == 7
    assert credited["amount"] == Decimal("25000")
    session.commit.assert_awaited_once()
    callback.answer.assert_awaited_once()


def test_broadcast_handler_matches_custom_emoji_button_text():
    """Premium emoji ID ulangan Xabar yuborish reply tugmasi handler bilan mos kelishi."""
    set_emoji("broadcast", "5900108844960322391")
    try:
        btn = reply_btn("broadcast", "Xabar yuborish")
        assert btn.text == "Xabar yuborish"

        handler_obj = next(
            h for h in broadcast_router.message.handlers
            if h.callback.__name__ == "start_broadcast"
        )
        msg = MagicMock(spec=Message)
        msg.text = btn.text
        assert any(f.callback(msg) for f in handler_obj.filters)
    finally:
        remove_emoji("broadcast")


def test_admin_orders_router_has_message_admin_filter():
    """Admin buyurtmalar routerida message uchun ham IsAdmin filtri bo'lishi shart."""
    assert any(isinstance(f.callback, IsAdmin) for f in admin_orders_router.message._handler.filters)


@pytest.mark.asyncio
async def test_unregistered_user_guards_balance_and_referral():
    """Ro'yxatdan o'tmagan foydalanuvchi uchun db_user=None holatida xato chiqmasligi."""
    cb = AsyncMock()
    cb.__class__ = type(cb)
    # CallbackQuery emasligi uchun oddiy Message kabi test qilamiz
    msg = AsyncMock()
    await show_balance_menu(msg, None)
    msg.answer.assert_awaited_once()

    msg2 = AsyncMock()
    await show_referral(msg2, AsyncMock(), None)
    msg2.answer.assert_awaited_once()


@pytest.mark.asyncio
async def test_i18n_middleware_blocks_blocked_user():
    """is_blocked=True bo'lgan foydalanuvchi handler'ga o'tkazilmasligi."""
    mw = I18nMiddleware()
    blocked_user = SimpleNamespace(language="uz", is_blocked=True)

    session = AsyncMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = blocked_user
    session.execute = AsyncMock(return_value=res)

    event = MagicMock()
    event.callback_query = None
    event.message = AsyncMock()

    handler = AsyncMock()
    await mw(handler, event, {"session": session, "event_from_user": SimpleNamespace(id=111222333)})

    handler.assert_not_awaited()
    event.message.answer.assert_awaited_once()
