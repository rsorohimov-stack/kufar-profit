
import requests
import re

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

MIN_PRICE = 10
MAX_PRICE = 300

EXCHANGE_WORDS = [
    "обмен", "обменяю", "меняю",
    "обмен на", "обмен интересует"
]

def get_param(ad, name):
    for item in ad.get("ad_parameters", []):
        if item.get("p") == name:
            return item.get("v")
    return None

def has_exchange(title, ad):
    possible = get_param(ad, "possible_exchange")

    if possible is True or str(possible).lower() in ("true", "да", "1"):
        return True, "Возможен обмен по параметрам Kufar"

    title_lower = title.lower()

    for word in EXCHANGE_WORDS:
        if word in title_lower:
            return True, "Обмен указан в заголовке"

    return False, ""

def main():
    print("KUFAЯ PROFIT")
    print("Проверка Kufar...")

    try:
        response = requests.get(
            API_URL,
            params=PARAMS,
            headers=HEADERS,
            timeout=30
        )

        print("HTTP:", response.status_code)
        response.raise_for_status()

        ads = response.json().get("ads", [])

        print("Получено объявлений:", len(ads))

        accepted = []
        rejected = []

        for ad in ads:
            title = ad.get("subject", "Без названия")
            ad_id = ad.get("ad_id")
            link = ad.get("ad_link") or (
                "https://www.kufar.by/item/" + str(ad_id)
            )

            try:
                price = float(ad.get("price_byn"))
            except (TypeError, ValueError):
                rejected.append((title, "Некорректная цена"))
                continue

            if price < MIN_PRICE or price > MAX_PRICE:
                rejected.append((title, "Цена вне диапазона"))
                continue

            remuneration = get_param(ad, "remuneration_type")
            if remuneration is not None and str(remuneration) != "1":
                rejected.append((title, "Не обычная цена"))
                continue

            exchange, reason = has_exchange(title, ad)

            if exchange:
                rejected.append((title, reason))
                continue

            condition = get_param(ad, "condition")
            brand = get_param(ad, "phones_brand")
            model = get_param(ad, "phones_model")

            accepted.append({
                "title": title,
                "price": price,
                "condition": condition,
                "brand": brand,
                "model": model,
                "link": link
            })

        print("\nИСКЛЮЧЕНО:", len(rejected))

        for title, reason in rejected:
            print("-", title, "|", reason)

        print("\nПОДХОДЯЩИЕ ОБЪЯВЛЕНИЯ:", len(accepted))

        for item in accepted:
            print("\n" + item["title"])
            print("Цена:", item["price"], "BYN")
            print("Состояние:", item["condition"] or "Не указано")
            print("Ссылка:", item["link"])

    except Exception as error:
        print("ОШИБКА СКАНЕРА:", error)
        raise

if __name__ == "__main__":
    main()
