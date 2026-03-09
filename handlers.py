import os
import time
import shutil
import logging
import threading
from telebot import types

from config import BOT_USERNAME, MAX_FILE_SIZE, CLEANUP_AFTER, RESULTS_PER_PAGE
from utils import format_size, format_duration, format_speed, progress_bar, short_id, make_hash, safe_title
from youtube import search_youtube, get_video_info
from downloader import download_video, split_video, get_temp_dir

logger = logging.getLogger(__name__)
search_cache = {}
active_downloads = {}

def register_handlers(bot):

    @bot.message_handler(commands=["start", "help"])
    def cmd_start(message):
        args = message.text.split()
        if len(args) > 1 and args[1].startswith("dl_"):
            threading.Thread(target=download_worker, args=(bot, args[1][3:], message.chat.id, None), daemon=True).start()
            return
        bot.reply_to(message, f"👋 Скачиваю видео с YouTube\n\n🔍 В любом чате: @{BOT_USERNAME} запрос\n📥 Или кидай ссылку сюда")

    @bot.message_handler(func=lambda m: "youtube.com" in m.text or "youtu.be" in m.text)
    def handle_link(message):
        import re
        match = re.search(r'(?:v=|youtu\.be/)([a-zA-Z0-9_-]{11})', message.text)
        if match:
            threading.Thread(target=download_worker, args=(bot, match.group(1), message.chat.id, None), daemon=True).start()

    @bot.inline_handler(lambda q: True)
    def handle_inline(query):
        text = query.query.strip()
        if not text:
            bot.answer_inline_query(query.id, [types.InlineQueryResultArticle(
                id="hint", title="🔍 Введите название", description="Например: мистер бист",
                thumbnail_url="https://img.youtube.com/vi/dQw4w9WgXcQ/default.jpg",
                input_message_content=types.InputTextMessageContent(f"@{BOT_USERNAME} название видео")
            )], cache_time=300)
            return

        offset = int(query.offset) if query.offset.isdigit() else 0
        cache_key = text.lower()
        
        if cache_key not in search_cache or len(search_cache[cache_key]) < offset + RESULTS_PER_PAGE:
            search_cache[cache_key] = search_youtube(text, offset + RESULTS_PER_PAGE)
        
        videos = search_cache[cache_key][offset:offset + RESULTS_PER_PAGE]
        results = []
        
        for i, v in enumerate(videos):
            title, channel = safe_title(v["title"]), safe_title(v["channel"], 50)
            kb = types.InlineKeyboardMarkup()
            kb.row(types.InlineKeyboardButton("📥 Скачать", url=f"https://t.me/{BOT_USERNAME}?start=dl_{v['id']}"))
            kb.row(types.InlineKeyboardButton("🔗 YouTube", url=v["url"]))
            
            results.append(types.InlineQueryResultArticle(
                id=make_hash(f"{v['id']}_{i}"), title=title,
                description=f"📺 {channel} | ⏱ {format_duration(v['duration'])}",
                thumbnail_url=v["thumbnail"],
                input_message_content=types.InputTextMessageContent(f"🎬 {title}\n📺 {channel}\n⏱ {format_duration(v['duration'])}\n🔗 {v['url']}"),
                reply_markup=kb
            ))
        
        bot.answer_inline_query(query.id, results, cache_time=60, next_offset=str(offset + RESULTS_PER_PAGE) if len(videos) >= RESULTS_PER_PAGE else "")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("p:"))
    def handle_part(call):
        _, vid, idx = call.data.split(":")
        full_vid = next((k for k in active_downloads if short_id(k) == vid), None)
        if not full_vid or "parts" not in active_downloads.get(full_vid, {}):
            return bot.answer_callback_query(call.id, "❌ Скачайте заново", show_alert=True)
        bot.answer_callback_query(call.id, f"📤 Часть {int(idx)+1}")
        send_part(bot, full_vid, int(idx), active_downloads[full_vid]["chat_id"])

    @bot.callback_query_handler(func=lambda c: c.data.startswith("all:"))
    def handle_all(call):
        vid = call.data.split(":")[1]
        full_vid = next((k for k in active_downloads if short_id(k) == vid), None)
        if not full_vid or "parts" not in active_downloads.get(full_vid, {}):
            return bot.answer_callback_query(call.id, "❌ Скачайте заново", show_alert=True)
        
        info = active_downloads[full_vid]
        bot.answer_callback_query(call.id, f"📤 Отправляю {len(info['parts'])} частей")
        for i, p in enumerate(info["parts"]):
            if os.path.exists(p):
                with open(p, "rb") as f:
                    bot.send_video(info["chat_id"], f, caption=f"📦 Часть {i+1}/{len(info['parts'])}", timeout=300)
                time.sleep(1)

    @bot.callback_query_handler(func=lambda c: c.data == "noop")
    def noop(call): bot.answer_callback_query(call.id)


def download_worker(bot, video_id, chat_id, msg_id):
    try:
        msg = bot.send_message(chat_id, "⏳ Получаю информацию...")
        msg_id = msg.message_id
        
        info = get_video_info(video_id)
        if not info:
            return bot.edit_message_text("❌ Видео недоступно", chat_id, msg_id)
        
        title = safe_title(info["title"])
        bot.edit_message_text(f"🎬 {title}\n\n⬇️ Скачиваю...", chat_id, msg_id)
        
        progress = {"downloaded": 0, "total": 0, "speed": 0, "error": None}
        stop = threading.Event()
        threading.Thread(target=update_progress, args=(bot, chat_id, msg_id, title, progress, stop), daemon=True).start()
        
        file_path = download_video(video_id, progress)
        stop.set()
        
        if not file_path or progress.get("error"):
            return bot.edit_message_text(f"❌ {progress.get('error', 'Ошибка')}", chat_id, msg_id)
        
        size = os.path.getsize(file_path)
        if size <= MAX_FILE_SIZE:
            bot.edit_message_text(f"📤 Отправляю ({format_size(size)})...", chat_id, msg_id)
            with open(file_path, "rb") as f:
                bot.send_video(chat_id, f, caption=f"🎬 {title}", supports_streaming=True, timeout=300)
            bot.delete_message(chat_id, msg_id)
        else:
            bot.edit_message_text(f"🎬 {title}\n\n✂️ Нарезаю...", chat_id, msg_id)
            parts = split_video(file_path, video_id)
            active_downloads[video_id] = {"parts": parts, "title": title, "chat_id": chat_id}
            send_part(bot, video_id, 0, chat_id, msg_id)
        
        threading.Thread(target=cleanup, args=(video_id,), daemon=True).start()
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        try: bot.edit_message_text(f"❌ {e}", chat_id, msg_id)
        except: pass


def update_progress(bot, chat_id, msg_id, title, progress, stop):
    last = ""
    while not stop.wait(3):
        if progress["downloaded"] <= 0: continue
        text = f"🎬 {title}\n\n⬇️ {progress_bar(progress['downloaded'], progress['total'])}\n📥 {format_size(progress['downloaded'])}/{format_size(progress['total'])}\n🚀 {format_speed(progress['speed'])}"
        if text != last:
            last = text
            try: bot.edit_message_text(text, chat_id, msg_id)
            except: pass


def send_part(bot, video_id, idx, chat_id, msg_id=None):
    info = active_downloads.get(video_id, {})
    parts, title = info.get("parts", []), info.get("title", "Видео")
    if idx >= len(parts): return
    
    if msg_id:
        try: bot.delete_message(chat_id, msg_id)
        except: pass
    
    kb = types.InlineKeyboardMarkup(row_width=3)
    btns = []
    if idx > 0: btns.append(types.InlineKeyboardButton("⬅️", callback_data=f"p:{short_id(video_id)}:{idx-1}"))
    btns.append(types.InlineKeyboardButton(f"{idx+1}/{len(parts)}", callback_data="noop"))
    if idx < len(parts)-1: btns.append(types.InlineKeyboardButton("➡️", callback_data=f"p:{short_id(video_id)}:{idx+1}"))
    kb.row(*btns)
    if len(parts) > 2: kb.row(types.InlineKeyboardButton(f"📦 Все {len(parts)}", callback_data=f"all:{short_id(video_id)}"))
    
    with open(parts[idx], "rb") as f:
        bot.send_video(chat_id, f, caption=f"🎬 {title}\n📦 Часть {idx+1}/{len(parts)}", reply_markup=kb, supports_streaming=True, timeout=300)


def cleanup(video_id, delay=CLEANUP_AFTER):
    time.sleep(delay)
    shutil.rmtree(get_temp_dir() / video_id, ignore_errors=True)
    active_downloads.pop(video_id, None)

def clear_search_cache(): search_cache.clear()
