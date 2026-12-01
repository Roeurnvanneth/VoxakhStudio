"""Standalone 24/7 VoxaKH Studio Pro Auto-Sales Telegram Bot with Bakong KHQR & Supabase.

Run from `backend/`:
    python -m bot.sales_bot
"""

import asyncio
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import secrets
import sys
import time
from typing import Any, Optional

from bakong_khqr import KHQR
from dotenv import load_dotenv
from PIL import Image, ImageDraw
import qrcode
from supabase import Client, create_client
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)


BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env")

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("voxakh.sales_bot")

# Environment configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_TELEGRAM_ID_RAW = os.getenv("ADMIN_TELEGRAM_ID", "").strip()
ADMIN_TELEGRAM_ID: Optional[int] = (
    int(ADMIN_TELEGRAM_ID_RAW) if ADMIN_TELEGRAM_ID_RAW.isdigit() else None
)
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "").strip().lstrip("@")
ABA_QR_IMAGE_PATH_RAW = os.getenv("ABA_QR_IMAGE_PATH", "bot/aba_qr.jpg").strip()

BAKONG_TOKEN = os.getenv("BAKONG_TOKEN", "").strip()
BAKONG_ACCOUNT_ID = os.getenv("BAKONG_ACCOUNT_ID", "").strip()
BAKONG_MERCHANT_NAME = os.getenv("BAKONG_MERCHANT_NAME", "VoxaKH Studio").strip()
BAKONG_MERCHANT_CITY = os.getenv("BAKONG_MERCHANT_CITY", "Phnom Penh").strip()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY = (
    os.getenv("SUPABASE_SECRET_KEY")
    or os.getenv("SUPABASE_ANON_KEY")
    or os.getenv("SUPABASE_PUBLISHABLE_KEY")
    or ""
).strip()

APP_DOWNLOAD_URL = os.getenv(
    "APP_DOWNLOAD_URL",
    "https://voxakh-studio.example.com/download/VoxaKH-Studio-Setup.exe",
).strip()

TRIAL_STORE_PATH = BACKEND_DIR / "storage" / "bot_trials.json"
_KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

PLANS = {
    "monthly": {"label": "Monthly (ប្រចាំខែ — 30 Days)", "amount": 5.0, "days": 30},
    "lifetime": {"label": "Lifetime (ប្រើរហូត)", "amount": 15.0, "days": 0},
}

# In-memory pending KHQR invoices (keyed by MD5) and static ABA orders (keyed by user_id)
PENDING_INVOICES: dict[str, dict[str, Any]] = {}
PENDING_ABA_ORDERS: dict[int, dict[str, Any]] = {}
_FULFILL_LOCK = asyncio.Lock()
_TRIAL_LOCK = asyncio.Lock()


def resolve_aba_qr_path() -> Optional[Path]:
    """Resolve static ABA QR image path relative to backend/ if present."""
    if not ABA_QR_IMAGE_PATH_RAW:
        return None
    p = Path(ABA_QR_IMAGE_PATH_RAW)
    if not p.is_absolute():
        p = BACKEND_DIR / p
    return p if p.is_file() else None


def generate_pro_license_key() -> str:
    """Generate a license key formatted as VOXAKH-PRO-XXXX-XXXX."""
    g1 = "".join(secrets.choice(_KEY_ALPHABET) for _ in range(4))
    g2 = "".join(secrets.choice(_KEY_ALPHABET) for _ in range(4))
    return f"VOXAKH-PRO-{g1}-{g2}"


def get_supabase_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_SECRET_KEY (or SUPABASE_ANON_KEY) must be set in backend/.env"
        )
    return create_client(SUPABASE_URL, SUPABASE_KEY)


def get_khqr_client() -> KHQR:
    return KHQR(BAKONG_TOKEN or None)


def _load_trial_claims() -> dict[str, dict[str, Any]]:
    if not TRIAL_STORE_PATH.exists():
        return {}
    try:
        return json.loads(TRIAL_STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_trial_claims(data: dict[str, dict[str, Any]]) -> None:
    TRIAL_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    TRIAL_STORE_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def insert_license_into_supabase(
    plan: str,
    days: int = 0,
    license_key: Optional[str] = None,
) -> dict[str, Any]:
    """Insert a newly created active license key into Supabase `licenses` table."""
    key = (license_key or generate_pro_license_key()).strip().upper()
    expires_at: Optional[str] = None
    if days > 0:
        expires_at = (
            datetime.now(timezone.utc) + timedelta(days=days)
        ).isoformat()

    record = {
        "license_key": key,
        "plan": plan,
        "status": "active",
        "device_id": None,
        "expires_at": expires_at,
    }
    client = get_supabase_client()
    client.table("licenses").insert(record).execute()
    return record


def create_khqr_payment(plan_key: str) -> tuple[str, str, str, BytesIO]:
    """Create a dynamic Bakong KHQR payload, MD5 hash, bill number, and PNG image."""
    if not BAKONG_ACCOUNT_ID:
        raise RuntimeError(
            "BAKONG_ACCOUNT_ID is not configured in backend/.env (e.g. your_name@acleda)."
        )

    plan = PLANS[plan_key]
    amount = float(plan["amount"])
    bill_number = f"VXK{int(time.time())}{secrets.token_hex(2).upper()}"

    khqr = get_khqr_client()
    qr_res = khqr.create_qr(
        amount=amount,
        account_id=BAKONG_ACCOUNT_ID,
        merchant_name=BAKONG_MERCHANT_NAME,
        merchant_city=BAKONG_MERCHANT_CITY,
        currency="USD",
        store_label="VoxaKH Studio Pro",
        bill_number=bill_number,
        static=False,
    )
    qr_string = str(qr_res)
    md5_hash = getattr(qr_res, "md5", None) or khqr.generate_md5(qr_string)

    # Render crisp QR code image via qrcode + PIL with clean white padding
    qr_obj = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr_obj.add_data(qr_string)
    qr_obj.make(fit=True)
    qr_img = qr_obj.make_image(fill_color="#111827", back_color="#FFFFFF").convert("RGB")

    # Add simple branded header bar
    w, h = qr_img.size
    header_h = 56
    canvas = Image.new("RGB", (w, h + header_h), "#FFFFFF")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([(0, 0), (w, header_h)], fill="#E11D48")
    draw.text(
        (16, 18),
        f"KHQR  |  VoxaKH Studio Pro  -  ${amount:.2f} USD",
        fill="#FFFFFF",
    )
    canvas.paste(qr_img, (0, header_h))

    buf = BytesIO()
    canvas.save(buf, format="PNG")
    buf.seek(0)
    return qr_string, md5_hash, bill_number, buf


def check_bakong_payment_status(md5_hash: str) -> str:
    """Verify transaction status via Bakong API (`PAID`, `UNPAID`, `SCANNED`, `EXPIRED`)."""
    if not BAKONG_TOKEN:
        raise RuntimeError("BAKONG_TOKEN is missing in backend/.env.")
    khqr = get_khqr_client()
    status = khqr.check_payment(md5_hash)
    return str(status).upper()


async def fulfill_paid_invoice(
    md5_hash: str,
    bot,
    reason: str = "verified",
) -> Optional[dict[str, Any]]:
    """Idempotently issue a Supabase license key and notify the buyer once paid."""
    async with _FULFILL_LOCK:
        invoice = PENDING_INVOICES.get(md5_hash)
        if not invoice:
            return None
        if invoice.get("paid"):
            return invoice

        plan_key = invoice["plan"]
        days = int(invoice["days"])
        record = await asyncio.to_thread(
            insert_license_into_supabase, plan_key, days
        )
        invoice["paid"] = True
        invoice["license_key"] = record["license_key"]
        invoice["expires_at"] = record["expires_at"]

    exp_text = (
        record["expires_at"][:10]
        if record.get("expires_at")
        else "Lifetime (គ្មានថ្ងៃផុតកំណត់)"
    )
    msg = (
        "✅ *ការបង់ប្រាក់បានជោគជ័យ! (Payment Confirmed)*\n\n"
        f"📦 គម្រោង (Plan): *{PLANS[plan_key]['label']}*\n"
        f"🧾 Bill No: `{invoice['bill_number']}`\n"
        f"🔑 *License Key:* `{record['license_key']}`\n"
        f"📅 ផុតកំណត់ (Expires): `{exp_text}`\n\n"
        f"⬇️ *ទាញយកកម្មវិធី (Download):*\n{APP_DOWNLOAD_URL}\n\n"
        "📌 បើក VoxaKH Studio Pro រួចបញ្ចូល License Key ខាងលើដើម្បីប្រើប្រាស់។"
    )
    await bot.send_message(
        chat_id=invoice["chat_id"],
        text=msg,
        parse_mode=ParseMode.MARKDOWN,
    )
    logger.info(
        "Issued license %s for user=%s plan=%s (%s)",
        record["license_key"],
        invoice["user_id"],
        plan_key,
        reason,
    )
    return invoice


async def _poll_payment_loop(md5_hash: str, bot) -> None:
    """Automatically poll Bakong API every 5 seconds for up to 5 minutes."""
    max_checks = 60  # 60 * 5s = 5 minutes
    for _ in range(max_checks):
        await asyncio.sleep(5)
        invoice = PENDING_INVOICES.get(md5_hash)
        if not invoice or invoice.get("paid"):
            return

        try:
            status = await asyncio.to_thread(check_bakong_payment_status, md5_hash)
            if status == "PAID":
                await fulfill_paid_invoice(md5_hash, bot, reason="auto-poll")
                return
            if status == "EXPIRED":
                await bot.send_message(
                    chat_id=invoice["chat_id"],
                    text=(
                        "⌛ QR កូដនេះបានផុតកំណត់ហើយ (KHQR Expired)។ "
                        "សូមចុច /start ដើម្បីបង្កើត QR ថ្មី។"
                    ),
                )
                return
        except Exception as exc:
            logger.debug("Bakong auto-poll check error for %s: %s", md5_hash, exc)


def _start_keyboard() -> InlineKeyboardMarkup:
    contact_btn = (
        InlineKeyboardButton(
            f"📞 ទាក់ទង Admin (@{ADMIN_USERNAME})",
            url=f"https://t.me/{ADMIN_USERNAME}",
        )
        if ADMIN_USERNAME
        else InlineKeyboardButton(
            "📞 ទាក់ទង Admin",
            callback_data="contact_admin",
        )
    )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "🛒 ទិញប្រចាំខែ (Monthly — $5 / 30 Days)",
                    callback_data="buy_monthly",
                )
            ],
            [
                InlineKeyboardButton(
                    "👑 ទិញប្រើរហូត (Lifetime — $15)",
                    callback_data="buy_lifetime",
                )
            ],
            [
                InlineKeyboardButton(
                    "🎁 សុំ Key សាកល្បង (Free 3-Day Trial — 1 per Telegram user)",
                    callback_data="claim_trial",
                )
            ],
            [contact_btn],
        ]
    )


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start with bilingual welcome message and inline purchase buttons."""
    text = (
        "🎬 *សូមស្វាគមន៍មកកាន់ VoxaKH Studio Pro!*\n"
        "_Welcome to VoxaKH Studio Pro — AI Drama Dubbing & TikTok/Reels Studio_\n\n"
        "✨ មុខងារពិសេសៗ (Pro Features):\n"
        "• Whisper AI ដកស្រង់អក្សររត់រហ័សទាន់ចិត្ត\n"
        "• Gemini 3.8 Flash បកប្រែខ្មែរធម្មជាតិ + បែងចែកភេទតួអង្គ\n"
        "• Edge-TTS & gTTS សំឡេងខ្មែរច្បាស់ មិនជាន់គ្នា\n"
        "• Demucs ដកសំឡេងនិយាយដើម ទុកតែភ្លេង BGM/SFX\n"
        "• Movie Recap Mode, 9:16 Reels Karaoke & Batch Queue\n\n"
        "👇 *សូមជ្រើសរើសគម្រោងខាងក្រោម៖*"
    )
    if update.message:
        await update.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_start_keyboard(),
        )


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline button callbacks for plans, trials, payment verification, and admin contact."""
    query = update.callback_query
    if not query or not update.effective_user or not update.effective_chat:
        return
    await query.answer()

    data = query.data or ""
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    if data == "contact_admin":
        admin_parts = []
        if ADMIN_USERNAME:
            admin_parts.append(f"Telegram: @{ADMIN_USERNAME}")
        if ADMIN_TELEGRAM_ID:
            admin_parts.append(f"Admin ID: `{ADMIN_TELEGRAM_ID}`")
        admin_hint = "\n".join(admin_parts) if admin_parts else "Admin contact is configured in bot settings."
        await context.bot.send_message(
            chat_id=chat_id,
            text=(
                "📞 *ទាក់ទង Admin (Support)*\n"
                f"{admin_hint}\n"
                "សូមផ្ញើរូបភាពវិក្កយបត្រ ឬសំណួររបស់អ្នកមកកាន់ Admin ប្រសិនបើត្រូវការជំនួយ។"
            ),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if data == "claim_trial":
        async with _TRIAL_LOCK:
            claims = _load_trial_claims()
            uid_str = str(user_id)
            if uid_str in claims:
                prev = claims[uid_str]
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=(
                        "ℹ️ *អ្នកបានសុំ Key សាកល្បងរួចហើយ (1 Trial per User)*\n\n"
                        f"🔑 License Key របស់អ្នក: `{prev['license_key']}`\n"
                        f"📅 ផុតកំណត់: `{str(prev.get('expires_at', ''))[:10]}`\n\n"
                        "សូមជ្រើសរើសគម្រោង Monthly ($5) ឬ Lifetime ($15) ដើម្បីបន្តប្រើប្រាស់!"
                    ),
                    parse_mode=ParseMode.MARKDOWN,
                )
                return

            try:
                record = await asyncio.to_thread(
                    insert_license_into_supabase, "trial", 3
                )
            except Exception as exc:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=f"❌ មិនអាចបង្កើត Trial Key បានទេ: {exc}",
                )
                return

            claims[uid_str] = {
                "license_key": record["license_key"],
                "expires_at": record["expires_at"],
                "claimed_at": datetime.now(timezone.utc).isoformat(),
            }
            _save_trial_claims(claims)

        await context.bot.send_message(
            chat_id=chat_id,
            text=(
                "🎁 *អបអរសាទរ! អ្នកទទួលបាន Trial Key 3 ថ្ងៃដោយឥតគិតថ្លៃ!*\n\n"
                f"🔑 *License Key:* `{record['license_key']}`\n"
                f"📅 ផុតកំណត់ (Expires): `{str(record['expires_at'])[:10]}`\n\n"
                f"⬇️ *ទាញយកកម្មវិធី (Download):*\n{APP_DOWNLOAD_URL}"
            ),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if data in ("buy_monthly", "buy_lifetime"):
        plan_key = "monthly" if data == "buy_monthly" else "lifetime"
        plan = PLANS[plan_key]

        # Mode A: Dynamic Bakong KHQR when BAKONG_ACCOUNT_ID & BAKONG_TOKEN are configured
        if BAKONG_ACCOUNT_ID and BAKONG_TOKEN:
            try:
                _, md5_hash, bill_number, qr_buf = await asyncio.to_thread(
                    create_khqr_payment, plan_key
                )
            except Exception as exc:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=(
                        f"❌ មិនអាចបង្កើត Bakong KHQR បានទេ: {exc}\n"
                        "សូមទាក់ទង Admin ឬពិនិត្យ `BAKONG_ACCOUNT_ID` ក្នុង `.env`។"
                    ),
                )
                return

            PENDING_INVOICES[md5_hash] = {
                "user_id": user_id,
                "chat_id": chat_id,
                "plan": plan_key,
                "days": plan["days"],
                "amount": plan["amount"],
                "bill_number": bill_number,
                "md5": md5_hash,
                "paid": False,
                "created_at": time.time(),
            }

            verify_kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "✅ ផ្ទៀងផ្ទាត់ការបង់ប្រាក់ (Verify Payment)",
                            callback_data=f"verify:{md5_hash}",
                        )
                    ]
                ]
            )
            caption = (
                f"🏦 *Bakong KHQR — {plan['label']}*\n"
                f"💵 ចំនួនទឹកប្រាក់ (Amount): *${plan['amount']:.2f} USD*\n"
                f"🧾 Bill No: `{bill_number}`\n"
                f"🔐 MD5: `{md5_hash[:12]}...`\n\n"
                "📲 សូមស្កេន QR កូដខាងលើតាម ABA / ACLEDA / Bakong ដើម្បីទូទាត់។\n"
                "🤖 Bot នឹងផ្ទៀងផ្ទាត់ដោយស្វ័យប្រវត្តិរៀងរាល់ ៥ វិនាទី (ឬចុចប៊ូតុងខាងក្រោម)។"
            )
            await context.bot.send_photo(
                chat_id=chat_id,
                photo=qr_buf,
                caption=caption,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=verify_kb,
            )

            # Start automatic 5s background polling for up to 5 minutes
            asyncio.create_task(_poll_payment_loop(md5_hash, context.bot))
            return

        # Mode B: Static ABA QR image (bot/aba_qr.jpg) + Slip forwarding & Admin 1-click approval
        aba_path = resolve_aba_qr_path()
        if aba_path is None:
            await context.bot.send_message(
                chat_id=chat_id,
                text=(
                    "⚠️ ប្រព័ន្ធទូទាត់មិនទាន់បានកំណត់ QR កូដនៅឡើយទេ។\n"
                    f"សូមទាក់ទង Admin @{ADMIN_USERNAME or 'support'} ដើម្បីទទួលការណែនាំ។"
                ),
            )
            return

        bill_number = f"ABA{int(time.time())}{secrets.token_hex(2).upper()}"
        PENDING_ABA_ORDERS[user_id] = {
            "user_id": user_id,
            "chat_id": chat_id,
            "username": update.effective_user.username or "",
            "full_name": update.effective_user.full_name or "",
            "plan": plan_key,
            "days": plan["days"],
            "amount": plan["amount"],
            "bill_number": bill_number,
            "created_at": time.time(),
        }

        aba_kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "✅ ខ្ញុំបានបង់ប្រាក់រួចហើយ (Notify Admin)",
                        callback_data=f"aba_paid:{plan_key}",
                    )
                ]
            ]
        )
        caption = (
            f"🏦 *ABA / KHQR — {plan['label']}*\n"
            f"💵 ចំនួនទឹកប្រាក់ (Amount): *${plan['amount']:.2f} USD*\n"
            f"🧾 Order Ref: `{bill_number}`\n\n"
            "📲 សូមស្កេន ABA QR កូដខាងលើដើម្បីទូទាត់ រួចផ្ញើ **រូបភាពវិក្កយបត្រ (Screenshot)** មកទីនេះ "
            "ឬចុចប៊ូតុងខាងក្រោមដើម្បីជូនដំណឹងទៅ Admin ឱ្យផ្ញើ Key ជូនភ្លាមៗ!"
        )
        with aba_path.open("rb") as photo_file:
            await context.bot.send_photo(
                chat_id=chat_id,
                photo=photo_file,
                caption=caption,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=aba_kb,
            )
        return

    if data.startswith("aba_paid:"):
        plan_key = data.split(":", 1)[1].strip()
        if plan_key not in PLANS:
            return
        await _notify_admin_aba_payment(update, context, plan_key, photo_file_id=None)
        return

    if data.startswith("approve:") or data.startswith("reject:"):
        if not _is_admin(update):
            await context.bot.send_message(
                chat_id=chat_id, text="⛔ Admin only action."
            )
            return
        parts = data.split(":")
        action = parts[0]
        target_uid = int(parts[1])
        target_chat_id = int(parts[2])
        if action == "reject":
            PENDING_ABA_ORDERS.pop(target_uid, None)
            await query.edit_message_text(
                f"❌ Rejected payment request for user `{target_uid}`.",
                parse_mode=ParseMode.MARKDOWN,
            )
            await context.bot.send_message(
                chat_id=target_chat_id,
                text=(
                    "❌ ការផ្ទៀងផ្ទាត់ការបង់ប្រាក់មិនទាន់ជោគជ័យទេ។ "
                    f"សូមទាក់ទង Admin @{ADMIN_USERNAME or 'support'} ប្រសិនបើមានកំហុស។"
                ),
            )
            return

        plan_key = parts[3]
        plan = PLANS.get(plan_key, PLANS["monthly"])
        try:
            record = await asyncio.to_thread(
                insert_license_into_supabase, plan_key, int(plan["days"])
            )
        except Exception as exc:
            await context.bot.send_message(
                chat_id=chat_id, text=f"❌ Supabase insert failed: {exc}"
            )
            return

        PENDING_ABA_ORDERS.pop(target_uid, None)
        exp_text = (
            record["expires_at"][:10]
            if record.get("expires_at")
            else "Lifetime (គ្មានថ្ងៃផុតកំណត់)"
        )
        await query.edit_message_text(
            f"✅ *Approved & Sent!*\nUser: `{target_uid}`\nPlan: `{plan_key}`\nKey: `{record['license_key']}`",
            parse_mode=ParseMode.MARKDOWN,
        )
        await context.bot.send_message(
            chat_id=target_chat_id,
            text=(
                "✅ *ការបង់ប្រាក់ត្រូវបានអនុម័ត! (Payment Approved)*\n\n"
                f"📦 គម្រោង (Plan): *{plan['label']}*\n"
                f"🔑 *License Key:* `{record['license_key']}`\n"
                f"📅 ផុតកំណត់ (Expires): `{exp_text}`\n\n"
                f"⬇️ *ទាញយកកម្មវិធី (Download):*\n{APP_DOWNLOAD_URL}\n\n"
                "📌 បើក VoxaKH Studio Pro រួចបញ្ចូល License Key ខាងលើដើម្បីប្រើប្រាស់!"
            ),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if data.startswith("verify:"):
        md5_hash = data.split(":", 1)[1].strip()
        invoice = PENDING_INVOICES.get(md5_hash)
        if not invoice:
            await context.bot.send_message(
                chat_id=chat_id,
                text="⚠️ រកមិនឃើញវិក្កយបត្រនេះទេ ឬវាបានផុតកំណត់ហើយ។ សូមចុច /start ម្ដងទៀត។",
            )
            return

        if invoice.get("paid"):
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"✅ ការបង់ប្រាក់រួចរាល់ហើយ! License Key: `{invoice.get('license_key')}`",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        try:
            status = await asyncio.to_thread(check_bakong_payment_status, md5_hash)
        except Exception as exc:
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"❌ មានបញ្ហាក្នុងការតភ្ជាប់ Bakong API: {exc}",
            )
            return

        if status == "PAID":
            await fulfill_paid_invoice(md5_hash, context.bot, reason="manual-verify")
        elif status == "EXPIRED":
            await context.bot.send_message(
                chat_id=chat_id,
                text="⌛ QR កូដនេះបានផុតកំណត់ហើយ។ សូមចុច /start ដើម្បីបង្កើត QR ថ្មី។",
            )
        else:
            await context.bot.send_message(
                chat_id=chat_id,
                text=(
                    f"⏳ មិនទាន់ទទួលបានការបង់ប្រាក់នៅឡើយទេ (Status: `{status}`)។\n"
                    "សូមស្កេនបង់ប្រាក់រួចរង់ចាំបន្តិច ឬចុច Verify ម្ដងទៀត។"
                ),
                parse_mode=ParseMode.MARKDOWN,
            )


def _is_admin(update: Update) -> bool:
    if ADMIN_TELEGRAM_ID is None or not update.effective_user:
        return False
    return update.effective_user.id == ADMIN_TELEGRAM_ID


async def _require_admin(update: Update) -> bool:
    if _is_admin(update):
        return True
    if update.message:
        await update.message.reply_text("⛔ Admin only command.")
    return False


async def cmd_genkey(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin: /genkey <plan> <days>"""
    if not await _require_admin(update) or not update.message:
        return

    args = context.args or []
    plan = args[0].lower() if len(args) >= 1 else "monthly"
    if len(args) >= 2:
        try:
            days = max(0, int(args[1]))
        except ValueError:
            await update.message.reply_text("Usage: `/genkey <plan> <days>` (e.g. `/genkey monthly 30` or `/genkey lifetime 0`)", parse_mode=ParseMode.MARKDOWN)
            return
    else:
        days = 30 if plan == "monthly" else (3 if plan == "trial" else 0)

    try:
        record = await asyncio.to_thread(insert_license_into_supabase, plan, days)
        await update.message.reply_text(
            f"✅ *Created License Key:*\n"
            f"🔑 `{record['license_key']}`\n"
            f"📦 Plan: `{record['plan']}`\n"
            f"📅 Expires: `{record['expires_at'] or 'NEVER (Lifetime)'}`",
            parse_mode=ParseMode.MARKDOWN,
        )
    except Exception as exc:
        await update.message.reply_text(f"❌ Failed to generate key: {exc}")


async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin: /ban <license_key>"""
    if not await _require_admin(update) or not update.message:
        return
    if not context.args:
        await update.message.reply_text("Usage: `/ban <license_key>`", parse_mode=ParseMode.MARKDOWN)
        return

    key = context.args[0].strip().upper()
    try:
        client = get_supabase_client()
        resp = await asyncio.to_thread(
            lambda: client.table("licenses")
            .update({"status": "banned"})
            .eq("license_key", key)
            .execute()
        )
        rows = getattr(resp, "data", None) or []
        if not rows:
            await update.message.reply_text(f"⚠️ Key `{key}` not found.", parse_mode=ParseMode.MARKDOWN)
        else:
            await update.message.reply_text(f"🚫 Banned license key `{key}`.", parse_mode=ParseMode.MARKDOWN)
    except Exception as exc:
        await update.message.reply_text(f"❌ Ban failed: {exc}")


async def cmd_resetdevice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin: /resetdevice <license_key>"""
    if not await _require_admin(update) or not update.message:
        return
    if not context.args:
        await update.message.reply_text("Usage: `/resetdevice <license_key>`", parse_mode=ParseMode.MARKDOWN)
        return

    key = context.args[0].strip().upper()
    try:
        client = get_supabase_client()
        resp = await asyncio.to_thread(
            lambda: client.table("licenses")
            .update({"device_id": None})
            .eq("license_key", key)
            .execute()
        )
        rows = getattr(resp, "data", None) or []
        if not rows:
            await update.message.reply_text(f"⚠️ Key `{key}` not found.", parse_mode=ParseMode.MARKDOWN)
        else:
            await update.message.reply_text(
                f"🔄 Reset `device_id` to `NULL` for `{key}`. User can activate on a new PC.",
                parse_mode=ParseMode.MARKDOWN,
            )
    except Exception as exc:
        await update.message.reply_text(f"❌ Reset device failed: {exc}")


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin: /stats"""
    if not await _require_admin(update) or not update.message:
        return

    try:
        client = get_supabase_client()
        resp = await asyncio.to_thread(
            lambda: client.table("licenses").select("plan,status,device_id").execute()
        )
        rows = getattr(resp, "data", None) or []
        total = len(rows)
        active = sum(1 for r in rows if str(r.get("status")).lower() == "active")
        banned = sum(1 for r in rows if str(r.get("status")).lower() == "banned")
        monthly = sum(1 for r in rows if str(r.get("plan")).lower() == "monthly")
        lifetime = sum(1 for r in rows if str(r.get("plan")).lower() == "lifetime")
        trial = sum(1 for r in rows if str(r.get("plan")).lower() == "trial")
        bound = sum(1 for r in rows if r.get("device_id"))
        est_revenue = monthly * 5 + lifetime * 15

        await update.message.reply_text(
            "📊 *VoxaKH Studio License & Sales Stats*\n\n"
            f"• Total Keys: *{total}*\n"
            f"• Active: *{active}* | Banned: *{banned}*\n"
            f"• Bound to PC: *{bound}*\n"
            f"• Plans — Monthly: *{monthly}* ($5) | Lifetime: *{lifetime}* ($15) | Trial: *{trial}*\n"
            f"• Estimated Sales Revenue: *${est_revenue:,.2f} USD*",
            parse_mode=ParseMode.MARKDOWN,
        )
    except Exception as exc:
        await update.message.reply_text(f"❌ Failed to load stats: {exc}")


async def _notify_admin_aba_payment(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    plan_key: str,
    photo_file_id: Optional[str] = None,
) -> None:
    """Forward ABA payment confirmation/slip to Admin with 1-click Approve/Reject buttons."""
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    order = PENDING_ABA_ORDERS.get(user.id) or {
        "user_id": user.id,
        "chat_id": chat.id,
        "plan": plan_key,
        "amount": PLANS[plan_key]["amount"],
        "bill_number": "ABA-SLIP",
    }
    plan = PLANS.get(plan_key, PLANS["monthly"])
    uname = f"@{user.username}" if user.username else user.full_name

    if ADMIN_TELEGRAM_ID:
        admin_kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "✅ Approve Monthly ($5)",
                        callback_data=f"approve:{user.id}:{chat.id}:monthly",
                    ),
                    InlineKeyboardButton(
                        "👑 Approve Lifetime ($15)",
                        callback_data=f"approve:{user.id}:{chat.id}:lifetime",
                    ),
                ],
                [
                    InlineKeyboardButton(
                        "❌ Reject",
                        callback_data=f"reject:{user.id}:{chat.id}",
                    )
                ],
            ]
        )
        admin_text = (
            "💰 *New ABA Payment Verification Request*\n"
            f"👤 User: {uname} (`{user.id}`)\n"
            f"📦 Plan: *{plan['label']}* (${plan['amount']:.2f})\n"
            f"🧾 Ref: `{order.get('bill_number', 'N/A')}`"
        )
        if photo_file_id:
            await context.bot.send_photo(
                chat_id=ADMIN_TELEGRAM_ID,
                photo=photo_file_id,
                caption=admin_text,
                parse_mode=ParseMode.MARKDOWN,
            )
        await context.bot.send_message(
            chat_id=ADMIN_TELEGRAM_ID,
            text=admin_text + "\n👇 ចុច Approve ដើម្បីផ្ញើ License Key ជូនអតិថិជនភ្លាមៗ៖",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=admin_kb,
        )

    await context.bot.send_message(
        chat_id=chat.id,
        text=(
            "📨 *បានផ្ញើសំណើផ្ទៀងផ្ទាត់ទៅ Admin រួចរាល់!*\n"
            "សូមរង់ចាំបន្តិច Admin នឹងអនុម័ត និងផ្ញើ License Key ជូនអ្នកដោយស្វ័យប្រវត្តិ។"
        ),
        parse_mode=ParseMode.MARKDOWN,
    )


async def handle_receipt_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Forward user-uploaded ABA payment receipt screenshots to Admin."""
    if not update.message or not update.effective_user or not update.message.photo:
        return
    user_id = update.effective_user.id
    order = PENDING_ABA_ORDERS.get(user_id)
    plan_key = order["plan"] if order else "monthly"
    largest_photo = update.message.photo[-1].file_id
    await _notify_admin_aba_payment(update, context, plan_key, photo_file_id=largest_photo)


def build_application() -> Application:
    """Build and configure the Telegram Application."""
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set in backend/.env.")

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("genkey", cmd_genkey))
    app.add_handler(CommandHandler("ban", cmd_ban))
    app.add_handler(CommandHandler("resetdevice", cmd_resetdevice))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.PHOTO, handle_receipt_photo))
    return app


def main() -> None:
    logger.info("Starting VoxaKH Studio Auto-Sales Telegram Bot (24/7 polling)...")
    app = build_application()
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
