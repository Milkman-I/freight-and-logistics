import html
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from bot.api_client import AdminApiClient, AdminApiError
from bot.config import BotSettings, get_bot_settings

_PAGE_SIZE = 6

_COUNTRY_FLAGS = {
    "US": "🇺🇸",
    "GB": "🇬🇧",
    "EU": "🇪🇺",
    "DE": "🇩🇪",
    "FR": "🇫🇷",
    "AE": "🇦🇪",
    "EG": "🇪🇬",
    "SA": "🇸🇦",
    "CA": "🇨🇦",
    "AU": "🇦🇺",
    "BR": "🇧🇷",
    "MX": "🇲🇽",
    "IN": "🇮🇳",
    "SG": "🇸🇬",
    "NG": "🇳🇬",
    "ZA": "🇿🇦",
    "TR": "🇹🇷",
    "JP": "🇯🇵",
    "CH": "🇨🇭",
}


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


def _is_custom_fee(user: dict[str, Any], defaults: dict[str, Any]) -> bool:
    bps = int(user.get("effective_app_fee_bps") or 0)
    amt = float(user.get("effective_app_fee_amount") or 0.0)
    def_bps = int(defaults.get("app_fee_bps") or 250)
    def_amt = float(defaults.get("app_fee_amount") or 0.0)
    return bps != def_bps or amt != def_amt


def _kyc_dot(kyc_status: str | None) -> str:
    s = (kyc_status or "").lower()
    if s == "approved":
        return "🟢"
    if s in ("under_review", "incomplete"):
        return "🟡"
    if s == "rejected":
        return "🔴"
    return "⚪"


def format_fee_badge(user: dict[str, Any], defaults: dict[str, Any] | None = None) -> str:
    """Short fee summary for list buttons."""
    bps = int(user.get("effective_app_fee_bps") or 0)
    amt = float(user.get("effective_app_fee_amount") or 0.0)
    pct_str = format_bps_pct(bps)
    star = " ★" if defaults and _is_custom_fee(user, defaults) else ""
    if amt > 0:
        return f"{pct_str} + ${amt:.2f}{star}"
    return f"{pct_str}{star}"


def format_dashboard(users: list[dict[str, Any]], defaults: dict[str, Any]) -> str:
    """Render the home control center card with live metrics."""
    total = len(users)
    verified = sum(1 for u in users if u.get("kyc_status") == "approved")
    custom = sum(1 for u in users if _is_custom_fee(u, defaults))
    def_bps = int(defaults.get("app_fee_bps") or 250)
    def_amt = float(defaults.get("app_fee_amount") or 0.0)
    def_flat = f" + ${def_amt:.2f}" if def_amt > 0 else ""

    return (
        "⚡ <b>F&amp;L Fee Control Center</b>\n\n"
        "<blockquote>"
        f"👥 Total Users: <b>{total}</b>\n"
        f"🟢 KYC Verified: <b>{verified}</b>\n"
        f"⭐ Custom Rates: <b>{custom}</b>\n"
        f"🌐 Default Fee: <b>{format_bps_pct(def_bps)}</b> (<code>{def_bps} bps</code>){def_flat}"
        "</blockquote>\n\n"
        "Choose an option below to view or edit fees by email:"
    )


def format_fee_summary(users: list[dict[str, Any]], defaults: dict[str, Any]) -> str:
    """Render a summary grouped by custom vs default fee tiers."""
    def_bps = int(defaults.get("app_fee_bps") or 250)
    custom_users = [u for u in users if _is_custom_fee(u, defaults)]
    default_count = len(users) - len(custom_users)

    lines = [
        "📊 <b>Fee Tier Breakdown</b>\n",
        "<blockquote>"
        f"🌐 <b>Default ({format_bps_pct(def_bps)}):</b> {default_count} user(s)\n"
        f"⭐ <b>Custom Rates:</b> {len(custom_users)} user(s)"
        "</blockquote>",
    ]
    if custom_users:
        lines.append("\n<b>Users with Custom Fees:</b>")
        for u in custom_users[:20]:
            email = html.escape(str(u.get("email") or "unknown"))
            badge = format_fee_badge(u)
            lines.append(f"• <code>{email}</code> — <b>{badge}</b>")
        if len(custom_users) > 20:
            lines.append(f"<i>…and {len(custom_users) - 20} more</i>")
    else:
        lines.append("\n<i>All users are currently on the default rate.</i>")
    return "\n".join(lines)


def format_user_card(user: dict[str, Any], defaults: dict[str, Any]) -> str:
    """Render a polished user fee card using email & metadata (never exposing UUID)."""
    email = html.escape(str(user.get("email") or "unknown"))
    name = html.escape(str(user.get("full_name") or "—"))
    country_code = str(user.get("country") or "").upper()
    flag = _COUNTRY_FLAGS.get(country_code, "🌍")
    country_label = f"{flag} {html.escape(country_code)}" if country_code else "🌍 —"

    raw_type = str(user.get("account_type") or "")
    type_label = (
        "🏢 Business"
        if raw_type == "business"
        else ("👤 Personal" if raw_type == "individual" else "—")
    )
    kyc_raw = str(user.get("kyc_status") or "not_started")
    kyc_label = f"{_kyc_dot(kyc_raw)} {html.escape(kyc_raw.replace('_', ' ').title())}"
    acct_status = str(user.get("status") or "active").lower()
    is_blocked = acct_status in {"blocked", "deactivated"}
    acct_label = "🚫 Blocked" if is_blocked else "🟢 Active"

    bps = int(user.get("effective_app_fee_bps") or 0)
    amt = float(user.get("effective_app_fee_amount") or 0.0)
    def_bps = int(defaults.get("app_fee_bps") or 250)
    is_custom = _is_custom_fee(user, defaults)
    tag = "⭐ Custom" if is_custom else "🌐 Default"

    example_fee = (1000.0 * (bps / 10000.0)) + amt

    return (
        f"👤 <b>{email}</b>\n"
        f"<i>{name}</i>\n"
        f"{type_label}  •  {country_label}  •  {kyc_label}  •  {acct_label}\n\n"
        "<blockquote>"
        f"💰 <b>Developer Fee</b> ({tag})\n"
        f"• Percentage: <b>{format_bps_pct(bps)}</b> (<code>{bps} bps</code>)\n"
        f"• Flat Fee: <b>${amt:.2f}</b>\n"
        f"• On $1,000 transfer: <b>${example_fee:.2f}</b>"
        "</blockquote>\n\n"
        f"<i>Global default: {format_bps_pct(def_bps)} ({def_bps} bps)</i>"
    )


def _menu_keyboard(users: list[dict[str, Any]], defaults: dict[str, Any]) -> InlineKeyboardMarkup:
    custom_count = sum(1 for u in users if _is_custom_fee(u, defaults))
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"👥 All Users ({len(users)})", callback_data="filter:all"),
                InlineKeyboardButton(f"⭐ Custom ({custom_count})", callback_data="filter:custom"),
            ],
            [
                InlineKeyboardButton("🔍 Search by Email", callback_data="search"),
                InlineKeyboardButton("📊 Fee Summary", callback_data="summary"),
            ],
            [InlineKeyboardButton("🔄 Refresh Stats", callback_data="menu_refresh")],
        ]
    )


def _filtered_indices(
    users: list[dict[str, Any]],
    defaults: dict[str, Any],
    flt: str,
) -> list[int]:
    if flt == "custom":
        return [i for i, u in enumerate(users) if _is_custom_fee(u, defaults)]
    if flt == "verified":
        return [i for i, u in enumerate(users) if u.get("kyc_status") == "approved"]
    return list(range(len(users)))


def _users_keyboard(
    users: list[dict[str, Any]],
    defaults: dict[str, Any],
    page: int,
    *,
    flt: str = "all",
    search_query: str | None = None,
) -> InlineKeyboardMarkup:
    indices = _filtered_indices(users, defaults, flt)
    total = len(indices)
    total_pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * _PAGE_SIZE
    chunk = indices[start : start + _PAGE_SIZE]

    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                "✓ All" if flt == "all" else "All",
                callback_data="filter:all",
            ),
            InlineKeyboardButton(
                "✓ ⭐ Custom" if flt == "custom" else "⭐ Custom",
                callback_data="filter:custom",
            ),
            InlineKeyboardButton(
                "✓ 🟢 Verified" if flt == "verified" else "🟢 Verified",
                callback_data="filter:verified",
            ),
        ]
    ]

    for idx in chunk:
        user = users[idx]
        email = str(user.get("email") or "unknown")
        short_email = email if len(email) <= 26 else f"{email[:23]}..."
        is_blocked = str(user.get("status") or "active").lower() in {"blocked", "deactivated"}
        dot = "🚫" if is_blocked else _kyc_dot(user.get("kyc_status"))
        badge = format_fee_badge(user, defaults)
        rows.append(
            [InlineKeyboardButton(f"{dot} {short_email}  •  {badge}", callback_data=f"user:{idx}")]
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
        InlineKeyboardButton("🏠 Home", callback_data="menu"),
    ]
    if search_query:
        action_row.insert(1, InlineKeyboardButton("✖ Clear", callback_data="clear_search"))
    rows.append(action_row)
    return InlineKeyboardMarkup(rows)


def _user_card_keyboard(
    user: dict[str, Any],
    defaults: dict[str, Any],
    idx: int,
    page: int,
) -> InlineKeyboardMarkup:
    cur_bps = int(user.get("effective_app_fee_bps") or 0)
    def_bps = int(defaults.get("app_fee_bps") or 250)
    is_blocked = str(user.get("status") or "active").lower() in {"blocked", "deactivated"}

    def _btn(label: str, bps: int) -> InlineKeyboardButton:
        prefix = "✓ " if cur_bps == bps else ""
        return InlineKeyboardButton(f"{prefix}{label}", callback_data=f"setbps:{idx}:{bps}")

    status_btn = (
        InlineKeyboardButton("✅ Reactivate User", callback_data=f"setstatus:{idx}:active")
        if is_blocked
        else InlineKeyboardButton("🚫 Block User", callback_data=f"setstatus:{idx}:blocked")
    )

    return InlineKeyboardMarkup(
        [
            [_btn("0%", 0), _btn("0.25%", 25), _btn("0.5%", 50), _btn("1.0%", 100)],
            [_btn("1.5%", 150), _btn("2.0%", 200), _btn("2.5% (Def)", 250), _btn("3.0%", 300)],
            [
                InlineKeyboardButton("✏️ Custom %", callback_data=f"askpct:{idx}"),
                InlineKeyboardButton("💵 Custom Flat $", callback_data=f"askamt:{idx}"),
            ],
            [
                status_btn,
                InlineKeyboardButton(
                    f"🔄 Reset ({format_bps_pct(def_bps)})",
                    callback_data=f"reset:{idx}",
                ),
            ],
            [InlineKeyboardButton("⬅️ Back to List", callback_data=f"list:{page}")],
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
    flt: str = "all",
    search: str | None = None,
) -> str:
    indices = _filtered_indices(users, defaults, flt)
    total = len(indices)
    total_pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    def_bps = int(defaults.get("app_fee_bps") or 250)
    filter_label = {"all": "All", "custom": "Custom Fee", "verified": "Verified KYC"}.get(
        flt, "All"
    )
    header = (
        f"👥 <b>{filter_label} Users ({total})</b>  •  Default: <b>{format_bps_pct(def_bps)}</b>\n"
    )
    if search:
        header += f"🔎 Filter: <code>{html.escape(search)}</code>\n"
    if total == 0:
        return f"{header}\nNo matching users found."
    return f"{header}Page {page + 1} of {total_pages} — tap a user to edit their fee:"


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
        context.user_data["search"] = None
        context.user_data["filter"] = "all"

    try:
        users, defaults = await _load_users_into_state(context)
    except AdminApiError as exc:
        if update.message:
            await update.message.reply_text(f"❌ Failed to connect to Admin API: {exc.message}")
        return

    if update.message:
        await update.message.reply_text(
            format_dashboard(users, defaults),
            parse_mode=ParseMode.HTML,
            reply_markup=_menu_keyboard(users, defaults),
        )


async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /users command to jump straight into the user list."""
    user_id = update.effective_user.id if update.effective_user else None
    if not is_authorized(user_id):
        await _deny(update)
        return
    if context.user_data is not None:
        context.user_data.pop("awaiting", None)
        context.user_data["filter"] = "all"
        context.user_data["page"] = 0

    try:
        users, defaults = await _load_users_into_state(context)
    except AdminApiError as exc:
        if update.message:
            await update.message.reply_text(f"❌ Failed to load users: {exc.message}")
        return

    if update.message:
        await update.message.reply_text(
            _render_list_text(users, defaults, 0),
            parse_mode=ParseMode.HTML,
            reply_markup=_users_keyboard(users, defaults, 0),
        )


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /search command."""
    user_id = update.effective_user.id if update.effective_user else None
    if not is_authorized(user_id):
        await _deny(update)
        return
    if context.user_data is not None:
        context.user_data["awaiting"] = "search"
    if update.message:
        await update.message.reply_text(
            "🔍 Send part of the user's <b>email</b> to search:",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ Cancel", callback_data="menu")]]
            ),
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

    data = query.data or ""
    state = context.user_data if context.user_data is not None else {}

    if data in ("menu", "menu_refresh"):
        await query.answer("Refreshed" if data == "menu_refresh" else None)
        state.pop("awaiting", None)
        state["search"] = None
        state["filter"] = "all"
        users = state.get("users") or []
        defaults = state.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0}
        if not users or data == "menu_refresh":
            try:
                users, defaults = await _load_users_into_state(context)
            except AdminApiError as exc:
                await query.edit_message_text(f"❌ Error: {exc.message}")
                return
        await query.edit_message_text(
            format_dashboard(users, defaults),
            parse_mode=ParseMode.HTML,
            reply_markup=_menu_keyboard(users, defaults),
        )
        return

    if data == "summary":
        await query.answer()
        users = state.get("users") or []
        defaults = state.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0}
        if not users:
            users, defaults = await _load_users_into_state(context)
        await query.edit_message_text(
            format_fee_summary(users, defaults),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("👥 Browse Users", callback_data="filter:all")],
                    [InlineKeyboardButton("🏠 Home", callback_data="menu")],
                ]
            ),
        )
        return

    if data == "search":
        await query.answer()
        state["awaiting"] = "search"
        await query.edit_message_text(
            "🔍 Send part of the user's <b>email</b> to search:",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ Cancel", callback_data="list:0")]]
            ),
        )
        return

    if data in ("refresh", "clear_search") or data.startswith("list:") or data.startswith("filter:"):
        await query.answer("Refreshed" if data == "refresh" else None)
        state.pop("awaiting", None)
        page = int(state.get("page") or 0)
        flt = str(state.get("filter") or "all")
        search_q = state.get("search")

        if data == "clear_search":
            search_q = None
            state["search"] = None
            page = 0
        elif data.startswith("list:"):
            page = int(data.split(":", 1)[1])
        elif data.startswith("filter:"):
            flt = data.split(":", 1)[1]
            state["filter"] = flt
            page = 0

        users = state.get("users") or []
        defaults = state.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0}
        if not users or data in ("refresh", "clear_search"):
            try:
                users, defaults = await _load_users_into_state(context, search=search_q)
            except AdminApiError as exc:
                await query.edit_message_text(f"❌ Error loading users: {exc.message}")
                return

        state["page"] = page
        await query.edit_message_text(
            _render_list_text(users, defaults, page, flt=flt, search=search_q),
            parse_mode=ParseMode.HTML,
            reply_markup=_users_keyboard(users, defaults, page, flt=flt, search_query=search_q),
        )
        return

    if data.startswith("user:"):
        await query.answer()
        state.pop("awaiting", None)
        idx = int(data.split(":", 1)[1])
        users = state.get("users") or []
        defaults = state.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0}
        if idx < 0 or idx >= len(users):
            users, defaults = await _load_users_into_state(context, search=state.get("search"))
            flt = str(state.get("filter") or "all")
            await query.edit_message_text(
                _render_list_text(users, defaults, 0, flt=flt, search=state.get("search")),
                parse_mode=ParseMode.HTML,
                reply_markup=_users_keyboard(
                    users, defaults, 0, flt=flt, search_query=state.get("search")
                ),
            )
            return

        page = int(state.get("page") or 0)
        await query.edit_message_text(
            format_user_card(users[idx], defaults),
            parse_mode=ParseMode.HTML,
            reply_markup=_user_card_keyboard(users[idx], defaults, idx, page),
        )
        return

    if data.startswith("setbps:") or data.startswith("reset:") or data.startswith("setstatus:"):
        parts = data.split(":")
        idx = int(parts[1])
        users = state.get("users") or []
        defaults = state.get("defaults") or {"app_fee_bps": 250, "app_fee_amount": 0.0}
        if idx < 0 or idx >= len(users):
            await query.answer("Session expired", show_alert=True)
            await query.edit_message_text("Session expired. Tap /users to reload.")
            return

        target_user = users[idx]
        try:
            if data.startswith("setstatus:"):
                new_status = parts[2]
                res = await _get_api().update_user_status(str(target_user["id"]), new_status)
                toast = "🚫 User blocked" if new_status == "blocked" else "✅ User reactivated"
            elif data.startswith("reset:"):
                res = await _get_api().update_user_fees(
                    str(target_user["id"]),
                    app_fee_bps=None,
                    app_fee_amount=None,
                    update_bps=True,
                    update_amount=True,
                )
                toast = "🔄 Reset to default"
            else:
                bps = int(parts[2])
                res = await _get_api().update_user_fees(
                    str(target_user["id"]),
                    app_fee_bps=bps,
                    update_bps=True,
                )
                toast = f"✅ Updated to {format_bps_pct(bps)}"
        except AdminApiError as exc:
            await query.answer("Update failed", show_alert=True)
            await query.edit_message_text(
                f"❌ Update failed: {html.escape(exc.message)}",
                parse_mode=ParseMode.HTML,
                reply_markup=_user_card_keyboard(target_user, defaults, idx, int(state.get("page") or 0)),
            )
            return

        await query.answer(toast)
        updated_user = res["user"]
        users[idx] = updated_user
        page = int(state.get("page") or 0)
        await query.edit_message_text(
            f"{toast}\n\n{format_user_card(updated_user, defaults)}",
            parse_mode=ParseMode.HTML,
            reply_markup=_user_card_keyboard(updated_user, defaults, idx, page),
        )
        return

    if data.startswith("askpct:") or data.startswith("askamt:"):
        await query.answer()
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
        return

    await query.answer()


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
        state["filter"] = "all"
        state["page"] = 0
        try:
            users, defaults = await _load_users_into_state(context, search=text)
        except AdminApiError as exc:
            await update.message.reply_text(f"❌ Search failed: {exc.message}")
            return
        await update.message.reply_text(
            _render_list_text(users, defaults, 0, search=text),
            parse_mode=ParseMode.HTML,
            reply_markup=_users_keyboard(users, defaults, 0, search_query=text),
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
            reply_markup=_user_card_keyboard(updated_user, defaults, idx, page),
        )
        return

    await update.message.reply_text(
        "Use /start for the dashboard, /users to browse users, or /search to find by email.",
    )
