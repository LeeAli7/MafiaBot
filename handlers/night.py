"""handlers/night.py — ночные действия из ЛС."""
from __future__ import annotations

from aiogram import Bot, Dispatcher, types, F
from game import get_game
from models import Role, Phase


def _parse(data: str, prefix: str) -> tuple[int, int]:
    s = data[len(prefix):]
    tid_s, cid_s = s.rsplit("_", 1)
    return int(tid_s), int(cid_s)


async def _done(cb: types.CallbackQuery, cid: int, text: str):
    game = get_game(cid)
    if not game:
        await cb.answer()
        return
    player = game.get(cb.from_user.id)
    if not player:
        await cb.answer()
        return
    await cb.answer(text[:200])
    try:
        await cb.message.edit_text(f"✅ {text}", parse_mode="HTML")
    except Exception:
        pass
    player.dm_msg_id = None
    game.mark_ready(player.id)


def register(dp: Dispatcher, bot: Bot):

    @dp.callback_query(F.data.startswith("nk_"))
    async def cb_nk(cb: types.CallbackQuery):
        tid, cid = _parse(cb.data, "nk_")
        game = get_game(cid)
        if not game or game.phase != Phase.NIGHT:
            await cb.answer("Ночь закончилась.")
            return
        p = game.get(cb.from_user.id)
        if not p or p.role != Role.MAFIA or not p.is_alive:
            await cb.answer("Ошибка.")
            return
        t = game.get(tid)
        if not t or not t.is_alive or t.role == Role.MAFIA:
            await cb.answer("Недопустимая цель.", show_alert=True)
            return
        # ← ФИКС: голос мафии — консенсус
        game.mafia_votes[cb.from_user.id] = tid
        # Уведомить сообщников о выборе
        teammates = [p2 for p2 in game.by_role(Role.MAFIA) if p2.id != cb.from_user.id]
        for tm in teammates:
            try:
                await bot.send_message(
                    tm.id,
                    f"🔪 <i>[Мафия]</i> @{p.username} выбирает @{t.username}",
                    parse_mode="HTML",
                )
            except Exception:
                pass
        await _done(cb, cid, f"🔪 Твой выбор: @{t.username}")

    @dp.callback_query(F.data.startswith("nh_"))
    async def cb_nh(cb: types.CallbackQuery):
        tid, cid = _parse(cb.data, "nh_")
        game = get_game(cid)
        if not game or game.phase != Phase.NIGHT:
            await cb.answer()
            return
        p = game.get(cb.from_user.id)
        if not p or p.role != Role.DOCTOR or not p.is_alive:
            await cb.answer("Ошибка.")
            return
        # ← ФИКС: нельзя лечить одного дважды подряд
        if game.settings.doctor_no_repeat and tid == game.doctor_last:
            await cb.answer("Нельзя лечить одного дважды подряд!", show_alert=True)
            return
        t = game.get(tid)
        game.doctor_target = tid
        await _done(cb, cid, f"💉 Лечишь: @{t.username if t else '?'}")

    @dp.callback_query(F.data.startswith("nc_"))
    async def cb_nc(cb: types.CallbackQuery):
        tid, cid = _parse(cb.data, "nc_")
        game = get_game(cid)
        if not game or game.phase != Phase.NIGHT:
            await cb.answer()
            return
        p = game.get(cb.from_user.id)
        if not p or p.role != Role.SHERIFF or not p.is_alive:
            await cb.answer("Ошибка.")
            return
        t = game.get(tid)
        if t:
            try:
                await bot.send_message(
                    p.id,
                    f"🕵️ <b>@{t.username}</b> — это <b>{t.role.value}</b>",
                    parse_mode="HTML",
                )
            except Exception:
                pass
        await _done(cb, cid, f"🕵️ Проверено: @{t.username if t else '?'}")

    @dp.callback_query(F.data.startswith("nm_"))
    async def cb_nm(cb: types.CallbackQuery):
        tid, cid = _parse(cb.data, "nm_")
        game = get_game(cid)
        if not game or game.phase != Phase.NIGHT:
            await cb.answer()
            return
        p = game.get(cb.from_user.id)
        if not p or p.role != Role.MANIAC or not p.is_alive:
            await cb.answer("Ошибка.")
            return
        t = game.get(tid)
        game.maniac_target = tid
        await _done(cb, cid, f"🪓 Жертва: @{t.username if t else '?'}")

    @dp.callback_query(F.data.startswith("ng_"))
    async def cb_ng(cb: types.CallbackQuery):
        tid, cid = _parse(cb.data, "ng_")
        game = get_game(cid)
        if not game or game.phase != Phase.NIGHT:
            await cb.answer()
            return
        p = game.get(cb.from_user.id)
        if not p or p.role != Role.BODYGUARD or not p.is_alive:
            await cb.answer("Ошибка.")
            return
        # ← ФИКС: нельзя защищать себя
        if tid == cb.from_user.id:
            await cb.answer("Нельзя защищать себя!", show_alert=True)
            return
        t = game.get(tid)
        game.guard_target = tid
        await _done(cb, cid, f"🛡 Охраняешь: @{t.username if t else '?'}")

    @dp.callback_query(F.data.startswith("nb_"))
    async def cb_nb(cb: types.CallbackQuery):
        tid, cid = _parse(cb.data, "nb_")
        game = get_game(cid)
        if not game or game.phase != Phase.NIGHT:
            await cb.answer()
            return
        p = game.get(cb.from_user.id)
        if not p or p.role != Role.PROSTITUTE or not p.is_alive:
            await cb.answer("Ошибка.")
            return
        # ← ФИКС: нельзя блокировать себя
        if tid == cb.from_user.id:
            await cb.answer("Нельзя блокировать себя!", show_alert=True)
            return
        t = game.get(tid)
        game.block_target = tid
        await _done(cb, cid, f"💋 Блокируешь: @{t.username if t else '?'}")

    @dp.callback_query(F.data.startswith("nj_"))
    async def cb_nj(cb: types.CallbackQuery):
        tid, cid = _parse(cb.data, "nj_")
        game = get_game(cid)
        if not game or game.phase != Phase.NIGHT:
            await cb.answer()
            return
        p = game.get(cb.from_user.id)
        if not p or p.role != Role.JOURNALIST or not p.is_alive:
            await cb.answer("Ошибка.")
            return
        if p.journalist_used:
            await cb.answer("Уже использовано!", show_alert=True)
            return
        t = game.get(tid)
        game.journal_target = tid
        await _done(cb, cid, f"📰 Раскроешь: @{t.username if t else '?'}")

    @dp.callback_query(F.data.startswith("ns_"))
    async def cb_ns(cb: types.CallbackQuery):
        cid = int(cb.data[3:])
        game = get_game(cid)
        if not game or game.phase != Phase.NIGHT:
            await cb.answer()
            return
        p = game.get(cb.from_user.id)
        if not p:
            await cb.answer()
            return
        await _done(cb, cid, "💤 Спишь.")
