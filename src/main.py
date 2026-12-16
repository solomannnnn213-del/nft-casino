import asyncio, secrets, hashlib, os
from datetime import datetime
from aiohttp import web

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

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
    spent_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)
    won_ton: Mapped[float] = mapped_column(Numeric(18, 6), default=0)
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
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Admin(Base):
    __tablename__ = "admins"
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)

class Log(Base):
    __tablename__ = "logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    admin_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    detail: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class GiveState(StatesGroup):
    wait_user = State()
    wait_amount = State()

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

def admin_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="adm:users")],
        [InlineKeyboardButton(text="👑 Админы", callback_data="adm:admins")],
        [InlineKeyboardButton(text="💰 Выдать баланс", callback_data="adm:give")],
        [InlineKeyboardButton(text="📜 Логи", callback_data="adm:logs")],
        [InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:main")],
    ])

router = Router()

async def is_admin(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    async with async_session() as s:
        return bool(await s.get(Admin, user_id))

async def add_log(user_id: int, action: str, detail: str = "", admin_id: int | None = None):
    async with async_session() as s:
        s.add(Log(user_id=user_id, admin_id=admin_id, action=action, detail=detail))
        await s.commit()

@router.message(CommandStart())
async def cmd_start(m: Message):
    async with async_session() as s:
        if not await s.get(User, m.from_user.id):
            s.add(User(id=m.from_user.id, username=m.from_user.username))
            await s.commit()
    await m.answer("👋 Привет! Выбери раздел:", reply_markup=main_menu())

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
        nfts = await s.scalar(select(func.count(NFT.id)))
        cases_opened = await s.scalar(select(func.coalesce(func.sum(User.cases_opened), 0)))
        spent = await s.scalar(select(func.coalesce(func.sum(User.spent_ton), 0)))
        won = await s.scalar(select(func.coalesce(func.sum(User.won_ton), 0)))
        latest = (await s.execute(select(User).order_by(User.created_at.desc()).limit(1))).scalar_one_or_none()
    last_txt = f"@{latest.username}" if latest and latest.username else (str(latest.id) if latest else "—")
    await cb.message.edit_text(
        f"📊 <b>Общая статистика</b>\n\n"
        f"👥 Пользователей: <b>{users}</b>\n"
        f"🎁 Открыто кейсов: <b>{cases_opened}</b>\n"
        f"🎨 NFT выдано: <b>{nfts}</b>\n"
        f"💸 Потрачено: <b>{float(spent):.2f} TON</b>\n"
        f"🏆 Выиграно: <b>{float(won):.2f} TON</b>\n"
        f"🆕 Последний: <b>{last_txt}</b>",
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
        rows.append([InlineKeyboardButton(
            text=f"👤 {name} | {float(u.balance_ton):.1f} TON",
            callback_data=f"adm:user:{u.id}"
        )])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:back")])
    await cb.message.edit_text(
        "👥 <b>Последние 10 пользователей:</b>\nНажми на пользователя:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="HTML"
    ); await cb.answer()

@router.callback_query(F.data.startswith("adm:user:"))
async def adm_user(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    uid = int(cb.data.split(":")[2])
    async with async_session() as s:
        u = await s.get(User, uid)
        is_adm = bool(await s.get(Admin, uid)) or uid in ADMIN_IDS
    if not u: await cb.answer("Не найден"); return
    name = f"@{u.username}" if u.username else str(u.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="❌ Снять админку" if is_adm else "👑 Выдать админку",
            callback_data=f"adm:toggle:{uid}"
        )],
        [InlineKeyboardButton(text="💰 Выдать баланс", callback_data=f"adm:giveuser:{uid}")],
        [InlineKeyboardButton(text="📜 Логи юзера", callback_data=f"adm:ulogs:{uid}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="adm:users")],
    ])
    await cb.message.edit_text(
        f"👤 <b>{name}</b>\n"
        f"ID: <code>{u.id}</code>\n\n"
        f"💰 Баланс: <b>{float(u.balance_ton):.2f} TON</b>\n"
        f"🎁 Кейсов: <b>{u.cases_opened}</b>\n"
        f"🎨 NFT: <b>{u.nfts_received}</b>\n"
        f"💸 Потратил: <b>{float(u.spent_ton):.2f} TON</b>\n"
        f"🏆 Выиграл: <b>{float(u.won_ton):.2f} TON</b>\n"
        f"👑 Админ: <b>{'да' if is_adm else 'нет'}</b>",
        reply_markup=kb, parse_mode="HTML"
    ); await cb.answer()

@router.callback_query(F.data.startswith("adm:toggle:"))
async def adm_toggle(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    uid = int(cb.data.split(":")[2])
    async with async_session() as s:
        a = await s.get(Admin, uid)
        if a:
            await s.delete(a); await s.commit()
            await add_log(uid, "admin_removed", admin_id=cb.from_user.id)
            await cb.answer("Админка снята")
        else:
            u = await s.get(User, uid)
            s.add(Admin(user_id=uid, username=u.username if u else None))
            await s.commit()
            await add_log(uid, "admin_added", admin_id=cb.from_user.id)
            await cb.answer("Админка выдана")
    await adm_user(cb)

@router.callback_query(F.data.startswith("adm:giveuser:"))
async def adm_giveuser_start(cb: CallbackQuery, state: FSMContext):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    uid = int(cb.data.split(":")[2])
    await state.update_data(give_uid=uid)
    await state.set_state(GiveState.wait_amount)
    await cb.message.edit_text(
        "💰 Введи сумму TON, которую нужно выдать:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отмена", callback_data="adm:cancel")]
        ])
    )
    await cb.answer()

@router.callback_query(F.data == "adm:give")
async def adm_give(cb: CallbackQuery, state: FSMContext):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    await state.clear()
    await state.set_state(GiveState.wait_user)
    await cb.message.edit_text(
        "💰 Введи <b>@username</b> или <b>ID</b> пользователя:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отмена", callback_data="adm:cancel")]
        ]),
        parse_mode="HTML"
    )
    await cb.answer()

@router.message(GiveState.wait_user)
async def give_wait_user(m: Message, state: FSMContext):
    if not await is_admin(m.from_user.id): return
    target = m.text.strip()
    async with async_session() as s:
        if target.startswith("@"):
            u = (await s.execute(select(User).where(User.username == target[1:]))).scalar_one_or_none()
        else:
            try:
                uid = int(target); u = await s.get(User, uid)
            except ValueError:
                u = None
    if not u:
        await m.answer("❌ Пользователь не найден. Попробуй ещё раз:")
        return
    await state.update_data(give_uid=u.id)
    await state.set_state(GiveState.wait_amount)
    await m.answer(f"Найден: <code>{u.id}</code> @{u.username or '—'}\nВведи сумму TON:", parse_mode="HTML")

@router.message(GiveState.wait_amount)
async def give_wait_amount(m: Message, state: FSMContext):
    if not await is_admin(m.from_user.id): return
    try: amount = float(m.text.strip())
    except ValueError:
        await m.answer("❌ Сумма должна быть числом. Попробуй ещё раз:")
        return
    data = await state.get_data()
    uid = data.get("give_uid")
    async with async_session() as s:
        u = await s.get(User, uid)
        if not u:
            await m.answer("Пользователь не найден"); await state.clear(); return
        u.balance_ton += amount
        await s.commit()
    await add_log(uid, "balance_given", f"+{amount} TON", admin_id=m.from_user.id)
    await state.clear()
    await m.answer(f"✅ Выдано <b>{amount} TON</b> пользователю <code>{uid}</code>", parse_mode="HTML")

@router.callback_query(F.data == "adm:cancel")
async def adm_cancel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu(), parse_mode="HTML")
    await cb.answer()

@router.callback_query(F.data.startswith("adm:ulogs:"))
async def adm_ulogs(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    uid = int(cb.data.split(":")[2])
    async with async_session() as s:
        logs = (await s.execute(
            select(Log).where(Log.user_id == uid).order_by(Log.created_at.desc()).limit(15)
        )).scalars().all()
    if not logs:
        txt = "📜 Логов пока нет."
    else:
        txt = "📜 <b>Последние действия:</b>\n\n" + "\n".join(
            f"• {l.created_at.strftime('%d.%m %H:%M')} — <b>{l.action}</b> {l.detail or ''}"
            for l in logs
        )
    await cb.message.edit_text(
        txt,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data=f"adm:user:{uid}")]
        ]),
        parse_mode="HTML"
    ); await cb.answer()

@router.callback_query(F.data == "adm:logs")
async def adm_logs(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    async with async_session() as s:
        logs = (await s.execute(select(Log).order_by(Log.created_at.desc()).limit(20))).scalars().all()
    if not logs:
        txt = "📜 Логов пока нет."
    else:
        txt = "📜 <b>Последние 20 событий:</b>\n\n" + "\n".join(
            f"• {l.created_at.strftime('%d.%m %H:%M')} — <code>{l.user_id}</code> <b>{l.action}</b> {l.detail or ''}"
            for l in logs
        )
    await cb.message.edit_text(txt, reply_markup=admin_menu(), parse_mode="HTML"); await cb.answer()

@router.callback_query(F.data == "adm:admins")
async def adm_admins(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id): await cb.answer("Нет доступа"); return
    async with async_session() as s:
        admins = (await s.execute(select(Admin))).scalars().all()
    txt = "👑 <b>Админы:</b>\n\n"
    txt += "\n".join(f"<code>{a.user_id}</code> @{a.username or '—'}" for a in admins) or "Пока никого"
    txt += "\n\nНажми на пользователя → «👑 Выдать админку», чтобы добавить."
    await cb.message.edit_text(txt, reply_markup=admin_menu(), parse_mode="HTML"); await cb.answer()

@router.callback_query(F.data == "adm:back")
async def adm_back(cb: CallbackQuery):
    await cb.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu(), parse_mode="HTML"); await cb.answer()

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
            u.spent_ton += c.price_ton
        items = (await s.execute(select(CaseItem).where(CaseItem.case_id == cid))).scalars().all()
        if not items: await cb.answer("Пусто"); return
        ch, ss, cs, h = pick_item(items)
        s.add(NFT(owner_id=u.id, name=ch.name, rarity=ch.rarity, value_ton=ch.value_ton))
        s.add(CaseOpen(user_id=u.id, case_id=cid, item_id=ch.id, server_seed=ss, client_seed=cs, result_hash=h))
        u.cases_opened += 1; u.nfts_received += 1
        u.won_ton += ch.value_ton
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
