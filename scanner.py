
import requests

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

    try:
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

        if ads:
            print("ПОЛЯ ОБЪЯВЛЕНИЯ:")
            print(list(ads[0].keys()))

            print("СТРУКТУРА ПОЛЕЙ:")
            for key, value in ads[0].items():
                if isinstance(value, dict):
                    print(key, ":", list(value.keys()))
                elif isinstance(value, list) and value and isinstance(value[0], dict):
                    print(key, ":", list(value[0].keys()))
        else:
            print("Объявлений нет")

        print("Найдено объявлений:", len(ads))

        for ad in ads:
            print("\n" + str(ad.get("subject", "Без названия")))
            print("Цена:", ad.get("price_byn", "Не указана"))
            print("ID:", ad.get("ad_id"))

    except Exception as error:
        print("Ошибка:", error)

if __name__ == "__main__":
    main()
