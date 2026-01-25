import os
import asyncio
import logging
from datetime import datetime, timedelta
import pytz
from flask import Flask
from threading import Thread
from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy.orm import Session
from sqlalchemy import func
import models

# ============================
# KEEPALIVE SERVER
# ============================

app = Flask('')

@app.route('/')
def home():
    return "I'm alive"

def run_keep_alive():
    app.run(host='0.0.0.0', port=5000)

def keep_alive():
    t = Thread(target=run_keep_alive)
    t.start()

# ============================
# НАСТРОЙКИ
# ============================

TOKEN = os.getenv("TOKEN")
MOSCOW_TZ = pytz.timezone('Europe/Moscow')

if not TOKEN:
    raise ValueError("TOKEN environment variable is required. Please set your Telegram bot token.")

ADMIN_IDS = {
    413784783: "Никита",
    938628158: "Ульяна"
}

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)
router = Router()

# ============================
# МЕНЮ И ДАННЫЕ
# ============================

COFFEE_MENU = {
    "Двойной эспрессо": "140 ₽ / 120 мл",
    "Американо": "140 ₽ / 300 мл",
    "Капучино": "160 ₽ / 350 мл",
    "Латте": "160 ₽ / 350 мл",
    "Флет Уайт": "160 ₽ / 350 мл",
    "Ванильный капучино": "160 ₽ / 350 мл",
    "Сливочный мокка": "160 ₽ / 350 мл"
}

orders = {}
user_names = {}
user_addresses = {}

# ============================
# СОСТОЯНИЯ
# ============================

class OrderStates(StatesGroup):
    entering_name = State()
    choosing_coffee = State()
    choosing_sugar = State()
    choosing_more = State()
    choosing_delivery_time = State()
    entering_custom_time = State()
    confirming_address = State()
    entering_floor = State()
    entering_apartment = State()
    waiting_for_subscription_contact = State()
    choosing_payment_method = State()
    admin_managing_orders = State()
    admin_broadcasting = State()
    confirming_order_cancel = State()
    viewing_archived_orders = State()

# ============================
# КЛАВИАТУРЫ
# ============================

def get_main_keyboard(user_id: int):
    keyboard = [
        [KeyboardButton(text="☕️ Заказать кофе"), KeyboardButton(text="✨ Подписка на счастье")],
        [KeyboardButton(text="📦 Мои заказы"), KeyboardButton(text="ℹ️ О нас / контакты")]
    ]
    if user_id in ADMIN_IDS:
        keyboard.append([KeyboardButton(text="📊 Отчёты и управление")])
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)

def get_admin_reports_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📅 Отчёт за день"), KeyboardButton(text="📅 Отчёт за неделю")],
            [KeyboardButton(text="📅 Отчёт за месяц")],
            [KeyboardButton(text="📢 Рассылка"), KeyboardButton(text="📈 Статистика пользователей")],
            [KeyboardButton(text="🗑️ Удалить заказ"), KeyboardButton(text="← На главную")]
        ],
        resize_keyboard=True
    )

def get_address_confirmation_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="✅ Да, верно")],
            [KeyboardButton(text="❌ Нет, надо изменить")],
            [KeyboardButton(text="← На главную")]
        ],
        resize_keyboard=True
    )

def get_subscription_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Да, интересно!")],
            [KeyboardButton(text="← На главную")]
        ],
        resize_keyboard=True
    )

def get_subscription_options_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="3 дня счастья")],
            [KeyboardButton(text="5 дней счастья")],
            [KeyboardButton(text="7 дней счастья")],
            [KeyboardButton(text="← На главную")]
        ],
        resize_keyboard=True
    )

def get_contact_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Поделиться контактом", request_contact=True)],
            [KeyboardButton(text="← На главную")]
        ],
        resize_keyboard=True
    )

def get_back_to_main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="← На главную")]],
        resize_keyboard=True
    )

def get_coffee_keyboard():
    buttons = []
    row = []
    for coffee, price in COFFEE_MENU.items():
        row.append(KeyboardButton(text=f"{coffee} - {price}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row: buttons.append(row)
    buttons.append([KeyboardButton(text="✅ Завершить выбор")])
    buttons.append([KeyboardButton(text="← На главную")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def get_sugar_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="0 - Без сахара")],
            [KeyboardButton(text="1 - Немного сладко")],
            [KeyboardButton(text="2 - В самый раз")],
            [KeyboardButton(text="3 - Очень сладко")],
            [KeyboardButton(text="← Назад к кофе")]
        ],
        resize_keyboard=True
    )

def get_more_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="☕️ Добавить ещё кофе")],
            [KeyboardButton(text="✅ Перейти к адресу")],
            [KeyboardButton(text="← На главную")]
        ],
        resize_keyboard=True
    )

def get_delivery_time_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="▫️ Сейчас")],
            [KeyboardButton(text="▫️ Заранее")],
            [KeyboardButton(text="Вернуться назад")]
        ],
        resize_keyboard=True
    )

def get_payment_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔗 По ссылке на оплату")],
            [KeyboardButton(text="📱 По QR-коду")],
            [KeyboardButton(text="💵 Перевод / Наличные")],
            [KeyboardButton(text="← На главную")]
        ],
        resize_keyboard=True
    )

def get_admin_inline_keyboard(order_id: str):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Принять", callback_data=f"accept_{order_id}"),
                InlineKeyboardButton(text="❌ Отменить", callback_data=f"cancel_{order_id}")
            ]
        ]
    )

# ============================
# КОРЗИНА
# ============================

class Cart:
    def __init__(self):
        self.items = []
    def add_item(self, coffee: str, price: str, sugar: int):
        self.items.append({"coffee": coffee, "price": price, "sugar": sugar})
    def get_summary(self, apply_discount: bool = False) -> str:
        if not self.items: return "Корзина пуста"
        text = "📦 *Твоя корзина:*\n\n"
        total = 0
        for i, item in enumerate(self.items, 1):
            sugar_text = f" (+{item['sugar']} сахар)" if item['sugar'] > 0 else ""
            text += f"{i}. {item['coffee']}{sugar_text} - {item['price']}\n"
            total += int(item['price'].split()[0])
        
        if apply_discount:
            discount = int(total * 0.25)
            final_total = total - discount
            text += f"\n*Итого: {total} ₽*"
            text += f"\n🎁 *Скидка -25%: -{discount} ₽*"
            text += f"\n🔥 *К оплате: {final_total} ₽*"
        else:
            text += f"\n*Итого: {total} ₽*"
        return text
    def clear(self):
        self.items.clear()

# ============================
# ОБРАБОТЧИКИ
# ============================

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    if not message.from_user: return
    await state.clear()
    user_id = message.from_user.id
    user = models.get_user(user_id)
    await state.update_data(cart=Cart())
    
    welcome_bonus_info = (
        "\n\n🎁 Приветственный бонус:\n"
        "–25% на первый заказ - действует и на кофе, и на подписку 🤍"
    )
    
    if not user or not user.name:
        await message.answer(
            "Привет, сосед! 👋\nЭто Никита и Ульяна, ваши соседи! \nМы тут уже нагрели кофе-машину и ждём твоего заказа 🙌🏻"
            + welcome_bonus_info +
            "\n\nПрежде чем начнём, давай познакомимся! \nНапиши, пожалуйста, своё имя, чтобы мы знали, к кому обращаемся 😊",
            reply_markup=ReplyKeyboardRemove()
        )
        await state.set_state(OrderStates.entering_name)
        return
        
    name = user.name
    await message.answer(
        f"Привет, {name}! 👋\nРады тебя видеть! Мы уже запустили нашу кофемашину и готовы поделиться с тобой вкуснейшим кофе! \n\n"
        "Хочешь чашечку с доставкой прямо до твоей двери?\n"
        "Это наш маленький семейный эксперимент — уютно, просто и по-соседски ☕️"
        + welcome_bonus_info,
        reply_markup=get_main_keyboard(user_id), parse_mode="Markdown"
    )

@router.message(OrderStates.entering_name)
async def process_name(message: Message, state: FSMContext):
    if not message.from_user or not message.text: return
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Пожалуйста, напиши свое настоящее имя 😊")
        return
    user_id = message.from_user.id
    user_names[user_id] = name
    models.save_user(user_id, name=name)
    await message.answer(
        f"Очень приятно, {name}! 👋\n\nМы, Никита и Ульяна, будем рады сварить для тебя кофе. \n"
        "Это наш маленький семейный эксперимент — уютно, просто и по-соседски ☕️",
        reply_markup=get_main_keyboard(user_id), parse_mode="Markdown"
    )
    await state.set_state(None)

@router.message(F.text == "✨ Подписка на счастье")
async def subscription_info(message: Message):
    await message.answer(
        "Подписка на счастье - это кофе по подписке\n"
        "Потому что счастье по утрам чаще всего выглядит как чашка хорошего кофе ☕️\n"
        "Чтобы утро начиналось проще, спокойнее и вкуснее.\n\n"
        "Как это работает:\n"
        "Ты выбираешь формат — на 3, 5 или 7 дней.\n"
        "Цена фиксированная, независимо от напитка.\n"
        "Каждый день в удобное время мы приносим тебе свежий кофе прямо к двери ☕️\n\n"
        "Цены:\n"
        "3 дня — 400 ₽\n"
        "5 дней — 625 ₽\n"
        "7 дней — 850 ₽\n\n"
        "Это всё тот же наш соседский сервис - просто в формате “по умолчанию”.\n"
        "Без суеты, без заказов каждый день, просто кофе, который приходит сам 🙂🤍\n\n"
        "Интересно попробовать? 👀",
        reply_markup=get_subscription_keyboard()
    )

@router.message(F.text == "Да, интересно!")
async def subscription_interest(message: Message):
    await message.answer("Здорово! Выбери, на какой срок хочешь оформить подписку:", reply_markup=get_subscription_options_keyboard())

@router.message(F.text.in_(["3 дня счастья", "5 дней счастья", "7 дней счастья"]))
async def subscription_duration_selected(message: Message, state: FSMContext):
    duration = message.text
    await state.update_data(subscription_duration=duration)
    await message.answer(
        "Отмечено! Теперь нажмите на кнопку \"поделиться контактом\", чтобы мы могли с вами связаться для уточнения всех деталей 🫶",
        reply_markup=get_contact_keyboard()
    )
    await state.set_state(OrderStates.waiting_for_subscription_contact)

@router.message(OrderStates.waiting_for_subscription_contact, F.contact)
async def subscription_contact_received(message: Message, state: FSMContext):
    user = message.from_user
    contact = message.contact
    if not user or not contact: return
    data = await state.get_data()
    duration = data.get('subscription_duration')
    display_name = user_names.get(user.id, user.first_name)
    addr = user_addresses.get(user.id, {})
    address_str = f"Этаж {addr.get('floor')}, кв. {addr.get('apartment')}" if addr else "Не указан"
    if message.bot and duration and display_name:
        await message.answer(f"Ура, {display_name}! В ближайшее время Никита свяжется с тобой для уточнения всех деталей. ✨", reply_markup=get_back_to_main_keyboard())
        admin_text = (f"✨ *НОВАЯ ПОДПИСКА!*\n\nИмя: *{display_name}*\nАдрес: {address_str}\nОт: @{user.username or user.first_name}\nТел: {contact.phone_number}\nСрок: *{duration}*")
        for admin_id in ADMIN_IDS:
            try: await message.bot.send_message(admin_id, admin_text, parse_mode="Markdown")
            except: pass
    await state.clear()

@router.message(F.text == "📋 Посмотреть меню")
async def show_menu(message: Message):
    menu_text = "☕️ *Меню нашей семейной кофейни:*\n\n"
    for coffee, price in COFFEE_MENU.items(): menu_text += f"• *{coffee}* – {price}\n"
    menu_text += "\n---\n*Всё готовится с душой, как для соседа.*\n*Выбери 'Заказать кофе' чтобы начать!*"
    await message.answer(menu_text, parse_mode="Markdown")

@router.message(F.text == "ℹ️ О нас / контакты")
async def about_us_handler(message: Message):
    about_text = (
        "👋 Привет! Мы - Никита и Ульяна. Ваши соседи и фанаты хорошего кофе ☕️\n\n"
        "Мы недавно переехали в Нижний Новгород из Хабаровска и быстро поняли, что хочется сделать что-то простое и полезное для дома - без пафоса, но с душой.\n"
        "Так появилась идея доставки свежего кофе прямо до двери.\n\n"
        "Мы оба давно в общепите, любим своё дело и недавно обзавелись собственной кофемашиной. Пока решаем вопросы с её размещением, решили начать с малого - радовать наших соседей вкусным кофе 🤍\n\n"
        "📍Мы рядом, в этом же доме :)\n"
        "📱Написать нам: @forwie / @ikwyv"
    )
    await message.answer(about_text)

@router.message(F.text == "☕️ Заказать кофе")
async def start_order(message: Message, state: FSMContext):
    await message.answer("Супер! Вот меню нашей семейной кофейни:\n\n*Нажми на кофе, который хочешь добавить.*", reply_markup=get_coffee_keyboard(), parse_mode="Markdown")
    await state.set_state(OrderStates.choosing_coffee)

@router.message(OrderStates.choosing_coffee, F.text.contains(" - "))
async def choose_coffee(message: Message, state: FSMContext):
    coffee_text = message.text or ""
    if " - " not in coffee_text:
        await message.answer("Пожалуйста, выбери напиток из меню ниже 😊")
        return
    try:
        name, price_info = coffee_text.split(" - ")
        await state.update_data(selected_coffee=name, selected_price=price_info)
        await message.answer(f"Отлично! *{name}* за {price_info}\n\n*Сколько сахара добавить?*", reply_markup=get_sugar_keyboard(), parse_mode="Markdown")
        await state.set_state(OrderStates.choosing_sugar)
    except ValueError:
        await message.answer("Пожалуйста, выбери напиток из меню ниже 😊")

@router.message(OrderStates.choosing_sugar, F.text.contains("сахара") | F.text.contains("сладко") | F.text.contains("раз"))
async def choose_sugar(message: Message, state: FSMContext):
    sugar_text = message.text or ""
    sugar = 0
    if "0 -" in sugar_text: sugar, desc = 0, "без сахара"
    elif "1 -" in sugar_text: sugar, desc = 1, "немного сладко"
    elif "2 -" in sugar_text: sugar, desc = 2, "в самый раз"
    elif "3 -" in sugar_text: sugar, desc = 3, "очень сладко"
    else: return
    data = await state.get_data()
    cart = data.get('cart')
    if not isinstance(cart, Cart):
        cart = Cart()
    
    coffee_name = data.get('selected_coffee')
    coffee_price = data.get('selected_price')
    if coffee_name and coffee_price and message.from_user:
        cart.add_item(str(coffee_name), str(coffee_price), sugar)
        await state.update_data(cart=cart)
        
        user_id = message.from_user.id
        user = models.get_user(user_id)
        apply_discount = False
        if user and not getattr(user, 'bonus_used', True):
            apply_discount = True
            
        await message.answer(f"✅ Добавлено: *{coffee_name}* ({desc})\n\n{cart.get_summary(apply_discount)}\n\n*Что дальше?*", reply_markup=get_more_keyboard(), parse_mode="Markdown")
        await state.set_state(OrderStates.choosing_more)

@router.message(OrderStates.choosing_sugar, F.text == "← Назад к кофе")
async def back_to_coffee(message: Message, state: FSMContext):
    await start_order(message, state)

@router.message(OrderStates.choosing_more, F.text == "☕️ Добавить ещё кофе")
async def add_more_coffee(message: Message, state: FSMContext):
    await start_order(message, state)

@router.message(OrderStates.choosing_more, F.text == "✅ Перейти к адресу")
async def go_to_delivery_time(message: Message, state: FSMContext):
    data = await state.get_data()
    cart = data.get('cart')
    if not isinstance(cart, Cart) or not cart.items:
        await message.answer("Корзина пуста!")
        return
    await message.answer("⏰ Когда доставить заказ?\nМожно сделать сейчас - принесём в течение 15 минут\nМожно выбрать дату и время", reply_markup=get_delivery_time_keyboard())
    await state.set_state(OrderStates.choosing_delivery_time)

@router.message(OrderStates.choosing_delivery_time, F.text == "▫️ Сейчас")
async def delivery_now(message: Message, state: FSMContext):
    await state.update_data(delivery_time="Сейчас (в течение 15 мин)")
    await check_address_logic(message, state)

@router.message(OrderStates.choosing_delivery_time, F.text == "▫️ Заранее")
async def delivery_custom(message: Message, state: FSMContext):
    await message.answer("Напиши, пожалуйста, дату и время, когда тебе принести кофе 🗓️⌚\nНапример: 'Сегодня в 10:30' или 'Завтра к 9:00'", reply_markup=get_back_to_main_keyboard())
    await state.set_state(OrderStates.entering_custom_time)

@router.message(OrderStates.entering_custom_time)
async def process_custom_time(message: Message, state: FSMContext):
    if not message.text: return
    await state.update_data(delivery_time=message.text.strip())
    await check_address_logic(message, state)

@router.message(OrderStates.choosing_delivery_time, F.text == "Вернуться назад")
async def delivery_back(message: Message, state: FSMContext):
    await state.set_state(OrderStates.choosing_more)
    await message.answer("Ок, возвращаемся в корзину", reply_markup=get_more_keyboard())

async def check_address_logic(message: Message, state: FSMContext):
    if not message.from_user: return
    user_id = message.from_user.id
    if user_id in user_addresses:
        addr = user_addresses[user_id]
        await message.answer(f"У меня указан следующий твой адрес:\nЭтаж: *{addr['floor']}*\nНомер квартиры: *{addr['apartment']}*\n\nВсё верно?", reply_markup=get_address_confirmation_keyboard(), parse_mode="Markdown")
        await state.set_state(OrderStates.confirming_address)
    else:
        await message.answer("Теперь, чтобы мы точно не заблудились в нашем лабиринте, давай уточним точный адрес 🏢\nЭто только в первый раз, а дальше мы зафиксируем эту информацию 🙌🏻\n\nНапиши цифру своего этажа*", reply_markup=ReplyKeyboardRemove())
        await state.set_state(OrderStates.entering_floor)

@router.message(OrderStates.confirming_address, F.text == "✅ Да, верно")
async def address_confirmed(message: Message, state: FSMContext):
    await ask_payment_method(message, state)

@router.message(OrderStates.entering_apartment)
async def process_apartment(message: Message, state: FSMContext):
    if not message.text or not message.from_user: return
    apt = message.text.strip()
    user_id = message.from_user.id
    data = await state.get_data()
    user_addresses[user_id] = {"floor": data.get('onboarding_floor'), "apartment": apt}
    models.save_user(user_id, address=user_addresses[user_id])
    await message.answer("Всё запомнили! 👌")
    await ask_payment_method(message, state)

async def ask_payment_method(message: Message, state: FSMContext):
    await message.answer("Как тебе было бы удобно оплатить? 😊", reply_markup=get_payment_keyboard())
    await state.set_state(OrderStates.choosing_payment_method)

@router.message(OrderStates.choosing_payment_method, F.text.in_(["🔗 По ссылке на оплату", "📱 По QR-коду", "💵 Перевод / Наличные"]))
async def process_payment_method(message: Message, state: FSMContext):
    if not message.from_user: return
    payment_method = message.text
    await state.update_data(payment_method=payment_method)
    data = await state.get_data()
    user_id = message.from_user.id
    user = models.get_user(user_id)
    addr = user_addresses[user_id]
    address_str = f"Этаж {addr['floor']}, кв. {addr['apartment']}"
    
    cart = data.get('cart')
    if not isinstance(cart, Cart): return
    
    apply_discount = False
    if user and not getattr(user, 'bonus_used', 0):
        apply_discount = True
        
    total = sum(int(item['price'].split()[0]) for item in cart.items)
    if apply_discount:
        total = int(total * 0.75)

    await finalize_order(message, state, address_str)

@router.message(F.text == "✅ Завершить выбор")
async def finish_choosing_trigger(message: Message, state: FSMContext):
    await go_to_delivery_time(message, state)

async def finalize_order(message: Message, state: FSMContext, address: str):
    data = await state.get_data()
    cart = data.get('cart')
    d_time = data.get('delivery_time', "Сейчас")
    p_method = data.get('payment_method')
    user = message.from_user
    if not cart or not user: return
    
    if message.bot and cart and user:
        name = user_names.get(user.id, user.first_name)
        now_moscow = datetime.now(MOSCOW_TZ)
        order_id = now_moscow.strftime("%H%M%S")
        
        db_user = models.get_user(user.id)
        apply_discount = False
        if db_user and not getattr(db_user, 'bonus_used', True):
            apply_discount = True
            
        total = sum(int(item['price'].split()[0]) for item in cart.items)
        if apply_discount:
            total = int(total * 0.75)
            
        orders[order_id] = {
            'user_id': user.id, 'username': user.username or user.first_name, 'user_display_name': name,
            'items': cart.items.copy(), 'address': address, 'delivery_time': d_time, 'total': total, 
            'payment_method': p_method, 'time': now_moscow.strftime("%H:%M"),
            'applied_discount': apply_discount
        }
        
        discount_text = f" (включая скидку 25% 🎁)" if apply_discount else ""
        await message.answer(f"🎉 *Заказ #{order_id} оформлен, {name}!*\n\n*Время доставки:* {d_time}\n*Адрес:* {address}\n*Способ оплаты:* {p_method}\n*Сумма:* {total} ₽{discount_text}\n\nЖди подтверждения!", parse_mode="Markdown", reply_markup=get_main_keyboard(user.id))
        
        admin_text = f"🚨 *НОВЫЙ ЗАКАЗ!*\n\n*ID:* {order_id}\n*Имя:* {name}\n*Время доставки:* {d_time}\n*Адрес:* {address}\n*Оплата:* {p_method}\n*Сумма:* {total} ₽{discount_text}\n*Создан:* {now_moscow.strftime('%H:%M')}\n\n"
        for item in cart.items: admin_text += f"• {item['coffee']} (+{item['sugar']} сах) - {item['price']}\n"
        admin_msgs = []
        for admin_id in ADMIN_IDS:
            try:
                sent_msg = await message.bot.send_message(admin_id, admin_text, parse_mode="Markdown", reply_markup=get_admin_inline_keyboard(order_id))
                admin_msgs.append((admin_id, sent_msg.message_id))
            except Exception as e:
                logger.error(f"Error sending admin notification to {admin_id}: {e}")
        orders[order_id]['admin_messages'] = admin_msgs
        await state.clear()

@router.callback_query(F.data.startswith("accept_") | F.data.startswith("cancel_"))
async def handle_admin_callback(callback: CallbackQuery):
    if not callback.from_user or callback.from_user.id not in ADMIN_IDS or not callback.message or not callback.bot or not callback.data: return
    action, order_id = callback.data.split("_")
    if order_id not in orders:
        await callback.answer("Заказ уже обработан.", show_alert=True)
        try:
            await callback.bot.edit_message_reply_markup(chat_id=callback.message.chat.id, message_id=callback.message.message_id, reply_markup=None)
        except Exception: pass
        return
    admin_name = ADMIN_IDS[callback.from_user.id]
    order = orders[order_id]
    admin_name_dative = "Никите" if admin_name == "Никита" else "Ульяне"
    status = "✅ Принят" if action == "accept" else "❌ Отменен"
    other_admin_text = f"📢 Заказ {order_id} уже {('принят' if action == 'accept' else 'отменен')} коллегой ({admin_name})"
    
    for admin_id, msg_id in order.get('admin_messages', []):
        try:
            if admin_id == callback.from_user.id:
                if isinstance(callback.message, Message) and callback.message.text:
                    await callback.bot.edit_message_text(
                        chat_id=admin_id, 
                        message_id=msg_id, 
                        text=callback.message.text + f"\n\nСтатус: {status} ({admin_name})", 
                        reply_markup=None
                    )
                await callback.bot.send_message(admin_id, f"Заказ #{order_id}: {status}", reply_markup=get_admin_reports_keyboard())
            else:
                await callback.bot.edit_message_reply_markup(chat_id=admin_id, message_id=msg_id, reply_markup=None)
                await callback.bot.send_message(admin_id, other_admin_text)
        except Exception: pass
    if action == "accept":
        models.save_order({
            'order_id': order_id,
            'user_id': order['user_id'],
            'user_display_name': order['user_display_name'],
            'items': order['items'],
            'total': order['total'],
            'payment_method': order['payment_method']
        })
        p_method = order['payment_method']
        payment_info = ""
        if p_method == "🔗 По ссылке на оплату":
            payment_info = (
                f"\n*Ссылка на оплату:*\nhttps://checkout.tochka.com/972f1564-14ea-432a-94a3-aae274631268\n\n"
                f"⚠️ *Важно:* При получении кофе, пожалуйста, покажи {admin_name_dative} чек об оплате."
            )
        elif p_method == "📱 По QR-коду":
            payment_info = f"\n\n{admin_name} покажет QR-код, когда принесёт кофе ☕️"
        elif p_method == "💵 Перевод / Наличные":
            payment_info = f"\n\n{admin_name} сообщит номер для перевода или примет наличные, когда принесёт кофе. \n*При оплате наличными очень желательно давать сумму без сдачи* 😊"

        client_text = f"✅ *Заказ #{order_id} принят!*\n\n{admin_name} уже {'получила' if admin_name == 'Ульяна' else 'получил'} заказ и варит кофе!\n\n*Время доставки:* {order['delivery_time']}\n*Адрес:* {order['address']}\n*Сумма:* {order['total']} ₽{payment_info}\n\nСпасибо за заказ! ☕️"
        await callback.bot.send_message(order['user_id'], client_text, parse_mode="Markdown")
    else:
        cancel_text = f"Эх, сосед, сегодня не судьба 😔 (Заказ #{order_id})\nМы ненадолго отлучились, и принести заказ прямо сейчас не получится. Надеемся, в другой раз всё сложится! Попробуйте позже.\n\nТвои соседи, Никита и Ульяна"
        await callback.bot.send_message(order['user_id'], cancel_text, parse_mode="Markdown")
    del orders[order_id]

@router.message(F.text == "📦 Мои заказы")
async def my_orders(message: Message):
    if not message.from_user: return
    user_id = message.from_user.id
    
    # Ищем активные заказы в памяти
    active_orders = []
    for oid, odata in orders.items():
        if odata['user_id'] == user_id:
            active_orders.append((oid, odata, "Оформлен"))
            
    # Ищем последние заказы в БД (за сегодня)
    with Session(models.engine) as session:
        now_moscow = datetime.now(MOSCOW_TZ)
        start_of_day = now_moscow.replace(hour=0, minute=0, second=0, microsecond=0)
        db_orders = session.query(models.Order).filter(
            models.Order.user_id == user_id,
            models.Order.created_at >= start_of_day
        ).order_by(models.Order.created_at.desc()).all()
        
        # Добавляем те, которых нет в памяти (уже принятые)
        for dbo in db_orders:
            if not any(oid == dbo.order_id for oid, _, _ in active_orders):
                active_orders.append((dbo.order_id, {
                    'items': dbo.items,
                    'delivery_time': "Принят в работу",
                    'total': dbo.total
                }, "Принят"))

    if not active_orders:
        # Убедимся, что кнопка "ℹ️ О нас / контакты" в главном меню совпадает с обработчиком
        await message.answer("У тебя пока нет активных заказов. ☕️\nСамое время что-нибудь заказать!", reply_markup=get_main_keyboard(user_id))
        
        # Кнопка архива
        archive_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📜 Архив заказов", callback_data="view_archive")]
        ])
        await message.answer("Хочешь посмотреть старые заказы?", reply_markup=archive_kb)
        return

    await message.answer("📦 *Твои активные заказы:*", parse_mode="Markdown")
    
    for oid, odata, status in active_orders:
        items_text = ""
        for item in odata['items']:
            items_text += f"• {item['coffee']} (+{item['sugar']} сах)\n"
            
        order_text = (
            f"🔢 *Заказ #{oid}*\n"
            f"📍 *Статус:* {status}\n"
            f"⏰ *Доставка:* {odata.get('delivery_time', 'Уточняется')}\n"
            f"💰 *Сумма:* {odata['total']} ₽\n\n"
            f"*Состав:*\n{items_text}"
        )
        
        btns = []
        if status == "Оформлен":
            btns.append([InlineKeyboardButton(text="❌ Отменить заказ", callback_data=f"confirm_cancel_{oid}")])
        btns.append([InlineKeyboardButton(text="🔁 Повторить заказ", callback_data=f"repeat_order_{oid}")])
        
        kb = InlineKeyboardMarkup(inline_keyboard=btns)
        
        await message.answer(order_text, parse_mode="Markdown", reply_markup=kb)

    # Кнопка архива
    archive_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📜 Архив заказов", callback_data="view_archive")]
    ])
    await message.answer("Хочешь посмотреть старые заказы?", reply_markup=archive_kb)

@router.callback_query(F.data == "view_archive")
async def view_archive(callback: CallbackQuery):
    user_id = callback.from_user.id
    with Session(models.engine) as session:
        # Берем последние 10 заказов, которые были раньше сегодня
        now_moscow = datetime.now(MOSCOW_TZ)
        start_of_day = now_moscow.replace(hour=0, minute=0, second=0, microsecond=0)
        archived = session.query(models.Order).filter(
            models.Order.user_id == user_id,
            models.Order.created_at < start_of_day
        ).order_by(models.Order.created_at.desc()).limit(10).all()

    if not callback.from_user or not callback.message or not callback.bot: return
    user_id = callback.from_user.id
    with Session(models.engine) as session:
        # Берем последние 10 заказов, которые были раньше сегодня
        now_moscow = datetime.now(MOSCOW_TZ)
        start_of_day = now_moscow.replace(hour=0, minute=0, second=0, microsecond=0)
        archived = session.query(models.Order).filter(
            models.Order.user_id == user_id,
            models.Order.created_at < start_of_day
        ).order_by(models.Order.created_at.desc()).limit(10).all()

    if not archived:
        await callback.answer("Архив пуст. 📭", show_alert=True)
        return

    await callback.message.answer("📜 *Твои прошлые заказы (последние 10):*", parse_mode="Markdown")
    for order in archived:
        items_text = ""
        items_list = order.items if isinstance(order.items, list) else []
        for item in items_list:
            items_text += f"• {item['coffee']} (+{item['sugar']} сах)\n"
        
        order_text = (
            f"🔢 *Заказ #{order.order_id}*\n"
            f"📅 *Дата:* {order.created_at.strftime('%d.%m.%Y')}\n"
            f"💰 *Сумма:* {order.total} ₽\n\n"
            f"*Состав:*\n{items_text}"
        )
        
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔁 Повторить этот заказ", callback_data=f"repeat_order_{order.order_id}")]
        ])
        await callback.message.answer(order_text, parse_mode="Markdown", reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data.startswith("repeat_order_"))
async def repeat_order(callback: CallbackQuery, state: FSMContext):
    if not callback.from_user or not callback.message or not callback.data: return
    order_id = callback.data.split("_")[2]
    
    # Сначала ищем в текущих заказах
    order_data = orders.get(order_id)
    items = []
    
    if order_data:
        items = order_data['items']
    else:
        # Если нет в памяти, ищем в БД
        with Session(models.engine) as session:
            db_order = session.query(models.Order).filter(models.Order.order_id == order_id).first()
            if db_order:
                items = db_order.items if isinstance(db_order.items, list) else []

    if not items:
        await callback.answer("Не удалось найти данные заказа для повтора. 😔", show_alert=True)
        return

    # Очищаем текущую корзину и загружаем старые товары
    cart = Cart()
    for item in items:
        # Важно: в БД цена может быть строкой или числом, приводим к формату меню
        cart.add_item(str(item.get('coffee', '')), str(item.get('price', '')), int(item.get('sugar', 0)))
        
    await state.update_data(cart=cart)
    await callback.message.answer("✅ Товары из старого заказа добавлены в корзину!")
    await callback.message.answer(cart.get_summary(), parse_mode="Markdown", reply_markup=get_more_keyboard())
    await callback.answer()

@router.callback_query(F.data.startswith("confirm_cancel_"))
async def confirm_cancel_order(callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.bot or not callback.data: return
    order_id = callback.data.split("_")[2]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да, отменить", callback_data=f"final_cancel_{order_id}"),
            InlineKeyboardButton(text="⬅️ Назад", callback_data="close_cancel")
        ]
    ])
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data == "close_cancel")
async def close_cancel_query(callback: CallbackQuery):
    if not callback.message: return
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer("Отмена отменена")

@router.callback_query(F.data.startswith("final_cancel_"))
async def final_cancel_order(callback: CallbackQuery):
    if not callback.data or not callback.message or not callback.bot: return
    order_id = callback.data.split("_")[2]
    if order_id in orders:
        order = orders[order_id]
        name = order['user_display_name']
        
        # Уведомляем админов
        for admin_id, msg_id in order.get('admin_messages', []):
            try:
                await callback.bot.send_message(admin_id, f"⚠️ *Клиент отменил заказ #{order_id}* ({name})", parse_mode="Markdown")
                await callback.bot.edit_message_reply_markup(chat_id=admin_id, message_id=msg_id, reply_markup=None)
            except: pass
            
        del orders[order_id]
        if isinstance(callback.message, Message):
            await callback.message.edit_text(f"✅ Заказ #{order_id} успешно отменен. Ждем тебя снова!", reply_markup=None)
        await callback.answer("Заказ отменен")
    else:
        await callback.answer("Заказ уже принят в работу или отменен.", show_alert=True)
        if isinstance(callback.message, Message):
            await callback.message.edit_reply_markup(reply_markup=None)

@router.message(F.text == "📊 Отчёты и управление")
async def admin_panel(message: Message):
    if not message.from_user or message.from_user.id not in ADMIN_IDS: return
    await message.answer("Добро пожаловать в админ-панель! 📊", reply_markup=get_admin_reports_keyboard())

@router.message(F.text.in_(["📅 Отчёт за день", "📅 Отчёт за неделю", "📅 Отчёт за месяц"]))
async def generate_report(message: Message):
    if not message.from_user or message.from_user.id not in ADMIN_IDS: return
    now = datetime.now(MOSCOW_TZ)
    if message.text == "📅 Отчёт за день":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        period = "день"
    elif message.text == "📅 Отчёт за неделю":
        start_date = now - timedelta(days=7)
        period = "неделю"
    else:
        start_date = now - timedelta(days=30)
        period = "месяц"
    
    orders_list = models.get_stats(start_date)
    if not orders_list:
        await message.answer(f"За этот {period} заказов пока не было. 📭")
        return

    total_revenue = sum(o.total for o in orders_list)
    count = len(orders_list)
    
    report = f"📊 *Отчёт за {period}*\n\n"
    report += f"✅ Выполнено заказов: *{count}*\n"
    report += f"💰 Общая выручка: *{total_revenue} ₽*\n\n"
    
    # Популярные напитки
    drinks = {}
    for o in orders_list:
        for item in o.items:
            name = item['coffee']
            drinks[name] = drinks.get(name, 0) + 1
    
    if drinks:
        report += "*Популярные напитки:*\n"
        sorted_drinks = sorted(drinks.items(), key=lambda x: x[1], reverse=True)
        for drink, d_count in sorted_drinks[:5]:
            report += f"• {drink}: {d_count} шт.\n"

    await message.answer(report, parse_mode="Markdown")

@router.message(F.text == "🗑️ Удалить заказ")
async def start_delete_order(message: Message, state: FSMContext):
    if not message.from_user or message.from_user.id not in ADMIN_IDS: return
    await message.answer("Введите ID заказа (цифры), который нужно удалить из статистики:")
    await state.set_state(OrderStates.admin_managing_orders)

@router.message(OrderStates.admin_managing_orders)
async def process_delete_order(message: Message, state: FSMContext):
    if not message.from_user or message.from_user.id not in ADMIN_IDS or not message.text: return
    order_id = message.text.strip()
    models.delete_order(order_id)
    await message.answer(f"Заказ #{order_id} удалён из базы данных. ✅", reply_markup=get_admin_reports_keyboard())
    await state.set_state(None)

@router.message(F.text == "📈 Статистика пользователей")
async def user_stats(message: Message):
    if not message.from_user or message.from_user.id not in ADMIN_IDS: return
    
    all_users = models.get_all_users()
    total_users = len(all_users)
    
    # Считаем активных (тех, кто делал заказы)
    with Session(models.engine) as session:
        active_users_count = session.query(func.count(func.distinct(models.Order.user_id))).scalar()
        total_orders = session.query(func.count(models.Order.id)).scalar()
        total_revenue = session.query(func.sum(models.Order.total)).scalar() or 0

    stats_text = (
        "📈 *Общая статистика пользователей*\n\n"
        f"👥 Всего запустили бота: *{total_users}*\n"
        f"☕️ Делали заказы (активные): *{active_users_count}*\n"
        f"📦 Всего оформлено заказов: *{total_orders}*\n"
        f"💰 Общая выручка за всё время: *{total_revenue} ₽*"
    )
    await message.answer(stats_text, parse_mode="Markdown")

@router.message(F.text == "📢 Рассылка")
async def start_broadcast(message: Message, state: FSMContext):
    if not message.from_user or message.from_user.id not in ADMIN_IDS: return
    await message.answer("Введите текст рассылки, который получат все пользователи бота. \nДля отмены нажмите «← На главную»", reply_markup=get_back_to_main_keyboard())
    await state.set_state(OrderStates.admin_broadcasting)

@router.message(OrderStates.admin_broadcasting)
async def process_broadcast(message: Message, state: FSMContext):
    if not message.from_user or message.from_user.id not in ADMIN_IDS or not message.text: return
    if message.text == "← На главную":
        await admin_panel(message)
        await state.set_state(None)
        return
        
    broadcast_text = message.text
    all_users = models.get_all_users()
    count = 0
    
    await message.answer(f"Начинаю рассылку для {len(all_users)} пользователей... ⏳")
    
    for user in all_users:
        try:
            if message.bot:
                await message.bot.send_message(user.user_id, broadcast_text)
            count += 1
            await asyncio.sleep(0.05) # Небольшая задержка для избежания лимитов
        except:
            pass
            
    await message.answer(f"✅ Рассылка завершена!\nУспешно отправлено: {count} чел.", reply_markup=get_admin_reports_keyboard())
    await state.set_state(None)

@router.message(F.text == "← На главную")
async def back_to_main(message: Message, state: FSMContext):
    await state.clear()
    await cmd_start(message, state)

@router.message(Command("status"))
async def check_status(message: Message):
    if not message.bot: return
    now_moscow = datetime.now(MOSCOW_TZ)
    await message.answer(f"✅ Бот работает!\n• Время (МСК): {now_moscow.strftime('%H:%M:%S')}\n• Активных заказов: {len(orders)}\n• Админы: {len(ADMIN_IDS)}", parse_mode="Markdown")

async def main():
    models.init_db()
    # Load users from DB
    try:
        all_users = models.get_all_users()
        for u in all_users:
            if u.name:
                user_names[u.user_id] = u.name
            if u.address:
                user_addresses[u.user_id] = u.address
    except Exception as e:
        logger.error(f"Error loading users from DB: {e}")

    keep_alive()
    bot = Bot(token=TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    logger.info("☕️ КОФЕ-БОТ ЗАПУЩЕН")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
