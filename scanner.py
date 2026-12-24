
import requests
import json
import re
import html
from concurrent.futures import ThreadPoolExecutor

API_URL = "https://cre-api.kufar.by/ads-search/v1/engine/v1/search/rendered-paginated"

PARAMS = {
    "cat": "17010",
    "typ": "sell",
    "cur": "BYN",
    "prc": "r:0,300",
    "size": "30",
    "lang": "ru"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Referer": "https://www.kufar.by/"
}

def get_param(ad, name):
    for p in ad.get("ad_parameters", []):
        if p.get("p") == name:
            return p.get("vl")
    return None

def get_description(ad):
    url = ad.get("ad_link")
    if not url:
        return ""

    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()

        match = re.search(
            r'<script id="__NEXT_DATA__"[^>]*>(.+?)</script>',
            r.text,
            re.DOTALL
        )

        if not match:
            return ""

        data = json.loads(match.group(1))

        body = (
            data.get("props", {})
            .get("initialState", {})
            .get("adView", {})
            .get("data", {})
        )

        description = body.get("body") or body.get("description") or ""

        if not isinstance(description, str):
            return ""

        description = re.sub(r"<[^>]+>", " ", description)
        description = html.unescape(description)
        return " ".join(description.split())

    except Exception as e:
        print("Ошибка описания:", ad.get("ad_id"), e)
        return ""

def main():
    print("Проверка Kufar...")

    response = requests.get(
        API_URL,
        params=PARAMS,
        headers=HEADERS,
        timeout=30
    )

    print("HTTP:", response.status_code)
    response.raise_for_status()

    ads = response.json().get("ads", [])
    print("Найдено объявлений:", len(ads))

    with ThreadPoolExecutor(max_workers=5) as executor:
        descriptions = list(executor.map(get_description, ads))

    good = []
    rejected = []

    for ad, description in zip(ads, descriptions):
        title = ad.get("subject", "Без названия")
        price = ad.get("price_byn")
        exchange = ad.get("possible_exchange", False)

        if exchange is False:
            exchange = get_param(ad, "possible_exchange") == "Да"

        text = (title + " " + description).lower()

        if exchange or any(word in text for word in [
            "обменяю", "обмен на", "только обмен",
            "интересует обмен", "меняю на"
        ]):
            rejected.append(title)
            continue

        good.append((ad, description))

    print("\nИСКЛЮЧЕНО ОБМЕНОВ:", len(rejected))
    for title in rejected:
        print("-", title)

    print("\nОСТАЛИСЬ ОБЪЯВЛЕНИЯ:", len(good))

    for ad, description in good:
        print("\n" + str(ad.get("subject")))
        print("Цена BYN:", ad.get("price_byn"))
        print("Состояние:", get_param(ad, "condition"))
        print("Описание:", description or "Не удалось получить")
        print("Ссылка:", ad.get("ad_link"))

if __name__ == "__main__":
    main()
