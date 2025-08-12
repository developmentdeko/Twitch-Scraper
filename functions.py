import requests
import subprocess, json
from typing import Union, Optional, Iterable
from playwright.sync_api import sync_playwright
import re
import time
import functools
from email_validator import validate_email, EmailNotValidError

def time_it(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        print(f"{func.__name__} executed in {end_time - start_time:.6f} seconds")
        return result
    return wrapper

def is_valid_email(mail_id: str) -> bool:
    try:
        validate_email(mail_id, check_deliverability=False)
        return True
    except EmailNotValidError:
        return False

@time_it
def scrape_twitter_profile(twitter_profile_url: str) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(twitter_profile_url)
        page.wait_for_selector('[data-testid="UserName"]', timeout=10000)

        display_name_element = page.query_selector('[data-testid="UserName"]')
        display_name = display_name_element.text_content().strip() if display_name_element else "Not found"

        bio_element = page.query_selector('[data-testid="UserDescription"]')
        bio = bio_element.text_content().strip() if bio_element else "No bio"

        join_date_element = page.query_selector('span:has-text("Joined")')
        join_date = join_date_element.text_content().strip() if join_date_element else "Not found"

        followers_element = page.query_selector('[aria-label*="Followers"][role="link"]')
        followers = (followers_element.get_attribute('aria-label').split()[0]
                     if followers_element else "Not found")

        following_element = page.query_selector('[aria-label*="Following"][role="link"]')
        following = (following_element.get_attribute('aria-label').split()[0]
                     if following_element else "Not found")

        browser.close()
        return {
            "display_name": display_name,
            "bio": bio,
            "join_date": join_date,
            "followers": followers,
            "following": following
        }

@time_it
def extract_emails(text: str) -> list[str]:
    email_pattern = r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b'
    raw_emails = re.findall(email_pattern, text or "")
    return [
        e.lower() for e in raw_emails
        if not e.lower().endswith(('.jpg', '.jpeg', '.png', '.gif'))
    ]

@time_it
def get_follower_count(client_id: str, access_token: str, user_id: Optional[str]=None, user_login: Optional[str]=None) -> Optional[int]:
    if user_id is None and user_login is None:
        raise ValueError("You must provide either user_id or user_login")

    headers = {
        'Client-Id': client_id,                      # Helix expects Client-Id
        'Authorization': f'Bearer {access_token}',
    }

    # ggf. user_id via /users holen
    if user_id is None:
        users_resp = requests.get(
            'https://api.twitch.tv/helix/users',
            headers=headers,
            params={'login': user_login}
        )
        users_resp.raise_for_status()
        users = users_resp.json().get('data', [])
        if not users:
            return None
        user_id = users[0]['id']

    # nur total nötig -> kein Scope erforderlich
    resp = requests.get(
        'https://api.twitch.tv/helix/channels/followers',
        headers=headers,
        params={'broadcaster_id': user_id, 'first': 1}
    )
    if resp.status_code != 200:
        return None
    return resp.json().get('total')

@time_it
def get_live_streams(game_id: Optional[str], client_id: str, access_token: str) -> list[dict]:
    """
    Liefert aktive Streams, optional gefiltert nach game_id.
    Paginierung über 'after' bis Ende. first=100 (max).
    """
    headers = {
        "Client-Id": client_id,
        "Authorization": f"Bearer {access_token}",
    }
    url = "https://api.twitch.tv/helix/streams"

    params = {"first": 100}                 # max für Get Streams
    if game_id:                             # nur setzen, wenn übergeben
        params["game_id"] = game_id

    all_streams = []
    while True:
        r = requests.get(url, headers=headers, params=params)
        r.raise_for_status()
        payload = r.json()
        all_streams.extend(payload.get("data", []))

        cursor = (payload.get("pagination") or {}).get("cursor")
        if not cursor:
            break
        params["after"] = cursor
        time.sleep(0.08)                    # sanftes Throttling

    return all_streams

@time_it
def scrape_twitch_about(url: str) -> dict | None:
    try:
        result = subprocess.run(
            ['node', 'scraper.js', url],
            capture_output=True,
            text=True,
            check=True
        )
        return json.loads(result.stdout)
    except subprocess.CalledProcessError as e:
        print(f"An error occurred: {e.stderr}")
        return None

@time_it
def scrape_youtube(channel_url: Union[list, set, Iterable[str]]) -> list[str]:
    mails = []
    for link in channel_url:
        try:
            response = requests.get(link, timeout=15)
            response.raise_for_status()
            mails.extend(i for i in set(extract_emails(response.text)))
        except requests.RequestException:
            continue
    return mails
