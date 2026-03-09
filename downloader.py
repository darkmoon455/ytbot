import os
import logging
import subprocess
import yt_dlp
from pathlib import Path
from config import MAX_FILE_SIZE

logger = logging.getLogger(__name__)

TEMP_DIR = Path("./temp_downloads")
TEMP_DIR.mkdir(parents=True, exist_ok=True)

def download_video(video_id, progress_dict):
    video_dir = TEMP_DIR / video_id
    video_dir.mkdir(parents=True, exist_ok=True)
    output_path = str(video_dir / "%(title)s.%(ext)s")

    downloaded_file = [None]

    def hook(d):
        if d["status"] == "downloading":
            progress_dict["downloaded"] = d.get("downloaded_bytes", 0)
            progress_dict["total"] = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            progress_dict["speed"] = d.get("speed") or 0
            progress_dict["eta"] = d.get("eta")
        elif d["status"] == "finished":
            downloaded_file[0] = d.get("filename")

    ydl_opts = {
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        "outtmpl": output_path,
        "progress_hooks": [hook],
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
    }

    try:
        url = f"https://www.youtube.com/watch?v={video_id}"
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
    except Exception as e:
        progress_dict["error"] = str(e)
        return None

    result = downloaded_file[0]
    if result and not os.path.exists(result):
        for f in video_dir.iterdir():
            if f.is_file() and f.suffix in (".mp4", ".mkv", ".webm"):
                result = str(f)
                break

    return result

def get_video_duration(input_file):
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            input_file,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return float(result.stdout.strip())
    except Exception:
        return 0

def split_video(input_file, video_id):
    video_dir = TEMP_DIR / video_id
    file_size = os.path.getsize(input_file)
    duration = get_video_duration(input_file)

    if duration <= 0:
        return [input_file]

    num_parts = (file_size // MAX_FILE_SIZE) + 1
    part_dur = duration / num_parts

    parts = []
    for i in range(num_parts):
        start = i * part_dur
        part_file = str(video_dir / f"part_{i+1:03d}.mp4")

        cmd = [
            "ffmpeg", "-y",
            "-ss", str(start),
            "-i", input_file,
            "-t", str(part_dur),
            "-c", "copy",
            "-avoid_negative_ts", "make_zero",
            "-movflags", "+faststart",
            part_file,
        ]

        logger.info(f"Нарезка {i+1}/{num_parts}")
        proc = subprocess.run(cmd, capture_output=True)

        if proc.returncode != 0:
            cmd2 = [
                "ffmpeg", "-y",
                "-ss", str(start),
                "-i", input_file,
                "-t", str(part_dur),
                "-c:v", "libx264", "-preset", "ultrafast",
                "-c:a", "aac",
                "-movflags", "+faststart",
                part_file,
            ]
            subprocess.run(cmd2, capture_output=True)

        if os.path.exists(part_file):
            ps = os.path.getsize(part_file)
            if ps > MAX_FILE_SIZE:
                sub = split_video(part_file, video_id + f"_sub{i}")
                parts.extend(sub)
                os.remove(part_file)
            else:
                parts.append(part_file)

    return parts

def get_temp_dir():
    return TEMP_DIR
