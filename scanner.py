
import requests
import json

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

    data = response.json()
    ads = data.get("ads", [])

    print("Найдено объявлений:", len(ads))

    if not ads:
        print("Объявлений нет")
        return

    print("\n=== ПОЛНАЯ СТРУКТУРА ПЕРВОГО ОБЪЯВЛЕНИЯ ===")
    print(json.dumps(ads[0], ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
