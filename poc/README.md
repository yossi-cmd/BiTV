# BiTV local proof of concept

This PoC proves the risky parts before the full app:

1. Telegram user login over MTProto
2. Access to one or more groups and channels
3. Historical message search across the configured source list
4. Media identification
5. Partial media download without saving a full copy
6. TMDB metadata fetch
7. Local persistence with duplicate prevention

## One-time setup

Use Python 3.12.

```bash
cd "/Users/yossibiton/שונות/BiTV/poc"
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill `poc/.env` locally.

### Telegram

1. Open https://my.telegram.org
2. Sign in with the Telegram account that can access the group and channel
3. Open **API development tools**
4. Create an application if needed
5. Put `api_id` in `TELEGRAM_API_ID` and `api_hash` in `TELEGRAM_API_HASH`

Then put every source in `TELEGRAM_SOURCES`, separated by commas.
A public username such as `@example` is enough. For a private source, use the numeric id.
Example: `TELEGRAM_SOURCES=@my_group,@my_channel,@another_channel`

### TMDB

1. Open https://www.themoviedb.org/settings/api
2. Request a developer key for personal use
3. Copy the **API Read Access Token** into `TMDB_READ_TOKEN`

## Run

From `poc/`, with the virtualenv active:

```bash
python -m bitv_poc doctor
python -m bitv_poc login
python -m bitv_poc sources
python -m bitv_poc inspect
python -m bitv_poc search "Breaking Bad"
python -m bitv_poc metadata "Breaking Bad"
python -m bitv_poc probe "Breaking Bad"
python -m bitv_poc run "Breaking Bad"
```

`login` asks for the phone number, Telegram code, and 2FA password in the terminal.
Do not send those values in chat.

The session file is stored under `poc/data/` and is gitignored.
The media probe downloads only a small sample and does not keep a full movie file.
