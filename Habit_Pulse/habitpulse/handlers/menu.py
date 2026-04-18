# -*- coding: utf-8 -*-
import re
from pathlib import Path

from telegram import InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from habitpulse.database import Database
from habitpulse.keyboards import (
    MENU_ABOUT,
    MENU_DAY,
    MENU_HABITS,
    MENU_PROGRESS,
    about_keyboard,
    achievements_keyboard,
    back_to_menu_keyboard,
    back_to_day_result_keyboard,
    day_habits_keyboard,
    day_result_keyboard,
    habit_delete_confirm_keyboard,
    habit_detail_keyboard,
    habits_keyboard,
    main_menu_keyboard,
    main_menu_reply_keyboard,
    progress_keyboard,
    rescue_day_keyboard,
    rescue_done_keyboard,
)
from habitpulse.services.habits import HabitService
from habitpulse.services.notifications import NotificationService
from habitpulse.services.progress import ProgressService


LOGO_PATH = Path(__file__).resolve().parents[2] / "image" / "logo.png"


def send_main_menu() -> ReplyKeyboardMarkup:
    return main_menu_reply_keyboard()


def queue_achievement_notice(context: ContextTypes.DEFAULT_TYPE, titles: list[str]) -> None:
    if not titles:
        return
    pending = context.user_data.get("pending_achievement_titles", [])
    for title in titles:
        if title not in pending:
            pending.append(title)
    context.user_data["pending_achievement_titles"] = pending


def build_main_menu_text(context: ContextTypes.DEFAULT_TYPE) -> str:
    return "Главное меню. Выбери, что хочешь сделать дальше."


async def send_pending_achievement_notice(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    titles = context.user_data.pop("pending_achievement_titles", [])
    if not titles:
        return
    if len(titles) == 1:
        text = f"Вы получили достижение: {titles[0]}"
    else:
        titles_text = "\n".join(f"👑 {title}" for title in titles)
        text = f"Вы получили достижения:\n{titles_text}"
    await context.bot.send_message(chat_id=chat_id, text=text)


ABOUT_TEXT = (
    "ℹ️ О боте HabitPulse\n\n"
    "HabitPulse помогает выстраивать полезные привычки и постепенно убирать те, которые мешают.\n"
    "С ним проще держать ритм, замечать свой прогресс и не бросать после сложных дней.\n\n"
    "Что умеет бот:\n"
    "• помогает создавать полезные и негативные привычки;\n"
    "• напоминает о привычках в удобное время;\n"
    "• показывает прогресс, серии дней и достижения;\n"
    "• поддерживает, если день получился сложным;\n"
    "• предлагает маленький шаг, чтобы не выпадать из ритма;\n"
    "• помогает помнить, ради чего ты начал.\n\n"
    "Создатели: 404: Команда не найдена\n"
    "Версия: 1.69"
)


def _database(context: ContextTypes.DEFAULT_TYPE) -> Database:
    return context.application.bot_data["db"]


def _habit_service(context: ContextTypes.DEFAULT_TYPE) -> HabitService:
    return HabitService(_database(context))


def _valid_time(value: str) -> bool:
    parts = value.split(":")
    if len(parts) != 2 or not all(part.isdigit() for part in parts):
        return False
    hour, minute = map(int, parts)
    return 0 <= hour <= 23 and 0 <= minute <= 59


def _parse_day_amount(value: str, habit: dict) -> int | None:
    normalized = value.strip().lower().replace(",", ".")
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([\w\u0400-\u04ff.]*)", normalized)
    if not match:
        return None

    number = float(match.group(1))
    unit = match.group(2)
    if number < 0:
        return None

    metric = ""
    try:
        metric = HabitService.__new__(HabitService)._contextual_period(habit).lower()
    except Exception:
        metric = str(habit.get("target_period") or "").lower()

    is_time_habit = any(word in metric for word in ("мин", "час", "ч."))
    hour_units = ("ч", "ч.", "час", "часа", "часов")
    minute_units = ("мин", "мин.", "минут", "минута", "минуты")

    if unit in hour_units:
        return int(round(number * 60))
    if unit in minute_units:
        return int(round(number))
    if unit:
        return None
    if is_time_habit:
        return int(round(number))
    return int(round(number))


async def _safe_answer(query, text: str | None = None, show_alert: bool = False) -> None:
    try:
        await query.answer(text=text, show_alert=show_alert)
    except BadRequest as error:
        message = str(error)
        if "Query is too old" not in message and "query id is invalid" not in message:
            raise


def _clear_time_edit_state(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("editing_habit_time_id", None)
    context.user_data.pop("editing_habit_time_prompt_id", None)
    context.user_data.pop("logging_day_value_id", None)
    context.user_data.pop("logging_day_value_prompt_id", None)


async def _delete_saved_confirmation(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    confirmation_message_id = context.user_data.pop("saved_confirmation_message_id", None)
    if not confirmation_message_id:
        return
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=confirmation_message_id)
    except BadRequest:
        return


async def _delete_creation_confirmation(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    confirmation_message_id = context.user_data.pop("creation_confirmation_message_id", None)
    if not confirmation_message_id:
        return
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=confirmation_message_id)
    except BadRequest:
        return


async def _delete_welcome_photo(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    welcome_photo_message_id = context.user_data.pop("welcome_photo_message_id", None)
    if not welcome_photo_message_id:
        return
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=welcome_photo_message_id)
    except BadRequest:
        return


async def _delete_message_if_possible(update: Update) -> None:
    if not update.message:
        return
    try:
        await update.message.delete()
    except BadRequest:
        return


async def _render_navigation_screen(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    text: str,
    reply_markup,
) -> None:
    message_id = context.user_data.get("navigation_message_id")
    if message_id:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
        except BadRequest:
            pass

    sent = await context.bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=reply_markup,
    )
    context.user_data["navigation_message_id"] = sent.message_id


async def _edit_habit_time_prompt(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    text: str,
    reply_markup: InlineKeyboardMarkup,
) -> bool:
    prompt_message_id = context.user_data.get("editing_habit_time_prompt_id")
    if not prompt_message_id:
        return False
    try:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=prompt_message_id,
            text=text,
            reply_markup=reply_markup,
        )
        return True
    except BadRequest as error:
        if "message to edit not found" in str(error):
            return False
        raise


async def _edit_day_value_prompt(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    text: str,
    reply_markup: InlineKeyboardMarkup,
) -> bool:
    prompt_message_id = context.user_data.get("logging_day_value_prompt_id")
    if not prompt_message_id:
        return False
    try:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=prompt_message_id,
            text=text,
            reply_markup=reply_markup,
        )
        return True
    except BadRequest as error:
        if "message to edit not found" in str(error):
            return False
        raise


async def _send_main_menu_screen(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    await send_pending_achievement_notice(context, chat_id)
    await _render_navigation_screen(
        context,
        chat_id,
        text=build_main_menu_text(context),
        reply_markup=main_menu_reply_keyboard(),
    )


async def _send_habits_screen(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> None:
    habits = _habit_service(context).get_active_habits(user_id)
    if not habits:
        await _render_navigation_screen(
            context,
            chat_id,
            text="Пока нет активных привычек. Через кнопку «Создать» можно добавить воду, сон, спорт, чтение, учёбу или свою привычку.",
            reply_markup=back_to_menu_keyboard(),
        )
        return

    await _render_navigation_screen(
        context,
        chat_id,
        text="Вот твои активные привычки. Открой любую, чтобы посмотреть прогресс или отметить результат.",
        reply_markup=habits_keyboard(habits),
    )


async def _send_progress_screen(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    telegram_id: int,
    username: str | None,
    first_name: str | None,
) -> None:
    db = _database(context)
    db.ensure_user(
        telegram_id=telegram_id,
        username=username,
        first_name=first_name,
    )
    progress = ProgressService(db).build_progress_text(telegram_id)
    await _render_navigation_screen(
        context,
        chat_id,
        text=progress,
        reply_markup=progress_keyboard(),
    )


async def _send_achievements_screen(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    telegram_id: int,
    username: str | None,
    first_name: str | None,
) -> None:
    db = _database(context)
    db.ensure_user(
        telegram_id=telegram_id,
        username=username,
        first_name=first_name,
    )
    achievements = ProgressService(db).build_achievements_text(telegram_id)
    await _render_navigation_screen(
        context,
        chat_id,
        text=achievements,
        reply_markup=achievements_keyboard(),
    )


async def _send_day_screen(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> None:
    habits = _habit_service(context).get_active_habits(user_id)
    if not habits:
        await _render_navigation_screen(
            context,
            chat_id,
            text="Сейчас нет активных привычек для подведения итогов дня.",
            reply_markup=back_to_menu_keyboard(),
        )
        return

    await _render_navigation_screen(
        context,
        chat_id,
        text="Выбери привычку, по которой хочешь вручную отметить успех, пропуск или заполнить данные за день.",
        reply_markup=day_habits_keyboard(habits),
    )


async def _send_about_screen(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    await _render_navigation_screen(
        context,
        chat_id,
        text=ABOUT_TEXT,
        reply_markup=about_keyboard(),
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = _database(context)
    db.ensure_user(
        telegram_id=update.effective_user.id,
        username=update.effective_user.username,
        first_name=update.effective_user.first_name,
    )
    _clear_time_edit_state(context)

    caption = (
        "Привет. Я помогу тебе выстраивать полезные привычки и постепенно убирать те, которые мешают, в удобном и спокойном ритме.\n"
        "Со мной проще не только начать, но и продолжать: с напоминаниями, поддержкой и понятной картиной прогресса.\n\n"
        "Если хочешь начать, нажимай кнопку «Создать»."
    )

    if LOGO_PATH.exists():
        with LOGO_PATH.open("rb") as logo_file:
            welcome_photo = await update.message.reply_photo(
                photo=logo_file,
                caption=caption,
                reply_markup=main_menu_reply_keyboard(),
            )
            context.user_data["welcome_photo_message_id"] = welcome_photo.message_id
        return

    await update.message.reply_text(caption, reply_markup=main_menu_reply_keyboard())


async def handle_reply_menu_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if not update.message or not update.message.text:
        return False

    text = update.message.text.strip()
    if text == MENU_HABITS:
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, update.effective_chat.id)
        await _delete_creation_confirmation(context, update.effective_chat.id)
        await _delete_welcome_photo(context, update.effective_chat.id)
        await _send_habits_screen(context, update.effective_chat.id, update.effective_user.id)
        return True
    if text == MENU_PROGRESS:
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, update.effective_chat.id)
        await _delete_creation_confirmation(context, update.effective_chat.id)
        await _delete_welcome_photo(context, update.effective_chat.id)
        await _send_progress_screen(
            context,
            update.effective_chat.id,
            update.effective_user.id,
            update.effective_user.username,
            update.effective_user.first_name,
        )
        return True
    if text == MENU_DAY:
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, update.effective_chat.id)
        await _delete_creation_confirmation(context, update.effective_chat.id)
        await _delete_welcome_photo(context, update.effective_chat.id)
        await _send_day_screen(context, update.effective_chat.id, update.effective_user.id)
        return True
    if text == MENU_ABOUT:
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, update.effective_chat.id)
        await _delete_creation_confirmation(context, update.effective_chat.id)
        await _delete_welcome_photo(context, update.effective_chat.id)
        await _send_about_screen(context, update.effective_chat.id)
        return True

    return False


async def menu_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    action = query.data.split(":")[1]

    if action == "root":
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, query.message.chat_id)
        await _delete_creation_confirmation(context, query.message.chat_id)
        await _delete_welcome_photo(context, query.message.chat_id)
        try:
            await query.message.delete()
        except BadRequest:
            try:
                await query.edit_message_reply_markup(reply_markup=None)
            except BadRequest:
                pass
        await _send_main_menu_screen(context, query.message.chat_id)
        return

    if query.message.photo:
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, query.message.chat_id)
        await _delete_creation_confirmation(context, query.message.chat_id)
        await _delete_welcome_photo(context, query.message.chat_id)
        if action == "habits":
            await _send_habits_screen(context, query.message.chat_id, query.from_user.id)
            return
        if action == "progress":
            await _send_progress_screen(
                context,
                query.message.chat_id,
                query.from_user.id,
                query.from_user.username,
                query.from_user.first_name,
            )
            return
        if action == "achievements":
            await _send_achievements_screen(
                context,
                query.message.chat_id,
                query.from_user.id,
                query.from_user.username,
                query.from_user.first_name,
            )
            return
        if action == "day":
            await _send_day_screen(context, query.message.chat_id, query.from_user.id)
            return
        if action == "about":
            await _send_about_screen(context, query.message.chat_id)
            return

    await _delete_welcome_photo(context, query.message.chat_id)

    if action == "habits":
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, query.message.chat_id)
        await _delete_creation_confirmation(context, query.message.chat_id)
        habits = _habit_service(context).get_active_habits(query.from_user.id)
        if not habits:
            await query.edit_message_text(
                "Пока нет активных привычек. Через кнопку «Создать» можно добавить воду, сон, спорт, чтение, учёбу или свою привычку.",
                reply_markup=back_to_menu_keyboard(),
            )
            return

        await query.edit_message_text(
            "Вот твои активные привычки. Открой любую, чтобы посмотреть прогресс или отметить результат.",
            reply_markup=habits_keyboard(habits),
        )
        return

    if action == "progress":
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, query.message.chat_id)
        await _delete_creation_confirmation(context, query.message.chat_id)
        db = _database(context)
        db.ensure_user(
            telegram_id=query.from_user.id,
            username=query.from_user.username,
            first_name=query.from_user.first_name,
        )
        progress = ProgressService(db).build_progress_text(query.from_user.id)
        await query.edit_message_text(progress, reply_markup=progress_keyboard())
        return

    if action == "achievements":
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, query.message.chat_id)
        await _delete_creation_confirmation(context, query.message.chat_id)
        db = _database(context)
        db.ensure_user(
            telegram_id=query.from_user.id,
            username=query.from_user.username,
            first_name=query.from_user.first_name,
        )
        achievements = ProgressService(db).build_achievements_text(query.from_user.id)
        await query.edit_message_text(achievements, reply_markup=achievements_keyboard())
        return

    if action == "day":
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, query.message.chat_id)
        await _delete_creation_confirmation(context, query.message.chat_id)
        habits = _habit_service(context).get_active_habits(query.from_user.id)
        if not habits:
            await query.edit_message_text(
                "Сейчас нет активных привычек для подведения итогов дня.",
                reply_markup=back_to_menu_keyboard(),
            )
            return

        await query.edit_message_text(
            "Выбери привычку, по которой хочешь вручную отметить успех, пропуск или заполнить данные за день.",
            reply_markup=day_habits_keyboard(habits),
        )
        return

    if action == "about":
        _clear_time_edit_state(context)
        await _delete_saved_confirmation(context, query.message.chat_id)
        await _delete_creation_confirmation(context, query.message.chat_id)
        await query.edit_message_text(ABOUT_TEXT, reply_markup=about_keyboard())


async def open_habit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    _clear_time_edit_state(context)
    await _delete_saved_confirmation(context, query.message.chat_id)
    await _delete_creation_confirmation(context, query.message.chat_id)
    habit_id = int(query.data.split(":")[2])
    habit = _habit_service(context).get_habit(habit_id)
    if not habit:
        await query.edit_message_text("Не удалось найти эту привычку.", reply_markup=back_to_menu_keyboard())
        return

    await query.edit_message_text(
        _habit_service(context).format_habit_card(habit),
        reply_markup=habit_detail_keyboard(habit_id),
    )


async def ask_habit_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    await _delete_saved_confirmation(context, query.message.chat_id)
    await _delete_creation_confirmation(context, query.message.chat_id)
    habit_id = int(query.data.split(":")[2])
    habit = _habit_service(context).get_habit(habit_id)
    if not habit:
        await query.edit_message_text("Не удалось найти эту привычку.", reply_markup=back_to_menu_keyboard())
        return

    context.user_data["editing_habit_time_id"] = habit_id
    context.user_data["editing_habit_time_prompt_id"] = query.message.message_id
    await query.edit_message_text(
        f"Текущее время для привычки «{habit['title']}»: {habit['reminder_time']}.\n\n"
        "Выбери удобное время, когда напоминать тебе об этой привычке.\n"
        "Например: 07:30 утром или 21:15 вечером.",
        reply_markup=back_to_menu_keyboard(),
    )


async def receive_habit_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    habit_id = context.user_data.get("editing_habit_time_id")
    if not habit_id:
        return

    value = update.message.text.strip()
    if not _valid_time(value):
        edited = await _edit_habit_time_prompt(
            context,
            update.effective_chat.id,
            "Я не смог понять время.\n\nНапиши его в формате ЧЧ:ММ, например: 08:00 или 21:30.",
            back_to_menu_keyboard(),
        )
        if not edited:
            await update.effective_chat.send_message(
                "Я не смог понять время.\n\nНапиши его в формате ЧЧ:ММ, например: 08:00 или 21:30.",
                reply_markup=back_to_menu_keyboard(),
            )
        return

    habit = _habit_service(context).update_reminder_time(habit_id, value)
    if not habit:
        edited = await _edit_habit_time_prompt(
            context,
            update.effective_chat.id,
            "Не удалось обновить время привычки.",
            back_to_menu_keyboard(),
        )
        _clear_time_edit_state(context)
        if not edited:
            await update.effective_chat.send_message(
                "Не удалось обновить время привычки.",
                reply_markup=main_menu_reply_keyboard(),
            )
        return

    notification_service: NotificationService = context.application.bot_data["notifications"]
    notification_service.schedule_habit_jobs(context.application, habit)
    edited = await _edit_habit_time_prompt(
        context,
        update.effective_chat.id,
        _habit_service(context).format_habit_card(habit),
        habit_detail_keyboard(habit["id"]),
    )
    _clear_time_edit_state(context)
    confirmation = await update.effective_chat.send_message("Хорошо, сохранил изменения.")
    context.user_data["saved_confirmation_message_id"] = confirmation.message_id
    if not edited:
        await update.effective_chat.send_message(
            _habit_service(context).format_habit_card(habit),
            reply_markup=habit_detail_keyboard(habit["id"]),
        )


async def complete_habit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    _clear_time_edit_state(context)
    habit_id = int(query.data.split(":")[2])
    completion = _habit_service(context).complete_habit(habit_id)
    if not completion:
        await query.edit_message_text("Не удалось завершить привычку.", reply_markup=back_to_menu_keyboard())
        return
    habit, new_achievements = completion
    queue_achievement_notice(context, new_achievements)

    notification_service: NotificationService = context.application.bot_data["notifications"]
    notification_service.remove_habit_jobs(context.application, habit_id)
    await query.edit_message_text(
        f"Привычка «{habit['title']}» отмечена как завершённая.",
        reply_markup=back_to_menu_keyboard(),
    )


async def delete_habit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    _clear_time_edit_state(context)
    await _delete_saved_confirmation(context, query.message.chat_id)
    await _delete_creation_confirmation(context, query.message.chat_id)
    habit_id = int(query.data.split(":")[2])
    habit = _habit_service(context).delete_habit(habit_id)
    if not habit:
        await query.edit_message_text("Не удалось удалить эту привычку.", reply_markup=back_to_menu_keyboard())
        return

    habits = _habit_service(context).get_active_habits(query.from_user.id)
    if not habits:
        await query.edit_message_text(
            f"Привычка «{habit['title']}» удалена.\n\nСейчас у тебя нет активных привычек.",
            reply_markup=back_to_menu_keyboard(),
        )
        return

    await query.edit_message_text(
        f"Привычка «{habit['title']}» удалена.\n\nВот твои текущие привычки:",
        reply_markup=habits_keyboard(habits),
    )


async def confirm_delete_habit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    _clear_time_edit_state(context)
    await _delete_saved_confirmation(context, query.message.chat_id)
    await _delete_creation_confirmation(context, query.message.chat_id)
    habit_id = int(query.data.split(":")[3])
    habit = _habit_service(context).get_habit(habit_id)
    if not habit:
        await query.edit_message_text("Не удалось найти эту привычку.", reply_markup=back_to_menu_keyboard())
        return

    await query.edit_message_text(
        f"Удалить привычку «{habit['title']}»?\n\nЭто действие нельзя отменить.",
        reply_markup=habit_delete_confirm_keyboard(habit_id),
    )


async def choose_day_habit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    _clear_time_edit_state(context)
    await _delete_saved_confirmation(context, query.message.chat_id)
    await _delete_creation_confirmation(context, query.message.chat_id)
    habit_id = int(query.data.split(":")[2])
    habit = _habit_service(context).get_habit(habit_id)
    if not habit:
        await query.edit_message_text("Не удалось найти эту привычку.", reply_markup=back_to_menu_keyboard())
        return

    try:
        await query.edit_message_text(
            f"Отметить день по привычке «{habit['title']}». Что записываем?",
            reply_markup=day_result_keyboard(habit_id),
        )
    except BadRequest as error:
        if "Message is not modified" in str(error):
            return
        raise


async def ask_day_value(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    _clear_time_edit_state(context)
    await _delete_saved_confirmation(context, query.message.chat_id)
    await _delete_creation_confirmation(context, query.message.chat_id)
    habit_id = int(query.data.split(":")[2])
    habit = _habit_service(context).get_habit(habit_id)
    if not habit:
        await query.edit_message_text('Не удалось найти эту привычку.', reply_markup=back_to_menu_keyboard())
        return

    metric = HabitService(_database(context))._metric_label(habit)
    context.user_data["logging_day_value_id"] = habit_id
    context.user_data["logging_day_value_prompt_id"] = query.message.message_id
    await query.edit_message_text(
        f"Данные за день по привычке «{habit['title']}».\n\n"
        f"План на сегодня: {habit['target_value']} {metric}.\n"
        'Напиши, сколько получилось за сегодня. Можно числом или с единицами: 30 минут, 1 час, 1.5 часа.',
        reply_markup=back_to_day_result_keyboard(habit_id),
    )


async def receive_day_value(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    habit_id = context.user_data.get("logging_day_value_id")
    if not habit_id:
        return

    value = update.message.text.strip()
    habit = _habit_service(context).get_habit(habit_id)
    amount = _parse_day_amount(value, habit) if habit else None
    invalid_text = (
        "Я не смог понять данные за день."
        "\n\n"
        "Напиши число или время, например: 30 минут, 1 час или 1.5 часа."
    )
    if amount is None:
        edited = await _edit_day_value_prompt(
            context,
            update.effective_chat.id,
            invalid_text,
            back_to_day_result_keyboard(habit_id),
        )
        if not edited:
            await update.effective_chat.send_message(
                invalid_text,
                reply_markup=back_to_day_result_keyboard(habit_id),
            )
        return

    outcome = _habit_service(context).record_numeric_result(habit_id, amount)
    queue_achievement_notice(context, outcome.new_achievements)
    context.user_data.pop("logging_day_value_id", None)
    context.user_data.pop("logging_day_value_prompt_id", None)

    notification_service: NotificationService = context.application.bot_data["notifications"]
    if outcome.habit["status"] == "completed":
        notification_service.remove_habit_jobs(context.application, outcome.habit["id"])

    if outcome.already_marked:
        confirmation = await update.effective_chat.send_message("За сегодня отметка уже сохранена.")
        context.user_data["saved_confirmation_message_id"] = confirmation.message_id
        return

    message = outcome.text + "\n\n" + _habit_service(context).format_habit_card(outcome.habit)

    if outcome.pending_day_value:
        await update.effective_chat.send_message(
            message,
            reply_markup=back_to_day_result_keyboard(outcome.habit["id"]),
        )
        return

    if "Ничего, поднажмем" in outcome.text:
        await update.effective_chat.send_message(
            message,
            reply_markup=rescue_day_keyboard(outcome.habit["id"]),
        )
        return

    await update.effective_chat.send_message(
        message,
        reply_markup=habit_detail_keyboard(outcome.habit["id"]),
    )

async def log_result(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _delete_saved_confirmation(context, query.message.chat_id)
    await _delete_creation_confirmation(context, query.message.chat_id)
    _, result, habit_id, source = query.data.split(":")
    outcome = _habit_service(context).record_result(int(habit_id), result, source)
    text = outcome.text
    queue_achievement_notice(context, outcome.new_achievements)

    notification_service: NotificationService = context.application.bot_data["notifications"]
    if outcome.habit["status"] == "completed":
        notification_service.remove_habit_jobs(context.application, outcome.habit["id"])

    if outcome.already_marked:
        await _safe_answer(query, "За сегодня отметка уже сохранена.", show_alert=True)
    else:
        await _safe_answer(query, "Результат сохранён.")

    if result == "fail" and not outcome.already_marked:
        await query.edit_message_text(
            text
            + "\n\nЕсли хочешь, я могу предложить очень маленький шаг, чтобы день не ощущался потерянным.",
            reply_markup=rescue_day_keyboard(outcome.habit["id"]),
        )
        return

    await query.edit_message_text(
        text + "\n\n" + _habit_service(context).format_habit_card(outcome.habit),
        reply_markup=habit_detail_keyboard(outcome.habit["id"]),
    )


async def show_rescue_day(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query)
    habit_id = int(query.data.split(":")[2])
    habit = _habit_service(context).get_habit(habit_id)
    if not habit:
        await query.edit_message_text("Не удалось найти эту привычку.", reply_markup=back_to_menu_keyboard())
        return

    suggestion = _habit_service(context).rescue_suggestion(habit)
    message = (
        f"✨ Режим спасения дня для привычки «{habit['title']}».\n\n"
        f"Попробуй вот такой маленький шаг:\n{suggestion}\n\n"
        "Даже маленькое действие помогает не потерять связь с привычкой."
    )
    if habit.get("why_text"):
        message += f"\n\nСейчас для тебя особенно важно: {habit['why_text']}."

    await query.edit_message_text(message, reply_markup=rescue_done_keyboard(habit_id))


async def complete_rescue_day(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await _safe_answer(query, "Маленький шаг тоже считается.")
    habit_id = int(query.data.split(":")[2])
    habit = _habit_service(context).get_habit(habit_id)
    if not habit:
        await query.edit_message_text("Не удалось найти эту привычку.", reply_markup=back_to_menu_keyboard())
        return

    motivation = HabitService(_database(context)).motivation_service.rescue_completion_line(habit.get("why_text"))
    await query.edit_message_text(
        "День не потерян.\n\n"
        + motivation
        + "\n\n"
        + _habit_service(context).format_habit_card(habit),
        reply_markup=habit_detail_keyboard(habit_id),
    )


async def stray_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await handle_reply_menu_button(update, context):
        return
    if context.user_data.get("editing_habit_time_id"):
        await receive_habit_time(update, context)
        return
    if context.user_data.get("logging_day_value_id"):
        await receive_day_value(update, context)
        return
    return


def register_menu_handlers(application: Application) -> None:
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CallbackQueryHandler(menu_router, pattern="^menu:(root|habits|progress|achievements|day|about)$"))
    application.add_handler(CallbackQueryHandler(open_habit, pattern="^habit:open:\\d+$"))
    application.add_handler(CallbackQueryHandler(ask_habit_time, pattern="^habit:time:\\d+$"))
    application.add_handler(CallbackQueryHandler(complete_habit, pattern="^habit:complete:\\d+$"))
    application.add_handler(CallbackQueryHandler(confirm_delete_habit, pattern="^habit:delete:confirm:\\d+$"))
    application.add_handler(CallbackQueryHandler(delete_habit, pattern="^habit:delete:\\d+$"))
    application.add_handler(CallbackQueryHandler(choose_day_habit, pattern="^day:habit:\\d+$"))
    application.add_handler(CallbackQueryHandler(ask_day_value, pattern=r"^day:data:\d+$"))
    application.add_handler(CallbackQueryHandler(log_result, pattern="^log:(success|fail):\\d+:[a-z]+$"))
    application.add_handler(CallbackQueryHandler(show_rescue_day, pattern="^rescue:show:\\d+$"))
    application.add_handler(CallbackQueryHandler(complete_rescue_day, pattern="^rescue:done:\\d+$"))
    application.add_handler(
        MessageHandler(
            filters.Regex(r"^(📊 Привычки|📈 Прогресс|🧾 Отметить день|ℹ️ О боте)$"),
            handle_reply_menu_button,
        )
    )
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, stray_text))
