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

# Konfiguration
access_token = "355cs9aizohb6v95j022xq6nf9rvv3"
client_id = "rgbyjf10jt3xgojwmsm4arjzfbiskm"
minimum_follower = 20000
game_id = "509672"
output_file_name = "scraped_tv_follower20k.csv"

max_accounts_to_check = 1000  # Gesamtanzahl der zu prüfenden Accounts (unabhängig von Email)

# --- Phase 1: Streams abrufen ---
streams = get_live_streams(game_id, client_id=client_id, access_token=access_token)

# Container für Endresultat
username, followers, viewer_count = [], [], []
language, game_name, discord, youtube, gmail = [], [], [], [], []

checked = 0  # wie viele Accounts bisher geprüft

# --- Phase 2: Durchgehen & Emails filtern ---
for s in tqdm(streams, desc="Checking accounts"):
    if checked >= max_accounts_to_check:
        break  # nicht mehr als erlaubt prüfen

    follower = get_follower_count(client_id, access_token, user_id=s.get("user_id"))
    if not (follower and follower > minimum_follower):
        continue  # überspringen, wenn Follower zu gering

    checked += 1  # Account zählt als "geprüft"

    yt_links = set()
    dc_links = []
    twitter_links = []
    mails_found = set()

    # Twitch About scrapen
    about = scrape_twitch_about(f"https://www.twitch.tv/{s['user_name']}/about") or {}
    socials = about.get('links', []) or []
    mails_found.update(about.get('emails', []) or [])

    # Social Links kategorisieren
    for link in socials:
        l = str(link).lower()
        if "youtube" in l:
            yt_links.add(link)
        elif "discord" in l:
            dc_links.append(link)
        elif "x.com" in l:
            twitter_links.append(link)

    # Twitter Bio scrapen
    if twitter_links:
        try:
            bio = scrape_twitter_profile(twitter_links[0]).get('bio', '')
            if bio:
                mails_found.update(extract_emails(bio) or [])
        except Exception as e:
            logging.warning("Twitter scraping failed for %s: %s", s['user_name'], e)

    # YouTube About scrapen
    if yt_links:
        try:
            mails_found.update(scrape_youtube(yt_links))
        except Exception as e:
            logging.warning("YouTube scraping failed for %s: %s", s['user_name'], e)

    # Nur speichern, wenn Email vorhanden
    valid_mails = [m for m in set(mails_found) if is_valid_email(m)]
    if not valid_mails:
        continue  # kein Eintrag ohne Email

    # Daten speichern
    username.append(s["user_name"])
    followers.append(follower)
    viewer_count.append(s["viewer_count"])
    language.append(s["language"])
    game_name.append(s["game_name"])
    youtube.append(", ".join(str(l) for l in yt_links) if yt_links else "Couldn't find youtube")
    discord.append(dc_links[0] if dc_links else "Couldn't find discord")
    gmail.append(",".join(sorted(set(valid_mails))))

# --- CSV schreiben ---
datas = {
    "Username": username,
    "Followers": followers,
    "Viewer_count": viewer_count,
    "Language": language,
    "Game": game_name,
    "Discord": discord,
    "Youtube": youtube,
    "Contact": gmail
}
pd.DataFrame(datas).to_csv(output_file_name, index=False)
print(f"Done. Checked {checked} accounts, saved {len(username)} with email.")
