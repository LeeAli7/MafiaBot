"""handlers/day.py — дневное голосование и ЛС-сообщения (чат мафии, последнее слово)."""
from __future__ import annotations

from aiogram import Bot, Dispatcher, types, F
from game import get_game, get_game_by_user
from models import Role, Phase


def register(dp: Dispatcher, bot: Bot):

    # ── Голосование ───────────────────────────────────────────

    @dp.callback_query(F.data.startswith("v_"))
    async def cb_vote(cb: types.CallbackQuery):
        parts = cb.data.split("_")   # v _ tid _ cid
        cid   = int(parts[-1])
        tid   = int(parts[-2])
        game  = get_game(cid)

        if not game or game.phase != Phase.DAY:
            await cb.answer("Голосование не активно.", show_alert=True)
            return

        p = game.get(cb.from_user.id)
        if not p or not p.is_alive:
            await cb.answer("Ты мёртв.", show_alert=True)
            return
        if p.has_voted:
            await cb.answer("Ты уже проголосовал!", show_alert=True)
            return

        if tid == 0:
            game.cast_vote(p.id, None)
            await cb.answer("⛔ Воздержался.")
        else:
            t = game.get(tid)
            if not t or not t.is_alive:
                await cb.answer("Цель недоступна.", show_alert=True)
                return
            game.cast_vote(p.id, tid)
            await cb.answer(f"✅ @{t.username}")

        try:
            await cb.message.edit_text("✅ Голос принят.", parse_mode="HTML")
        except Exception:
            pass
        p.dm_msg_id = None

    # ── Личные сообщения: чат мафии + последнее слово ─────────

    @dp.message(F.chat.type == "private")
    async def dm_handler(msg: types.Message):
        uid  = msg.from_user.id
        game = get_game_by_user(uid)
        if not game:
            return

        player = game.get(uid)
        if not player:
            return

        # — Последнее слово —
        if game.last_word_active and game.lw_player_id == uid and game.lw_event:
            await bot.send_message(
                game.chat_id,
                f"🕯 <b>Последнее слово @{player.username}:</b>\n\n{msg.text or '...'}",
                parse_mode="HTML",
            )
            game.lw_event.set()
            try:
                await msg.delete()
            except Exception:
                pass
            return

        # — Чат мафии —
        if (
            game.phase == Phase.NIGHT
            and game.settings.mafia_chat
            and player.role == Role.MAFIA
            and player.is_alive
        ):
            teammates = [p for p in game.by_role(Role.MAFIA) if p.id != uid]
            if not teammates:
                await msg.reply("Ты единственный в мафии.")
                return
            for tm in teammates:
                try:
                    await bot.send_message(
                        tm.id,
                        f"🔪 <i>[Чат мафии]</i> <b>@{player.username}:</b> {msg.text or '...'}",
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
            await msg.reply("✅ Отправлено сообщникам.")
