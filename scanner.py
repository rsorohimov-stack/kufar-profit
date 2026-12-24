

            params["cuimport requests
import time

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
MAX_PAGES = 10

EXCHANGE_WORDS = [
    "обмен", "обменяю", "меняю"
]


def get_param(ad, name):
    for item in ad.get("ad_parameters", []):
        if item.get("p") == name:
            return item.get("v")
    return None


def has_exchange_in_title(title):
    title = title.lower()
    return any(word in title for word in EXCHANGE_WORDS)

def check_ad_description(ad):
    link = ad.get("ad_link")

    if not link:
        return "Ссылка отсутствует"

    try:
        response = requests.get(
            link,
            headers=HEADERS,
            timeout=15
        )

        print("Проверка описания:", response.status_code, link)

        if response.status_code == 429:
            return "Kufar ограничил запросы"

        return "HTTP " + str(response.status_code)

    except requests.RequestException as error:
        return "Ошибка: " + str(error)


def get_all_ads():
    all_ads = []
    seen_ids = set()
    cursor = None
    total = 0

    for page_number in range(1, MAX_PAGES + 1):
        params = PARAMS.copy()

        if cursor:rsor"] = cursor

        print(f"\nЗагружаем страницу {page_number}...")

        response = requests.get(
            API_URL,
            params=params,
            headers=HEADERS,
            timeout=30
        )

        print("HTTP:", response.status_code)
        response.raise_for_status()

        data = response.json()

        if page_number == 1:
            total = data.get("total", 0)
            print("Всего объявлений на Kufar:", total)

        ads = data.get("ads", [])
        print("Получено:", len(ads))

        for ad in ads:
            ad_id = ad.get("ad_id")

            if ad_id not in seen_ids:
                seen_ids.add(ad_id)
                all_ads.append(ad)

        cursor = None

        for page in data.get("pagination", {}).get("pages", []):
            if page.get("label") == "next":
                cursor = page.get("token")
                break

        if not cursor:
            break

        time.sleep(1)

    print("\nВсего загружено уникальных объявлений:", len(all_ads))
    return all_ads, total


def main():
    print("KUFAЯ PROFIT")
    print("Проверка Kufar...")

    
    try:
        ads, total = get_all_ads()

        print("\n=== ПРОВЕРКА НОВИЗНЫ ОБЪЯВЛЕНИЙ ===")
        for ad in ads[:10]:
            print(
                ad.get("list_time"),
                "|",
                ad.get("price_byn"),
                "BYN |",
                ad.get("subject")
            )

        if ads:
            print("\n=== ТЕСТ ОПИСАНИЯ ОДНОГО ОБЪЯВЛЕНИЯ ===")
            result = check_ad_description(ads[0])
            print("Результат:", result)

            
        if ads:
            print("\n=== ТЕСТ ОПИСАНИЯ ОДНОГО ОБЪЯВЛЕНИЯ ===")
            result = check_ad_description(ads[0])
            print("Результат:", result)

        accepted = []
        rejected = []

        for ad in ads:
            title = ad.get("subject") or "Без названия"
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

            if has_exchange_in_title(title):
                rejected.append((title, "Обмен указан в заголовке"))
                continue

            accepted.append({
                "title": title,
                "price": price,
                "condition": get_param(ad, "condition"),
                "brand": get_param(ad, "phones_brand"),
                "model": get_param(ad, "phones_model"),
                "link": link
            })

        print("\nИСКЛЮЧЕНО:", len(rejected))

        from collections import Counter

        print("\nПРИЧИНЫ ИСКЛЮЧЕНИЯ:")
        reasons = Counter(reason for title, reason in rejected)

        for reason, count in reasons.items():
            print(reason, ":", count)

        print("\nПЕРВЫЕ 15 ИСКЛЮЧЁННЫХ:")

        for title, reason in rejected[:15]:
            print("-", title, "|", reason)

        print("\nПОДХОДЯЩИХ ОБЪЯВЛЕНИЙ:", len(accepted))

        for item in accepted:
            print("\n" + item["title"])
            print("Цена:", item["price"], "BYN")
            print("Состояние:", item["condition"] or "Не указано")
            print("Бренд:", item["brand"] or "Не указан")
            print("Модель:", item["model"] or "Не указана")
            print("Ссылка:", item["link"])

    except Exception as error:
        print("ОШИБКА СКАНЕРА:", error)
        raise


if __name__ == "__main__":
    main()
