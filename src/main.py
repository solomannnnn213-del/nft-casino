import asyncio, secrets, hashlib, os
from datetime import datetime
from aiohttp import web

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from sqlalchemy import BigInteger, String, Integer, DateTime, ForeignKey, Boolean, Numeric, select, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

BOT_TOKEN = "9252741657:AAE3g7Jijq6DDXzEvcxuESq4He1oEgYhvgY"
WEBAPP_URL = "https://solomannnnn213-del.github.io/nft-casino/"
ADMIN_IDS = [7680859962]
DB_URL = os.environ.get("DB_URL", "sqlite+aiosqlite:///nft_bot.db")

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    balance_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)
    balance_stars: Mapped[int] = mapped_column(Integer, default=0)
    cases_opened: Mapped[int] = mapped_column(Integer, default=0)
    nfts_received: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class NFT(Base):
    __tablename__ = "nfts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(128))
    rarity: Mapped[str] = mapped_column(String(32))
    value_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)

class Case(Base):
    __tablename__ = "cases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128))
    price_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)
    is_free: Mapped[bool] = mapped_column(Boolean, default=False)

class CaseItem(Base):
    __tablename__ = "case_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(Integer, ForeignKey("cases.id"))
    name: Mapped[str] = mapped_column(String(128))
    rarity: Mapped[str] = mapped_column(String(32))
    weight: Mapped[int] = mapped_column(Integer, default=1)
    value_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)

class CaseOpen(Base):
    __tablename__ = "case_opens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    case_id: Mapped[int] = mapped_column(Integer)
    item_id: Mapped[int] = mapped_column(Integer)
    server_seed: Mapped[str] = mapped_column(String(128))
    client_seed: Mapped[str] = mapped_column(String(128))
    result_hash: Mapped[str] = mapped_column(String(128))

engine = create_async_engine(DB_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_session() as s:
        if not await s.scalar(select(Case).limit(1)):
            free = Case(name="🎁 Бесплатный кейс", is_free=True)
            paid = Case(name="💎 Премиум кейс", price_ton=1.5)
            s.add_all([free, paid])
            await s.commit()
            await s.refresh(free); await s.refresh(paid)
            s.add_all([
                CaseItem(case_id=free.id, name="Common NFT", rarity="common", weight=70, value_ton=0.1),
                CaseItem(case_id=free.id, name="Rare NFT", rarity="rare", weight=25, value_ton=0.5),
                CaseItem(case_id=free.id, name="Epic NFT", rarity="epic", weight=5, value_ton=1.0),
                CaseItem(case_id=paid.id, name="Common NFT", rarity="common", weight=50, value_ton=0.3),
                CaseItem(case_id=paid.id, name="Rare NFT", rarity="rare", weight=35, value_ton=1.0),
                CaseItem(case_id=paid.id, name="Epic NFT", rarity="epic", weight=12, value_ton=3.0),
                CaseItem(case_id=paid.id, name="Legendary NFT", rarity="legendary", weight=3, value_ton=10.0),
            ])
            await s.commit()

def pick_item(items):
    ss = secrets.token_hex(32); cs = secrets.token_hex(16)
    h = hashlib.sha256(f"{ss}:{cs}".encode()).hexdigest()
    roll = int(h, 16) % sum(i.weight for i in items)
    acc = 0
    for it in items:
        acc += it.weight
        if roll < acc: return it, ss, cs, h
    return items[0], ss, cs, h

def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Открыть приложение", web_app=WebAppInfo(url=WEBAPP_URL))],
        [InlineKeyboardButton(text="🎁 Кейсы", callback_data="menu:cases")],
        [InlineKeyboardButton(text="🎒 Инвентарь", callback_data="menu:inventory")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="menu:profile")],
    ])

def cases_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Бесплатный", callback_data="case:open:1")],
        [InlineKeyboardButton(text="💎 Премиум (1.5 TON)", callback_data="case:open:2")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main")],
    ])

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:main")]])

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

def admin_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats")],
        [InlineKeyboardButton(text="🎁 Кейсы", callback_data="adm:cases")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="adm:users")],
        [InlineKeyboardButton(text="💰 Выдать баланс", callback_data="adm:give")],
        [InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main")],
    ])

router = Router()

@router.message(CommandStart())
async def cmd_start(m: Message):
    async with async_session() as s:
        if not await s.get(User, m.from_user.id):
            s.add(User(id=m.from_user.id, username=m.from_user.username))
            await s.commit()
    await m.answer("👋 Привет! Выбери раздел:", reply_markup=main_menu())

@router.message(Command("admin"))
async def cmd_admin(m: Message):
    if not is_admin(m.from_user.id):
        await m.answer("⛔ Нет доступа")
        return
    await m.answer("🛠 <b>Админ-панель</b>", reply_markup=admin_menu(), parse_mode="HTML")

@router.callback_query(F.data == "adm:stats")
async def adm_stats(cb: CallbackQuery):
    if not is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    async with async_session() as s:
        users = await s.scalar(select(func.count(User.id)))
        cases = await s.scalar(select(func.count(Case.id)))
        nfts = await s.scalar(select(func.count(NFT.id)))
    await cb.message.edit_text(
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: <b>{users}</b>\n"
        f"🎁 Кейсов: <b>{cases}</b>\n"
        f"🎨 NFT выдано: <b>{nfts}</b>",
        reply_markup=admin_menu(), parse_mode="HTML"
    ); await cb.answer()

@router.callback_query(F.data == "adm:cases")
async def adm_cases(cb: CallbackQuery):
    if not is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    async with async_session() as s:
        cases = (await s.execute(select(Case))).scalars().all()
    txt = "🎁 <b>Кейсы:</b>\n\n" + "\n".join(
        f"#{c.id} {c.name} — {'FREE' if c.is_free else str(c.price_ton) + ' TON'}"
        for c in cases
    )
    await cb.message.edit_text(txt, reply_markup=admin_menu(), parse_mode="HTML"); await cb.answer()

@router.callback_query(F.data == "adm:users")
async def adm_users(cb: CallbackQuery):
    if not is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    async with async_session() as s:
        users = (await s.execute(select(User).limit(20))).scalars().all()
    txt = "👥 <b>Последние 20 пользователей:</b>\n\n" + "\n".join(
        f"<code>{u.id}</code> @{u.username or '—'} | TON: {u.balance_ton} | NFT: {u.nfts_received}"
        for u in users
    )
    await cb.message.edit_text(txt, reply_markup=admin_menu(), parse_mode="HTML"); await cb.answer()

@router.callback_query(F.data == "adm:give")
async def adm_give(cb: CallbackQuery):
    if not is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    await cb.message.edit_text(
        "💰 <b>Выдать баланс</b>\n\n"
        "Отправь сообщение в формате:\n"
        "<code>/give USER_ID AMOUNT</code>\n\n"
        "Пример: <code>/give 123456789 5</code> — выдаст 5 TON",
        parse_mode="HTML"
    ); await cb.answer()

@router.message(Command("give"))
async def cmd_give(m: Message):
    if not is_admin(m.from_user.id): await m.answer("⛔ Нет доступа"); return
    parts = m.text.split()
    if len(parts) != 3:
        await m.answer("Формат: /give USER_ID AMOUNT")
        return
    try:
        uid = int(parts[1]); amount = float(parts[2])
    except ValueError:
        await m.answer("Неверные числа")
        return
    async with async_session() as s:
        u = await s.get(User, uid)
        if not u: await m.answer("Пользователь не найден"); return
        u.balance_ton += amount
        await s.commit()
    await m.answer(f"✅ Выдано {amount} TON пользователю <code>{uid}</code>", parse_mode="HTML")

@router.callback_query(F.data == "menu:main")
async def menu_main(cb: CallbackQuery):
    await cb.message.edit_text("Главное меню:", reply_markup=main_menu()); await cb.answer()

@router.callback_query(F.data == "menu:cases")
async def menu_cases(cb: CallbackQuery):
    await cb.message.edit_text("🎁 Выбери кейс:", reply_markup=cases_menu()); await cb.answer()

@router.callback_query(F.data.startswith("case:open:"))
async def open_case(cb: CallbackQuery):
    cid = int(cb.data.split(":")[2])
    async with async_session() as s:
        u = await s.get(User, cb.from_user.id); c = await s.get(Case, cid)
        if not c: await cb.answer("Нет кейса"); return
        if not c.is_free:
            if u.balance_ton < c.price_ton: await cb.answer("Мало TON"); return
            u.balance_ton -= c.price_ton
        items = (await s.execute(select(CaseItem).where(CaseItem.case_id == cid))).scalars().all()
        if not items: await cb.answer("Пусто"); return
        ch, ss, cs, h = pick_item(items)
        s.add(NFT(owner_id=u.id, name=ch.name, rarity=ch.rarity, value_ton=ch.value_ton))
        s.add(CaseOpen(user_id=u.id, case_id=cid, item_id=ch.id, server_seed=ss, client_seed=cs, result_hash=h))
        u.cases_opened += 1; u.nfts_received += 1
        await s.commit()
        em = {"common":"⚪","rare":"🔵","epic":"🟣","legendary":"🟡"}.get(ch.rarity,"⚪")
        await cb.message.edit_text(f"🎉 {em} <b>{ch.name}</b>\nРедкость: {ch.rarity}\nЦена: {ch.value_ton} TON", reply_markup=back_kb(), parse_mode="HTML")
    await cb.answer()

@router.callback_query(F.data == "menu:inventory")
async def menu_inventory(cb: CallbackQuery):
    async with async_session() as s:
        nfts = (await s.execute(select(NFT).where(NFT.owner_id == cb.from_user.id))).scalars().all()
    if not nfts:
        await cb.message.edit_text("🎒 Пусто. Открой кейс!", reply_markup=back_kb())
    else:
        txt = "\n".join(f"<b>{n.name}</b> — {n.value_ton} TON" for n in nfts)
        await cb.message.edit_text(f"🎒 <b>Инвентарь:</b>\n\n{txt}", reply_markup=back_kb(), parse_mode="HTML")
    await cb.answer()

@router.callback_query(F.data == "menu:profile")
async def menu_profile(cb: CallbackQuery):
    async with async_session() as s:
        u = await s.get(User, cb.from_user.id)
    await cb.message.edit_text(
        f"👤 <b>Профиль</b>\n\nID: <code>{u.id}</code>\nTON: <b>{u.balance_ton}</b>\nStars: <b>{u.balance_stars}</b>\nКейсов: <b>{u.cases_opened}</b>\nNFT: <b>{u.nfts_received}</b>",
        reply_markup=back_kb(), parse_mode="HTML"
    ); await cb.answer()

@router.callback_query(F.data == "menu:deposit")
async def menu_deposit(cb: CallbackQuery):
    await cb.message.edit_text("💳 Пополнение — в разработке", reply_markup=back_kb()); await cb.answer()

async def health(request):
    return web.Response(text="ok")

async def start_web():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await init_db()
    asyncio.create_task(start_web())
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
