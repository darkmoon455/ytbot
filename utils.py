import hashlib
import re

def format_size(b):
    if b < 1024:
        return f"{b} B"
    if b < 1024**2:
        return f"{b/1024:.1f} KB"
    if b < 1024**3:
        return f"{b/1024**2:.1f} MB"
    return f"{b/1024**3:.2f} GB"

def format_duration(s):
    if s is None:
        return "?"
    s = int(s)
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    if h > 0:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"

def format_speed(bps):
    if not bps or bps <= 0:
        return "—"
    if bps < 1024**2:
        return f"{bps/1024:.1f} KB/s"
    return f"{bps/1024**2:.1f} MB/s"

def progress_bar(current, total, length=20):
    if total <= 0:
        return "▱" * length
    filled = int(length * current / total)
    bar = "▰" * filled + "▱" * (length - filled)
    pct = current / total * 100
    return f"{bar} {pct:.1f}%"

def short_id(video_id):
    return video_id[:11]

def make_hash(text):
    return hashlib.md5(text.encode()).hexdigest()

def escape_md(text):
    """Экранирует спецсимволы Markdown."""
    if not text:
        return ""
    # Экранируем: _ * [ ] ( ) ~ ` > # + - = | { } . !
    escape_chars = r'_*[]()~`>#+-=|{}.!'
    return re.sub(f'([{re.escape(escape_chars)}])', r'\\\1', str(text))

def safe_title(text, max_len=100):
    """Безопасное название без Markdown и обрезанное."""
    if not text:
        return "Без названия"
    # Убираем все спецсимволы вместо экранирования (проще)
    clean = re.sub(r'[_*`\[\]()~>#+=|{}.!-]', ' ', str(text))
    clean = re.sub(r'\s+', ' ', clean).strip()
    if len(clean) > max_len:
        clean = clean[:max_len] + "..."
    return clean if clean else "Видео"
