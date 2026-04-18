from pathlib import Path

from telegram import Update
from telegram.error import BadRequest
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from habitpulse.database import Database
from habitpulse.handlers.menu import build_main_menu_text, handle_reply_menu_button, queue_achievement_notice, send_main_menu, send_pending_achievement_notice
from habitpulse.keyboards import (
    MAIN_MENU_TEXTS,
    MENU_CREATE,
    habit_examples_keyboard,
    habit_kind_keyboard,
    optional_step_keyboard,
    step_keyboard,
)
from habitpulse.services.habits import HabitService
from habitpulse.services.notifications import NotificationService
from habitpulse.states import (
    CANCEL_FALLBACK,
    CHOOSE_KIND,
    CHOOSE_PRESET,
    ENTER_TARGET,
    ENTER_TIME,
    ENTER_TITLE,
    ENTER_WHY,
)


PRESETS = {
    "build": {
        "sleep": {
            "title": "Ложиться спать вовремя",
            "goal_hint": "Например: 5 раз в неделю",
            "prompt_text": "Теперь напиши, в каком ритме хочешь ложиться спать вовремя.",
        },
        "sport": {
            "title": "Заниматься спортом",
            "goal_hint": "Например: 20 минут в день",
            "prompt_text": "Теперь напиши, в каком ритме хочешь заниматься спортом.",
        },
        "reading": {
            "title": "Читать",
            "goal_hint": "Например: 15 страниц в день",
            "prompt_text": "Теперь напиши, в каком ритме хочешь читать.",
        },
        "study": {
            "title": "Учиться",
            "goal_hint": "Например: 30 минут в день",
            "prompt_text": "Теперь напиши, в каком ритме хочешь учиться.",
        },
        "walk": {
            "title": "Гулять",
            "goal_hint": "Например: 30 минут в день",
            "prompt_text": "Теперь напиши, в каком ритме хочешь гулять.",
        },
    },
    "quit": {
        "social": {
            "title": "Меньше соцсетей вечером",
            "goal_hint": "Например: 1 раз в день",
            "prompt_text": "Теперь напиши, как хочешь ограничивать соцсети вечером.",
        },
        "smoking": {
            "title": "Не курить",
            "goal_hint": "Например: 0 сигарет в день",
            "prompt_text": "Теперь напиши, в каком ритме хочешь держаться без курения.",
        },
        "fastfood": {
            "title": "Меньше фастфуда",
            "goal_hint": "Например: 1 раз в неделю",
            "prompt_text": "Теперь напиши, как хочешь ограничивать фастфуд.",
        },
        "swearing": {
            "title": "Меньше мата",
            "goal_hint": "Например: 0 раз в день",
            "prompt_text": "Теперь напиши, как хочешь сокращать мат в речи.",
        },
        "latesleep": {
            "title": "Не ложиться поздно",
            "goal_hint": "Например: 1 срыв в неделю",
            "prompt_text": "Теперь напиши, как хочешь сокращать поздние отходы ко сну.",
        },
    },
}

IMAGE_DIR = Path(__file__).resolve().parents[2] / "image"
SECTION_IMAGES = {
    "build": IMAGE_DIR / "png1.png",
    "quit": IMAGE_DIR / "png2.png",
}


def _habit_service(context: ContextTypes.DEFAULT_TYPE) -> HabitService:
    database: Database = context.application.bot_data["db"]
    return HabitService(database)


def _valid_time(value: str) -> bool:
    parts = value.split(":")
    if len(parts) != 2 or not all(part.isdigit() for part in parts):
        return False
    hour, minute = map(int, parts)
    return 0 <= hour <= 23 and 0 <= minute <= 59


async def _safe_answer(query) -> None:
    try:
        await query.answer()
    except BadRequest as error:
        message = str(error)
        if "Query is too old" not in message and "query id is invalid" not in message:
            raise


async def _delete_welcome_photo(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    welcome_photo_message_id = context.user_data.pop("welcome_photo_message_id", None)
    if not welcome_photo_message_id:
        return
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=welcome_photo_message_id)
    except BadRequest:
        return


async def _delete_navigation_message(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    navigation_message_id = context.user_data.pop("navigation_message_id", None)
    if not navigation_message_id:
        return
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=navigation_message_id)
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


async def _send_tracked_main_menu(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    text: str,
) -> None:
    await _delete_navigation_message(context, chat_id)
    if text == "Главное меню. Выбери, что хочешь сделать дальше.":
        await send_pending_achievement_notice(context, chat_id)
    sent = await context.bot.send_message(
        chat_id=chat_id,
        text=build_main_menu_text(context) if text == "Главное меню. Выбери, что хочешь сделать дальше." else text,
        reply_markup=send_main_menu(),
    )
    context.user_data["navigation_message_id"] = sent.message_id


async def _send_kind_screen(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    await context.bot.send_message(
        chat_id=chat_id,
        text="Давай быстро добавим привычку.\n\nСначала выбери, с чем работаем:",
        reply_markup=habit_kind_keyboard(),
    )


async def _clear_last_prompt(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    prompt_message_id = context.user_data.pop("creation_prompt_message_id", None)
    if not prompt_message_id:
        return
    try:
        await context.bot.delete_message(
            chat_id=chat_id,
            message_id=prompt_message_id,
        )
    except BadRequest as error:
        message = str(error)
        if "message to delete not found" not in message and "message can't be deleted" not in message:
            raise


def _remember_prompt(context: ContextTypes.DEFAULT_TYPE, message_id: int) -> None:
    context.user_data["creation_prompt_message_id"] = message_id


def _build_action_prompt(draft: dict) -> str:
    if draft.get("preset_key"):
        preset = PRESETS[draft["kind"]][draft["preset_key"]]
        prompt_text = preset.get("prompt_text")
        if prompt_text:
            return prompt_text
    if draft["kind"] == "build":
        return f"Теперь напиши, в каком ритме хочешь заниматься привычкой «{draft['title']}»."
    return f"Теперь напиши, как хочешь ограничивать привычку «{draft['title']}»."


def _goal_prompt(draft: dict) -> str:
    if draft.get("preset_key"):
        hint = PRESETS[draft["kind"]][draft["preset_key"]]["goal_hint"]
    elif draft["kind"] == "build":
        hint = "Например: 20 минут в день, 8 стаканов в день или 3 раза в неделю"
    else:
        hint = "Например: 0 раз в день, 1 сигарета в день или 2 срыва в неделю"
    return f"{_build_action_prompt(draft)}\n\n{hint}"


def _why_prompt(kind: str) -> str:
    if kind == "quit":
        return (
            "И последний штрих для опоры.\n\n"
            "Напиши коротко, ради чего ты хочешь сократить эту привычку.\n"
            "Например: чувствовать себя лучше, меньше уставать, быть спокойнее, вернуть себе контроль.\n\n"
            "Если не хочешь заполнять сейчас, просто нажми «Пропустить»."
        )
    return (
        "И последний штрих для мотивации.\n\n"
        "Напиши коротко, зачем тебе нужна эта привычка. "
        "Например: больше энергии, чувствовать себя спокойнее, меньше уставать.\n\n"
        "Если не хочешь заполнять сейчас, просто нажми «Пропустить»."
    )


def _time_prompt() -> str:
    return (
        "Выбери удобное время для напоминания.\n"
        "Например: 07:30 или 21:15"
    )


def _time_error_prompt() -> str:
    return (
        "Я не смог понять время.\n\n"
        "Напиши его в формате ЧЧ:ММ, например: 08:00 или 21:30."
    )


def _default_period_for_draft(draft: dict) -> str | None:
    preset_periods = {
        "sleep": "раз в неделю",
        "sport": "минут в день",
        "reading": "страниц в день",
        "study": "минут в день",
        "walk": "минут в день",
        "social": "раз в день",
        "smoking": "сигарет в день",
        "fastfood": "раз в неделю",
        "swearing": "раз в день",
        "latesleep": "срыв в неделю",
    }
    preset_key = draft.get("preset_key")
    if preset_key:
        return preset_periods.get(preset_key)
    return None


def _parse_goal(raw_value: str, kind: str, default_period: str | None = None) -> tuple[int, str] | None:
    parts = raw_value.strip().split(maxsplit=1)
    if not parts or not parts[0].isdigit():
        return None
    value = int(parts[0])
    period = default_period if len(parts) == 1 and default_period else ("раз в день" if len(parts) == 1 else parts[1].strip())
    if not period:
        return None
    if kind == "quit" and value < 0:
        return None
    if kind == "build" and value <= 0:
        return None
    return value, period


async def _show_kind_screen(query) -> None:
    await query.edit_message_text(
        "Давай быстро добавим привычку.\n\nСначала выбери, с чем работаем:",
        reply_markup=habit_kind_keyboard(),
    )


async def _show_examples_screen(query, kind: str) -> None:
    text = (
        "Выбери полезную привычку из примеров или добавь свою."
        if kind == "build"
        else "Выбери негативную привычку из примеров или добавь свою."
    )
    if query.message.photo:
        await query.delete_message()
        await _send_examples_screen(query.get_bot(), query.message.chat_id, kind)
        return
    await query.edit_message_text(text, reply_markup=habit_examples_keyboard(kind))


async def _send_examples_screen(bot, chat_id: int, kind: str) -> None:
    image_path = SECTION_IMAGES.get(kind)
    text = (
        "Выбери полезную привычку из примеров или добавь свою."
        if kind == "build"
        else "Выбери негативную привычку из примеров или добавь свою."
    )
    if image_path and image_path.exists():
        with image_path.open("rb") as image_file:
            await bot.send_photo(
                chat_id=chat_id,
                photo=image_file,
                caption=text,
                reply_markup=habit_examples_keyboard(kind),
            )
        return
    await bot.send_message(chat_id=chat_id, text=text, reply_markup=habit_examples_keyboard(kind))


async def begin_creation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await _safe_answer(query)
    await _delete_navigation_message(context, query.message.chat_id)
    await _delete_creation_confirmation(context, query.message.chat_id)
    if query.message.photo:
        await _delete_welcome_photo(context, query.message.chat_id)
        context.user_data["draft_habit"] = {}
        await _send_kind_screen(context, query.message.chat_id)
        return CHOOSE_KIND

    try:
        await query.message.delete()
    except BadRequest:
        pass
    await _delete_welcome_photo(context, query.message.chat_id)
    context.user_data["draft_habit"] = {}
    await _send_kind_screen(context, query.message.chat_id)
    return CHOOSE_KIND


async def begin_creation_from_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await _delete_navigation_message(context, update.effective_chat.id)
    await _delete_creation_confirmation(context, update.effective_chat.id)
    await _delete_welcome_photo(context, update.effective_chat.id)
    context.user_data["draft_habit"] = {}
    await _send_kind_screen(context, update.effective_chat.id)
    return CHOOSE_KIND


async def choose_kind(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await _safe_answer(query)
    kind = query.data.split(":")[2]
    context.user_data["draft_habit"] = {"kind": kind}
    try:
        await query.message.delete()
    except BadRequest:
        pass
    await _send_examples_screen(context.bot, query.message.chat_id, kind)
    return CHOOSE_PRESET


async def choose_preset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await _safe_answer(query)
    preset_key = query.data.split(":")[2]
    draft = context.user_data["draft_habit"]
    preset = PRESETS[draft["kind"]][preset_key]
    draft["preset_key"] = preset_key
    draft["title"] = preset["title"]

    if query.message.photo:
        await query.delete_message()
        prompt = await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=_goal_prompt(draft),
            reply_markup=step_keyboard("preset"),
        )
        _remember_prompt(context, prompt.message_id)
        return ENTER_TARGET

    await query.edit_message_text(_goal_prompt(draft), reply_markup=step_keyboard("preset"))
    _remember_prompt(context, query.message.message_id)
    return ENTER_TARGET


async def choose_custom(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await _safe_answer(query)
    if query.message.photo:
        await query.delete_message()
        prompt = await context.bot.send_message(
            chat_id=query.message.chat_id,
            text="Напиши название привычки одним сообщением.\n\nПример: Читать, Учиться, Меньше соцсетей.",
            reply_markup=step_keyboard("preset"),
        )
        _remember_prompt(context, prompt.message_id)
        return ENTER_TITLE

    await query.edit_message_text(
        "Напиши название привычки одним сообщением.\n\nПример: Читать, Учиться, Меньше соцсетей.",
        reply_markup=step_keyboard("preset"),
    )
    _remember_prompt(context, query.message.message_id)
    return ENTER_TITLE


async def _handle_menu_text_during_creation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int | None:
    if not update.message or not update.message.text:
        return None
    text = update.message.text.strip()
    if text == MENU_CREATE:
        context.user_data["draft_habit"] = {}
        await _clear_last_prompt(context, update.effective_chat.id)
        await _delete_navigation_message(context, update.effective_chat.id)
        await _delete_creation_confirmation(context, update.effective_chat.id)
        await _delete_welcome_photo(context, update.effective_chat.id)
        await _send_kind_screen(context, update.effective_chat.id)
        return CHOOSE_KIND
    if text in MAIN_MENU_TEXTS:
        context.user_data.pop("draft_habit", None)
        await _clear_last_prompt(context, update.effective_chat.id)
        await handle_reply_menu_button(update, context)
        return ConversationHandler.END
    return None


async def receive_title(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    navigation_state = await _handle_menu_text_during_creation(update, context)
    if navigation_state is not None:
        return navigation_state
    title = update.message.text.strip()
    if len(title) < 2:
        await update.message.reply_text("Название слишком короткое. Напиши привычку чуть подробнее.")
        return ENTER_TITLE

    draft = context.user_data["draft_habit"]
    draft["title"] = title
    await _clear_last_prompt(context, update.effective_chat.id)
    prompt = await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text=_goal_prompt(draft),
        reply_markup=step_keyboard("title"),
    )
    _remember_prompt(context, prompt.message_id)
    return ENTER_TARGET


async def receive_target(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    navigation_state = await _handle_menu_text_during_creation(update, context)
    if navigation_state is not None:
        return navigation_state
    draft = context.user_data["draft_habit"]
    parsed_goal = _parse_goal(update.message.text.strip(), draft["kind"], _default_period_for_draft(draft))
    if not parsed_goal:
        await _clear_last_prompt(context, update.effective_chat.id)
        prompt = await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=(
                "Лучше написать так: число и понятная частота.\n\n"
                "Примеры: 8 стаканов в день, 20 минут в день, 3 раза в неделю, 1 срыв в неделю."
            ),
            reply_markup=step_keyboard("title"),
        )
        _remember_prompt(context, prompt.message_id)
        return ENTER_TARGET

    draft["target_value"], draft["target_period"] = parsed_goal
    await _clear_last_prompt(context, update.effective_chat.id)
    prompt = await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text=_time_prompt(),
        reply_markup=step_keyboard("target"),
    )
    _remember_prompt(context, prompt.message_id)
    return ENTER_TIME


async def receive_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    navigation_state = await _handle_menu_text_during_creation(update, context)
    if navigation_state is not None:
        return navigation_state
    value = update.message.text.strip()
    if not _valid_time(value):
        await _clear_last_prompt(context, update.effective_chat.id)
        prompt = await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=_time_error_prompt(),
            reply_markup=step_keyboard("target"),
        )
        _remember_prompt(context, prompt.message_id)
        return ENTER_TIME

    draft = context.user_data["draft_habit"]
    draft["reminder_time"] = value

    await _clear_last_prompt(context, update.effective_chat.id)
    prompt = await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text=_why_prompt(draft["kind"]),
        reply_markup=optional_step_keyboard("time", "create:skip:why"),
    )
    _remember_prompt(context, prompt.message_id)
    return ENTER_WHY


async def _finish_creation(context: ContextTypes.DEFAULT_TYPE, chat_id: int, telegram_user) -> int:
    draft = context.user_data["draft_habit"]
    habit_service = _habit_service(context)
    habit, new_achievements = habit_service.create_habit(telegram_user, draft)
    queue_achievement_notice(context, new_achievements)

    notification_service: NotificationService = context.application.bot_data["notifications"]
    notification_service.schedule_habit_jobs(context.application, habit)

    confirmation = await context.bot.send_message(
        chat_id=chat_id,
        text=(
            f"Готово, привычка «{habit['title']}» добавлена.\n"
            f"Буду напоминать в {habit['reminder_time']}.\n"
            f"Твой ритм: {habit['target_value']} {habit['target_period']}."
        ),
        reply_markup=send_main_menu(),
    )
    context.user_data["creation_confirmation_message_id"] = confirmation.message_id
    context.user_data.pop("draft_habit", None)
    context.user_data.pop("creation_prompt_message_id", None)
    return ConversationHandler.END


async def receive_why(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    navigation_state = await _handle_menu_text_during_creation(update, context)
    if navigation_state is not None:
        return navigation_state
    draft = context.user_data["draft_habit"]
    draft["why_text"] = update.message.text.strip()[:220] or None
    await _clear_last_prompt(context, update.effective_chat.id)
    return await _finish_creation(context, update.effective_chat.id, update.effective_user)


async def skip_why(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await _safe_answer(query)
    context.user_data["draft_habit"]["why_text"] = None
    try:
        await query.message.delete()
    except BadRequest:
        pass
    return await _finish_creation(context, query.message.chat_id, query.from_user)


async def cancel_creation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("draft_habit", None)
    query = update.callback_query
    menu_text = "Главное меню. Выбери, что хочешь сделать дальше."
    if query:
        await _safe_answer(query)
        await _clear_last_prompt(context, query.message.chat_id)
        if query.message.photo:
            await query.delete_message()
            await _send_tracked_main_menu(context, query.message.chat_id, menu_text)
        else:
            try:
                await query.message.delete()
            except BadRequest:
                try:
                    await context.bot.delete_message(
                        chat_id=query.message.chat_id,
                        message_id=query.message.message_id,
                    )
                except BadRequest:
                    try:
                        await query.edit_message_reply_markup(reply_markup=None)
                    except BadRequest:
                        pass
            await _send_tracked_main_menu(context, query.message.chat_id, menu_text)
    elif update.message:
        await _send_tracked_main_menu(context, update.effective_chat.id, menu_text)
    return CANCEL_FALLBACK


async def go_back(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await _safe_answer(query)
    target = query.data.split(":")[2]
    draft = context.user_data.get("draft_habit", {})

    if target == "kind":
        context.user_data["draft_habit"] = {}
        if query.message.photo:
            await query.delete_message()
            await _send_kind_screen(context, query.message.chat_id)
        else:
            await _show_kind_screen(query)
        return CHOOSE_KIND

    if target == "preset":
        kind = draft.get("kind", "build")
        try:
            await query.message.delete()
        except BadRequest:
            pass
        await _send_examples_screen(context.bot, query.message.chat_id, kind)
        return CHOOSE_PRESET

    if target == "title":
        await query.edit_message_text(
            "Напиши название привычки одним сообщением.\n\nПример: Читать, Учиться, Меньше соцсетей.",
            reply_markup=step_keyboard("preset"),
        )
        _remember_prompt(context, query.message.message_id)
        return ENTER_TITLE

    if target == "target":
        if draft.get("title"):
            await query.edit_message_text(
                _goal_prompt(draft),
                reply_markup=step_keyboard("title" if not draft.get("preset_key") else "preset"),
            )
            _remember_prompt(context, query.message.message_id)
            return ENTER_TARGET
        kind = draft.get("kind", "build")
        try:
            await query.message.delete()
        except BadRequest:
            pass
        await _send_examples_screen(context.bot, query.message.chat_id, kind)
        return CHOOSE_PRESET

    if target == "time":
        await query.edit_message_text(
            _time_prompt(),
            reply_markup=step_keyboard("target"),
        )
        _remember_prompt(context, query.message.message_id)
        return ENTER_TIME

    await _show_kind_screen(query)
    return CHOOSE_KIND


def build_creation_conversation() -> ConversationHandler:
    back_handler = CallbackQueryHandler(go_back, pattern=r"^create:back:(kind|preset|title|target|time)$")
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(begin_creation, pattern=r"^menu:start$"),
            MessageHandler(filters.Regex(r"^🚀 Создать$"), begin_creation_from_message),
        ],
        states={
            CHOOSE_KIND: [CallbackQueryHandler(choose_kind, pattern=r"^create:kind:(build|quit)$")],
            CHOOSE_PRESET: [
                CallbackQueryHandler(choose_preset, pattern=r"^create:preset:[a-z]+$"),
                CallbackQueryHandler(choose_custom, pattern=r"^create:custom$"),
                back_handler,
            ],
            ENTER_TITLE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_title),
                back_handler,
            ],
            ENTER_TARGET: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_target),
                back_handler,
            ],
            ENTER_TIME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_time),
                back_handler,
            ],
            ENTER_WHY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_why),
                CallbackQueryHandler(skip_why, pattern=r"^create:skip:why$"),
                back_handler,
            ],
        },
        fallbacks=[
            CallbackQueryHandler(cancel_creation, pattern=r"^menu:root$"),
            CallbackQueryHandler(cancel_creation, pattern=r"^create:exit$"),
            CommandHandler("start", cancel_creation),
        ],
        per_message=False,
    )
