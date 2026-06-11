"""
Telegram Bot Application setup for BharatJobBot.
Contains the ConversationHandler subscription wizard, interactive inline filters, and bot builder.
"""

import logging
from typing import Dict, Any, List
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    AIORateLimiter
)

from config.settings import settings
from core.database import SupabaseDB
from models.job import UserSubscription
from bot.commands import (
    start_command,
    help_command,
    upcoming_command,
    search_command,
    unsubscribe_command
)

logger = logging.getLogger(__name__)

# State constants for subscription conversation wizard
CATEGORY, QUALIFICATION, AGE, RESERVATION = range(4)

# Available choices and database mappings
CATEGORIES = {
    "banking": "Banking / Finance",
    "railway": "Railways (RRB)",
    "civil_services": "UPSC / Civil Services",
    "state_psc": "State PSCs",
    "defence": "Defence / Paramilitary"
}

QUALIFICATIONS = {
    "graduate": "Graduate (B.Sc, B.Tech, B.A, etc.)",
    "12th": "12th Pass (HSC)",
    "10th": "10th Pass (SSC)",
    "postgraduate": "Postgraduate (M.Tech, M.Sc, etc.)"
}

RESERVATIONS = ["General", "OBC", "SC", "ST", "EWS"]

db = SupabaseDB()

# --- Helper Functions ---

def get_checkbox_keyboard(choices: Dict[str, str], selected: List[str], prefix: str, action: str = "next") -> InlineKeyboardMarkup:
    """
    Generate an inline keyboard markup with checkmarks next to selected options.
    """
    keyboard = []
    for key, label in choices.items():
        checkmark = "✅ " if key in selected else "⬜ "
        keyboard.append([InlineKeyboardButton(f"{checkmark}{label}", callback_data=f"{prefix}:{key}")])
    
    # Navigation row
    nav_buttons = []
    if action == "next":
        nav_buttons.append(InlineKeyboardButton("Next ➡️", callback_data=f"{prefix}:done"))
    elif action == "save":
        nav_buttons.append(InlineKeyboardButton("Save and Close 🏁", callback_data=f"{prefix}:done"))
        
    keyboard.append(nav_buttons)
    return InlineKeyboardMarkup(keyboard)

def get_reservation_keyboard(selected: List[str], prefix: str, action: str = "submit") -> InlineKeyboardMarkup:
    """
    Generate an inline keyboard markup for reservations.
    """
    keyboard = []
    for res in RESERVATIONS:
        checkmark = "✅ " if res in selected else "⬜ "
        keyboard.append([InlineKeyboardButton(f"{checkmark}{res}", callback_data=f"{prefix}:{res}")])
        
    nav_buttons = []
    if action == "submit":
        nav_buttons.append(InlineKeyboardButton("Submit and Finish 🏁", callback_data=f"{prefix}:done"))
    elif action == "save":
        nav_buttons.append(InlineKeyboardButton("Save and Close 🏁", callback_data=f"{prefix}:done"))
        
    keyboard.append(nav_buttons)
    return InlineKeyboardMarkup(keyboard)


# --- Subscription Conversation Wizard Handlers ---

async def subscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Entry point for `/subscribe` conversation.
    """
    logger.info(f"User {update.effective_user.id} initiated subscribe wizard.")
    
    # Initialize temporary wizard storage
    context.user_data["temp_sub"] = {
        "categories": [],
        "qualifications": [],
        "age_max": 30,
        "reservations": ["General"]
    }
    
    reply_markup = get_checkbox_keyboard(
        choices=CATEGORIES,
        selected=context.user_data["temp_sub"]["categories"],
        prefix="sub_cat"
    )
    
    await update.message.reply_text(
        "📝 <b>STEP 1: JOB CATEGORIES</b>\n\n"
        "Select the job categories you are interested in. You can select multiple. "
        "Click <b>Next</b> once you are finished.",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )
    return CATEGORY

async def category_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles inline buttons clicked in STEP 1 (Category selection).
    """
    query = update.callback_query
    await query.answer()
    
    data = query.data
    selected = context.user_data["temp_sub"]["categories"]
    
    if data == "sub_cat:done":
        # Check if they selected at least one
        if not selected:
            await query.edit_message_text(
                "⚠️ <b>Please select at least one category to proceed.</b>\n\n"
                "📝 <b>STEP 1: JOB CATEGORIES</b>\n\n"
                "Select the job categories you are interested in:",
                reply_markup=get_checkbox_keyboard(CATEGORIES, selected, "sub_cat"),
                parse_mode="HTML"
            )
            return CATEGORY
            
        # Move to Qualification Step
        reply_markup = get_checkbox_keyboard(
            choices=QUALIFICATIONS,
            selected=context.user_data["temp_sub"]["qualifications"],
            prefix="sub_qual"
        )
        await query.edit_message_text(
            "📝 <b>STEP 2: EDUCATIONAL QUALIFICATIONS</b>\n\n"
            "Select the educational qualifications you hold. You can select multiple. "
            "Click <b>Next</b> once done.",
            reply_markup=reply_markup,
            parse_mode="HTML"
        )
        return QUALIFICATION
        
    # Toggle category
    category_key = data.split(":")[1]
    if category_key in selected:
        selected.remove(category_key)
    else:
        selected.append(category_key)
        
    await query.edit_message_reply_markup(
        reply_markup=get_checkbox_keyboard(CATEGORIES, selected, "sub_cat")
    )
    return CATEGORY

async def qualification_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles inline buttons clicked in STEP 2 (Qualification selection).
    """
    query = update.callback_query
    await query.answer()
    
    data = query.data
    selected = context.user_data["temp_sub"]["qualifications"]
    
    if data == "sub_qual:done":
        if not selected:
            await query.edit_message_text(
                "⚠️ <b>Please select at least one qualification to proceed.</b>\n\n"
                "📝 <b>STEP 2: EDUCATIONAL QUALIFICATIONS</b>\n\n"
                "Select the educational qualifications you hold:",
                reply_markup=get_checkbox_keyboard(QUALIFICATIONS, selected, "sub_qual"),
                parse_mode="HTML"
            )
            return QUALIFICATION
            
        # Move to Age Step
        await query.edit_message_text(
            "📝 <b>STEP 3: AGE LIMITS</b>\n\n"
            "Please type your current age in years (numbers only, e.g. <code>23</code>, <code>28</code>).\n"
            "This filters out vacancies for which you exceed the maximum age limit.",
            parse_mode="HTML"
        )
        return AGE
        
    # Toggle qualification
    qual_key = data.split(":")[1]
    if qual_key in selected:
        selected.remove(qual_key)
    else:
        selected.append(qual_key)
        
    await query.edit_message_reply_markup(
        reply_markup=get_checkbox_keyboard(QUALIFICATIONS, selected, "sub_qual")
    )
    return QUALIFICATION

async def age_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles user text entry representing age in STEP 3.
    """
    age_text = update.message.text.strip()
    try:
        age = int(age_text)
        if not (15 <= age <= 60):
            raise ValueError()
    except ValueError:
        await update.message.reply_text(
            "⚠️ <b>Invalid input.</b> Please enter your age as a number between 15 and 60 (e.g. <code>25</code>):",
            parse_mode="HTML"
        )
        return AGE
        
    context.user_data["temp_sub"]["age_max"] = age
    
    reply_markup = get_reservation_keyboard(
        selected=context.user_data["temp_sub"]["reservations"],
        prefix="sub_res"
    )
    
    await update.message.reply_text(
        "📝 <b>STEP 4: RESERVATION CATEGORY</b>\n\n"
        "Select your reservation category. This determines if you are eligible for age/vacancy exemptions. "
        "Click <b>Submit and Finish</b> to complete your profile.",
        reply_markup=reply_markup,
        parse_mode="HTML"
    )
    return RESERVATION

async def reservation_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handles inline buttons in STEP 4 (Reservation selection & submission).
    """
    query = update.callback_query
    await query.answer()
    
    data = query.data
    selected = context.user_data["temp_sub"]["reservations"]
    
    if data == "sub_res:done":
        # Submission
        telegram_user = query.from_user
        temp_data = context.user_data["temp_sub"]
        
        # Save to database
        user_sub = UserSubscription(
            telegram_id=telegram_user.id,
            username=telegram_user.username,
            full_name=telegram_user.full_name,
            is_active=True,
            filter_categories=temp_data["categories"],
            filter_qualifications=temp_data["qualifications"],
            filter_age_max=temp_data["age_max"],
            filter_reservations=temp_data["reservations"]
        )
        
        await db.upsert_user(user_sub)
        
        # Format filters summary
        cats_formatted = ", ".join([CATEGORIES[c] for c in temp_data["categories"]])
        quals_formatted = ", ".join([QUALIFICATIONS[q] for q in temp_data["qualifications"]])
        res_formatted = ", ".join(temp_data["reservations"])
        
        summary_text = (
            f"🎉 <b>PROFILE SAVED SUCCESSFULLY!</b>\n\n"
            f"You are now subscribed to automated vacancy notifications from BharatJobBot! "
            f"I will alert you as soon as a posting matching your criteria is scraped.\n\n"
            f"📋 <b>Your Filters Summary:</b>\n"
            f"📁 <b>Categories:</b> {cats_formatted}\n"
            f"🎓 <b>Qualifications:</b> {quals_formatted}\n"
            f"🎂 <b>Age:</b> {temp_data['age_max']} years\n"
            f"👥 <b>Reservation Group:</b> {res_formatted}\n\n"
            f"Use the /filter command at any time to adjust these preferences, or /unsubscribe to pause alerts."
        )
        
        await query.edit_message_text(summary_text, parse_mode="HTML")
        return ConversationHandler.END
        
    # Toggle reservation
    res_key = data.split(":")[1]
    if res_key in selected:
        # Prevent completely empty reservations, keep General as base
        if len(selected) > 1:
            selected.remove(res_key)
    else:
        selected.append(res_key)
        
    await query.edit_message_reply_markup(
        reply_markup=get_reservation_keyboard(selected, "sub_res")
    )
    return RESERVATION

async def cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Cancels the subscription setup.
    """
    logger.info(f"User {update.effective_user.id} cancelled subscription wizard.")
    await update.message.reply_text("❌ Setup cancelled. Use /subscribe to start again.")
    return ConversationHandler.END


# --- /filter Command Interactive Dashboard ---

async def filter_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Accesses current filters of user and allows updating via inline buttons.
    """
    telegram_id = update.effective_user.id
    user = await db.get_user(telegram_id)
    
    if not user or not user.is_active:
        await update.message.reply_text(
            "ℹ️ <b>You do not have active filters set up yet.</b>\n"
            "Run <b>/subscribe</b> to create your subscription profile.",
            parse_mode="HTML"
        )
        return
        
    # Save filters in context temporarily to handle editing
    context.user_data["edit_filter"] = {
        "categories": user.filter_categories or [],
        "qualifications": user.filter_qualifications or [],
        "age_max": user.filter_age_max or 30,
        "reservations": user.filter_reservations or ["General"]
    }
    
    await send_filter_dashboard(update.message.reply_text, context.user_data["edit_filter"])

async def send_filter_dashboard(reply_func, edit_dict: Dict[str, Any], query_update=False):
    """
    Helper to render filter dashboard menu.
    """
    cats = ", ".join([CATEGORIES.get(c, c) for c in edit_dict["categories"]]) or "None"
    quals = ", ".join([QUALIFICATIONS.get(q, q) for q in edit_dict["qualifications"]]) or "None"
    res = ", ".join(edit_dict["reservations"]) or "None"
    
    text = (
        f"⚙️ <b>BharatJobBot Alert Filters Dashboard</b>\n\n"
        f"Customize your subscription criteria using the quick links below:\n\n"
        f"📁 <b>Job Categories:</b> {cats}\n"
        f"🎓 <b>Qualifications:</b> {quals}\n"
        f"🎂 <b>Aspirant Age:</b> {edit_dict['age_max']} years\n"
        f"👥 <b>Reservation Category:</b> {res}\n"
    )
    
    keyboard = [
        [
            InlineKeyboardButton("📁 Toggle Categories", callback_data="filt_menu:cat"),
            InlineKeyboardButton("🎓 Toggle Qualifications", callback_data="filt_menu:qual")
        ],
        [
            InlineKeyboardButton("🎂 Edit Age Limit", callback_data="filt_menu:age"),
            InlineKeyboardButton("👥 Toggle Reservations", callback_data="filt_menu:res")
        ],
        [InlineKeyboardButton("✅ Done and Save", callback_data="filt_menu:save")]
    ]
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if query_update:
        await reply_func(text, reply_markup=reply_markup, parse_mode="HTML")
    else:
        await reply_func(text, reply_markup=reply_markup, parse_mode="HTML")

async def dashboard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles callbacks from the filter dashboard menu clicks.
    """
    query = update.callback_query
    await query.answer()
    
    data = query.data
    edit_dict = context.user_data.get("edit_filter")
    if not edit_dict:
        await query.edit_message_text("Session expired. Please run /filter again.")
        return
        
    action = data.split(":")[1]
    
    if action == "save":
        # Save modifications in Supabase
        telegram_id = query.from_user.id
        await db.update_user_filters(telegram_id, {
            "filter_categories": edit_dict["categories"],
            "filter_qualifications": edit_dict["qualifications"],
            "filter_age_max": edit_dict["age_max"],
            "filter_reservations": edit_dict["reservations"]
        })
        
        await query.edit_message_text(
            "✨ <b>Filters updated successfully.</b>\nYour alerts preferences have been applied.",
            parse_mode="HTML"
        )
        return
        
    elif action == "cat":
        # Draw Categories list
        await query.edit_message_text(
            "📁 <b>Modify Categories:</b>\nToggle checkboxes and click Save when done.",
            reply_markup=get_checkbox_keyboard(CATEGORIES, edit_dict["categories"], "filt_cat", "save"),
            parse_mode="HTML"
        )
        
    elif action == "qual":
        # Draw Qualifications list
        await query.edit_message_text(
            "🎓 <b>Modify Qualifications:</b>\nToggle checkboxes and click Save when done.",
            reply_markup=get_checkbox_keyboard(QUALIFICATIONS, edit_dict["qualifications"], "filt_qual", "save"),
            parse_mode="HTML"
        )
        
    elif action == "res":
        # Draw Reservations list
        await query.edit_message_text(
            "👥 <b>Modify Reservations:</b>\nToggle checkboxes and click Save when done.",
            reply_markup=get_reservation_keyboard(edit_dict["reservations"], "filt_res", "save"),
            parse_mode="HTML"
        )
        
    elif action == "age":
        # Switch conversation state or just instruct how to edit age
        # For simplicity in inline menu, we ask them to use the /subscribe wizard for full updates,
        # or we ask them to type their age. Since this is click, we instruct them:
        await query.edit_message_text(
            "🎂 <b>Updating Age Limit:</b>\n\n"
            "To modify your age preference, please run the full <b>/subscribe</b> setup wizard again.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Menu", callback_data="filt_menu:back")]]),
            parse_mode="HTML"
        )

async def dashboard_nav_back_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Navigates back to main dashboard panel.
    """
    query = update.callback_query
    await query.answer()
    
    edit_dict = context.user_data.get("edit_filter")
    if not edit_dict:
        return
        
    await send_filter_dashboard(query.edit_message_text, edit_dict)

async def inline_toggle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handles checkbox toggles under /filter submenus.
    """
    query = update.callback_query
    await query.answer()
    
    data = query.data
    prefix, key = data.split(":")
    
    edit_dict = context.user_data.get("edit_filter")
    if not edit_dict:
        return
        
    if prefix == "filt_cat":
        selected = edit_dict["categories"]
        if key == "done":
            await send_filter_dashboard(query.edit_message_text, edit_dict)
            return
        if key in selected:
            selected.remove(key)
        else:
            selected.append(key)
        await query.edit_message_reply_markup(reply_markup=get_checkbox_keyboard(CATEGORIES, selected, "filt_cat", "save"))
        
    elif prefix == "filt_qual":
        selected = edit_dict["qualifications"]
        if key == "done":
            await send_filter_dashboard(query.edit_message_text, edit_dict)
            return
        if key in selected:
            selected.remove(key)
        else:
            selected.append(key)
        await query.edit_message_reply_markup(reply_markup=get_checkbox_keyboard(QUALIFICATIONS, selected, "filt_qual", "save"))
        
    elif prefix == "filt_res":
        selected = edit_dict["reservations"]
        if key == "done":
            await send_filter_dashboard(query.edit_message_text, edit_dict)
            return
        if key in selected:
            if len(selected) > 1:
                selected.remove(key)
        else:
            selected.append(key)
        await query.edit_message_reply_markup(reply_markup=get_reservation_keyboard(selected, "filt_res", "save"))


# --- App Builder ---

def build_telegram_bot(post_init=None, post_shutdown=None) -> Application:
    """
    Initializes and builds the Telegram Application with all routers, 
    conversation wizard handlers, and automated rate limiter.
    """
    if not settings.TELEGRAM_BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN environment variable is not configured.")
        
    # Build bot application with built-in rate limiter
    builder = (
        Application.builder()
        .token(settings.TELEGRAM_BOT_TOKEN)
        .rate_limiter(AIORateLimiter(max_retries=3))
    )
    if post_init:
        builder.post_init(post_init)
    if post_shutdown:
        builder.post_shutdown(post_shutdown)
        
    app = builder.build()
    
    # 1. Setup subscription wizard conversation handler
    sub_conv_handler = ConversationHandler(
        entry_points=[CommandHandler("subscribe", subscribe_command)],
        states={
            CATEGORY: [CallbackQueryHandler(category_callback, pattern="^sub_cat:")],
            QUALIFICATION: [CallbackQueryHandler(qualification_callback, pattern="^sub_qual:")],
            AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, age_received)],
            RESERVATION: [CallbackQueryHandler(reservation_callback, pattern="^sub_res:")]
        },
        fallbacks=[CommandHandler("cancel", cancel_callback)],
        allow_reentry=True
    )
    
    app.add_handler(sub_conv_handler)
    
    # 2. Add regular command handlers
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("upcoming", upcoming_command))
    app.add_handler(CommandHandler("search", search_command))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe_command))
    app.add_handler(CommandHandler("filter", filter_command))
    
    # 3. Add inline filter menu callback handlers
    app.add_handler(CallbackQueryHandler(dashboard_callback, pattern="^filt_menu:(?!back|save)"))
    app.add_handler(CallbackQueryHandler(dashboard_nav_back_callback, pattern="^filt_menu:back"))
    app.add_handler(CallbackQueryHandler(dashboard_callback, pattern="^filt_menu:save"))
    app.add_handler(CallbackQueryHandler(inline_toggle_callback, pattern="^filt_(cat|qual|res):"))
    
    return app
