"""
game_loop.py  —  асинхронный игровой цикл.
Импортируется из handlers/game_commands.py при запуске игры.
"""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot

from config import NIGHT_TIMEOUT, VOTE_TIMEOUT, LAST_WORD_TIMEOUT
from game import MafiaGame, remove_game, register_player, unregister_player
from keyboards import kb_night, kb_vote
from models import Role, ROLE_EMOJI, ROLE_DESC, Phase, PASSIVE_NIGHT_ROLES
import ratings

log = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
#  УТИЛИТЫ ОТПРАВКИ
# ──────────────────────────────────────────────────────────────

async def _send(bot: Bot, cid: int, text: str, **kw):
    try:
        return await bot.send_message(cid, text, **kw)
    except Exception as e:
        log.warning("send %s: %s", cid, e)


async def _edit(bot: Bot, cid: int, mid: int, text: str, **kw):
    try:
        await bot.edit_message_text(text, chat_id=cid, message_id=mid, **kw)
    except Exception as e:
        log.warning("edit %s/%s: %s", cid, mid, e)


async def _dm(bot: Bot, player, text: str, **kw):
    """Редактирует последнее сообщение в ЛС или отправляет новое."""
    if player.dm_msg_id:
        await _edit(bot, player.id, player.dm_msg_id, text, **kw)
    else:
        m = await _send(bot, player.id, text, **kw)
        if m:
            player.dm_msg_id = m.message_id


async def _dm_clear(bot: Bot, player, text: str = "✅"):
    if player.dm_msg_id:
        await _edit(bot, player.id, player.dm_msg_id, text, parse_mode="HTML")
        player.dm_msg_id = None


async def _clear_all_dm(bot: Bot, game: MafiaGame, text: str = "✅"):
    for p in game.alive():
        if p.dm_msg_id:
            await _dm_clear(bot, p, text)


# ──────────────────────────────────────────────────────────────
#  ОСНОВНОЙ ЦИКЛ
# ──────────────────────────────────────────────────────────────

async def game_loop(game: MafiaGame, bot: Bot):
    try:
        await _start_phase(game, bot)
        await _night_loop(game, bot)
    except asyncio.CancelledError:
        log.info("game_loop cancelled for chat %s", game.chat_id)
    except Exception as e:
        log.exception("game_loop error: %s", e)
        await _send(bot, game.chat_id, "❌ Произошла внутренняя ошибка, игра остановлена.")
        remove_game(game.chat_id)


async def _start_phase(game: MafiaGame, bot: Bot):
    """Раздаёт роли и отправляет их игрокам."""
    game.assign_roles()
    for uid in game.players:
        register_player(uid, game.chat_id)

    mafia_names = [p.username for p in game.players.values() if p.role == Role.MAFIA]

    for player in game.players.values():
        r    = player.role
        text = (
            f"🎭 Твоя роль: <b>{ROLE_EMOJI[r]} {r.value}</b>\n\n"
            f"{ROLE_DESC[r]}"
        )
        if r == Role.MAFIA:
            others = [n for n in mafia_names if n != player.username]
            if others:
                text += f"\n\n🤝 Сообщники: {', '.join('@' + n for n in others)}"
        if r == Role.SPY:
            text += f"\n\n🕶 Мафия: {', '.join('@' + n for n in mafia_names)}"

        m = await _send(bot, player.id, text, parse_mode="HTML")
        if m:
            player.dm_msg_id = m.message_id
        else:
            # ← ФИКС: уведомляем чат что игрок не получил роль
            await _send(
                bot, game.chat_id,
                f"⚠️ @{player.username} заблокировал бота в ЛС — не получил роль! "
                f"Напишите /start боту в личку.",
            )


# ──────────────────────────────────────────────────────────────
#  НОЧЬ
# ──────────────────────────────────────────────────────────────

async def _night_loop(game: MafiaGame, bot: Bot):
    while True:
        await _do_night(game, bot)
        winner = game.check_win()
        if winner:
            await _end_game(game, bot, winner)
            return

        await _do_day(game, bot)
        winner = game.check_win()
        if winner:
            await _end_game(game, bot, winner)
            return


async def _do_night(game: MafiaGame, bot: Bot):
    game.phase = Phase.NIGHT
    game.day  += 1
    game.reset_night()

    timeout = game.settings.night_timeout

    await _send(
        bot, game.chat_id,
        f"🌑 <b>Ночь {game.day}</b>  —  город засыпает.",
        parse_mode="HTML",
    )

    # ← ФИКС: пассивным ролям не отправляем кнопки
    for player in game.alive():
        if player.role in PASSIVE_NIGHT_ROLES:
            game.mark_ready(player.id)
            await _dm(bot, player,
                f"🌑 <b>Ночь {game.day}</b> — ты спишь. Жди утра.",
                parse_mode="HTML",
            )
        else:
            text = (
                f"🌑 <b>Ночь {game.day}</b> — твой ход\n"
                f"{ROLE_EMOJI[player.role]} <b>{player.role.value}</b>"
            )
            await _dm(bot, player, text,
                reply_markup=kb_night(player, game),
                parse_mode="HTML",
            )

    try:
        await asyncio.wait_for(game.night_event.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        pass

    # Применяем ночь
    msgs, killed_ids = game.resolve_night()

    # Уведомить заблокированного (если блок был)
    blocked_id = getattr(game, "_blocked_this_night", None)
    if blocked_id:
        bp = game.players.get(blocked_id)
        if bp and bp.id not in killed_ids:
            await _send(bot, bp.id,
                "🚫 Кто-то помешал тебе действовать этой ночью.",
            )

    # Последние слова убитых
    if game.settings.last_word:
        for pid in list(killed_ids):
            dead = game.players.get(pid)
            if dead:
                await _do_last_word(game, bot, dead)

    # Утренний репорт
    role_killed = ""
    if game.settings.reveal_role_on_kill:
        reveals = []
        for pid in killed_ids:
            p = game.players.get(pid)
            if p:
                reveals.append(f"{ROLE_EMOJI[p.role]} {p.role.value}")
        if reveals:
            role_killed = "\nРоли: " + ", ".join(reveals)

    await _send(
        bot, game.chat_id,
        f"☀️ <b>День {game.day}</b>\n\n" + "\n".join(msgs) + role_killed,
        parse_mode="HTML",
    )


# ──────────────────────────────────────────────────────────────
#  ПОСЛЕДНЕЕ СЛОВО
# ──────────────────────────────────────────────────────────────

async def _do_last_word(game: MafiaGame, bot: Bot, dead):
    timeout = game.settings.last_word_timeout

    # ← ФИКС: флаг вместо смены фазы (ночные кнопки продолжают работать)
    game.last_word_active = True
    game.lw_player_id     = dead.id
    game.lw_event         = asyncio.Event()

    await _dm_clear(bot, dead,
        f"💀 <b>Ты погиб!</b>\n\n"
        f"У тебя <b>{timeout} секунд</b> на последнее слово.\n"
        f"Просто напиши мне сюда — и оно появится в чате.",
    )

    try:
        await asyncio.wait_for(game.lw_event.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        await _send(bot, game.chat_id,
            f"🪦 <b>@{dead.username}</b> промолчал...",
            parse_mode="HTML",
        )

    game.last_word_active = False
    game.lw_player_id     = None
    game.lw_event         = None


# ──────────────────────────────────────────────────────────────
#  ДЕНЬ / ГОЛОСОВАНИЕ
# ──────────────────────────────────────────────────────────────

async def _do_day(game: MafiaGame, bot: Bot):
    game.phase = Phase.DAY
    game.reset_votes()
    timeout = game.settings.vote_timeout

    alive = game.alive()
    await _send(
        bot, game.chat_id,
        f"🗣 <b>День {game.day}</b>  ·  живых: {len(alive)}\n"
        f"Голосование в личке. Завершится как только все проголосуют или через {timeout}с.",
        parse_mode="HTML",
    )

    for player in alive:
        await _dm(bot, player,
            f"🗳 <b>День {game.day}</b> — кого изгнать?",
            reply_markup=kb_vote(game, player),
            parse_mode="HTML",
        )

    try:
        await asyncio.wait_for(game.vote_event.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        pass

    # Убираем кнопки у всех
    await _clear_all_dm(bot, game, "✅ Голосование завершено.")

    exiled = game.resolve_votes()
    if exiled:
        role_txt = (
            f"\nРоль: {ROLE_EMOJI[exiled.role]} <b>{exiled.role.value}</b>"
            if game.settings.reveal_role_on_vote else ""
        )
        await _send(
            bot, game.chat_id,
            f"⚖️ <b>@{exiled.username}</b> изгнан!{role_txt}\n\n🕯 Последнее слово...",
            parse_mode="HTML",
        )
        if game.settings.last_word:
            await _do_last_word(game, bot, exiled)
    else:
        await _send(bot, game.chat_id, "🤷 Голоса разделились — никто не изгнан.", parse_mode="HTML")


# ──────────────────────────────────────────────────────────────
#  КОНЕЦ ИГРЫ
# ──────────────────────────────────────────────────────────────

async def _end_game(game: MafiaGame, bot: Bot, result: str):
    game.phase = Phase.OVER

    reveal = "\n".join(
        f"{'✅' if p.is_alive else '💀'} @{p.username} — {ROLE_EMOJI[p.role]} {p.role.value}"
        for p in game.players.values()
    )

    alive_ids = {p.id for p in game.alive()}
    ratings.apply_game_result(list(game.players.values()), alive_ids, result)

    for p in game.players.values():
        await _dm_clear(bot, p, "🏁 Игра окончена!")
        unregister_player(p.id)

    await _send(
        bot, game.chat_id,
        f"🏁 <b>Игра окончена!</b>\n\n{result}\n\n<b>Роли:</b>\n{reveal}",
        parse_mode="HTML",
    )

    remove_game(game.chat_id)
