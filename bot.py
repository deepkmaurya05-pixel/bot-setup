import logging
import time
import io
import qrcode
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, filters, ContextTypes
)
from config import BOT_TOKEN, ADMIN_IDS
from database import (
    init_db, get_setting, set_setting, add_user, set_premium, is_premium,
    total_users, add_payment_log, get_pending_logs, update_log_status
)

# Enable logging
logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# Conversation states
WAITING_FOR_SCREENSHOT = 1

# Default settings
DEFAULTS = {
    "upi_id": "example@upi",
    "price": "99",
    "premium_name": "Lifetime VIP",
    "premium_link": "https://t.me/your_premium_channel",
    "demo_link": "https://t.me/demo_channel",
    "start_text": "Welcome to Daily Drops!\n\nGet premium access for exclusive content.",
    "start_image": None  # will be set by admin
}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    add_user(user.id, user.username, user.first_name, int(time.time()))
    
    # Get start settings
    start_text = get_setting("start_text", DEFAULTS["start_text"])
    start_image = get_setting("start_image")
    demo_link = get_setting("demo_link", DEFAULTS["demo_link"])
    
    keyboard = [
        [InlineKeyboardButton("💎 Buy Premium", callback_data="buy_premium")],
        [InlineKeyboardButton("🔗 Demo", url=demo_link)],
        [InlineKeyboardButton("❓ How to Purchase", callback_data="how_to_pay")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if start_image:
        await update.message.reply_photo(photo=start_image, caption=start_text, reply_markup=reply_markup)
    else:
        await update.message.reply_text(start_text, reply_markup=reply_markup)

async def how_to_pay_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    # You can customize this message
    how_text = (
        "💳 *How to Purchase Premium:*\n\n"
        "1. Click on 'Buy Premium' button.\n"
        "2. Scan the QR code using any UPI app (Google Pay, PhonePe, Paytm).\n"
        "3. Pay the amount shown.\n"
        "4. After payment, click '✅ Payment Complete' and upload the screenshot.\n"
        "5. Wait for admin approval. You'll get premium access within 24 hours."
    )
    await query.edit_message_text(how_text, parse_mode="Markdown")

async def buy_premium_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    upi_id = get_setting("upi_id", DEFAULTS["upi_id"])
    price = get_setting("price", DEFAULTS["price"])
    premium_name = get_setting("premium_name", DEFAULTS["premium_name"])
    
    # Generate UPI QR code
    upi_string = f"upi://pay?pa={upi_id}&pn=DailyDrops&am={price}&cu=INR"
    qr = qrcode.make(upi_string)
    bio = io.BytesIO()
    qr.save(bio, format='PNG')
    bio.seek(0)
    
    caption = (
        f"💎 *{premium_name}* - ₹{price}\n\n"
        f"📌 *UPI ID:* `{upi_id}`\n"
        "Scan the QR code or pay to above UPI ID.\n\n"
        "After payment, click the button below and upload screenshot."
    )
    keyboard = [[InlineKeyboardButton("✅ Payment Complete", callback_data="payment_complete")]]
    await query.edit_message_caption(
        caption=caption,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    # Also send the QR image (since edit_message_caption can't replace photo)
    # We'll send a new message with QR photo and delete the old one? Simpler: send as new message
    await query.message.reply_photo(photo=bio, caption=caption, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    await query.message.delete()  # remove previous message

async def payment_complete_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("📸 Please send a screenshot of the payment transaction.\n\nSend /cancel to abort.")
    return WAITING_FOR_SCREENSHOT

async def receive_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not update.message.photo:
        await update.message.reply_text("❌ Please send a valid image (screenshot).")
        return WAITING_FOR_SCREENSHOT
    
    photo_file_id = update.message.photo[-1].file_id
    timestamp = int(time.time())
    log_id = add_payment_log(user.id, user.username, photo_file_id, timestamp)
    
    # Notify all admins
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=photo_file_id,
                caption=f"🧾 *New Payment Verification*\nUser: @{user.username or user.first_name} (ID: {user.id})\nLog ID: {log_id}\nTime: {time.ctime(timestamp)}",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("✅ Approve", callback_data=f"approve_{log_id}"),
                     InlineKeyboardButton("❌ Reject", callback_data=f"reject_{log_id}")]
                ])
            )
        except Exception as e:
            logger.error(f"Failed to notify admin {admin_id}: {e}")
    
    await update.message.reply_text("✅ Screenshot received! Admin will verify and grant premium access soon.")
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Payment verification cancelled.")
    return ConversationHandler.END

# --- Admin commands ---
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("⛔ Unauthorized.")
        return
    text = (
        "⚡ *Admin Panel*\n\n"
        "Available commands:\n"
        "`/set_upi [id]` - Set UPI ID\n"
        "`/set_price [amount]` - Set price (e.g., 99)\n"
        "`/set_name [name]` - Set premium plan name\n"
        "`/set_premium_link [link]` - Set premium channel/link\n"
        "`/set_demo_link [link]` - Set demo channel link\n"
        "`/set_start_text [text]` - Set start message\n"
        "`/set_start_image` - Reply to an image to set as start photo\n"
        "`/total_users` - Show total users\n"
        "`/view_logs` - Show pending payment logs\n"
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def set_upi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    if len(context.args) < 1:
        await update.message.reply_text("Usage: `/set_upi yourupi@bank`", parse_mode="Markdown")
        return
    upi = context.args[0]
    set_setting("upi_id", upi)
    await update.message.reply_text(f"✅ UPI ID set to `{upi}`", parse_mode="Markdown")

async def set_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    if len(context.args) < 1:
        await update.message.reply_text("Usage: `/set_price 99`", parse_mode="Markdown")
        return
    price = context.args[0]
    set_setting("price", price)
    await update.message.reply_text(f"✅ Price set to ₹{price}")

async def set_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    name = " ".join(context.args)
    if not name:
        await update.message.reply_text("Usage: `/set_name Lifetime VIP`", parse_mode="Markdown")
        return
    set_setting("premium_name", name)
    await update.message.reply_text(f"✅ Premium plan name set to: {name}")

async def set_premium_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    if len(context.args) < 1:
        await update.message.reply_text("Usage: `/set_premium_link https://t.me/...`", parse_mode="Markdown")
        return
    link = context.args[0]
    set_setting("premium_link", link)
    await update.message.reply_text(f"✅ Premium link set: {link}")

async def set_demo_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    if len(context.args) < 1:
        await update.message.reply_text("Usage: `/set_demo_link https://t.me/...`", parse_mode="Markdown")
        return
    link = context.args[0]
    set_setting("demo_link", link)
    await update.message.reply_text(f"✅ Demo link set: {link}")

async def set_start_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    text = " ".join(context.args)
    if not text:
        await update.message.reply_text("Usage: `/set_start_text Your welcome message`", parse_mode="Markdown")
        return
    set_setting("start_text", text)
    await update.message.reply_text("✅ Start text updated.")

async def set_start_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    if not update.message.reply_to_message or not update.message.reply_to_message.photo:
        await update.message.reply_text("Reply to an image with `/set_start_image`", parse_mode="Markdown")
        return
    file_id = update.message.reply_to_message.photo[-1].file_id
    set_setting("start_image", file_id)
    await update.message.reply_text("✅ Start image updated.")

async def total_users_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    count = total_users()
    await update.message.reply_text(f"👥 Total users: {count}")

async def view_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: return
    logs = get_pending_logs()
    if not logs:
        await update.message.reply_text("No pending payment logs.")
        return
    for log_id, user_id, username, photo_file_id, ts in logs:
        await update.message.reply_photo(
            photo=photo_file_id,
            caption=f"Log ID: {log_id}\nUser: @{username or user_id}\nTime: {time.ctime(ts)}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ Approve", callback_data=f"approve_{log_id}"),
                 InlineKeyboardButton("❌ Reject", callback_data=f"reject_{log_id}")]
            ])
        )

async def handle_admin_approval(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data.startswith("approve_"):
        log_id = int(data.split("_")[1])
        # Get log details from DB
        conn = sqlite3.connect("settings.db")
        c = conn.cursor()
        c.execute("SELECT user_id FROM payment_logs WHERE id = ?", (log_id,))
        row = c.fetchone()
        if row:
            user_id = row[0]
            set_premium(user_id, 1)
            update_log_status(log_id, "approved")
            await query.edit_message_caption(caption=f"✅ Approved! User {user_id} got premium.")
            # Notify user
            try:
                await context.bot.send_message(user_id, "🎉 Congratulations! Your payment is verified. You now have lifetime premium access.")
            except:
                pass
        else:
            await query.edit_message_text("Log not found.")
    elif data.startswith("reject_"):
        log_id = int(data.split("_")[1])
        update_log_status(log_id, "rejected")
        # Get user_id to notify
        conn = sqlite3.connect("settings.db")
        c = conn.cursor()
        c.execute("SELECT user_id FROM payment_logs WHERE id = ?", (log_id,))
        row = c.fetchone()
        if row:
            user_id = row[0]
            try:
                await context.bot.send_message(user_id, "❌ Your payment verification was rejected. Please contact admin or submit again.")
            except:
                pass
        await query.edit_message_caption(caption="❌ Payment rejected.")
    await query.answer()

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    
    # Conversation for payment screenshot
    conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(payment_complete_callback, pattern="^payment_complete$")],
        states={
            WAITING_FOR_SCREENSHOT: [MessageHandler(filters.PHOTO, receive_screenshot), CommandHandler("cancel", cancel)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(conv_handler)
    
    # Command handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CommandHandler("set_upi", set_upi))
    app.add_handler(CommandHandler("set_price", set_price))
    app.add_handler(CommandHandler("set_name", set_name))
    app.add_handler(CommandHandler("set_premium_link", set_premium_link))
    app.add_handler(CommandHandler("set_demo_link", set_demo_link))
    app.add_handler(CommandHandler("set_start_text", set_start_text))
    app.add_handler(CommandHandler("set_start_image", set_start_image))
    app.add_handler(CommandHandler("total_users", total_users_command))
    app.add_handler(CommandHandler("view_logs", view_logs))
    
    # Callback handlers
    app.add_handler(CallbackQueryHandler(how_to_pay_callback, pattern="^how_to_pay$"))
    app.add_handler(CallbackQueryHandler(buy_premium_callback, pattern="^buy_premium$"))
    app.add_handler(CallbackQueryHandler(handle_admin_approval, pattern="^(approve_|reject_)"))
    
    logger.info("Bot started...")
    app.run_polling()

if __name__ == "__main__":
    main()