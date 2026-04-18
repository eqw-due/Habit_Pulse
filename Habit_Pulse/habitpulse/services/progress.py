from habitpulse.database import Database
from habitpulse.services.achievements import AchievementService
from habitpulse.services.motivation import MotivationService


class ProgressService:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.motivation_service = MotivationService(database)
        self.achievement_service = AchievementService(database)

    def calculate_rank(self, completed_count: int) -> str:
        if completed_count >= 40:
            return "Архитектор привычек"
        if completed_count >= 30:
            return "Хранитель ритма"
        if completed_count >= 20:
            return "Проводник перемен"
        if completed_count >= 15:
            return "Легенда ритма"
        if completed_count >= 10:
            return "Мастер привычек"
        if completed_count >= 6:
            return "Уверенный практик"
        if completed_count >= 3:
            return "Практик"
        if completed_count >= 1:
            return "На старте"
        return "Новичок"

    def build_progress_text(self, telegram_id: int) -> str:
        summary = self.database.user_summary(telegram_id)
        self.achievement_service.evaluate(summary["user"]["id"])
        summary = self.database.user_summary(telegram_id)
        rank = self.calculate_rank(summary["completed_count"])

        current_rhythm = "день подряд" if summary["current_best_streak"] == 1 else "дней подряд"
        best_rhythm = "день подряд" if summary["best_streak"] == 1 else "дней подряд"

        return (
            "📈 Твой прогресс\n\n"
            f"👑 Ранг: {rank}\n"
            "\n"
            f"🌱 Активных привычек: {summary['active_count']}\n"
            f"🏆 Завершённых привычек: {summary['completed_count']}\n\n"
            f"🔥 Текущая серия: {summary['current_best_streak']} {current_rhythm}\n"
            f"✨ Лучшая серия: {summary['best_streak']} {best_rhythm}\n\n"
            "Ты уже прошёл заметный путь. Даже спокойный темп со временем даёт сильный результат."
        )

    def build_achievements_text(self, telegram_id: int) -> str:
        summary = self.database.user_summary(telegram_id)
        self.achievement_service.evaluate(summary["user"]["id"])
        summary = self.database.user_summary(telegram_id)
        earned = {item["code"] for item in self.database.list_achievements(summary["user"]["id"])}
        lines = []
        for code, title in self.achievement_service.all_titles():
            prefix = "👑 " if code in earned else ""
            lines.append(f"{prefix}{title}")
        return "🎖 Мои достижения\n\n" + "\n".join(lines)
