"""הגדרות ראשיות של הלאנצ'ר - ערוך רק את הקובץ הזה כדי להתאים לשרת שלך."""

import os

# --- פרטי השרת (ברירת מחדל לשדה החיבור הישיר) ---
SERVER_NAME = "לאנצ'ר GTA:SA & SA-MP"
SERVER_IP = "il.myftp.org"
SERVER_PORT = "7777"

# --- קרדיטים ---
CREDITS_NAME = "@JewishSamp"
CREDITS_YOUTUBE_URL = "https://www.youtube.com/@JewishSamp"

# --- קישורי הורדה ישירים (Direct Download בלבד לקובצי ZIP) ---
# 1. חבילת ה-GTA המשופרת (עם מודים ותמיכה ב-Voice)
GAME_ZIP_URL = "https://github.com/Salomonas/Samp-Launcher-Hebrew/releases/download/v1.0/GTA_SAMP_Pack.zip"
GAME_ZIP_SHA256 = "8fc1a880ea1cc7a6db8acfbcb5440c8e554be653c435625a50572ebff74c0ee5"

# 1ב. חבילת ה-GTA הנקייה (ללא מודים וללא Voice)
CLEAN_GAME_ZIP_URL = "https://github.com/Salomonas/Samp-Launcher-Hebrew/releases/download/v1.0/GTA_SAMP_Clean_Pack.zip"
CLEAN_GAME_ZIP_SHA256 = "b9b5744456b1d02c833b358d6d8e7915334f2a6a068763b6a4ac8ef896cdba47"

# 2. תוסף SAMP Voice בנפרד (לגרסה המשופרת בלבד)
VOICE_ZIP_URL = "https://github.com/Salomonas/Samp-Launcher-Hebrew/releases/download/v1.0/SampVoice_Plugin.zip"
VOICE_ZIP_SHA256 = "43ee598af3c628daf88e7deec2559f04bb26f0808e455a6e8038fddc67978b6d"

# 3. חבילת דרייברים אופציונלית (VC++ & DirectX)
DRIVERS_ZIP_URL = "https://github.com/Salomonas/Samp-Launcher-Hebrew/releases/download/v1.0/Drivers_Pack.zip"
DRIVERS_ZIP_SHA256 = "7f57f6bb4506ee5a4f80f27012f04c8362a0568f3fffe0f35ad717119711bd64"

# --- הגדרות התקנה ---
APP_FOLDER_NAME = "GTA_SAMP_Server"
DEFAULT_INSTALL_DIR = os.path.join("C:\\Games", APP_FOLDER_NAME)
CLEAN_FOLDER_NAME = "GTA_SAMP_Clean"
CLEAN_INSTALL_DIR = os.path.join("C:\\Games", CLEAN_FOLDER_NAME)

# מקום פנוי מינימלי נדרש בדיסק בגיגה-בייט (לפני הורדה, אם השרת לא דיווח גודל)
MIN_FREE_SPACE_GB = 2.5
CLEAN_MIN_FREE_SPACE_GB = 6.0

# מפתחות רג'יסטרי
SAMP_REG_KEY = r"Software\SAMP"
LAUNCHER_REG_KEY = r"Software\SAMP_Launcher"

# הגדרות רשת
DOWNLOAD_TIMEOUT_SEC = 30
DOWNLOAD_CHUNK_SIZE = 64 * 1024  # 64 KB
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
