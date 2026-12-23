# auto-short-bot v2.0

## Secrets (GitHub > Settings > Secrets and variables > Actions)
Zaroori: GEMINI_API_KEY, YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
Recommended: PIXABAY_API_KEY, CF_ACCOUNT_ID, CF_API_TOKEN (Workers AI permission)
Optional: OPENROUTER_API_KEY

## Termux test
    pkg update && pkg install python ffmpeg git clang unzip
    cd auto-short-bot-v2
    pip install -r requirements.txt
    python tests/selftest.py
    export GEMINI_API_KEY="..." PIXABAY_API_KEY="..."
    DRY_RUN=1 python main.py
    termux-setup-storage && cp build/final.mp4 ~/storage/downloads/

## GitHub test
Actions > Auto Short Bot > Run workflow (dry_run tick rahe) > artifact "short" download karo.

## Live karna
- config.json me "privacy": "public" (default "private" hai).
- Google OAuth consent screen "In production" karo, warna token 7 din me expire hota hai.
- Upload se pehle kuch videos khud dekho: facts, pronunciation, images.

## Folders
assets/fonts/  Poppins-Bold.ttf already hai.
assets/music/  royalty-free mp3 daalo (optional).
