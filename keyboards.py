from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram.utils.keyboard import InlineKeyboardBuilder

from models import Role, ROLE_EMOJI, ROLE_MIN_PLAYERS, GameSettings

if TYPE_CHECKING:
    from game import MafiaGame
    from models import Player


def _tick(v: bool) -> str:
    return "✅" if v else "❌"


def _dot(active: bool) -> str:
    return "●" if active else "○"


# ══════════════════════════════════════════════════════════════
#  ЛОББИ
# ══════════════════════════════════════════════════════════════

def kb_lobby(is_creator: bool = False) -> object:
    b = InlineKeyboardBuilder()
    b.button(text="✋ Войти",       callback_data="join")
    b.button(text="🏆 Рейтинг",    callback_data="rating")
    if is_creator:
        b.button(text="⚙️ Настройки", callback_data="cfg_main")
        b.button(text="▶️ Начать",    callback_data="force_start")
    else:
        b.button(text="▶️ Начать",    callback_data="force_start")
    b.adjust(2)
    return b.as_markup()


# ══════════════════════════════════════════════════════════════
#  НАСТРОЙКИ — ГЛАВНАЯ СТРАНИЦА
# ══════════════════════════════════════════════════════════════

def kb_settings_main(s: GameSettings) -> object:
    b = InlineKeyboardBuilder()
    b.button(text="🎭  Роли",             callback_data="cfg_roles")
    b.button(text="👥  Игроки",           callback_data="cfg_players")
    b.button(text="⏱   Тайм-ауты",       callback_data="cfg_timers")
    b.button(text="📋  Правила игры",     callback_data="cfg_rules")
    b.button(text="🔢  Состав мафии",     callback_data="cfg_mafia_count")
    b.button(text="◀️  Назад в лобби",   callback_data="back_lobby")
    b.adjust(2, 2, 1, 1)
    return b.as_markup()


def settings_main_text(s: GameSettings) -> str:
    roles_on = [r for r, v in s.role_enabled.items() if v]
    mafia_n  = s.mafia_count or "авто (n÷3)"
    return (
        "⚙️ <b>Настройки игры</b>\n\n"
        f"👥 Игроков: {s.min_players}–{s.max_players}\n"
        f"🔪 Мафии: {mafia_n}\n"
        f"🎭 Спецроли: {', '.join(ROLE_EMOJI[r] for r in roles_on) or 'нет'}\n"
        f"⏱ Ночь: {s.night_timeout}с | Голос: {s.vote_timeout}с | Послесл.: {s.last_word_timeout}с\n"
        f"📋 Макс. дней: {s.max_days}\n"
        f"🏥 Доктор без повторов: {_tick(s.doctor_no_repeat)}\n"
        f"💬 Чат мафии: {_tick(s.mafia_chat)} | Последнее слово: {_tick(s.last_word)}\n"
    )


# ══════════════════════════════════════════════════════════════
#  НАСТРОЙКИ — РОЛИ
# ══════════════════════════════════════════════════════════════

def kb_settings_roles(s: GameSettings) -> object:
    b = InlineKeyboardBuilder()
    for r in [
        Role.SHERIFF, Role.DOCTOR, Role.MANIAC,
        Role.BODYGUARD, Role.SPY, Role.PROSTITUTE, Role.JOURNALIST,
    ]:
        on  = s.role_enabled.get(r, False)
        req = ROLE_MIN_PLAYERS.get(r, 0)
        b.button(
            text=f"{_tick(on)} {ROLE_EMOJI[r]} {r.value} (≥{req})",
            callback_data=f"tog_{r.name}",
        )
    b.button(text="◀️ Назад", callback_data="cfg_main")
    b.adjust(1)
    return b.as_markup()


# ══════════════════════════════════════════════════════════════
#  НАСТРОЙКИ — ИГРОКИ
# ══════════════════════════════════════════════════════════════

def kb_settings_players(s: GameSettings) -> object:
    b = InlineKeyboardBuilder()
    b.button(text="➖", callback_data="cfg_minp_dec")
    b.button(text=f"Мин: {s.min_players}", callback_data="noop")
    b.button(text="➕", callback_data="cfg_minp_inc")
    b.button(text="➖", callback_data="cfg_maxp_dec")
    b.button(text=f"Макс: {s.max_players}", callback_data="noop")
    b.button(text="➕", callback_data="cfg_maxp_inc")
    b.button(text="◀️ Назад", callback_data="cfg_main")
    b.adjust(3, 3, 1)
    return b.as_markup()


# ══════════════════════════════════════════════════════════════
#  НАСТРОЙКИ — ТАЙМ-АУТЫ
# ══════════════════════════════════════════════════════════════

def kb_settings_timers(s: GameSettings) -> object:
    b = InlineKeyboardBuilder()
    # Ночь
    for v in [30, 45, 60, 90]:
        b.button(text=f"{_dot(s.night_timeout==v)} {v}с (ночь)", callback_data=f"cfg_night_{v}")
    # Голосование
    for v in [60, 90, 120, 180]:
        b.button(text=f"{_dot(s.vote_timeout==v)} {v}с (голос)", callback_data=f"cfg_vote_{v}")
    # Последнее слово
    for v in [15, 30, 45, 60]:
        b.button(text=f"{_dot(s.last_word_timeout==v)} {v}с (посл.сл.)", callback_data=f"cfg_lw_{v}")
    b.button(text="◀️ Назад", callback_data="cfg_main")
    b.adjust(4, 4, 4, 1)
    return b.as_markup()


# ══════════════════════════════════════════════════════════════
#  НАСТРОЙКИ — ПРАВИЛА
# ══════════════════════════════════════════════════════════════

def kb_settings_rules(s: GameSettings) -> object:
    b = InlineKeyboardBuilder()
    b.button(text=f"{_tick(s.doctor_no_repeat)} Доктор без повторов",    callback_data="cfg_r_doctor_repeat")
    b.button(text=f"{_tick(s.allow_self_heal)} Доктор лечит себя",       callback_data="cfg_r_self_heal")
    b.button(text=f"{_tick(s.reveal_role_on_vote)} Роль при изгнании",   callback_data="cfg_r_reveal_vote")
    b.button(text=f"{_tick(s.reveal_role_on_kill)} Роль при убийстве",   callback_data="cfg_r_reveal_kill")
    b.button(text=f"{_tick(s.mafia_chat)} Чат мафии в ЛС",              callback_data="cfg_r_mafia_chat")
    b.button(text=f"{_tick(s.last_word)} Последнее слово",               callback_data="cfg_r_last_word")
    # Макс дней
    b.button(text="➖", callback_data="cfg_maxdays_dec")
    b.button(text=f"Макс. дней: {s.max_days}", callback_data="noop")
    b.button(text="➕", callback_data="cfg_maxdays_inc")
    b.button(text="◀️ Назад", callback_data="cfg_main")
    b.adjust(1, 1, 1, 1, 1, 1, 3, 1)
    return b.as_markup()


# ══════════════════════════════════════════════════════════════
#  НАСТРОЙКИ — СОСТАВ МАФИИ
# ══════════════════════════════════════════════════════════════

def kb_settings_mafia_count(s: GameSettings) -> object:
    b = InlineKeyboardBuilder()
    b.button(text=f"{_dot(s.mafia_count is None)} Авто (n÷3)", callback_data="cfg_mc_auto")
    for n in [1, 2, 3, 4, 5]:
        active = s.mafia_count == n
        b.button(text=f"{_dot(active)} {n}", callback_data=f"cfg_mc_{n}")
    b.button(text="◀️ Назад", callback_data="cfg_main")
    b.adjust(1, 5, 1)
    return b.as_markup()


# ══════════════════════════════════════════════════════════════
#  НОЧНЫЕ КНОПКИ (в ЛС)
# ══════════════════════════════════════════════════════════════

def kb_night(player: Player, game: MafiaGame) -> object:
    b   = InlineKeyboardBuilder()
    cid = game.chat_id
    s   = game.settings
    rest = [p for p in game.alive() if p.id != player.id]

    if player.role == Role.MAFIA:
        targets = [p for p in rest if p.role != Role.MAFIA]
        for p in targets:
            b.button(text=f"🔪 {p.username}", callback_data=f"nk_{p.id}_{cid}")

    elif player.role == Role.DOCTOR:
        heal_pool = game.alive() if s.allow_self_heal else rest
        for p in heal_pool:
            disabled = (s.doctor_no_repeat and p.id == game.doctor_last)
            if not disabled:
                b.button(text=f"💉 {p.username}", callback_data=f"nh_{p.id}_{cid}")

    elif player.role == Role.SHERIFF:
        for p in rest:
            b.button(text=f"🕵️ {p.username}", callback_data=f"nc_{p.id}_{cid}")

    elif player.role == Role.MANIAC:
        for p in rest:
            b.button(text=f"🪓 {p.username}", callback_data=f"nm_{p.id}_{cid}")

    elif player.role == Role.BODYGUARD:
        for p in rest:
            b.button(text=f"🛡 {p.username}", callback_data=f"ng_{p.id}_{cid}")

    elif player.role == Role.PROSTITUTE:
        for p in rest:
            b.button(text=f"💋 {p.username}", callback_data=f"nb_{p.id}_{cid}")

    elif player.role == Role.JOURNALIST and not player.journalist_used:
        for p in rest:
            b.button(text=f"📰 {p.username}", callback_data=f"nj_{p.id}_{cid}")
        b.button(text="⏭ Пропустить", callback_data=f"ns_{cid}")

    else:
        b.button(text="💤 Пропустить ход", callback_data=f"ns_{cid}")

    b.adjust(2)
    return b.as_markup()


# ══════════════════════════════════════════════════════════════
#  ГОЛОСОВАНИЕ (в ЛС)
# ══════════════════════════════════════════════════════════════

def kb_vote(game: MafiaGame, voter: Player) -> object:
    b   = InlineKeyboardBuilder()
    cid = game.chat_id
    for p in game.alive():
        if p.id != voter.id:
            b.button(text=f"☠️ {p.username}", callback_data=f"v_{p.id}_{cid}")
    b.button(text="⛔ Воздержаться", callback_data=f"v_0_{cid}")
    b.adjust(2)
    return b.as_markup()
