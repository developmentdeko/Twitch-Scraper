# necessary imports
from functions import (
    get_follower_count,
    scrape_twitch_about,
    scrape_twitter_profile,
    extract_emails,
    scrape_youtube,
    get_live_streams,
    is_valid_email,
)
import pandas as pd
from tqdm import tqdm
import logging
import time

# ---------------- Konfiguration ----------------
access_token = "355cs9aizohb6v95j022xq6nf9rvv3"
client_id = "rgbyjf10jt3xgojwmsm4arjzfbiskm"

minimum_follower = 10000
output_file_name = "scraped_tv_follower20k.csv"

max_accounts_to_check = 10     # maximale Zahl geprüfter Accounts (unabhängig vom Ergebnis)
prioritize_by_followers = True   # erst Follower holen, dann nach Followern sortiert scrapen
sleep_between_requests = 0.08    # Twitch-Refill ~75ms

# --- Phase 1: Streams global abrufen (ohne game_id) ---
streams = get_live_streams(game_id=None, client_id=client_id, access_token=access_token) or []

# --- Optional: Vor-Priorisierung nach Followerzahl ---
if prioritize_by_followers:
    tmp = []
    seen = set()
    for s in tqdm(streams, desc="Pre-check follower for prioritization"):
        uid = s.get("user_id")
        if not uid or uid in seen:
            continue
        try:
            f = get_follower_count(client_id, access_token, user_id=uid) or 0
        except Exception as e:
            logging.warning("Follower check failed for %s: %s", s.get("user_name"), e)
            f = 0
        tmp.append((f, s))
        seen.add(uid)
        time.sleep(sleep_between_requests)
    streams = [s for f, s in sorted(tmp, key=lambda x: x[0], reverse=True)]

# --- Container für Endresultat ---
username, followers, viewer_count = [], [], []
language, game_name, discord, youtube, gmail = [], [], [], [], []

checked = 0
seen_user_ids = set()

# --- Phase 2: Durchgehen & Emails filtern ---
for s in tqdm(streams, desc="Checking accounts"):
    if checked >= max_accounts_to_check:
        break

    uid = s.get("user_id")
    uname = s.get("user_name")
    if not uid or uid in seen_user_ids:
        continue

    # zentrale Filterung nach Followern
    try:
        follower = get_follower_count(client_id, access_token, user_id=uid)
    except Exception as e:
        logging.warning("Follower lookup failed for %s: %s", uname, e)
        follower = None

    checked += 1
    if not (follower and follower >= minimum_follower):
        continue

    seen_user_ids.add(uid)

    yt_links = set()
    dc_links = []
    twitter_links = []
    mails_found = set()

    # Twitch About scrapen
    about = scrape_twitch_about(f"https://www.twitch.tv/{uname}/about") or {}
    socials = about.get('links', []) or []
    mails_found.update(about.get('emails', []) or [])

    # Social Links klassifizieren
    for link in socials:
        l = str(link).lower()
        if "youtube" in l:
            yt_links.add(link)
        elif "discord" in l:
            dc_links.append(link)
        elif "x.com" in l or "twitter.com" in l:
            twitter_links.append(link)

    # Twitter/X Bio scrapen
    if twitter_links:
        try:
            bio = scrape_twitter_profile(twitter_links[0]).get('bio', '')
            if bio:
                mails_found.update(extract_emails(bio) or [])
        except Exception as e:
            logging.warning("Twitter scraping failed for %s: %s", uname, e)

    # YouTube About scrapen
    if yt_links:
        try:
            mails_found.update(scrape_youtube(yt_links))
        except Exception as e:
            logging.warning("YouTube scraping failed for %s: %s", uname, e)

    # Nur speichern mit validen Mails
    valid_mails = [m for m in set(mails_found) if is_valid_email(m)]
    if not valid_mails:
        time.sleep(sleep_between_requests)
        continue

    # Daten speichern
    username.append(uname)
    followers.append(follower)
    viewer_count.append(s.get("viewer_count"))
    language.append(s.get("language"))
    game_name.append(s.get("game_name"))
    youtube.append(", ".join(str(l) for l in yt_links) if yt_links else "Couldn't find youtube")
    discord.append(dc_links[0] if dc_links else "Couldn't find discord")
    gmail.append(",".join(sorted(set(valid_mails))))

    time.sleep(sleep_between_requests)

# --- CSV schreiben ---
pd.DataFrame({
    "Username": username,
    "Followers": followers,
    "Viewer_count": viewer_count,
    "Language": language,
    "Game": game_name,
    "Discord": discord,
    "Youtube": youtube,
    "Contact": gmail
}).to_csv(output_file_name, index=False)

print(f"Done. Checked {checked} accounts, saved {len(username)} with email.")
