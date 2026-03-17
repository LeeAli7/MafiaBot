from __future__ import annotations

import asyncio
from collections import Counter
from enum import Enum
from typing import Dict, List, Optional, Set


# ══════════════════════════════════════════════════════════════
#  РОЛИ
# ══════════════════════════════════════════════════════════════

class Role(Enum):
    MAFIA      = "Мафия"
    CIVILIAN   = "Мирный житель"
    SHERIFF    = "Шериф"
    DOCTOR     = "Доктор"
    MANIAC     = "Маньяк"
    BODYGUARD  = "Телохранитель"
    SPY        = "Шпион"
    PROSTITUTE = "Путана"
    JOURNALIST = "Журналист"


ROLE_EMOJI: Dict[Role, str] = {
    Role.MAFIA:      "🔪",
    Role.CIVILIAN:   "👤",
    Role.SHERIFF:    "🕵️",
    Role.DOCTOR:     "💉",
    Role.MANIAC:     "🪓",
    Role.BODYGUARD:  "🛡",
    Role.SPY:        "🕶",
    Role.PROSTITUTE: "💋",
    Role.JOURNALIST: "📰",
}

ROLE_DESC: Dict[Role, str] = {
    Role.MAFIA: (
        "Убиваешь ночью вместе с сообщниками.\n"
        "💬 Ночью пиши мне в ЛС — сообщения анонимно уходят сообщникам."
    ),
    Role.CIVILIAN:  "Голосуешь днём, вычисляешь мафию. Ночью спишь.",
    Role.SHERIFF:   "Каждую ночь проверяешь одного игрока — узнаёшь его роль.",
    Role.DOCTOR:    "Каждую ночь лечишь одного игрока. Нельзя лечить одного дважды подряд.",
    Role.MANIAC:    "Одиночка. Убиваешь ночью. Победа — остаться последним живым.",
    Role.BODYGUARD: "Каждую ночь защищаешь игрока: если на него нападают — умираешь ты.",
    Role.SPY:       "Знаешь всю мафию с самого начала. Ночью пассивен.",
    Role.PROSTITUTE:"Каждую ночь блокируешь ночное действие одного игрока.",
    Role.JOURNALIST:"Один раз за игру публично раскрываешь роль любого игрока.",
}

# Минимум игроков для включения роли
ROLE_MIN_PLAYERS: Dict[Role, int] = {
    Role.SHERIFF:    4,
    Role.DOCTOR:     4,
    Role.MANIAC:     7,
    Role.BODYGUARD:  5,
    Role.SPY:        6,
    Role.PROSTITUTE: 6,
    Role.JOURNALIST: 5,
}

# Роли которые пассивны ночью (не получают кнопки)
PASSIVE_NIGHT_ROLES: Set[Role] = {Role.CIVILIAN, Role.SPY}


# ══════════════════════════════════════════════════════════════
#  ФАЗЫ
# ══════════════════════════════════════════════════════════════

class Phase(Enum):
    WAITING  = "waiting"
    NIGHT    = "night"
    DAY      = "day"
    OVER     = "over"


# ══════════════════════════════════════════════════════════════
#  НАСТРОЙКИ ИГРЫ
# ══════════════════════════════════════════════════════════════

class GameSettings:
    def __init__(self):
        # Лобби
        self.min_players: int = 4
        self.max_players: int = 15

        # Роли (можно включать/выключать)
        self.role_enabled: Dict[Role, bool] = {
            Role.SHERIFF:    True,
            Role.DOCTOR:     True,
            Role.MANIAC:     False,
            Role.BODYGUARD:  False,
            Role.SPY:        False,
            Role.PROSTITUTE: False,
            Role.JOURNALIST: False,
        }

        # Тайм-ауты (переопределяют глобальные)
        self.night_timeout:     int = 45
        self.vote_timeout:      int = 90
        self.last_word_timeout: int = 30

        # Правила
        self.doctor_no_repeat:   bool = True   # нельзя лечить одного дважды подряд
        self.reveal_role_on_vote: bool = True   # показывать роль изгнанного
        self.reveal_role_on_kill: bool = False  # показывать роль убитого ночью
        self.allow_self_heal:    bool = True    # доктор может лечить себя
        self.max_days:           int  = 15      # максимум раундов до ничьи
        self.mafia_chat:         bool = True    # чат мафии в ЛС
        self.last_word:          bool = True    # последнее слово

        # Количество мафии (None = авто n//3)
        self.mafia_count: Optional[int] = None


# ══════════════════════════════════════════════════════════════
#  ИГРОК
# ══════════════════════════════════════════════════════════════

class Player:
    def __init__(self, uid: int, username: str, first_name: str):
        self.id       = uid
        self.username = username or first_name or f"id{uid}"
        self.role: Optional[Role] = None
        self.is_alive  = True
        self.vote_target: Optional[int] = None
        self.has_voted   = False
        self.journalist_used = False
        self.dm_msg_id: Optional[int] = None

    def tag(self) -> str:
        return f"@{self.username}"
