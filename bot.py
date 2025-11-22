import sqlite3
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

# --- कॉन्फ़िगरेशन ---
BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN_HERE"
ADMIN_USER_IDS = [123456789, 987654321] # <-- यहाँ अपना एडमिन Telegram ID डालें

# --- डाटाबेस फंक्शन्स ---

def init_db():
    conn = sqlite3.connect('trader_bot.db')
    cursor = conn.cursor()
    # Users टेबल: ID, बैलेंस, और नाम स्टोर करता है
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance REAL DEFAULT 0.0,
            username TEXT
        )
    ''')
    # Transactions टेबल: डिपॉजिट रिक्वेस्ट स्टोर करता है
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            status TEXT DEFAULT 'Pending', -- Pending, Approved, Rejected
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

# यूज़र को डाटाबेस में जोड़ें
def add_user_if_not_exists(user_id, username):
    conn = sqlite3.connect('trader_bot.db')
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (user_id, username))
    conn.commit()
    conn.close()

# --- कीबोर्ड (बटन) परिभाषाएँ ---

# मुख्य मेनू कीबोर्ड (पिछले कोड से)
# ...

# Account Menu Keyboard (नया)
def get_account_menu_keyboard():
    keyboard = [
        [
            InlineKeyboardButton("💰 Balance", callback_data='show_balance'),
            InlineKeyboardButton("➕ Deposit (Add Funds)", callback_data='start_deposit')
        ],
        [
            InlineKeyboardButton("Track Order", callback_data='track_order'),
            InlineKeyboardButton("BACK ⬅️", callback_data='main_menu')
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

# --- कमांड हैंडलर ---

# /start कमांड का जवाब (अपडेटेड)
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    # 1. यूज़र को डाटाबेस में जोड़ें
    add_user_if_not_exists(user.id, user.username)

    # 2. वेलकम मैसेज भेजें
    keyboard = [
        [InlineKeyboardButton("❤️ ACCOUNT", callback_data='account_menu')],
        [InlineKeyboardButton("💖 ORDER NOW", callback_data='main_menu')],
        # ... बाकी बटन ...
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "👋 WELCOME To ORDER SECTION 🌱",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

# --- बटन (CallbackQuery) हैंडलर ---

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # ... पिछले कोड से बाकी बटन हैंडलिंग ...

    query = update.callback_query
    await query.answer() 
    data = query.data

    if data == 'account_menu':
        await query.edit_message_text(
            text="👤 **Your Account Menu**",
            reply_markup=get_account_menu_keyboard(),
            parse_mode='Markdown'
        )
    
    elif data == 'show_balance':
        conn = sqlite3.connect('trader_bot.db')
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (query.from_user.id,))
        balance = cursor.fetchone()[0]
        conn.close()
        
        await query.edit_message_text(
            text=f"💰 **Current Balance:** ₹{balance:.2f}",
            reply_markup=get_account_menu_keyboard(),
            parse_mode='Markdown'
        )

    elif data == 'start_deposit':
        # Deposit प्रक्रिया शुरू करें
        text = "**➕ Deposit Funds**\n\n" \
               "1. **QR Code Scan करें** और राशि जमा करें।\n" \
               "2. पेमेंट के बाद, कृपया हमें **सटीक राशि (Exact Amount)** भेजें जो आपने जमा की है।\n" \
               "3. एडमिन द्वारा अप्रूव होने पर राशि आपके खाते में जुड़ जाएगी।"

        # 1. QR कोड इमेज भेजें
        try:
            await context.bot.send_photo(
                chat_id=query.from_user.id, 
                photo=open('my_qr_code.jpg', 'rb'), # <-- अपनी फ़ाइल का नाम यहाँ बदलें
                caption=text
            )
            # 2. यूज़र को राशि भेजने के लिए कहें
            context.user_data['waiting_for_deposit_amount'] = True
            await query.message.reply_text("कृपया वह **राशि (Amount)** भेजें जो आपने अभी-अभी जमा की है:")
            
        except FileNotFoundError:
             await query.message.reply_text("❌ **ERROR:** QR code image not found. Please contact support.")


# Deposit Amount हैंडलर (यह यूज़र के सादे टेक्स्ट मैसेज को हैंडल करेगा)
async def handle_deposit_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.message.from_user.id
    if context.user_data.get('waiting_for_deposit_amount'):
        try:
            amount = float(update.message.text.strip())
            if amount <= 0:
                raise ValueError
            
            # 1. ट्रांजैक्शन को 'Pending' के रूप में डाटाबेस में स्टोर करें
            conn = sqlite3.connect('trader_bot.db')
            cursor = conn.cursor()
            cursor.execute("INSERT INTO transactions (user_id, amount) VALUES (?, ?)", (user_id, amount))
            transaction_id = cursor.lastrowid
            conn.commit()
            conn.close()

            # 2. यूज़र को कन्फर्मेशन मैसेज भेजें
            await update.message.reply_text(
                f"✅ **Deposit Request Placed!**\n"
                f"Amount: ₹{amount:.2f}\n"
                f"Transaction ID: #{transaction_id}\n\n"
                "एडमिन जल्द ही आपके पेमेंट को चेक करेंगे। धन्यवाद!"
            )
            
            # 3. एडमिन को सूचित करें
            await notify_admin(context, user_id, amount, transaction_id)

            # 4. स्टेटस रीसेट करें
            context.user_data['waiting_for_deposit_amount'] = False

        except ValueError:
            await update.message.reply_text("❌ Invalid amount. कृपया केवल **संख्या (Number)** में राशि भेजें।")
        
# एडमिन को सूचित करें
async def notify_admin(context, user_id, amount, transaction_id):
    user = await context.bot.get_chat(user_id)
    username = f"@{user.username}" if user.username else f"ID: {user_id}"
    
    message = f"🚨 **NEW DEPOSIT REQUEST** 🚨\n" \
              f"User: {username}\n" \
              f"Amount: **₹{amount:.2f}**\n" \
              f"Txn ID: **#{transaction_id}**"
              
    keyboard = [
        [InlineKeyboardButton("✅ Approve", callback_data=f'approve_{transaction_id}_{user_id}_{amount}'),
         InlineKeyboardButton("❌ Reject", callback_data=f'reject_{transaction_id}')]
    ]
    
    for admin_id in ADMIN_USER_IDS:
        await context.bot.send_message(
            chat_id=admin_id, 
            text=message, 
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )


# --- एडमिन कमांड और फंक्शन्स ---

# /traderadmin कमांड हैंडलर
async def trader_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message.from_user.id not in ADMIN_USER_IDS:
        await update.message.reply_text("❌ Access Denied.")
        return

    conn = sqlite3.connect('trader_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, user_id, amount, timestamp FROM transactions WHERE status='Pending' ORDER BY timestamp DESC")
    pending_txns = cursor.fetchall()
    conn.close()

    if not pending_txns:
        await update.message.reply_text("✅ No pending deposit requests.")
        return

    for txn_id, user_id, amount, timestamp in pending_txns:
        # यहाँ यूज़र की जानकारी प्राप्त करें
        user_info = await context.bot.get_chat(user_id)
        username = f"@{user_info.username}" if user_info.username else f"ID: {user_id}"
        
        message = f"💰 **Pending Deposit**\n" \
                  f"User: {username}\n" \
                  f"Amount: **₹{amount:.2f}**\n" \
                  f"Time: {timestamp}\n" \
                  f"Txn ID: **#{txn_id}**"
                  
        keyboard = [
            [InlineKeyboardButton("✅ Approve", callback_data=f'approve_{txn_id}_{user_id}_{amount}'),
             InlineKeyboardButton("❌ Reject", callback_data=f'reject_{txn_id}')]
        ]

        await update.message.reply_text(
            text=message, 
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )

# एडमिन अप्रूव/रिजेक्ट बटन हैंडलर (Admin Approve/Reject Button Handler)
async def admin_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer() 
    
    if query.from_user.id not in ADMIN_USER_IDS:
        await query.edit_message_text("❌ You are not an Admin.")
        return

    action, txn_id_str, user_id_str, *amount_str = query.data.split('_')
    txn_id = int(txn_id_str)
    
    conn = sqlite3.connect('trader_bot.db')
    cursor = conn.cursor()

    if action == 'approve':
        user_id = int(user_id_str)
        amount = float(amount_str[0])
        
        # 1. यूज़र के बैलेंस में राशि जोड़ें
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        
        # 2. ट्रांजैक्शन स्टेटस को 'Approved' पर अपडेट करें
        cursor.execute("UPDATE transactions SET status = 'Approved' WHERE id = ?", (txn_id,))
        conn.commit()
        
        # 3. एडमिन को कन्फर्मेशन दें
        await query.edit_message_text(f"✅ Transaction #{txn_id} Approved. ₹{amount:.2f} added to User ID {user_id} balance.")
        
        # 4. यूज़र को सूचित करें
        await context.bot.send_message(user_id, f"🎉 **Good News!**\nYour deposit of **₹{amount:.2f}** (Txn ID #{txn_id}) has been **Approved** by the Admin! You can now place orders.")

    elif action == 'reject':
        # ट्रांजैक्शन स्टेटस को 'Rejected' पर अपडेट करें
        cursor.execute("UPDATE transactions SET status = 'Rejected' WHERE id = ?", (txn_id,))
        conn.commit()
        
        # एडमिन को कन्फर्मेशन दें और यूज़र को सूचित करें
        await query.edit_message_text(f"❌ Transaction #{txn_id} Rejected.")
        
    conn.close()

# --- मुख्य फ़ंक्शन ---
def main() -> None:
    # डाटाबेस शुरू करें
    init_db() 
    
    application = Application.builder().token(BOT_TOKEN).build()
    
    # कमांड हैंडलर जोड़ें
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("traderadmin", trader_admin)) # नया एडमिन कमांड
    
    # बटन क्लिक हैंडलर जोड़ें
    application.add_handler(CallbackQueryHandler(admin_callback_handler, pattern=r'^(approve|reject)_\d+.*')) # एडमिन बटन के लिए
    application.add_handler(CallbackQueryHandler(button))
    
    # यूज़र मैसेज हैंडलर (डिपॉजिट राशि के लिए)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_deposit_amount))

    # बॉट शुरू करें
    logger.info("Bot Started Polling...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()

