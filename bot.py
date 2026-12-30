
import os
import json
import logging
from pathlib import Path

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

TOKEN = os.getenv("BOT_TOKEN")
USERNAME = "@Malsagoveji"
CONTACT_LINK = "https://t.me/Malsagoveji"

DATA_FILE = Path("groups.json")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def load_groups():
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return []


def save_groups(groups):
    DATA_FILE.write_text(
        json.dumps(groups, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def main_menu():
    keyboard = [
        [InlineKeyboardButton("➕ Добавить эту группу", callback_data="add")],
        [InlineKeyboardButton("📋 Список групп", callback_data="list")],
        [InlineKeyboardButton("✉️ Создать рассылку", callback_data="send")],
    ]
    return InlineKeyboardMarkup(keyboard)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! Я бот для отправки объявлений "
        "в заранее подключённые группы.\n\n"
        "Добавь меня в разрешённую группу, "
        "а затем используй меню.",
        reply_markup=main_menu()
    )


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "add":
        chat = update.effective_chat
        await query.edit_message_text(
            "Чтобы добавить группу, открой эту команду "
            "непосредственно в нужной группе: /addgroup"
        )

    elif query.data == "list":
        groups = load_groups()

        if not groups:
            text = "Список групп пока пуст."
        else:
            text = "Сохранённые группы:\n\n"
            for group in groups:
                text += f"• {group['title']} (ID: {group['id']})\n"

        await query.edit_message_text(text, reply_markup=main_menu())

    elif query.data == "send":
        context.user_data["waiting_message"] = True
        await query.edit_message_text(
            "Напиши текст объявления. "
            "Я покажу предпросмотр перед отправкой."
        )


async def addgroup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    member = await context.bot.get_chat_member(
        chat.id, context.bot.id
    )

    if member.status not in ("administrator", "creator"):
        await update.message.reply_text(
            "Сначала предоставь боту необходимые права."
        )
        return

    groups = load_groups()

    if any(g["id"] == chat.id for g in groups):
        await update.message.reply_text("Эта группа уже добавлена.")
        return

    groups.append({
        "id": chat.id,
        "title": chat.title or str(chat.id)
    })

    save_groups(groups)
    await update.message.reply_text(
        f"Группа «{chat.title}» добавлена!"
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("waiting_message"):
        return

    if update.effective_chat.type != "private":
        return

    context.user_data["waiting_message"] = False

    text = update.message.text
    context.user_data["draft"] = text

    preview = (
        f"{text}\n\n"
        f"Связаться со мной: {CONTACT_LINK}"
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Подтвердить",
                callback_data="confirm"
            ),
            InlineKeyboardButton(
                "❌ Отменить",
                callback_data="cancel"
            )
        ]
    ])

    await update.message.reply_text(
        "ПРЕДПРОСМОТР ОБЪЯВЛЕНИЯ:\n\n" + preview,
        reply_markup=keyboard,
        disable_web_page_preview=True
    )


async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "cancel":
        context.user_data.pop("draft", None)
        await query.edit_message_text("Рассылка отменена.")
        return

    draft = context.user_data.pop("draft", None)

    if not draft:
        await query.edit_message_text("Черновик не найден.")
        return

    groups = load_groups()

    if not groups:
        await query.edit_message_text("Список групп пуст.")
        return

    message = f"{draft}\n\nСвязаться со мной: {CONTACT_LINK}"

    success = 0
    failed = 0

    for group in groups:
        try:
            await context.bot.send_message(
                chat_id=group["id"],
                text=message,
                disable_web_page_preview=True
            )
            success += 1
        except Exception as error:
            logger.warning(
                "Ошибка отправки в %s: %s",
                group["id"], error
            )
            failed += 1

    await query.edit_message_text(
        f"Рассылка завершена!\n\n"
        f"Успешно: {success}\n"
        f"Ошибок: {failed}"
    )


async def post_init(application):
    await application.bot.set_my_commands([
        ("start", "Открыть меню"),
        ("addgroup", "Добавить текущую группу"),
    ])


def main():
    if not TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN в Render.")

    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addgroup", addgroup))
    app.add_handler(CallbackQueryHandler(menu,
        pattern="^(add|list|send)$"))
    app.add_handler(CallbackQueryHandler(confirm,
        pattern="^(confirm|cancel)$"))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        handle_text
    ))

    app.run_polling()


if __name__ == "__main__":
    main()
