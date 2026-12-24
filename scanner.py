 
import os
import re
import json
import time
import requests

from datetime import datetime
from bs4 import BeautifulSoup

# ================= НАСТРОЙКИ =================

API_URL = "https://cre-api.kufar.by/ads-search/v1/engine/v1/search/rendered-paginated"
AI_URL = "https://api.nano-gpt.com/api/v1/chat/completions"

AI_MODEL = "z-ai/glm-5.3"

API_KEY = os.getenv("NANOGPT_API_KEY")

MAX_PRICE = 300
MAX_PAGES = 10
MAX_AI_PER_RUN = 10
MIN_PROFIT = 30

SEEN_FILE = "seen_ads.json"

PARAMS = {
    "cat": "17010",
    "typ": "sell",
    "cur": "BYN",
    "prc": "r:0,300",
    "size": "30",
    "lang": "ru",
    "sort": "lst.d"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Referer": "https://www.kufar.by/"
}


# ================= ПАРАМЕТРЫ ОБЪЯВЛЕНИЯ =================

def get_param(ad, name, display=False):
    for item in ad.get("ad_parameters", []):
        if item.get("p") == name:
            if display:
                return item.get("vl") or item.get("pl") or item.get("v")
            return item.get("v")
    return None


def get_date(ad):
    return ad.get("list_time") or ""


# ================= ЗАГРУЗКА ОБЪЯВЛЕНИЙ =================

def get_all_ads():
    all_ads = []
    seen_ids = set()
    cursor = None

    for page_number in range(1, MAX_PAGES + 1):
        params = PARAMS.copy()

        if cursor:
            params["cursor"] = cursor

        print("Загружаем страницу:", page_number)

        response = requests.get(
            API_URL,
            params=params,
            headers=HEADERS,
            timeout=30
        )

        response.raise_for_status()
        data = response.json()

        print("Получено:", len(data.get("ads", [])))

        for ad in data.get("ads", []):
            ad_id = str(ad.get("ad_id"))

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

    all_ads.sort(key=get_date, reverse=True)

    print("Всего объявлений:", len(all_ads))
    return all_ads


# ================= ЧТЕНИЕ ОПИСАНИЯ =================

def get_description(ad):
    link = ad.get("ad_link")

    if not link:
        return None

    if link.startswith("/"):
        link = "https://www.kufar.by" + link

    try:
        response = requests.get(
            link,
            headers=HEADERS,
            timeout=20
        )

        if response.status_code == 429:
            print("Kufar ограничил запросы.")
            return None

        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        description = soup.find(attrs={"itemprop": "description"})

        if description:
            return description.get_text(" ", strip=True)

        # Дополнительная проверка структурированных данных
        for script in soup.find_all(
            "script",
            type="application/ld+json"
        ):
            try:
                data = json.loads(script.string or script.get_text())

                if isinstance(data, dict):
                    text = data.get("description")
                    if text:
                        return str(text)

            except (ValueError, TypeError):
                continue

        return None

    except requests.RequestException as error:
        print("Ошибка загрузки описания:", error)
        return None


# ================= NANO GPT =================

def analyze_with_ai(ad, description):
    if not API_KEY:
        raise RuntimeError("Не найден NANOGPT_API_KEY в GitHub Secrets")

    title = ad.get("subject") or "Без названия"
    card_price = ad.get("price_byn")

    prompt = f"""
Ты анализируешь объявления Kufar для перепродажи смартфонов.

Название: {title}
Цена в карточке Kufar: {card_price} BYN
Описание продавца: {description}

Определи:

1. Продавец действительно продаёт телефон или предлагает обмен?
2. Какая реальная цена покупки указана в описании?
3. Совпадает ли цена в карточке с описанием?
4. Есть ли неисправности, повреждения или недостатки?
5. Какое состояние телефона?
6. Какая примерная цена перепродажи в BYN?
7. Какая потенциальная прибыль?

Правила:
- Обмен, продажа запчастей и предложения "цену предлагайте"
  не считать подтверждённой продажей.
- Если написано "1 рубль", но карточка показывает другую цену,
  отметь несоответствие.
- Если цена неясна, укажи null.
- Не выдумывай характеристики телефона.
- Не скрывай неисправности.
- Не обещай прибыль.
- Если модель телефона неизвестна, не выдумывай цену перепродажи.
- Оценивай консервативно.

Верни только JSON следующего вида:

{{
  "transaction_type": "sale/exchange/unclear",
  "real_price_byn": null,
  "price_status": "confirmed/mismatch/unclear",
  "condition_summary": "описание состояния",
  "defects": [],
  "resale_price_byn": null,
  "profit_byn": null,
  "confidence": "low/medium/high",
  "reason": "объяснение решения"
}}
"""

    response = requests.post(
        AI_URL,
        headers={
            "Authorization": "Bearer " + API_KEY,
            "Content-Type": "application/json"
        },
        json={
            "model": AI_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": "Ты внимательный аналитик объявлений смартфонов."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.1,
            "max_tokens": 700
        },
        timeout=90
    )

    response.raise_for_status()

    result = response.json()
    content = result["choices"][0]["message"]["content"]

    if isinstance(content, list):
        content = "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict)
        )

    match = re.search(r"\{.*\}", content, re.DOTALL)

    if not match:
        raise ValueError("ИИ вернул ответ не в формате JSON")

    return json.loads(match.group(0))


# ================= ПАМЯТЬ ОБЪЯВЛЕНИЙ =================

def load_seen():
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as file:
            return set(json.load(file))
    except (FileNotFoundError, ValueError):
        return set()


def save_seen(seen):
    with open(SEEN_FILE, "w", encoding="utf-8") as file:
        json.dump(list(seen)[-1000:], file)


# ================= ОСНОВНАЯ ПРОГРАММА =================

def main():
    print("KUFAЯ PROFIT — NANO GPT")
    print("Поиск самых новых объявлений...")

    ads = get_all_ads()
    seen = load_seen()

    new_ads = [
        ad for ad in ads
        if str(ad.get("ad_id")) not in seen
    ]

    print("Новых объявлений:", len(new_ads))

    analyzed = 0

    for ad in new_ads:
        if analyzed >= MAX_AI_PER_RUN:
            break

        title = ad.get("subject") or "Без названия"
        ad_id = str(ad.get("ad_id"))
        card_price = ad.get("price_byn")

        try:
            card_price = float(card_price)
        except (TypeError, ValueError):
            continue

        if card_price > MAX_PRICE:
            seen.add(ad_id)
            continue

        print("\n--------------------------------")
        print("Объявление:", title)
        print("Цена карточки:", card_price, "BYN")
        print("Дата:", get_date(ad))

        description = get_description(ad)

        if not description:
            print("Описание не получено. Повторим позже.")
            continue

        print("Описание получено.")

        time.sleep(1)

        try:
            result = analyze_with_ai(ad, description)
        except Exception as error:
            print("Ошибка NanoGPT:", error)
            break

        analyzed += 1
        seen.add(ad_id)

        print("\nАНАЛИЗ ИИ:")
        print("Тип сделки:", result.get("transaction_type"))
        print("Реальная цена:", result.get("real_price_byn"))
        print("Проверка цены:", result.get("price_status"))
        print("Состояние:", result.get("condition_summary"))
        print("Неисправности:", result.get("defects"))
        print("Перепродажа:", result.get("resale_price_byn"))
        print("Прибыль:", result.get("profit_byn"))
        print("Уверенность:", result.get("confidence"))
        print("Причина:", result.get("reason"))

        real_price = result.get("real_price_byn")
        resale_price = result.get("resale_price_byn")

        try:
            profit = float(resale_price) - float(real_price)
        except (TypeError, ValueError):
            profit = None

        if (
            result.get("transaction_type") == "sale"
            and result.get("price_status") == "confirmed"
            and real_price is not None
            and float(real_price) <= MAX_PRICE
            and profit is not None
            and profit >= MIN_PROFIT
        ):
            print("\n*** ВОЗМОЖНО ВЫГОДНОЕ ОБЪЯВЛЕНИЕ ***")
            print("Потенциальная прибыль:", round(profit, 2), "BYN")
            print(ad.get("ad_link"))

        else:
            print("\nНе прошло проверку выгодной покупки.")

        time.sleep(2)

    save_seen(seen)

    print("\n--------------------------------")
    print("Проверка завершена.")
    print("Объявлений обработано ИИ:", analyzed)


if __name__ == "__main__":
    main()
