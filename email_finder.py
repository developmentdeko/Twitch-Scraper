# email_finder.py
import pandas as pd
from functions import (
    scrape_twitch_about,
    scrape_twitter_profile,
    extract_emails,
    scrape_youtube,
    is_valid_email,
)
import logging
import sys
from tqdm import tqdm


def find_email_for_twitch_user(username: str):
    """
    Versucht, für einen einzelnen Twitch-Username eine oder mehrere valide E-Mails zu finden.
    Nutzt Twitch-About, X/Twitter-Bio und YouTube-About.
    """
    mails_found = set()
    yt_links = set()
    twitter_links = []

    # 1. Twitch About scrapen
    about = scrape_twitch_about(f"https://www.twitch.tv/{username}/about") or {}
    socials = about.get('links', []) or []
    mails_found.update(about.get('emails', []) or [])

    # Social-Links sortieren
    for link in socials:
        l = str(link).lower()
        if "youtube" in l:
            yt_links.add(link)
        elif "twitter.com" in l or "x.com" in l:
            twitter_links.append(link)

    # 2. X/Twitter Bio scrapen
    for tw_link in twitter_links:
        try:
            bio = scrape_twitter_profile(tw_link).get('bio', '')
            if bio:
                mails_found.update(extract_emails(bio) or [])
        except Exception as e:
            logging.warning("Twitter/X scraping failed for %s (%s): %s", username, tw_link, e)

    # 3. YouTube About scrapen
    if yt_links:
        try:
            mails_found.update(scrape_youtube(yt_links))
        except Exception as e:
            logging.warning("YouTube scraping failed for %s: %s", username, e)

    # Nur gültige Mails behalten
    valid_mails = sorted({m for m in mails_found if is_valid_email(m)})
    return valid_mails


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python email_finder.py <input_csv> <output_csv>")
        sys.exit(1)

    input_csv = sys.argv[1]
    output_csv = sys.argv[2]

    # CSV laden
    df = pd.read_csv(input_csv)

    # Spalte mit Username finden (erste Spalte wird genutzt)
    username_col = df.columns[0]
    usernames = df[username_col].dropna().astype(str).tolist()

    results = []

    for user in tqdm(usernames, desc="Finding emails"):
        emails = find_email_for_twitch_user(user)
        results.append({
            "Username": user,
            "Emails": ", ".join(emails) if emails else ""
        })

    # Ergebnisse speichern
    pd.DataFrame(results).to_csv(output_csv, index=False)
    print(f"Done. Processed {len(usernames)} usernames. Results saved to {output_csv}")
