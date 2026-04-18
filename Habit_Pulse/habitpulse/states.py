from telegram.ext import ConversationHandler


CHOOSE_KIND, CHOOSE_PRESET, ENTER_TITLE, ENTER_TARGET, ENTER_TIME, ENTER_WHY = range(6)
CANCEL_FALLBACK = ConversationHandler.END
