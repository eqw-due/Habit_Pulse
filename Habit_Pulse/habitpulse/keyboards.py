# -*- coding: utf-8 -*-
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup


MENU_CREATE = "🚀 Создать"
MENU_HABITS = "📊 Привычки"
MENU_PROGRESS = "📈 Прогресс"
MENU_DAY = "🧾 Отметить день"
MENU_ABOUT = "ℹ️ О боте"

MAIN_MENU_TEXTS = {
    MENU_CREATE,
    MENU_HABITS,
    MENU_PROGRESS,
    MENU_DAY,
}


def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(MENU_CREATE, callback_data="menu:start")],
            [InlineKeyboardButton(MENU_HABITS, callback_data="menu:habits")],
            [InlineKeyboardButton(MENU_PROGRESS, callback_data="menu:progress")],
            [InlineKeyboardButton(MENU_DAY, callback_data="menu:day")],
        ]
    )


def main_menu_reply_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(MENU_CREATE)],
            [KeyboardButton(MENU_HABITS)],
            [KeyboardButton(MENU_PROGRESS)],
            [KeyboardButton(MENU_DAY)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
        input_field_placeholder="Выбери раздел HabitPulse",
    )


def habit_kind_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🌱 Полезная привычка", callback_data="create:kind:build")],
            [InlineKeyboardButton("🛡 Негативная привычка", callback_data="create:kind:quit")],
            [InlineKeyboardButton("✖️ Выйти", callback_data="create:exit")],
        ]
    )


def habit_examples_keyboard(kind: str) -> InlineKeyboardMarkup:
    if kind == "build":
        rows = [
            [InlineKeyboardButton("😴 Сон", callback_data="create:preset:sleep")],
            [InlineKeyboardButton("🏃 Спорт", callback_data="create:preset:sport")],
            [InlineKeyboardButton("📚 Чтение", callback_data="create:preset:reading")],
            [InlineKeyboardButton("🧠 Учёба", callback_data="create:preset:study")],
            [InlineKeyboardButton("🚶 Прогулка", callback_data="create:preset:walk")],
        ]
    else:
        rows = [
            [InlineKeyboardButton("📱 Меньше соцсетей", callback_data="create:preset:social")],
            [InlineKeyboardButton("🚬 Курение", callback_data="create:preset:smoking")],
            [InlineKeyboardButton("🍔 Фастфуд", callback_data="create:preset:fastfood")],
            [InlineKeyboardButton("🤬 Мат", callback_data="create:preset:swearing")],
            [InlineKeyboardButton("🌙 Поздний сон", callback_data="create:preset:latesleep")],
        ]
    rows.append([InlineKeyboardButton("✍️ Своя привычка", callback_data="create:custom")])
    rows.append([InlineKeyboardButton("🔚 Назад", callback_data="create:back:kind")])
    rows.append([InlineKeyboardButton("✖️ Выйти", callback_data="create:exit")])
    return InlineKeyboardMarkup(rows)


def step_keyboard(back_target: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🔚 Назад", callback_data=f"create:back:{back_target}")],
            [InlineKeyboardButton("✖️ Выйти", callback_data="create:exit")],
        ]
    )


def optional_step_keyboard(back_target: str, skip_callback: str, skip_label: str = "Пропустить") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(skip_label, callback_data=skip_callback)],
            [InlineKeyboardButton("🔚 Назад", callback_data=f"create:back:{back_target}")],
            [InlineKeyboardButton("✖️ Выйти", callback_data="create:exit")],
        ]
    )


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("В меню", callback_data="menu:root")]])


def back_to_day_result_keyboard(habit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔚 Назад", callback_data=f"day:habit:{habit_id}")]])


def progress_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎖 Мои достижения", callback_data="menu:achievements")],
            [InlineKeyboardButton("✖️ Выйти", callback_data="menu:root")],
        ]
    )


def achievements_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📈 К прогрессу", callback_data="menu:progress"),
                InlineKeyboardButton(MENU_ABOUT, callback_data="menu:about"),
            ],
            [InlineKeyboardButton("В меню", callback_data="menu:root")],
        ]
    )


def about_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎖 Достижения", callback_data="menu:achievements"),
                InlineKeyboardButton("В меню", callback_data="menu:root"),
            ],
        ]
    )


def habits_keyboard(habits: list[dict]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []
    for habit in habits:
        current_row.append(
            InlineKeyboardButton(f"📌 {habit['title']}", callback_data=f"habit:open:{habit['id']}")
        )
        if len(current_row) == 2:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)
    rows.append([InlineKeyboardButton("✖️ Выйти", callback_data="menu:root")])
    return InlineKeyboardMarkup(rows)


def habit_detail_keyboard(habit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Сегодня получилось", callback_data=f"log:success:{habit_id}:details")],
            [InlineKeyboardButton("⚪ Сегодня не получилось", callback_data=f"log:fail:{habit_id}:details")],
            [InlineKeyboardButton("🕒 Изменить время", callback_data=f"habit:time:{habit_id}")],
            [InlineKeyboardButton("🏁 Завершить привычку", callback_data=f"habit:complete:{habit_id}")],
            [InlineKeyboardButton("🗑 Удалить привычку", callback_data=f"habit:delete:confirm:{habit_id}")],
            [InlineKeyboardButton("🔚 Назад", callback_data="menu:habits")],
            [InlineKeyboardButton("✖️ Выйти", callback_data="menu:root")],
        ]
    )


def habit_delete_confirm_keyboard(habit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🗑 Да, удалить", callback_data=f"habit:delete:{habit_id}"),
                InlineKeyboardButton("🔚 Назад", callback_data=f"habit:open:{habit_id}"),
            ],
            [InlineKeyboardButton("✖️ Выйти", callback_data="menu:root")],
        ]
    )


def day_habits_keyboard(habits: list[dict]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []
    for habit in habits:
        current_row.append(
            InlineKeyboardButton(f"🧾 {habit['title']}", callback_data=f"day:habit:{habit['id']}")
        )
        if len(current_row) == 2:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)
    rows.append([InlineKeyboardButton("✖️ Выйти", callback_data="menu:root")])
    return InlineKeyboardMarkup(rows)


def day_result_keyboard(habit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Успех", callback_data=f"log:success:{habit_id}:day")],
            [InlineKeyboardButton("⚪ Не получилось", callback_data=f"log:fail:{habit_id}:day")],
            [InlineKeyboardButton("📝 Данные за день", callback_data=f"day:data:{habit_id}")],
            [InlineKeyboardButton("✖️ Выйти", callback_data="menu:root")],
        ]
    )


def checkin_keyboard(habit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Сделано", callback_data=f"log:success:{habit_id}:checkin")],
            [InlineKeyboardButton("⚪ Не получилось", callback_data=f"log:fail:{habit_id}:checkin")],
        ]
    )


def rescue_day_keyboard(habit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✨ Спасти день", callback_data=f"rescue:show:{habit_id}")],
            [InlineKeyboardButton("📋 К привычке", callback_data=f"habit:open:{habit_id}")],
            [InlineKeyboardButton("✖️ Выйти", callback_data="menu:root")],
        ]
    )


def rescue_done_keyboard(habit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Сделал маленький шаг", callback_data=f"rescue:done:{habit_id}")],
            [InlineKeyboardButton("📋 К привычке", callback_data=f"habit:open:{habit_id}")],
            [InlineKeyboardButton("✖️ Выйти", callback_data="menu:root")],
        ]
    )
