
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

response = requests.get(
    API_URL,
    params=PARAMS,
    headers=HEADERS,
    timeout=30
)

print("HTTP:", response.status_code)
response.raise_for_status()

data = response.json()

print("\n=== КЛЮЧИ ОТВЕТА ===")
print(list(data.keys()))

print("\n=== ДАННЫЕ ПАГИНАЦИИ ===")

for key, value in data.items():
    if key != "ads":
        print(f"\n{key}:")
        print(json.dumps(value, ensure_ascii=False, indent=2)[:5000])

ads = data.get("ads", [])
print("\nОбъявлений:", len(ads))

if ads:
    print("Первое ID:", ads[0].get("ad_id"))
    print("Последнее ID:", ads[-1].get("ad_id"))
