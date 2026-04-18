from habitpulse.database import Database


ACHIEVEMENT_DEFINITIONS = {
    "first_habit": ("Первый шаг", "Ты добавил первую привычку."),
    "second_habit": ("Вторая привычка", "У тебя уже две привычки в работе."),
    "triple_habit": ("Три в фокусе", "Ты собрал три привычки в одном ритме."),
    "five_habits": ("Пять направлений", "У тебя уже пять привычек."),
    "active_3": ("В ритме сразу", "Ты держишь сразу три активные привычки."),
    "active_5": ("Система привычек", "У тебя собралась полноценная система привычек."),
    "first_success": ("Первый плюс", "Появился первый успешный день."),
    "success_10": ("Десять удачных дней", "Набралось уже десять успешных дней."),
    "success_30": ("Тридцать удачных дней", "Ты собрал тридцать успешных дней."),
    "success_50": ("Пятьдесят удачных дней", "Пятьдесят успешных дней уже позади."),
    "first_fail": ("Честная отметка", "Ты честно отметил сложный день."),
    "fail_5": ("Честность с собой", "У тебя уже пять честных отметок без самообмана."),
    "streak_3": ("Три дня подряд", "Получилось продержать ритм три дня подряд."),
    "streak_7": ("Неделя в ритме", "Удалось выдержать неделю в ритме."),
    "streak_14": ("Две недели в ритме", "Ты продержался в ритме две недели."),
    "streak_30": ("Месяц в ритме", "Удалось держать привычку целый месяц."),
    "first_completion": ("Первая завершённая", "Ты довёл первую привычку до завершения."),
    "complete_3": ("Три завершения", "У тебя уже три завершённые привычки."),
    "complete_5": ("Пять завершений", "Пять привычек уже завершены."),
    "complete_10": ("Десять завершений", "Ты завершил десять привычек."),
    "comeback": ("Снова в ритме", "Ты вернулся после сложного периода."),
    "current_5": ("Пять дней без срыва", "Сейчас у тебя хороший текущий ритм."),
    "current_10": ("Десять дней без срыва", "Текущая серия уже очень уверенная."),
    "balance": ("Баланс в руках", "Ты и завершаешь старое, и держишь новое."),
    "complete_15": ("Пятнадцать завершений", "У тебя уже пятнадцать завершённых привычек."),
}


class AchievementService:
    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    def _success_rate(stats: dict) -> float:
        attempts = stats["success_total"] + stats["fail_total"]
        if attempts == 0:
            return 0.0
        return stats["success_total"] / attempts

    def grant(self, user_id: int, code: str) -> bool:
        title, description = ACHIEVEMENT_DEFINITIONS[code]
        return self.database.award_achievement(user_id, code, title, description)

    def all_titles(self) -> list[tuple[str, str]]:
        return [(code, data[0]) for code, data in ACHIEVEMENT_DEFINITIONS.items()]

    def evaluate(self, user_id: int, *, comeback: bool = False) -> list[str]:
        stats = self.database.user_progress_by_user_id(user_id)
        success_rate = self._success_rate(stats)
        newly_earned: list[str] = []

        checks = [
            ("first_habit", stats["total_count"] >= 1),
            ("second_habit", stats["total_count"] >= 2),
            ("triple_habit", stats["total_count"] >= 3),
            ("five_habits", stats["total_count"] >= 5),
            ("active_3", stats["active_count"] >= 3 and stats["success_total"] >= 6),
            ("active_5", stats["active_count"] >= 5 and stats["success_total"] >= 15 and success_rate >= 0.65),
            ("first_success", stats["success_total"] >= 1),
            ("success_10", stats["success_total"] >= 15 and success_rate >= 0.65),
            ("success_30", stats["success_total"] >= 40 and stats["best_streak"] >= 7 and success_rate >= 0.7),
            ("success_50", stats["success_total"] >= 60 and stats["completed_count"] >= 3 and success_rate >= 0.75),
            ("first_fail", stats["fail_total"] >= 1),
            ("fail_5", stats["fail_total"] >= 5 and stats["success_total"] >= 5),
            ("streak_3", stats["best_streak"] >= 5),
            ("streak_7", stats["best_streak"] >= 10),
            ("streak_14", stats["best_streak"] >= 18),
            ("streak_30", stats["best_streak"] >= 40),
            ("first_completion", stats["completed_count"] >= 1),
            ("complete_3", stats["completed_count"] >= 4 and stats["success_total"] >= 12),
            ("complete_5", stats["completed_count"] >= 6 and stats["success_total"] >= 20),
            ("complete_10", stats["completed_count"] >= 12 and stats["success_total"] >= 35 and stats["best_streak"] >= 10),
            ("current_5", stats["current_best_streak"] >= 7 and success_rate >= 0.65),
            ("current_10", stats["current_best_streak"] >= 15 and success_rate >= 0.7),
            ("balance", stats["active_count"] >= 3 and stats["completed_count"] >= 3 and stats["success_total"] >= 15),
            ("complete_15", stats["completed_count"] >= 18 and stats["best_streak"] >= 14 and success_rate >= 0.72),
        ]

        if comeback:
            checks.append(("comeback", True))

        for code, reached in checks:
            if reached and self.grant(user_id, code):
                newly_earned.append(ACHIEVEMENT_DEFINITIONS[code][0])

        return newly_earned
