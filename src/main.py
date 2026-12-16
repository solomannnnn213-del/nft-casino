import asyncio, secrets, hashlib, os
from datetime import datetime
from aiohttp import web, ClientSession

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    BotCommand, LabeledPrice, PreCheckoutQuery
)
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from sqlalchemy import BigInteger, String, Integer, DateTime, ForeignKey, Boolean, Numeric, select, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

BOT_TOKEN = "9252741657:AAE3g7Jijq6DDXzEvcxuESq4He1oEgYhvgY"
ADMIN_IDS = [7680859962]
LOG_CHAT_ID = -5545771474
SUPPORT_USERNAME = "soloman_seller"
MERCHANT_WALLET = "UQAafs2mOEwEejMtB7wJt95ic3OGazWkYM8JIhWoLFJ6xXXx"
TONCENTER_API_KEY = "c5553dda75155499656c82ef3a1e8c01739cb91f6a4c54247d731ebf89c3f047"
DB_URL = os.environ.get("DB_URL", "sqlite+aiosqlite:///nft_bot.db")

PROMO_CODE = "pepe2027"
PROMO_BONUS_STARS = 10

bot_instance: Bot | None = None

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    balance_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)
    balance_stars: Mapped[int] = mapped_column(Integer, default=0)
    cases_opened: Mapped[int] = mapped_column(Integer, default=0)
    nfts_received: Mapped[int] = mapped_column(Integer, default=0)
    spent_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)
    won_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)
    promo_used: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Admin(Base):
    __tablename__ = "admins"
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)

class GiveState(StatesGroup):
    wait_user = State()
    wait_amount = State()

class DepositState(StatesGroup):
    wait_amount = State()

class StarsDepositState(StatesGroup):
    wait_amount = State()

engine = create_async_engine(DB_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

async def log_event(text: str):
    if bot_instance and LOG_CHAT_ID:
        try:
            await bot_instance.send_message(LOG_CHAT_ID, text, parse_mode="HTML")
        except Exception as e:
            print("LOG ERROR:", e)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Профиль", callback_data="menu:profile")],
        [InlineKeyboardButton(text="💳 Оплата", callback_data="menu:pay")],
        [InlineKeyboardButton(text="🆘 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}")],
    ])

def pay_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💎 TON", callback_data="menu:deposit")],
        [InlineKeyboardButton(text="⭐ Stars", callback_data="menu:deposit_stars")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main")],
    ])

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main")]])

def admin_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="adm:users")],
        [InlineKeyboardButton(text="👑 Админы", callback_data="adm:admins")],
        [InlineKeyboardButton(text="💰 Выдать баланс", callback_data="adm:give")],
        [InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main")],
    ])

router = Router()

async def is_admin(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    async with async_session() as s:
        return bool(await s.get(Admin, user_id))

@router.message(CommandStart())
async def cmd_start(m: Message):
    async with async_session() as s:
        u = await s.get(User, m.from_user.id)
        if not u:
            s.add(User(id=m.from_user.id, username=m.from_user.username))
            await s.commit()
            await log_event(f"🆕 <b>Новый пользователь</b>\n<code>{m.from_user.id}</code> @{m.from_user.username or '—'}")
        elif u.is_banned:
            await m.answer("🚫 Вы забанены."); return

    try:
        await m.answer_photo(
            photo="https://i.imgur.com/8Q9Z9Q8.png",
            caption=(
                "🐸 <b>Добро пожаловать!</b>\n\n"
                "Рад видеть тебя здесь. Пополняй баланс и забирай свои NFT 🚀\n\n"
                f"🎁 <b>Промокод:</b> <code>{PROMO_CODE}</code>\n"
                f"Введи <code>/promo {PROMO_CODE}</code> и получи <b>+{PROMO_BONUS_STARS} Stars</b>!\n\n"
                "Выбери раздел:"
            ),
            reply_markup=main_menu(),
            parse_mode="HTML"
        )
    except Exception:
        await m.answer(
            "🐸 <b>Добро пожаловать!</b>\n\n"
            f"🎁 Промокод: <code>{PROMO_CODE}</code>\n\nВыбери раздел:",
            reply_markup=main_menu(),
            parse_mode="HTML"
        )

@router.message(Command("promo"))
async def cmd_promo(m: Message):
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2:
        await m.answer(f"Введи: <code>/promo {PROMO_CODE}</code>", parse_mode="HTML"); return
    code = parts[1].strip().lower()
    if code != PROMO_CODE:
        await m.answer("❌ Неверный промокод"); return
    async with async_session() as s:
        u = await s.get(User, m.from_user.id)
        if not u:
            await m.answer("Сначала напиши /start"); return
        if u.promo_used:
            await m.answer("⚠️ Ты уже активировал этот промокод"); return
        u.promo_used = True
        u.balance_stars += PROMO_BONUS_STARS
        await s.commit()
    await log_event(f"🎁 <b>Промокод</b> активирован\nЮзер: <code>{m.from_user.id}</code> @{m.from_user.username or '—'}\n+{PROMO_BONUS_STARS} Stars")
    await m.answer(f"✅ Промокод активирован! Зачислено <b>+{PROMO_BONUS_STARS} Stars</b>", parse_mode="HTML")

@router.message(Command("admin"))
async def cmd_admin(m: Message):
    if not await is_admin(m.from_user.id):
        await m.answer("⛔ Нет доступа"); return
    await m.answer("🛠 <b>Админ-панель</b>", reply_markup=admin_menu(), parse_mode="HTML")

@router.callback_query(F.data == "adm:stats")
async def adm_stats(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    async with async_session() as s:
        users = await s.scalar(select(func.count(User.id)))
        total_bal = await s.scalar(select(func.coalesce(func.sum(User.balance_ton), 0)))
    await cb.message.edit_text(
        f"📊 <b>Статистика</b>\n\n👥 Пользователей: <b>{users}</b>\n💼 Баланс всех: <b>{float(total_bal):.2f} TON</b>",
        reply_markup=admin_menu(), parse_mode="HTML"
    ); await cb.answer()

@router.callback_query(F.data == "adm:users")
async def adm_users(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    async with async_session() as s:
        users = (await s.execute(select(User).order_by(User.created_at.desc()).limit(10))).scalars().all()
    rows = []
    for u in users:
        name = f"@{u.username}" if u.username else str(u.id)
        rows.append([InlineKeyboardButton(text=f"{name} | {float(u.balance_ton):.1f} TON", callback_data=f"adm:user:{u.id}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:back")])
    await cb.message.edit_text("👥 <b>Пользователи:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows), parse_mode="HTML"); await cb.answer()

@router.callback_query(F.data.startswith("adm:user:"))
async def adm_user(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    uid = int(cb.data.split(":")[2])
    async with async_session() as s:
        u = await s.get(User, uid)
    if not u: await cb.answer("Не найден"); return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 Выдать баланс", callback_data=f"adm:giveuser:{uid}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:users")],
    ])
    await cb.message.edit_text(
        f"👤 <b>{u.username or u.id}</b>\nID: <code>{u.id}</code>\nTON: <b>{u.balance_ton}</b>\nStars: <b>{u.balance_stars}</b>",
        reply_markup=kb, parse_mode="HTML"
    ); await cb.answer()

@router.callback_query(F.data.startswith("adm:giveuser:"))
async def adm_giveuser_start(cb: CallbackQuery, state: FSMContext):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    uid = int(cb.data.split(":")[2])
    await state.update_data(give_uid=uid)
    await state.set_state(GiveState.wait_amount)
    await cb.message.edit_text("💰 Введи сумму TON:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Отмена", callback_data="adm:cancel")]]))
    await cb.answer()

@router.callback_query(F.data == "adm:give")
async def adm_give(cb: CallbackQuery, state: FSMContext):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    await state.clear()
    await state.set_state(GiveState.wait_user)
    await cb.message.edit_text("💰 Введи <b>@username</b> или <b>ID</b>:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Отмена", callback_data="adm:cancel")]]), parse_mode="HTML")
    await cb.answer()

@router.message(GiveState.wait_user)
async def give_wait_user(m: Message, state: FSMContext):
    if not await is_admin(m.from_user.id): return
    target = m.text.strip()
    async with async_session() as s:
        if target.startswith("@"):
            u = (await s.execute(select(User).where(User.username == target[1:]))).scalar_one_or_none()
        else:
            try: u = await s.get(User, int(target))
            except: u = None
    if not u:
        await m.answer("❌ Не найден. Попробуй ещё раз:"); return
    await state.update_data(give_uid=u.id)
    await state.set_state(GiveState.wait_amount)
    await m.answer(f"Найден: <code>{u.id}</code> @{u.username or '—'}\nВведи сумму TON:", parse_mode="HTML")

@router.message(GiveState.wait_amount)
async def give_wait_amount(m: Message, state: FSMContext):
    if not await is_admin(m.from_user.id): return
    try: amount = float(m.text.strip().replace(",", "."))
    except: await m.answer("❌ Введи число"); return
    data = await state.get_data()
    uid = data.get("give_uid")
    async with async_session() as s:
        u = await s.get(User, uid)
        if not u: await m.answer("Не найден"); await state.clear(); return
        u.balance_ton += amount
        await s.commit()
    await state.clear()
    await m.answer(f"✅ Выдано <b>{amount} TON</b> пользователю <code>{uid}</code>", parse_mode="HTML")
    await log_event(f"💰 Выдача: <code>{uid}</code> +{amount} TON")

@router.callback_query(F.data == "adm:cancel")
async def adm_cancel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu(), parse_mode="HTML")
    await cb.answer()

@router.callback_query(F.data == "adm:admins")
async def adm_admins(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    async with async_session() as s:
        admins = (await s.execute(select(Admin))).scalars().all()
    txt = "👑 <b>Админы:</b>\n\n" + ("\n".join(f"<code>{a.user_id}</code> @{a.username or '—'}" for a in admins) or "Пока никого")
    await cb.message.edit_text(txt, reply_markup=admin_menu(), parse_mode="HTML"); await cb.answer()

@router.callback_query(F.data == "adm:back")
async def adm_back(cb: CallbackQuery):
    await cb.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu(), parse_mode="HTML"); await cb.answer()

@router.callback_query(F.data == "menu:main")
async def menu_main(cb: CallbackQuery):
    await cb.message.edit_text("Главное меню:", reply_markup=main_menu()); await cb.answer()

@router.callback_query(F.data == "menu:pay")
async def menu_pay(cb: CallbackQuery):
    await cb.message.edit_text("💳 <b>Оплата</b>\n\nВыбери способ:", reply_markup=pay_menu(), parse_mode="HTML"); await cb.answer()

@router.callback_query(F.data == "menu:profile")
async def menu_profile(cb: CallbackQuery):
    async with async_session() as s:
        u = await s.get(User, cb.from_user.id)
    if not u or u.is_banned: await cb.answer("🚫 Нет доступа"); return
    await cb.message.edit_text(
        f"👤 <b>Профиль</b>\n\nID: <code>{u.id}</code>\nTON: <b>{u.balance_ton}</b>\nStars: <b>{u.balance_stars}</b>\nКейсов: <b>{u.cases_opened}</b>\nNFT: <b>{u.nfts_received}</b>",
        reply_markup=back_kb(), parse_mode="HTML"
    ); await cb.answer()

@router.callback_query(F.data == "menu:deposit")
async def menu_deposit(cb: CallbackQuery, state: FSMContext):
    await state.set_state(DepositState.wait_amount)
    await cb.message.edit_text("💎 <b>Пополнение TON</b>\n\nВведи сумму (например: <code>5</code>):", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Отмена", callback_data="menu:pay")]]), parse_mode="HTML")
    await cb.answer()

@router.message(DepositState.wait_amount)
async def deposit_amount(m: Message, state: FSMContext):
    try:
        amount = float(m.text.strip().replace(",", "."))
        assert amount > 0
    except:
        await m.answer("❌ Введи положительное число"); return
    await state.clear()
    nano = int(amount * 1_000_000_000)
    comment = f"deposit_{m.from_user.id}"
    link = f"https://app.tonkeeper.com/transfer/{MERCHANT_WALLET}?amount={nano}&text={comment}"
    await m.answer(
        f"💎 <b>Пополнение на {amount} TON</b>\nКомментарий: <code>{comment}</code>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"💎 Оплатить {amount} TON", url=link)],
            [InlineKeyboardButton(text="✅ Я оплатил", callback_data=f"menu:check_deposit:{amount}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:pay")],
        ]), parse_mode="HTML"
    )

@router.callback_query(F.data.startswith("menu:check_deposit:"))
async def check_deposit(cb: CallbackQuery):
    amount = float(cb.data.split(":")[2])
    await cb.answer("Проверяю...")
    comment = f"deposit_{cb.from_user.id}"
    async with ClientSession() as session:
        url = "https://toncenter.com/api/v3/transactions"
        params = {"account": MERCHANT_WALLET, "limit": 20, "api_key": TONCENTER_API_KEY}
        try:
            async with session.get(url, params=params) as resp:
                data = await resp.json()
        except Exception as e:
            await cb.message.answer(f"❌ Ошибка: {e}"); return

    paid = False
    for tx in data.get("transactions", []):
        msg = tx.get("in_msg")
        if not msg:
            continue
        raw_value = msg.get("value")
        if raw_value is None:
            continue
        value = int(raw_value) / 1e9
        if msg.get("message", "") == comment and value >= amount - 0.01:
            paid = True
            break

    if paid:
        async with async_session() as s:
            u = await s.get(User, cb.from_user.id)
            if u:
                u.balance_ton += amount
                await s.commit()
        await log_event(f"💳 Пополнение TON: <code>{cb.from_user.id}</code> +{amount}")
        await cb.message.edit_text(f"✅ Зачислено +{amount} TON", reply_markup=back_kb())
    else:
        await cb.message.edit_text("⏳ Ещё не поступило. Подожди.", reply_markup=back_kb())

@router.callback_query(F.data == "menu:deposit_stars")
async def menu_deposit_stars(cb: CallbackQuery, state: FSMContext):
    await state.set_state(StarsDepositState.wait_amount)
    await cb.message.edit_text("⭐ <b>Пополнение Stars</b>\n\nВведи количество (минимум <b>50</b>):", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Отмена", callback_data="menu:pay")]]), parse_mode="HTML")
    await cb.answer()

@router.message(StarsDepositState.wait_amount)
async def stars_amount(m: Message, state: FSMContext):
    try:
        amount = int(m.text.strip())
        if amount < 50:
            raise ValueError
    except ValueError:
        await m.answer("❌ Введи целое число, минимум 50:"); return
    await state.clear()
    await m.answer(
        f"⭐ <b>Оплата {amount} Stars</b>\n\n"
        "Нажми кнопку ниже, чтобы перейти к оплате:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"⭐ Оплатить {amount} Stars", callback_data=f"stars_pay:{amount}")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:pay")],
        ]),
        parse_mode="HTML"
    )

@router.callback_query(F.data.startswith("stars_pay:"))
async def stars_pay_cb(cb: CallbackQuery):
    amount = int(cb.data.split(":")[1])
    await cb.message.answer_invoice(
        title=f"Пополнение {amount} Stars",
        description=f"Зачисление {amount} звёзд на баланс бота",
        payload=f"stars_{cb.from_user.id}_{amount}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{amount} Stars", amount=amount)],
    )
    await cb.answer()

@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)

@router.message(F.successful_payment)
async def successful_payment(m: Message):
    payload = m.successful_payment.invoice_payload
    amount = int(payload.split("_")[2])
    async with async_session() as s:
        u = await s.get(User, m.from_user.id)
        if u:
            u.balance_stars += amount
            await s.commit()
    await log_event(f"⭐ Пополнение Stars: <code>{m.from_user.id}</code> +{amount}")
    await m.answer(f"✅ Зачислено <b>{amount} Stars</b>!", parse_mode="HTML")

async def check_payments_loop():
    while True:
        await asyncio.sleep(60)
        try:
            async with ClientSession() as session:
                url = "https://toncenter.com/api/v3/transactions"
                params = {"account": MERCHANT_WALLET, "limit": 30, "api_key": TONCENTER_API_KEY}
                async with session.get(url, params=params) as resp:
                    data = await resp.json()
                for tx in data.get("transactions", []):
                    msg = tx.get("in_msg")
                    if not msg:
                        continue
                    comment = msg.get("message", "")
                    raw_value = msg.get("value")
                    if raw_value is None:
                        continue
                    value = int(raw_value) / 1e9
                    if comment.startswith("deposit_") and value >= 1:
                        uid = int(comment.split("_")[1])
                        async with async_session() as s:
                            u = await s.get(User, uid)
                            if not u:
                                continue
                            u.balance_ton += value
                            await s.commit()
                            await log_event(f"💳 Автопополнение TON: <code>{uid}</code> +{value:.2f}")
        except Exception as e:
            print("PAYMENT CHECK ERROR:", e)

async def health(request):
    return web.Response(text="ok")

async def start_web():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 10000)))
    await site.start()

async def main():
    global bot_instance
    await init_db()
    asyncio.create_task(start_web())
    asyncio.create_task(check_payments_loop())
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot_instance = bot

    await bot.set_my_commands([
        BotCommand(command="start", description="Запустить бота"),
        BotCommand(command="admin", description="Админ-панель"),
        BotCommand(command="promo", description="Промокод"),
    ])

    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
