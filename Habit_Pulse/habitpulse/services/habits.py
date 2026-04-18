from dataclasses import dataclass
from datetime import date

from habitpulse.database import Database
from habitpulse.services.achievements import AchievementService
from habitpulse.services.motivation import MotivationService


@dataclass(slots=True)
class HabitResult:
    habit: dict
    text: str
    new_achievements: list[str]
    already_marked: bool = False
    pending_day_value: bool = False


class HabitService:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.achievement_service = AchievementService(database)
        self.motivation_service = MotivationService(database)

    def create_habit(self, telegram_user, draft: dict) -> tuple[dict, list[str]]:
        user = self.database.ensure_user(
            telegram_id=telegram_user.id,
            username=telegram_user.username,
            first_name=telegram_user.first_name,
        )

        habit = self.database.create_habit(
            user_id=user["id"],
            title=draft["title"],
            kind=draft["kind"],
            reminder_time=draft["reminder_time"],
            why_text=draft.get("why_text"),
            target_value=draft["target_value"],
            target_period=draft["target_period"],
        )

        new_achievements = self.achievement_service.evaluate(user["id"])
        return habit, new_achievements

    def get_active_habits(self, telegram_id: int) -> list[dict]:
        return self.database.list_user_habits(telegram_id, status="active")

    def get_habit(self, habit_id: int) -> dict | None:
        return self.database.get_habit(habit_id)

    def complete_habit(self, habit_id: int) -> tuple[dict, list[str]] | None:
        habit = self.database.complete_habit(habit_id)
        if not habit:
            return None
        user = self.database.get_user_by_habit(habit_id)
        if not user:
            return habit, []
        new_achievements = self.achievement_service.evaluate(user["id"])
        return habit, new_achievements

    def delete_habit(self, habit_id: int) -> dict | None:
        return self.database.delete_habit(habit_id)

    def update_reminder_time(self, habit_id: int, reminder_time: str) -> dict | None:
        return self.database.update_habit_reminder_time(habit_id, reminder_time)

    def _habit_description(self, habit: dict) -> str | None:
        title = str(habit["title"]).lower()
        preset_descriptions = (
            (("учиться", "учёба", "учеба", "уч"), "Эта привычка помогает двигаться вперёд без рывков. Даже спокойный регулярный темп в учёбе даёт очень сильный результат."),
            (("читать", "чтение", "книг", "страниц"), "Чтение хорошо возвращает внимание и даёт ощущение, что день прошёл не только в суете, но и с пользой для себя."),
            (("ложиться спать вовремя", "сон"), "Эта привычка помогает высыпаться, легче вставать и в целом чувствовать себя спокойнее в течение дня."),
            (("заниматься спортом", "спорт", "трен"), "Эта привычка нужна не только для формы. С ней обычно больше энергии, яснее голова и проще держать себя в тонусе."),
            (("гулять", "прогулка", "гуля"), "Прогулки хорошо разгружают голову, помогают переключиться и обычно заметно улучшают самочувствие."),
            (("меньше соцсетей вечером", "соц", "телефон"), "Эта привычка помогает возвращать себе внимание и не отдавать весь день телефону или ленте без остатка."),
            (("не курить", "кур"), "Это важная привычка для здоровья, дыхания и общего самочувствия. Здесь особенно важен не идеал, а постепенное движение."),
            (("меньше фастфуда", "фаст"), "Эта привычка помогает есть чуть осознаннее и не скатываться в быстрые решения, после которых часто нет ни лёгкости, ни энергии."),
            (("меньше мата", "мат"), "Эта привычка помогает говорить спокойнее и чище, а вместе с этим обычно меняется и внутреннее состояние."),
            (("не ложиться поздно", "поздно"), "Она нужна, чтобы не растягивать день до ночи и постепенно возвращать себе более спокойный режим."),
        )

        for keys, description in preset_descriptions:
            if any(key in title for key in keys):
                return description

        if habit["kind"] == "build":
            return (
                "Эта привычка помогает держать свой ритм и спокойно двигаться шаг за шагом. "
                "Даже небольшие, но регулярные действия со временем дают заметный результат."
            )

        return (
            "Эта привычка нужна, чтобы постепенно возвращать себе больше контроля, внимания и внутренней устойчивости. "
            "Здесь важнее не идеальность, а спокойное движение в нужную сторону."
        )

    def _contextual_period(self, habit: dict) -> str:
        period = str(habit.get("target_period") or "").strip()
        if period and period not in {"раз в день", "раза в день"}:
            return period

        title = str(habit["title"]).lower()
        if any(key in title for key in ("учиться", "учёба", "учеба", "уч", "спорт", "трен", "гулять", "прогулка")):
            return "минут в день"
        if any(key in title for key in ("читать", "чтение", "книг", "страниц")):
            return "страниц в день"
        if "вод" in title:
            return "стаканов в день"
        if "кур" in title:
            return "сигарет в день"
        if "фаст" in title or "поздно" in title:
            return "раз в неделю"
        return period or "раз в день"

    def _metric_label(self, habit: dict) -> str:
        period = self._contextual_period(habit)
        if " в " in period:
            return period.split(" в ", 1)[0].strip()
        return period or "единиц"

    def _tracking_target(self, habit: dict) -> tuple[int, str]:
        target_value = int(habit["target_value"] or 0)
        period = self._contextual_period(habit).lower()
        metric_label = self._metric_label(habit)
        if any(word in period for word in ("час", "ч.")):
            return target_value * 60, "минут"
        return target_value, metric_label

    def _is_time_habit(self, habit: dict) -> bool:
        period = self._contextual_period(habit).lower()
        return any(word in period for word in ("мин", "час", "ч."))

    def _format_time_value(self, minutes: int) -> str:
        minutes = int(minutes or 0)
        hours, rest_minutes = divmod(minutes, 60)
        parts: list[str] = []
        if hours:
            parts.append(f"{hours} {self._plural_ru(hours, 'час', 'часа', 'часов')}")
        if rest_minutes or not parts:
            parts.append(f"{rest_minutes} {self._plural_ru(rest_minutes, 'минута', 'минуты', 'минут')}")
        return " ".join(parts)

    @staticmethod
    def _plural_ru(value: int, one: str, few: str, many: str) -> str:
        value = abs(int(value))
        if value % 10 == 1 and value % 100 != 11:
            return one
        if 2 <= value % 10 <= 4 and not 12 <= value % 100 <= 14:
            return few
        return many

    def _format_actual_value(self, habit: dict, value: int) -> str:
        if self._is_time_habit(habit):
            return self._format_time_value(value)
        return f"{value} {self._metric_label(habit)}"

    def _progress_line(self, habit: dict) -> str:
        stats = self.database.habit_value_stats(habit["id"])
        if stats["entries_count"] == 0:
            return "Зафиксировано по факту: пока нет данных"

        lines = [f"Всего по факту: {self._format_actual_value(habit, stats['total_value'])}"]
        if stats["today_value"] > 0:
            lines.append(f"Сегодня по факту: {self._format_actual_value(habit, stats['today_value'])}")
        return "\n".join(lines)

    def format_habit_card(self, habit: dict) -> str:
        kind_label = "Полезная привычка" if habit["kind"] == "build" else "Негативная привычка"
        card = (
            f"📊 Привычка: {habit['title']}\n"
            f"Тип: {kind_label}\n"
            f"План: {habit['target_value']} {self._contextual_period(habit)}\n"
            f"Напоминание: {habit['reminder_time']}\n"
            f"Текущая серия: {habit['streak_current']}\n"
            f"Лучшая серия: {habit['streak_best']}\n"
            f"Успешных дней: {habit['success_count']}\n"
            f"Пропусков: {habit['fail_count']}\n"
            f"{self._progress_line(habit)}"
        )
        description = self._habit_description(habit)
        if description:
            card += f"\n\nОписание: {description}"
        if habit.get("why_text"):
            card += f"\nВажно для тебя: {habit['why_text']}"
        return card

    def rescue_suggestion(self, habit: dict) -> str:
        title = str(habit["title"]).lower()
        if habit["kind"] == "build":
            if "вода" in title:
                return "Выпей 1 стакан воды прямо сейчас."
            if "чит" in title:
                return "Прочитай 1 страницу. Этого уже достаточно, чтобы сохранить ритм."
            if "спорт" in title or "трен" in title:
                return "Сделай 5 минут любого движения: пройтись, размяться или сделать пару упражнений."
            if "сон" in title:
                return "Попробуй лечь сегодня хотя бы на 15 минут раньше."
            if "уч" in title:
                return "Удели привычке всего 5 минут. Маленький шаг тоже считается."
            return f"Сделай самый маленький шаг по привычке «{habit['title']}» хотя бы на 2 минуты."
        if "соц" in title or "телефон" in title:
            return "Убери телефон хотя бы на ближайшие 20 минут и дай себе короткую паузу."
        if "кур" in title:
            return "Продержись следующий 1 час без сигареты. Один короткий отрезок уже важен."
        return (
            f"Выбери один ближайший небольшой участок дня и постарайся удержаться "
            f"по привычке «{habit['title']}» именно в нём."
        )

    def _apply_result_to_habit(
        self,
        *,
        habit: dict,
        user_id: int,
        result: str,
        success_text: str | None = None,
        fail_text: str | None = None,
    ) -> HabitResult:
        streak_current = habit["streak_current"]
        streak_best = habit["streak_best"]
        success_count = habit["success_count"]
        fail_count = habit["fail_count"]
        new_achievements: list[str] = []

        if result == "success":
            streak_current += 1
            streak_best = max(streak_best, streak_current)
            success_count += 1
            text = success_text or (
                "Отлично, записал успешный день."
                if habit["kind"] == "build"
                else "Отлично, сегодня удалось удержаться в своём ритме."
            )
        else:
            streak_current = 0
            fail_count += 1
            text = fail_text or (
                "Сегодня не получилось, и это нормально. Такие дни бывают."
                if habit["kind"] == "build"
                else "Сегодня было сложнее, чем хотелось. Ничего страшного, продолжаем спокойно."
            )

        updated = self.database.update_habit_after_log(
            habit_id=habit["id"],
            streak_current=streak_current,
            streak_best=streak_best,
            success_count=success_count,
            fail_count=fail_count,
            hp_current=None,
            status=habit["status"],
            completed=False,
        )
        comeback = result == "success" and updated["streak_current"] == 1 and updated["fail_count"] > 0
        new_achievements.extend(self.achievement_service.evaluate(user_id, comeback=comeback))
        if result == "success":
            text += "\n\n" + self.motivation_service.success_line(updated["id"], updated["streak_current"])
        else:
            text += "\n\n" + self.motivation_service.support_line(updated["id"], updated["fail_count"])
            purpose_line = self.motivation_service.purpose_line(updated.get("why_text"))
            if purpose_line:
                text += "\n" + purpose_line
        return HabitResult(updated, text, new_achievements)

    def _save_result(
        self,
        *,
        habit: dict,
        user_id: int,
        result: str,
        source: str,
        actual_value: int | None = None,
        success_text: str | None = None,
        fail_text: str | None = None,
    ) -> HabitResult:
        today = date.today().isoformat()
        created = self.database.create_log(
            user_id=user_id,
            habit_id=habit["id"],
            log_date=today,
            result=result,
            source=source,
            actual_value=actual_value,
        )
        if not created:
            return HabitResult(
                habit=habit,
                text="За сегодня отметка уже сохранена.",
                new_achievements=[],
                already_marked=True,
            )

        return self._apply_result_to_habit(
            habit=habit,
            user_id=user_id,
            result=result,
            success_text=success_text,
            fail_text=fail_text,
        )

    def record_result(self, habit_id: int, result: str, source: str) -> HabitResult:
        habit = self.database.get_habit(habit_id)
        if not habit:
            raise ValueError("Habit not found")

        user = self.database.get_user_by_habit(habit_id)
        if not user:
            raise ValueError("User not found")

        today = date.today().isoformat()
        existing_log = self.database.get_log(habit_id, today)
        if existing_log:
            if existing_log["source"] == "value" and existing_log["result"] == "progress":
                self.database.update_log_result(habit_id, today, result)
                success_text = None
                fail_text = None
                if result == "success":
                    current_value = existing_log.get("actual_value") or 0
                    metric_label = self._metric_label(habit)
                    success_text = (
                        f"Сегодня получилось {current_value} {metric_label}. Молодец, ты справился."
                    )
                return self._apply_result_to_habit(
                    habit=habit,
                    user_id=user["id"],
                    result=result,
                    success_text=success_text,
                    fail_text=fail_text,
                )
            return HabitResult(
                habit=habit,
                text="За сегодня отметка уже сохранена.",
                new_achievements=[],
                already_marked=True,
            )

        return self._save_result(
            habit=habit,
            user_id=user["id"],
            result=result,
            source=source,
        )

    def record_numeric_result(self, habit_id: int, actual_value: int) -> HabitResult:
        habit = self.database.get_habit(habit_id)
        if not habit:
            raise ValueError("Habit not found")

        user = self.database.get_user_by_habit(habit_id)
        if not user:
            raise ValueError("User not found")

        today = date.today().isoformat()
        existing_log = self.database.get_log(habit_id, today)
        if existing_log and existing_log["source"] != "value":
            return HabitResult(
                habit=habit,
                text="За сегодня отметка уже сохранена.",
                new_achievements=[],
                already_marked=True,
            )
        if existing_log and existing_log["result"] in ("success", "fail"):
            return HabitResult(
                habit=habit,
                text="За сегодня отметка уже сохранена.",
                new_achievements=[],
                already_marked=True,
            )

        log = self.database.add_value_to_log(
            user_id=user["id"],
            habit_id=habit_id,
            log_date=today,
            amount=actual_value,
        )
        if not log:
            return HabitResult(
                habit=habit,
                text="За сегодня отметка уже сохранена.",
                new_achievements=[],
                already_marked=True,
            )

        total_value = int(log.get("actual_value") or 0)
        metric_label = self._metric_label(habit)
        target_value, metric_label = self._tracking_target(habit)

        if habit["kind"] == "build":
            if total_value < target_value:
                return HabitResult(
                    habit=self.database.get_habit(habit_id) or habit,
                    text=(
                        f"Сегодня уже {total_value} из {target_value} {metric_label}. "
                        "Цель ещё не выполнена — можешь внести данные позже или выбрать успех вручную."
                    ),
                    new_achievements=[],
                    pending_day_value=True,
                )
            self.database.update_log_result(habit_id, today, "success")
            return self._apply_result_to_habit(
                habit=habit,
                user_id=user["id"],
                result="success",
                success_text=(
                    f"Сегодня получилось {total_value} из {target_value} {metric_label}. "
                    "Молодец, ты справился."
                ),
            )

        if total_value > target_value:
            self.database.update_log_result(habit_id, today, "fail")
            return self._apply_result_to_habit(
                habit=habit,
                user_id=user["id"],
                result="fail",
                fail_text=(
                    f"Сегодня уже {total_value} при лимите {target_value} {metric_label}. "
                    "Ничего, поднажмем и все будет сделано."
                ),
            )

        return HabitResult(
            habit=self.database.get_habit(habit_id) or habit,
            text=(
                f"Сегодня пока {total_value} из допустимых {target_value} {metric_label}. "
                "Если на сегодня это всё, можешь выбрать успех вручную позже."
            ),
            new_achievements=[],
            pending_day_value=True,
        )
