from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes
from core.conversation import handle_message, handle_callback, handle_start, handle_image_reference
from storage.database import update_session, get_user_by_telegram_id
from dotenv import load_dotenv
import os
import requests as req

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    
    if args:
        bot_token = args[0]
        telegram_id = str(update.effective_user.id)
        
        result = await handle_start(bot_token, telegram_id)
        await update.message.reply_text(result)
    else:
        await update.message.reply_text(
            "Welcome to PostGenie AI\n\n"
            "I create professional promotional posters for your business.\n\n"
            "To get started, sign up at our website and "
            "use your unique bot link to connect your account."
        )

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = str(update.effective_user.id)
    message_text = update.message.text
    
    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action="typing"
    )
    
    try:
        response = await handle_message(telegram_id, message_text)
    except Exception as e:
        print(f"Error in handle_message: {e}")
        await update.message.reply_text("Something went wrong. Please try again.")
        return
    
    if response["type"] == "text":
        await update.message.reply_text(response["content"])
    
    elif response["type"] == "image":
        if response.get("confirmation"):
            await update.message.reply_text(response["confirmation"])

        image_path = response.get("image_path")
        image_url  = response.get("image_url")

        try:
            if image_path and os.path.exists(image_path):
                # Send directly from local file — no Supabase upload needed
                with open(image_path, "rb") as f:
                    file_bytes = f.read()

                await context.bot.send_document(
                    chat_id=update.effective_chat.id,
                    document=file_bytes,
                    filename="PostGenie_Poster.png",
                    caption=f"{response['caption']}\n\n{response['hashtags']}",
                )
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=file_bytes,
                    caption="Preview (full quality file sent above)",
                )
                # Delete local file after sending
                try:
                    os.remove(image_path)
                except Exception:
                    pass

            elif image_url:
                # Fallback: URL-based sending (legacy path)
                img_data = req.get(image_url).content
                temp_path = "temp_send.png"
                with open(temp_path, "wb") as f:
                    f.write(img_data)
                with open(temp_path, "rb") as f:
                    await context.bot.send_document(
                        chat_id=update.effective_chat.id,
                        document=f,
                        filename="PostGenie_Poster.png",
                        caption=f"{response['caption']}\n\n{response['hashtags']}",
                    )
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=image_url,
                    caption="Preview (full quality file sent above)",
                )
                if os.path.exists(temp_path):
                    os.remove(temp_path)

        except Exception as e:
            print(f"Send error: {e}")
            if image_url:
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=image_url,
                    caption=f"{response['caption']}\n\n{response['hashtags']}",
                )
        
        keyboard = [
            [
                InlineKeyboardButton("Yes, I am satisfied", callback_data="post_yes"),
                InlineKeyboardButton("No, change/regenerate", callback_data="post_no"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(
            "Are you satisfied with the poster you received?",
            reply_markup=reply_markup
        )
    
    elif response["type"] == "error":
        await update.message.reply_text(response["content"])


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle reference images sent by the user."""
    telegram_id = str(update.effective_user.id)

    # get the caption (extra instructions) if any
    extra_request = update.message.caption or ""

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action="typing"
    )

    await update.message.reply_text(
        "Got your reference image! Analyzing the style...\n"
        "I'll create an improved version for you."
    )

    # download the highest quality photo Telegram sends
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    temp_ref_path = f"ref_{telegram_id}.jpg"

    try:
        await file.download_to_drive(temp_ref_path)
    except Exception as e:
        print(f"Photo download error: {e}")
        await update.message.reply_text(
            "Sorry, I couldn't download your image. Please try again."
        )
        return

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action="upload_photo"
    )

    try:
        response = await handle_image_reference(telegram_id, temp_ref_path, extra_request)
    except Exception as e:
        print(f"Error in handle_image_reference: {e}")
        await update.message.reply_text("Something went wrong. Please try again.")
        return
    finally:
        if os.path.exists(temp_ref_path):
            os.remove(temp_ref_path)

    if response["type"] == "text":
        await update.message.reply_text(response["content"])

    elif response["type"] == "image":
        if response.get("confirmation"):
            await update.message.reply_text(response["confirmation"])

        image_path = response.get("image_path")
        image_url  = response.get("image_url")

        try:
            if image_path and os.path.exists(image_path):
                # Send directly from local file — no Supabase upload needed
                with open(image_path, "rb") as f:
                    file_bytes = f.read()

                await context.bot.send_document(
                    chat_id=update.effective_chat.id,
                    document=file_bytes,
                    filename="PostGenie_Poster.png",
                    caption=f"{response['caption']}\n\n{response['hashtags']}",
                )
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=file_bytes,
                    caption="Preview (full quality file sent above)",
                )
                # Delete local file after sending
                try:
                    os.remove(image_path)
                except Exception:
                    pass

            elif image_url:
                # Fallback: URL-based sending (legacy path)
                img_data = req.get(image_url).content
                temp_path = "temp_send.png"
                with open(temp_path, "wb") as f:
                    f.write(img_data)
                with open(temp_path, "rb") as f:
                    await context.bot.send_document(
                        chat_id=update.effective_chat.id,
                        document=f,
                        filename="PostGenie_Poster.png",
                        caption=f"{response['caption']}\n\n{response['hashtags']}",
                    )
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=image_url,
                    caption="Preview (full quality file sent above)",
                )
                if os.path.exists(temp_path):
                    os.remove(temp_path)

        except Exception as e:
            print(f"Send error: {e}")
            if image_url:
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=image_url,
                    caption=f"{response['caption']}\n\n{response['hashtags']}",
                )

        keyboard = [
            [
                InlineKeyboardButton("Yes, I am satisfied", callback_data="post_yes"),
                InlineKeyboardButton("No, change/regenerate", callback_data="post_no"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(
            "Are you satisfied with the poster you received?",
            reply_markup=reply_markup
        )

    elif response["type"] == "error":
        await update.message.reply_text(response["content"])

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    telegram_id = str(query.from_user.id)
    callback_data = query.data
    
    if callback_data == "post_yes":
        response = await handle_callback(telegram_id, "post_yes")
        try:
            await query.edit_message_text(response)
        except Exception:
            pass
    
    elif callback_data == "post_no":
        user = get_user_by_telegram_id(telegram_id)
        if user:
            update_session(telegram_id, user_id=user["id"], state="awaiting_feedback")
        
        try:
            await query.edit_message_text(
                "Tell me what to change about the poster.\n\n"
                "For example:\n"
                "- \"make it brighter\"\n"
                "- \"change the color scheme to red\"\n"
                "- \"add a Diwali theme\"\n\n"
                "I'll keep the original idea and apply your changes."
            )
        except Exception:
            pass

def run_bot():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    app.add_handler(CallbackQueryHandler(button_handler))

    print("Bot is running...")
    app.run_polling()