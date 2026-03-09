import logging
import yt_dlp

logger = logging.getLogger(__name__)

def search_youtube(query, count=15):
    try:
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": True,
            "skip_download": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            data = ydl.extract_info(
                f"ytsearch{count}:{query}",
                download=False,
            )

        videos = []
        for entry in (data.get("entries") or []):
            if entry is None:
                continue
            vid = entry.get("id", "")
            videos.append({
                "id": vid,
                "title": entry.get("title", "Без названия"),
                "channel": entry.get("channel") or entry.get("uploader") or "?",
                "duration": entry.get("duration"),
                "thumbnail": entry.get("thumbnail") or f"https://img.youtube.com/vi/{vid}/hqdefault.jpg",
                "url": f"https://www.youtube.com/watch?v={vid}",
            })
        return videos
    except Exception as e:
        logger.error(f"Ошибка поиска: {e}")
        return []

def get_video_info(video_id):
    try:
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={video_id}",
                download=False,
            )

        file_size = None
        for fmt in (info.get("formats") or []):
            h = fmt.get("height") or 0
            if h > 1080:
                continue
            fs = fmt.get("filesize") or fmt.get("filesize_approx")
            if fs and (file_size is None or fs > file_size):
                file_size = fs

        return {
            "id": video_id,
            "title": info.get("title", "Без названия"),
            "channel": info.get("channel") or info.get("uploader") or "?",
            "duration": info.get("duration"),
            "thumbnail": info.get("thumbnail", ""),
            "file_size": file_size,
            "url": f"https://www.youtube.com/watch?v={video_id}",
        }
    except Exception as e:
        logger.error(f"Ошибка инфо {video_id}: {e}")
        return None
