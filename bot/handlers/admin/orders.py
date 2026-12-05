import html
from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db.models.order import Order, OrderStatus
from db.models.account import Account, AccountStatus
from bot.filters.admin import IsAdmin
from core.config import config
from core.emoji import btn_args
from core.utils import format_money

router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


@router.message(F.text.endswith("Buyurtmalar"))
async def list_pending_orders(message: Message, state: FSMContext, session: AsyncSession):
    await state.clear()

    # 1. Avval tekshirilayotgan (PAYMENT_REVIEW) eski turdagi buyurtmalarni tekshiramiz
    result = await session.execute(
        select(Order)
        .options(selectinload(Order.payment), selectinload(Order.user), selectinload(Order.account))
        .where(Order.status == OrderStatus.PAYMENT_REVIEW)
        .order_by(Order.created_at.asc())
        .limit(1)
    )
    pending_order = result.scalar_one_or_none()

    if pending_order:
        user = pending_order.user
        buyer_name = html.escape(user.first_name or "—") if user else "—"
        buyer_uname = f"@{html.escape(user.username)}" if (user and user.username) else (f"ID: {user.telegram_id}" if user else "—")
        method = html.escape(pending_order.payment.method) if pending_order.payment else "—"
        acc_id = pending_order.account_id or pending_order.product_id or "—"

        text = f"🛍 <b>Buyurtma:</b> <code>{pending_order.order_number}</code>\n"
        text += f"👤 <b>Xaridor:</b> {buyer_name} ({buyer_uname})\n"
        text += f"🎮 <b>Akkaunt/Mahsulot ID:</b> {acc_id}\n"
        text += f"💰 <b>Summa:</b> {format_money(pending_order.price)}\n"
        text += f"💳 <b>Usul:</b> {method}\n\n"
        text += "To'lovni tasdiqlang yoki rad eting:"

        from aiogram.utils.keyboard import InlineKeyboardBuilder
        builder = InlineKeyboardBuilder()
        builder.button(**btn_args("confirm", "Tasdiqlash"), callback_data=f"adm_approve_{pending_order.id}")
        builder.button(**btn_args("cancel", "Rad etish"), callback_data=f"adm_reject_{pending_order.id}")
        builder.adjust(2)

        if pending_order.payment and pending_order.payment.receipt_file_id:
            try:
                await message.answer_photo(
                    photo=pending_order.payment.receipt_file_id,
                    caption=text,
                    reply_markup=builder.as_markup()
                )
                return
            except Exception:
                pass
        await message.answer(text, reply_markup=builder.as_markup())
        return

    # 2. Do'konning oxirgi 15 ta buyurtmasini ko'rsatamiz
    recent_res = await session.execute(
        select(Order)
        .options(selectinload(Order.user), selectinload(Order.product))
        .order_by(Order.created_at.desc())
        .limit(15)
    )
    recent_orders = recent_res.scalars().all()

    if not recent_orders:
        await message.answer("🛒 Hozircha buyurtmalar yo'q.")
        return

    status_icons = {
        OrderStatus.COMPLETED: "✅",
        OrderStatus.APPROVED: "✔️",
        OrderStatus.PENDING_PAYMENT: "⏳",
        OrderStatus.PAYMENT_REVIEW: "🔍",
        OrderStatus.REJECTED: "❌",
        OrderStatus.CANCELLED: "🚫",
        OrderStatus.DELIVERY_FAILED: "⚠️",
    }

    lines = ["🛒 <b>Oxirgi 15 ta buyurtma:</b>\n"]
    for idx, o in enumerate(recent_orders, 1):
        icon = status_icons.get(o.status, "•")
        prod_name = html.escape(o.product.name) if o.product else "Mahsulot"
        if o.user:
            buyer = f"@{html.escape(o.user.username)}" if o.user.username else html.escape(o.user.first_name or str(o.user.telegram_id))
        else:
            buyer = "—"
        date_str = o.created_at.strftime("%d.%m %H:%M") if o.created_at else "—"
        lines.append(
            f"{idx}. {icon} <code>#{o.order_number}</code> | <b>{prod_name}</b>\n"
            f"   👤 {buyer} | 💰 {format_money(o.price)} | ⏰ {date_str}"
        )

    await message.answer("\n".join(lines))


@router.callback_query(F.data.startswith("adm_approve_"))
async def approve_order(callback: CallbackQuery, session: AsyncSession, bot: Bot):
    order_id = int(callback.data.split("_")[2])

    result = await session.execute(
        select(Order)
        .options(selectinload(Order.account), selectinload(Order.user))
        .where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()

    if not order or order.status != OrderStatus.PAYMENT_REVIEW:
        await callback.answer("Buyurtma topilmadi yoki allaqachon ko'rib chiqilgan.", show_alert=True)
        return

    order.status = OrderStatus.APPROVED
    if order.account:
        order.account.status = AccountStatus.SOLD
    await session.commit()

    if order.user:
        user_msg = (
            f"🎉 <b>To'lovingiz tasdiqlandi!</b>\n\n"
            f"🧾 <b>Buyurtma:</b> {order.order_number}\n\n"
            f"⏳ Admin tez orada sizga akkaunt login va parolini shaxsiy xabarda yuboradi."
        )
        try:
            await bot.send_message(order.user.telegram_id, user_msg)
        except Exception:
            pass

    if order.account and config.ORDERS_CHANNEL_ID:
        channel_msg = (
            f"🛒 <b>YANGI XARID AMALGA OSHIRILDI</b>\n\n"
            f"🧾 <b>Buyurtma:</b> {order.order_number}\n"
            f"🎮 <b>Akkaunt:</b> #{order.account.id}\n"
            f"💰 <b>Narxi:</b> {order.price:,.0f} {order.account.currency}\n"
            f"✅ <b>Holati:</b> Sotildi"
        )
        try:
            await bot.send_message(config.ORDERS_CHANNEL_ID, channel_msg)
        except Exception:
            pass

    order.status = OrderStatus.COMPLETED
    await session.commit()

    buyer_info = (
        f"@{html.escape(order.user.username)}"
        if (order.user and order.user.username)
        else (f"ID: {order.user.telegram_id}" if order.user else "—")
    )
    admin_success_msg = (
        f"✅ Buyurtma {order.order_number} TASDIQLANDI.\n\n"
        f"👤 Xaridor: {buyer_info}\n"
        f"❗️ <b>Iltimos, xaridorning shaxsiy xabariga o'tib akkaunt login va parolini yuboring.</b>"
    )

    try:
        await callback.message.edit_caption(caption=admin_success_msg)
    except Exception:
        try:
            await callback.message.edit_text(text=admin_success_msg)
        except Exception:
            await callback.message.answer(admin_success_msg)
    await callback.answer("✅ Tasdiqlandi!")


@router.callback_query(F.data.startswith("adm_reject_"))
async def reject_order(callback: CallbackQuery, session: AsyncSession, bot: Bot):
    order_id = int(callback.data.split("_")[2])

    result = await session.execute(
        select(Order)
        .options(selectinload(Order.account), selectinload(Order.user))
        .where(Order.id == order_id)
    )
    order = result.scalar_one_or_none()

    if not order or order.status != OrderStatus.PAYMENT_REVIEW:
        await callback.answer("Buyurtma topilmadi yoki allaqachon ko'rib chiqilgan.", show_alert=True)
        return

    order.status = OrderStatus.REJECTED
    if order.account and order.account.status == AccountStatus.RESERVED:
        order.account.status = AccountStatus.PUBLISHED
    await session.commit()

    if order.user:
        try:
            await bot.send_message(
                order.user.telegram_id,
                f"❌ <b>Buyurtmangiz (#{order.order_number}) rad etildi.</b>\n\n"
                f"Savol bo'lsa qo'llab-quvvatlash bilan bog'laning."
            )
        except Exception:
            pass

    admin_reject_msg = f"❌ Buyurtma <code>{order.order_number}</code> RAD ETILDI."
    try:
        await callback.message.edit_caption(caption=admin_reject_msg)
    except Exception:
        try:
            await callback.message.edit_text(text=admin_reject_msg)
        except Exception:
            await callback.message.answer(admin_reject_msg)
    await callback.answer("❌ Rad etildi!")
