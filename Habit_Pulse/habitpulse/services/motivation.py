from habitpulse.database import Database


SUCCESS_LINES = [
    "Даже маленький шаг сегодня работает на большую стабильность завтра.",
    "Регулярность важнее идеальности. Ты уже двигаешься в правильную сторону.",
    "Хороший день для привычки. Из таких дней и складывается результат.",
]

SUPPORT_LINES = [
    "Один сложный день не перечеркивает весь путь. Завтра можно спокойно вернуться в ритм.",
    "Неудачный день бывает у всех. Ты не начинаешь с нуля, ты продолжаешь с опытом.",
    "Стабильность строится не на идеальности, а на возвращении после сложных дней.",
]

MORNING_LINES = [
    "Пусть сегодня будет спокойный, посильный шаг в сторону выбранного тобой ритма.",
    "Не нужно идеально. Достаточно просто сделать свой небольшой шаг сегодня.",
    "Один выполненный пункт сегодня - это вклад в уверенность в себе.",
]

REMINDER_LINES = [
    "Если день получился насыщенным, это нормально. Просто отметь результат, когда будет удобно.",
    "Даже короткое касание привычки сегодня лучше, чем ждать идеальный момент.",
    "Ты можешь вернуться к привычке в своем темпе. Я рядом, чтобы поддержать ритм.",
]


class MotivationService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def _pick(self, items: list[str], key: int) -> str:
        return items[key % len(items)]

    def success_line(self, habit_id: int, streak: int) -> str:
        return self._pick(SUCCESS_LINES, habit_id + streak)

    def support_line(self, habit_id: int, fails: int) -> str:
        return self._pick(SUPPORT_LINES, habit_id + fails)

    def purpose_line(self, why_text: str | None) -> str:
        if not why_text:
            return ""
        return f"То, что для тебя важно - {why_text}. К этому можно мягко вернуться уже завтра."

    def rescue_completion_line(self, why_text: str | None) -> str:
        if why_text:
            return f"Хороший возврат в ритм. Ты сделал шаг ради того, что для тебя важно: {why_text}."
        return "Хороший возврат в ритм. Даже маленькое действие помогает не терять опору."

    def morning_line(self, habit_id: int) -> str:
        return self._pick(MORNING_LINES, habit_id)

    def reminder_line(self, habit_id: int) -> str:
        return self._pick(REMINDER_LINES, habit_id)

    def progress_summary_line(self, current_streak: int, active_count: int) -> str:
        if current_streak >= 7:
            return "Ты уже держишь хороший ритм. Важно просто продолжать без лишнего давления."
        if active_count == 0:
            return "Можно начать с одной простой привычки и наращивать темп постепенно."
        return "Даже спокойный стабильный темп дает сильный результат на дистанции."
