import os

# ── Токен (из переменной окружения или .env файла) ──────────────────────────
TOKEN: str = os.getenv("8570650936:AAHPoF87Qn9Cg8XhXhAZjjdKezHEGShFFU0", "8570650936:AAHPoF87Qn9Cg8XhXhAZjjdKezHEGShFFU0")

# ── Тайм-ауты (в секундах) ──────────────────────────────────────────────────
NIGHT_TIMEOUT:     int = 45
VOTE_TIMEOUT:      int = 90
LAST_WORD_TIMEOUT: int = 30

# ── Лобби ───────────────────────────────────────────────────────────────────
MIN_PLAYERS: int = 4
MAX_PLAYERS: int = 15

# ── Рейтинг ─────────────────────────────────────────────────────────────────
RATINGS_FILE: str = "data/ratings.json"

# ── Очки ────────────────────────────────────────────────────────────────────
PTS_SURVIVE:  int = 10
PTS_WIN:      int = 15
PTS_MANIAC:   int = 25
