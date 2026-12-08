import html
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from bot.api_client import AdminApiClient, AdminApiError
from bot.config import BotSettings, get_bot_settings

_PAGE_SIZE = 6


def is_authorized(user_id: int | None, settings: BotSettings | None = None) -> bool:
    """Return True only if Telegram user_id is in the allowed admin set."""
    if user_id is None:
        return False
    cfg = settings or get_bot_settings()
    return user_id in cfg.allowed_user_ids


def format_bps_pct(bps: int) -> str:
    """Format basis points as human-readable percentage (e.g. 250 -> '2.50%')."""
    pct = bps / 100.0
    if pct == 0:
        return "0%"
    return f"{pct:.2f}%"


def format_fee_badge(user: dict[str, Any]) -> str:
    """Short fee summary for list buttons."""
    bps = int(user.get("effective_app_fee_bps") or 0)
    amt = float(user.get("effective_app_fee_amount") or 0.0)
    pct_str = format_bps_pct(bps)
    if amt > 0:
        return f"{pct_str} + ${amt:.2f}"
    return pct_str


def format_user_card(user: dict[str, Any], defaults: dict[str, Any]) -> str:
    """Render a clean user fee card using email & metadata (never exposing UUID)."""
    email = html.escape(str(user.get("email") or "unknown"))
    name = html.escape(str(user.get("full_name") or "—"))
    country = html.escape(str(user.get("country") or "—"))
    acc_type = html.escape(str(user.get("account_type") or "—"))
    kyc = html.escape(str(user.get("kyc_status") or "—"))

    bps = int(user.get("effective_app_fee_bps") or 0)
    amt = float(user.get("effective_app_fee_amount") or 0.0)
    def_bps = int(defaults.get("app_fee_bps") or 250)

    return (
        f"👤 <b>{email}</b>\n"
        f"Name: {name}\n"
        f"Profile: {acc_type} · {country} · KYC: <code>{kyc}</code>\n\n"
        f"💰 <b>Current Developer Fee</b>\n"
        f"• Percentage: <b>{format_bps_pct(bps)}</b> (<code>{bps} bps</code>)\n"
        f"• Flat Fee: <b>${amt:.2f}</b>\n"
        f"<i>Default rate: {format_bps_pct(def_bps)} ({def_bps} bps)</i>"
    )


def _menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👥 All Users", callback_data="list:0")],
            [InlineKeyboardButton("🔍 Search by Email", callback_data="search")],
        ]
    )


def _users_keyboard(
    users: list[dict[str, Any]],
    page: int,
    *,
    search_query: str | None = None,
) -> InlineKeyboardMarkup:
    total = len(users)
    total_pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * _PAGE_SIZE
    chunk = users[start : start + _PAGE_SIZE]

    rows: list[list[InlineKeyboardButton]] = []
    for offset, user in enumerate(chunk):
        idx = start + offset
        email = str(user.get("email") or "unknown")
        short_email = email if len(email) <= 28 else f"{email[:25]}..."
        badge = format_fee_badge(user)
        rows.append(
            [InlineKeyboardButton(f"{short_email}  •  {badge}", callback_data=f"user:{idx}")]
        )

    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"list:{page - 1}"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton("Next ➡️", callback_data=f"list:{page + 1}"))
    if nav_row:
        rows.append(nav_row)

    action_row = [
        InlineKeyboardButton("🔍 Search", callback_data="search"),
        InlineKeyboardButton("🔄 Refresh", callback_data="refresh"),
    ]
    if search_query:
        action_row.append(InlineKeyboardButton("✖ Clear", callback_data="clear_search"))
    rows.append(action_row)
    return InlineKeyboardMarkup(rows)


def _user_card_keyboard(idx: int, page: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("0%", callback_data=f"setbps:{idx}:0"),
                InlineKeyboardButton("0.5%", callback_data=f"setbps:{idx}:50"),
                InlineKeyboardButton("1.0%", callback_data=f"setbps:{idx}:100"),
            ],
            [
                InlineKeyboardButton("1.5%", callback_data=f"setbps:{idx}:150"),
                InlineKeyboardButton("2.0%", callback_data=f"setbps:{idx}:200"),
                InlineKeyboardButton("2.5% (Def)", callback_data=f"setbps:{idx}:250"),
            ],
            [
                InlineKeyboardButton("✏️ Custom %", callback_data=f"askpct:{idx}"),
                InlineKeyboardButton("💵 Custom Flat $", callback_data=f"askamt:{idx}"),
            ],
            [InlineKeyboardButton("🔄 Reset to Default", callback_data=f"reset:{idx}")],
            [InlineKeyboardButton("⬅️ Back to Users", callback_data=f"list:{page}")],
        ]
    )


def _get_api() -> AdminApiClient:
    cfg = get_bot_settings()
    return AdminApiClient(cfg.admin_api_base_url, cfg.admin_api_key)


async def _load_users_into_state(
    context: ContextTypes.DEFAULT_TYPE,
    *,
    search: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    data = await _get_api().list_users(search=search)
    users = list(data.get("users") or [])
    defaults = dict(data.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0})
    if context.user_data is not None:
        context.user_data["users"] = users
        context.user_data["defaults"] = defaults
        context.user_data["search"] = search
    return users, defaults


def _render_list_text(
    users: list[dict[str, Any]],
    defaults: dict[str, Any],
    page: int,
    *,
    search: str | None = None,
) -> str:
    total = len(users)
    total_pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    def_bps = int(defaults.get("app_fee_bps") or 250)
    header = (
        f"👥 <b>F&amp;L Users ({total})</b>  •  Default: <b>{format_bps_pct(def_bps)}</b>\n"
    )
    if search:
        header += f"🔎 Filter: <code>{html.escape(search)}</code>\n"
    if total == 0:
        return f"{header}\nNo matching users found."
    return f"{header}Page {page + 1}/{total_pages} — tap a user to edit their fee:"


async def _deny(update: Update) -> None:
    if update.callback_query:
        await update.callback_query.answer("Access denied.", show_alert=True)
    elif update.message:
        await update.message.reply_text("⛔ Access denied.")


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start and /menu commands."""
    user_id = update.effective_user.id if update.effective_user else None
    if not is_authorized(user_id):
        await _deny(update)
        return
    if context.user_data is not None:
        context.user_data.pop("awaiting", None)

    if update.message:
        await update.message.reply_text(
            "⚡ <b>F&amp;L Fee Manager</b>\n\n"
            "View all users and customize developer fees by email.",
            parse_mode=ParseMode.HTML,
            reply_markup=_menu_keyboard(),
        )


async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /users command to jump straight into the user list."""
    user_id = update.effective_user.id if update.effective_user else None
    if not is_authorized(user_id):
        await _deny(update)
        return
    if context.user_data is not None:
        context.user_data.pop("awaiting", None)

    try:
        users, defaults = await _load_users_into_state(context)
    except AdminApiError as exc:
        if update.message:
            await update.message.reply_text(f"❌ Failed to load users: {exc.message}")
        return

    if context.user_data is not None:
        context.user_data["page"] = 0
    if update.message:
        await update.message.reply_text(
            _render_list_text(users, defaults, 0),
            parse_mode=ParseMode.HTML,
            reply_markup=_users_keyboard(users, 0),
        )


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle all inline keyboard interactions."""
    query = update.callback_query
    if not query:
        return
    user_id = update.effective_user.id if update.effective_user else None
    if not is_authorized(user_id):
        await _deny(update)
        return

    await query.answer()
    data = query.data or ""
    state = context.user_data if context.user_data is not None else {}

    if data == "search":
        state["awaiting"] = "search"
        await query.edit_message_text(
            "🔍 Send part of the user's <b>email</b> to search:",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ Cancel", callback_data="list:0")]]
            ),
        )
        return

    if data in ("refresh", "clear_search") or data.startswith("list:"):
        state.pop("awaiting", None)
        page = 0
        search_q = state.get("search")
        if data == "clear_search":
            search_q = None
            state["search"] = None
        elif data.startswith("list:"):
            page = int(data.split(":", 1)[1])

        users: list[dict[str, Any]] = state.get("users") or []
        defaults: dict[str, Any] = state.get("defaults") or {
            "app_fee_bps": 250,
            "app_fee_amount": 0.0,
        }
        if not users or data in ("refresh", "clear_search"):
            try:
                users, defaults = await _load_users_into_state(context, search=search_q)
            except AdminApiError as exc:
                await query.edit_message_text(f"❌ Error loading users: {exc.message}")
                return

        state["page"] = page
        await query.edit_message_text(
            _render_list_text(users, defaults, page, search=search_q),
            parse_mode=ParseMode.HTML,
            reply_markup=_users_keyboard(users, page, search_query=search_q),
        )
        return

    if data.startswith("user:"):
        state.pop("awaiting", None)
        idx = int(data.split(":", 1)[1])
        users = state.get("users") or []
        defaults = state.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0}
        if idx < 0 or idx >= len(users):
            users, defaults = await _load_users_into_state(context, search=state.get("search"))
            page = 0
            await query.edit_message_text(
                _render_list_text(users, defaults, page, search=state.get("search")),
                parse_mode=ParseMode.HTML,
                reply_markup=_users_keyboard(users, page, search_query=state.get("search")),
            )
            return

        page = int(state.get("page") or 0)
        await query.edit_message_text(
            format_user_card(users[idx], defaults),
            parse_mode=ParseMode.HTML,
            reply_markup=_user_card_keyboard(idx, page),
        )
        return

    if data.startswith("setbps:") or data.startswith("reset:"):
        parts = data.split(":")
        idx = int(parts[1])
        users = state.get("users") or []
        defaults = state.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0}
        if idx < 0 or idx >= len(users):
            await query.edit_message_text("Session expired. Tap /users to reload.")
            return

        target_user = users[idx]
        try:
            if data.startswith("reset:"):
                res = await _get_api().update_user_fees(
                    str(target_user["id"]),
                    app_fee_bps=None,
                    app_fee_amount=None,
                    update_bps=True,
                    update_amount=True,
                )
            else:
                bps = int(parts[2])
                res = await _get_api().update_user_fees(
                    str(target_user["id"]),
                    app_fee_bps=bps,
                    update_bps=True,
                )
        except AdminApiError as exc:
            await query.edit_message_text(
                f"❌ Update failed: {html.escape(exc.message)}",
                parse_mode=ParseMode.HTML,
                reply_markup=_user_card_keyboard(idx, int(state.get("page") or 0)),
            )
            return

        updated_user = res["user"]
        users[idx] = updated_user
        page = int(state.get("page") or 0)
        await query.edit_message_text(
            f"✅ <b>Fee updated</b>\n\n{format_user_card(updated_user, defaults)}",
            parse_mode=ParseMode.HTML,
            reply_markup=_user_card_keyboard(idx, page),
        )
        return

    if data.startswith("askpct:") or data.startswith("askamt:"):
        idx = int(data.split(":", 1)[1])
        users = state.get("users") or []
        if idx < 0 or idx >= len(users):
            await query.edit_message_text("Session expired. Tap /users to reload.")
            return

        email = html.escape(str(users[idx].get("email") or "user"))
        is_pct = data.startswith("askpct:")
        state["awaiting"] = "custom_pct" if is_pct else "custom_amt"
        state["selected_idx"] = idx
        prompt = (
            f"✏️ Enter percentage fee for <b>{email}</b>\n(e.g. <code>0.75</code> for 0.75%, or <code>0</code> for free):"
            if is_pct
            else f"💵 Enter flat fee in USD for <b>{email}</b>\n(e.g. <code>1.50</code>, or <code>0</code> for none):"
        )
        await query.edit_message_text(
            prompt,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ Cancel", callback_data=f"user:{idx}")]]
            ),
        )


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle text inputs for email search and custom fee entry."""
    user_id = update.effective_user.id if update.effective_user else None
    if not is_authorized(user_id):
        await _deny(update)
        return
    if not update.message or not update.message.text:
        return

    state = context.user_data if context.user_data is not None else {}
    awaiting = state.get("awaiting")
    text = update.message.text.strip()

    if awaiting == "search":
        state.pop("awaiting", None)
        try:
            users, defaults = await _load_users_into_state(context, search=text)
        except AdminApiError as exc:
            await update.message.reply_text(f"❌ Search failed: {exc.message}")
            return
        state["page"] = 0
        await update.message.reply_text(
            _render_list_text(users, defaults, 0, search=text),
            parse_mode=ParseMode.HTML,
            reply_markup=_users_keyboard(users, 0, search_query=text),
        )
        return

    if awaiting in ("custom_pct", "custom_amt"):
        idx = int(state.get("selected_idx") or -1)
        users = state.get("users") or []
        defaults = state.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0}
        if idx < 0 or idx >= len(users):
            state.pop("awaiting", None)
            await update.message.reply_text("Session expired. Tap /users to reload.")
            return

        cleaned = text.replace("%", "").replace("$", "").strip()
        try:
            value = float(cleaned)
        except ValueError:
            await update.message.reply_text("⚠️ Please send a valid number (e.g. `1.25` or `0`).")
            return

        if awaiting == "custom_pct":
            if value < -10 or value > 100:
                await update.message.reply_text("⚠️ Percentage must be between -10 and 100.")
                return
            bps = round(value * 100)
            kwargs: dict[str, Any] = {"app_fee_bps": bps, "update_bps": True}
        else:
            if value < 0:
                await update.message.reply_text("⚠️ Flat fee cannot be negative.")
                return
            kwargs = {"app_fee_amount": round(value, 6), "update_amount": True}

        state.pop("awaiting", None)
        try:
            res = await _get_api().update_user_fees(str(users[idx]["id"]), **kwargs)
        except AdminApiError as exc:
            await update.message.reply_text(f"❌ Update failed: {exc.message}")
            return

        updated_user = res["user"]
        users[idx] = updated_user
        page = int(state.get("page") or 0)
        await update.message.reply_text(
            f"✅ <b>Fee updated</b>\n\n{format_user_card(updated_user, defaults)}",
            parse_mode=ParseMode.HTML,
            reply_markup=_user_card_keyboard(idx, page),
        )
        return

    await update.message.reply_text(
        "Use /users to browse users or /start to open the menu.",
        reply_markup=_menu_keyboard(),
    )
