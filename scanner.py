
import requests
import json

API_URL = "https://api.kufar.by/search-api/v2/search/rendered-paginated"

PARAMS = {
    "cat": "17010",
    "typ": "sell",
    "cur": "BYN",
    "prc": "r:0,300",
    "size": "30",
    "lang": "ru"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

def main():
    print("Проверяю подключение к Kufar...")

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

        print("Получено объявлений:", len(ads))

        for ad in ads:
            title = ad.get("subject", "Без названия")
            price = ad.get("price_byn", "Цена не указана")
            ad_id = ad.get("ad_id")

            print("\nТелефон:", title)
            print("Цена:", price, "BYN")
            if ad_id:
                print("Ссылка: https://www.kufar.by/item/" + str(ad_id))

    except Exception as error:
        print("Ошибка подключения:", error)

if __name__ == "__main__":
    main()
