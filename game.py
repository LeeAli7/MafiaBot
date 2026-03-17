from __future__ import annotations

import asyncio
import random
from collections import Counter
from typing import Dict, List, Optional, Set

from models import (
    Role, Phase, Player, GameSettings,
    ROLE_MIN_PLAYERS, PASSIVE_NIGHT_ROLES,
)


class MafiaGame:
    def __init__(self, chat_id: int, creator_id: int):
        self.chat_id    = chat_id
        self.creator_id = creator_id
        self.settings   = GameSettings()

        self.players: Dict[int, Player] = {}
        self.phase = Phase.WAITING
        self.day   = 0

        # ── Ночные действия ─────────────────────────────────────
        # Мафия голосует отдельно — выбирается цель большинством
        self.mafia_votes:   Dict[int, int]  = {}  # voter_id → target_id
        self.mafia_target:  Optional[int]   = None

        self.doctor_target:  Optional[int] = None
        self.doctor_last:    Optional[int] = None  # нельзя лечить одного дважды
        self.maniac_target:  Optional[int] = None
        self.guard_target:   Optional[int] = None
        self.block_target:   Optional[int] = None
        self.journal_target: Optional[int] = None

        self.night_ready: Set[int] = set()
        self.night_event = asyncio.Event()
        self.vote_event  = asyncio.Event()

        # ── Последнее слово ──────────────────────────────────────
        self.lw_player_id: Optional[int]      = None
        self.lw_event:     Optional[asyncio.Event] = None
        self.last_word_active: bool            = False

        # ── Фоновая задача (для отмены при /stopgame) ────────────
        self._task: Optional[asyncio.Task] = None

        # ── Лобби-сообщение ──────────────────────────────────────
        self.lobby_msg_id: Optional[int] = None

    # ──────────────────────────────────────────────────────────
    #  ЛОББИ
    # ──────────────────────────────────────────────────────────

    def add_player(self, uid: int, username: str, first_name: str) -> str:
        """Возвращает 'ok' / 'already' / 'full'."""
        if uid in self.players:
            return "already"
        if len(self.players) >= self.settings.max_players:
            return "full"
        self.players[uid] = Player(uid, username, first_name)
        return "ok"

    # ──────────────────────────────────────────────────────────
    #  HELPERS
    # ──────────────────────────────────────────────────────────

    def alive(self) -> List[Player]:
        return [p for p in self.players.values() if p.is_alive]

    def by_role(self, r: Role, only_alive: bool = True) -> List[Player]:
        pool = self.alive() if only_alive else list(self.players.values())
        return [p for p in pool if p.role == r]

    def get(self, uid: int) -> Optional[Player]:
        return self.players.get(uid)

    # ──────────────────────────────────────────────────────────
    #  РАЗДАЧА РОЛЕЙ
    # ──────────────────────────────────────────────────────────

    def assign_roles(self):
        n = len(self.players)
        s = self.settings

        mafia_n = s.mafia_count if s.mafia_count else max(1, n // 3)
        pool = [Role.MAFIA] * mafia_n

        for r in [
            Role.SHERIFF, Role.DOCTOR, Role.MANIAC,
            Role.BODYGUARD, Role.SPY, Role.PROSTITUTE, Role.JOURNALIST,
        ]:
            if s.role_enabled.get(r) and n >= ROLE_MIN_PLAYERS.get(r, 0):
                pool.append(r)

        # ← ФИКС: добиваем civilians до n ПОСЛЕ всего
        while len(pool) < n:
            pool.append(Role.CIVILIAN)
        pool = pool[:n]
        random.shuffle(pool)

        for player, role in zip(self.players.values(), pool):
            player.role = role

    # ──────────────────────────────────────────────────────────
    #  НОЧЬ
    # ──────────────────────────────────────────────────────────

    def reset_night(self):
        self.mafia_votes   = {}
        self.mafia_target  = None
        self.doctor_target = None
        self.maniac_target = None
        self.guard_target  = None
        self.block_target  = None
        self.journal_target = None
        self.night_ready   = set()
        self.night_event   = asyncio.Event()

    def mark_ready(self, uid: int):
        self.night_ready.add(uid)
        if self._all_night_done():
            self.night_event.set()

    def _all_night_done(self) -> bool:
        return {p.id for p in self.alive()}.issubset(self.night_ready)

    def finalize_mafia_target(self):
        """Выбирает цель мафии большинством голосов."""
        if self.mafia_votes:
            self.mafia_target = Counter(self.mafia_votes.values()).most_common(1)[0][0]

    # ──────────────────────────────────────────────────────────
    #  РАЗРЕШЕНИЕ НОЧИ
    # ──────────────────────────────────────────────────────────

    def resolve_night(self) -> tuple[list[str], set[int]]:
        """
        Применяет ночные действия.
        Возвращает (список строк для утреннего репорта, set убитых uid).
        """
        self.finalize_mafia_target()

        killed: Set[int] = set()
        msgs: List[str]  = []

        blocked = self.block_target
        guarded = self.guard_target
        guards  = self.by_role(Role.BODYGUARD)
        guard   = guards[0] if guards else None

        def try_kill(tid: Optional[int], kill_fmt: str, save_fmt: str, guard_fmt: str):
            if not tid:
                return
            # ← ФИКС: заблокированная цель не умирает
            if tid == blocked:
                return
            t = self.players.get(tid)
            if not t or not t.is_alive or t.id in killed:
                return
            if guarded == tid and guard and guard.is_alive:
                guard.is_alive = False
                killed.add(guard.id)
                msgs.append(guard_fmt.format(g=guard.username, t=t.username))
            elif self.doctor_target == tid:
                msgs.append(save_fmt.format(t=t.username))
            else:
                t.is_alive = False
                killed.add(t.id)
                msgs.append(kill_fmt.format(t=t.username))

        try_kill(
            self.maniac_target,
            "🪓 <b>@{t}</b> убит маньяком.",
            "💉 Доктор спас <b>@{t}</b> от маньяка!",
            "🛡 <b>@{g}</b> погиб, защищая @{t} от маньяка.",
        )
        try_kill(
            self.mafia_target,
            "🔪 <b>@{t}</b> убит мафией.",
            "💉 Доктор спас <b>@{t}</b> от мафии!",
            "🛡 <b>@{g}</b> погиб, защищая @{t} от мафии.",
        )

        # Журналист
        j_list = self.by_role(Role.JOURNALIST)
        if self.journal_target and j_list and j_list[0].id not in killed:
            jt = self.players.get(self.journal_target)
            if jt:
                j_list[0].journalist_used = True
                msgs.append(
                    f"📰 Журналист раскрывает: <b>@{jt.username}</b> — "
                    f"{'🔪' if jt.role == Role.MAFIA else '👤'} <b>{jt.role.value}</b>!"
                )

        # Заблокированному — уведомление (накапливаем, отправим в обработчике)
        self._blocked_this_night = blocked

        if not msgs:
            msgs.append("😴 Ночь прошла тихо.")

        # Запомнить кого лечили (для правила нельзя дважды)
        if self.settings.doctor_no_repeat:
            self.doctor_last = self.doctor_target

        return msgs, killed

    # ──────────────────────────────────────────────────────────
    #  ГОЛОСОВАНИЕ
    # ──────────────────────────────────────────────────────────

    def reset_votes(self):
        self.vote_event = asyncio.Event()
        for p in self.players.values():
            p.vote_target = None
            p.has_voted   = False

    def _all_voted(self) -> bool:
        return all(p.has_voted for p in self.alive())

    def cast_vote(self, voter_id: int, target_id: Optional[int]) -> bool:
        """Принимает голос. Возвращает True если все проголосовали."""
        p = self.players.get(voter_id)
        if not p or not p.is_alive or p.has_voted:
            return False
        p.vote_target = target_id
        p.has_voted   = True
        if self._all_voted():
            self.vote_event.set()
        return True

    def resolve_votes(self) -> Optional[Player]:
        """Подсчитывает голоса. Возвращает изгнанного или None при ничье."""
        counts: Dict[int, int] = {}
        for p in self.alive():
            if p.vote_target:
                counts[p.vote_target] = counts.get(p.vote_target, 0) + 1
        if not counts:
            return None
        mx   = max(counts.values())
        tops = [uid for uid, c in counts.items() if c == mx]
        if len(tops) == 1:
            exiled = self.players.get(tops[0])
            if exiled:
                exiled.is_alive = False
            return exiled
        return None  # ничья

    # ──────────────────────────────────────────────────────────
    #  ПОБЕДА
    # ──────────────────────────────────────────────────────────

    def check_win(self) -> Optional[str]:
        alive   = self.alive()
        mafias  = [p for p in alive if p.role == Role.MAFIA]
        maniacs = [p for p in alive if p.role == Role.MANIAC]

        # ← ФИКС: маньяк побеждает когда остался 1 на 1 с кем угодно
        if maniacs and len(alive) <= len(maniacs) + 1:
            return "🪓 <b>Маньяк победил!</b> Последний выживший в аду."

        if not mafias and not maniacs:
            return "🎉 <b>Мирные победили!</b> Все злодеи уничтожены."

        others = [p for p in alive if p.role not in (Role.MAFIA, Role.MANIAC)]
        if mafias and len(mafias) >= len(others) + len(maniacs) and not maniacs:
            return "🩸 <b>Мафия победила!</b> Мирные в меньшинстве."

        if self.day >= self.settings.max_days:
            return "⏳ <b>Ничья!</b> Превышено максимальное число раундов."

        return None


# ══════════════════════════════════════════════════════════════
#  ГЛОБАЛЬНЫЙ РЕЕСТР
# ══════════════════════════════════════════════════════════════

_games: Dict[int, MafiaGame] = {}   # chat_id → MafiaGame
_pmap:  Dict[int, int]       = {}   # user_id → chat_id


def new_game(chat_id: int, creator_id: int) -> MafiaGame:
    g = MafiaGame(chat_id, creator_id)
    _games[chat_id] = g
    return g


def get_game(chat_id: int) -> Optional[MafiaGame]:
    return _games.get(chat_id)


def get_game_by_user(uid: int) -> Optional[MafiaGame]:
    cid = _pmap.get(uid)
    return _games.get(cid) if cid else None


def register_player(uid: int, chat_id: int):
    _pmap[uid] = chat_id


def unregister_player(uid: int):
    _pmap.pop(uid, None)


def remove_game(chat_id: int):
    g = _games.pop(chat_id, None)
    if g:
        for uid in list(g.players):
            _pmap.pop(uid, None)
        if g._task and not g._task.done():
            g._task.cancel()
