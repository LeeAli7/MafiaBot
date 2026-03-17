"""handlers/lobby.py — лобби, настройки, старт игры."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command

from game import new_game, get_game, remove_game
from keyboards import (
    kb_lobby, kb_settings_main, settings_main_text,
    kb_settings_roles, kb_settings_players,
    kb_settings_timers, kb_settings_rules, kb_settings_mafia_count,
)
from models import Role, Phase
import ratings

log = logging.getLogger(__name__)


def _lobby_txt(game) -> str:
    rows = "\n".join(f"{i}. @{p.username}" for i, p in enumerate(game.players.values(), 1))
    s = game.settings
    return (
        f"🕵️‍♂️ <b>Лобби Мафии</b>\n\n"
        f"<b>Игроки ({len(game.players)}/{s.max_players}):</b>\n{rows or '  (пусто)'}"
    )


def _require_creator(cb: types.CallbackQuery, game) -> bool:
    if game and cb.from_user.id == game.creator_id:
        return True
    return False


def register(dp: Dispatcher, bot: Bot):

    # ── /start (в личке) ────────────────────────────────────

    @dp.message(Command("start"))
    async def cmd_start(msg: types.Message):
        if msg.chat.type == "private":
            await msg.answer(
                "👋 Привет! Я бот для <b>Мафии</b>.\n"
                "Добавь меня в группу и напиши /newgame.",
                parse_mode="HTML",
            )

    # ── /newgame ─────────────────────────────────────────────

    @dp.message(Command("newgame"))
    async def cmd_newgame(msg: types.Message):
        cid = msg.chat.id
        if cid in (g.chat_id for g in []):  # placeholder
            pass
        if get_game(cid):
            await msg.answer("⚠️ Игра уже идёт. /stopgame — чтобы остановить.")
            return
        game = new_game(cid, msg.from_user.id)
        game.add_player(
            msg.from_user.id,
            msg.from_user.username or "",
            msg.from_user.first_name,
        )
        m = await msg.answer(
            _lobby_txt(game),
            reply_markup=kb_lobby(is_creator=True),
            parse_mode="HTML",
        )
        game.lobby_msg_id = m.message_id
        try:
            await msg.delete()
        except Exception:
            pass

    # ── Войти ────────────────────────────────────────────────

    @dp.callback_query(F.data == "join")
    async def cb_join(cb: types.CallbackQuery):
        game = get_game(cb.message.chat.id)
        if not game or game.phase != Phase.WAITING:
            await cb.answer("Нельзя войти сейчас.", show_alert=True)
            return
        result = game.add_player(
            cb.from_user.id,
            cb.from_user.username or "",
            cb.from_user.first_name,
        )
        if result == "already":
            await cb.answer("Ты уже в игре!")
            return
        if result == "full":
            await cb.answer(f"Игра заполнена ({game.settings.max_players} игроков)!", show_alert=True)
            return
        await cb.answer("✅ Ты в игре!")
        is_creator = (cb.from_user.id == game.creator_id)
        await cb.message.edit_text(
            _lobby_txt(game),
            reply_markup=kb_lobby(is_creator=is_creator),
            parse_mode="HTML",
        )

    # ── Рейтинг ──────────────────────────────────────────────

    @dp.callback_query(F.data == "rating")
    async def cb_rating(cb: types.CallbackQuery):
        await cb.answer()
        await cb.message.answer(ratings.top10(), parse_mode="HTML")

    @dp.message(Command("rating"))
    async def cmd_rating(msg: types.Message):
        await msg.answer(ratings.top10(), parse_mode="HTML")

    # ── Старт ────────────────────────────────────────────────

    @dp.callback_query(F.data == "force_start")
    async def cb_force_start(cb: types.CallbackQuery):
        game = get_game(cb.message.chat.id)
        if not game or game.phase != Phase.WAITING:
            await cb.answer("Нельзя.", show_alert=True)
            return
        # ← ФИКС: только создатель запускает
        if cb.from_user.id != game.creator_id:
            await cb.answer("Только создатель может начать игру!", show_alert=True)
            return
        if len(game.players) < game.settings.min_players:
            await cb.answer(
                f"Нужно минимум {game.settings.min_players} игрока "
                f"(сейчас {len(game.players)}).",
                show_alert=True,
            )
            return
        await cb.message.edit_text(
            f"🎮 <b>Игра начинается!</b>  Игроков: {len(game.players)}",
            parse_mode="HTML",
        )
        # Импортируем здесь чтобы избежать circular import
        from game_loop import game_loop
        task = asyncio.create_task(game_loop(game, bot))
        game._task = task

    # ── /stopgame ────────────────────────────────────────────

    @dp.message(Command("stopgame"))
    async def cmd_stop(msg: types.Message):
        game = get_game(msg.chat.id)
        if not game:
            await msg.answer("Нет активной игры.")
            return
        if msg.from_user.id != game.creator_id:
            await msg.answer("Только создатель может остановить игру.")
            return
        remove_game(msg.chat.id)
        await msg.answer("🛑 Игра остановлена.")
        try:
            await msg.delete()
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════
    #  НАСТРОЙКИ
    # ══════════════════════════════════════════════════════════

    async def _require(cb: types.CallbackQuery):
        """Проверяет что пользователь — создатель. Возвращает game или None."""
        game = get_game(cb.message.chat.id)
        if not game:
            await cb.answer("Нет игры!", show_alert=True)
            return None
        if cb.from_user.id != game.creator_id:
            await cb.answer("Только создатель меняет настройки!", show_alert=True)
            return None
        return game

    @dp.callback_query(F.data == "cfg_main")
    async def cb_cfg_main(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        await cb.message.edit_text(
            settings_main_text(game.settings),
            reply_markup=kb_settings_main(game.settings),
            parse_mode="HTML",
        )
        await cb.answer()

    @dp.callback_query(F.data == "cfg_roles")
    async def cb_cfg_roles(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        await cb.message.edit_text(
            "⚙️ <b>Роли</b>\nМафия и Мирные всегда включены.",
            reply_markup=kb_settings_roles(game.settings),
            parse_mode="HTML",
        )
        await cb.answer()

    @dp.callback_query(F.data.startswith("tog_"))
    async def cb_toggle_role(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        try:
            role = Role[cb.data[4:]]
        except KeyError:
            await cb.answer()
            return
        s = game.settings
        s.role_enabled[role] = not s.role_enabled.get(role, False)
        await cb.answer("✅ Включено" if s.role_enabled[role] else "❌ Выключено")
        await cb.message.edit_reply_markup(reply_markup=kb_settings_roles(s))

    @dp.callback_query(F.data == "cfg_players")
    async def cb_cfg_players(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        await cb.message.edit_text(
            "⚙️ <b>Игроки</b>",
            reply_markup=kb_settings_players(game.settings),
            parse_mode="HTML",
        )
        await cb.answer()

    @dp.callback_query(F.data.in_({"cfg_minp_dec", "cfg_minp_inc", "cfg_maxp_dec", "cfg_maxp_inc"}))
    async def cb_players_count(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        s = game.settings
        if cb.data == "cfg_minp_inc":   s.min_players = min(s.min_players + 1, s.max_players - 1)
        elif cb.data == "cfg_minp_dec": s.min_players = max(2, s.min_players - 1)
        elif cb.data == "cfg_maxp_inc": s.max_players = min(s.max_players + 1, 20)
        elif cb.data == "cfg_maxp_dec": s.max_players = max(s.min_players + 1, s.max_players - 1)
        await cb.answer(f"Мин: {s.min_players} / Макс: {s.max_players}")
        await cb.message.edit_reply_markup(reply_markup=kb_settings_players(s))

    @dp.callback_query(F.data == "cfg_timers")
    async def cb_cfg_timers(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        await cb.message.edit_text(
            "⚙️ <b>Тайм-ауты</b>",
            reply_markup=kb_settings_timers(game.settings),
            parse_mode="HTML",
        )
        await cb.answer()

    @dp.callback_query(F.data.startswith("cfg_night_"))
    async def cb_timer_night(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        v = int(cb.data.split("_")[-1])
        game.settings.night_timeout = v
        await cb.answer(f"Ночь: {v}с")
        await cb.message.edit_reply_markup(reply_markup=kb_settings_timers(game.settings))

    @dp.callback_query(F.data.startswith("cfg_vote_"))
    async def cb_timer_vote(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        v = int(cb.data.split("_")[-1])
        game.settings.vote_timeout = v
        await cb.answer(f"Голосование: {v}с")
        await cb.message.edit_reply_markup(reply_markup=kb_settings_timers(game.settings))

    @dp.callback_query(F.data.startswith("cfg_lw_"))
    async def cb_timer_lw(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        v = int(cb.data.split("_")[-1])
        game.settings.last_word_timeout = v
        await cb.answer(f"Последнее слово: {v}с")
        await cb.message.edit_reply_markup(reply_markup=kb_settings_timers(game.settings))

    @dp.callback_query(F.data == "cfg_rules")
    async def cb_cfg_rules(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        await cb.message.edit_text(
            "⚙️ <b>Правила игры</b>",
            reply_markup=kb_settings_rules(game.settings),
            parse_mode="HTML",
        )
        await cb.answer()

    _RULE_TOGGLES = {
        "cfg_r_doctor_repeat": "doctor_no_repeat",
        "cfg_r_self_heal":     "allow_self_heal",
        "cfg_r_reveal_vote":   "reveal_role_on_vote",
        "cfg_r_reveal_kill":   "reveal_role_on_kill",
        "cfg_r_mafia_chat":    "mafia_chat",
        "cfg_r_last_word":     "last_word",
    }

    @dp.callback_query(F.data.in_(set(_RULE_TOGGLES.keys())))
    async def cb_rule_toggle(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        attr = _RULE_TOGGLES[cb.data]
        val  = not getattr(game.settings, attr)
        setattr(game.settings, attr, val)
        await cb.answer("✅ Включено" if val else "❌ Выключено")
        await cb.message.edit_reply_markup(reply_markup=kb_settings_rules(game.settings))

    @dp.callback_query(F.data.in_({"cfg_maxdays_dec", "cfg_maxdays_inc"}))
    async def cb_maxdays(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        s = game.settings
        if cb.data == "cfg_maxdays_inc": s.max_days = min(s.max_days + 1, 30)
        else:                            s.max_days = max(5, s.max_days - 1)
        await cb.answer(f"Макс. дней: {s.max_days}")
        await cb.message.edit_reply_markup(reply_markup=kb_settings_rules(s))

    @dp.callback_query(F.data == "cfg_mafia_count")
    async def cb_cfg_mc(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        await cb.message.edit_text(
            "⚙️ <b>Количество мафии</b>",
            reply_markup=kb_settings_mafia_count(game.settings),
            parse_mode="HTML",
        )
        await cb.answer()

    @dp.callback_query(F.data.startswith("cfg_mc_"))
    async def cb_mc_value(cb: types.CallbackQuery):
        game = await _require(cb)
        if not game:
            return
        v = cb.data[7:]
        game.settings.mafia_count = None if v == "auto" else int(v)
        await cb.answer(f"Мафии: {game.settings.mafia_count or 'авто'}")
        await cb.message.edit_reply_markup(reply_markup=kb_settings_mafia_count(game.settings))

    @dp.callback_query(F.data == "back_lobby")
    async def cb_back_lobby(cb: types.CallbackQuery):
        game = get_game(cb.message.chat.id)
        if not game:
            await cb.answer()
            return
        is_creator = (cb.from_user.id == game.creator_id)
        await cb.message.edit_text(
            _lobby_txt(game),
            reply_markup=kb_lobby(is_creator=is_creator),
            parse_mode="HTML",
        )
        await cb.answer()

    @dp.callback_query(F.data == "noop")
    async def cb_noop(cb: types.CallbackQuery):
        await cb.answer()
