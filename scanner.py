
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

        print("Найдено объявлений:", len(ads))

        for ad in ads:
            title = ad.get("subject", "Без названия")
            price = ad.get("price_byn", "Не указана")
            ad_id = ad.get("ad_id")

            print("\n" + title)
            print("Цена:", price)

            if ad_id:
                print(
                    "https://www.kufar.by/item/"
                    + str(ad_id)
                )

    except Exception as error:
        print("Ошибка:", error)

if __name__ == "__main__":
    main()
