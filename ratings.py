import json
import os
from typing import Dict

from config import RATINGS_FILE, PTS_SURVIVE, PTS_WIN, PTS_MANIAC
from models import Role

# Хранилище в памяти
_scores: Dict[int, int] = {}
_names:  Dict[int, str] = {}


def _load():
    global _scores, _names
    if os.path.exists(RATINGS_FILE):
        try:
            with open(RATINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            _scores = {int(k): v for k, v in data.get("scores", {}).items()}
            _names  = {int(k): v for k, v in data.get("names",  {}).items()}
        except Exception:
            pass


def _save():
    os.makedirs(os.path.dirname(RATINGS_FILE), exist_ok=True)
    with open(RATINGS_FILE, "w", encoding="utf-8") as f:
        json.dump({"scores": _scores, "names": _names}, f, ensure_ascii=False, indent=2)


_load()


def update(uid: int, username: str, pts: int):
    _scores[uid] = _scores.get(uid, 0) + pts
    _names[uid]  = username
    _save()


def apply_game_result(players, alive_ids: set, result_text: str):
    """Начисляет очки всем участникам завершённой игры."""
    for p in players:
        pts = 0
        if p.id in alive_ids:
            pts += PTS_SURVIVE
        if "Мирные" in result_text and p.role not in (Role.MAFIA, Role.MANIAC):
            pts += PTS_WIN
        elif "Мафия" in result_text and p.role == Role.MAFIA:
            pts += PTS_WIN
        elif "Маньяк" in result_text and p.role == Role.MANIAC:
            pts += PTS_MANIAC
        if pts:
            update(p.id, p.username, pts)


def top10() -> str:
    if not _scores:
        return "Рейтинг пуст — сыграйте первую игру!"
    top    = sorted(_scores.items(), key=lambda x: x[1], reverse=True)[:10]
    medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
    lines  = [
        f"{medals[i]} @{_names.get(uid, str(uid))} — <b>{sc}</b> очков"
        for i, (uid, sc) in enumerate(top)
    ]
    return "🏆 <b>Топ игроков:</b>\n\n" + "\n".join(lines)
