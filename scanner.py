
import os
import re
import json
import time
import requests

from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup

# ================= НАСТРОЙКИ =================

API_URL = "https://api.kufar.by/search-api/v2/search/rendered-paginated"
AI_URL = "https://api.nano-gpt.com/api/v1/chat/completions"

AI_MODEL = "z-ai/glm-5.3"
API_KEY = os.getenv("NANOGPT_API_KEY")

MAX_PRICE = 300
MIN_PROFIT = 30
MAX_PAGES = 10
PAGE_SIZE = 100
MAX_AI_PER_RUN = 10
MAX_AD_AGE_HOURS = 48

SEEN_FILE = "seen_ads.json"

PARAMS = {
    "cat": "17010",
    "typ": "sell",
    "cur": "BYR",
    "prc": "r:0,300",
    "size": str(PAGE_SIZE),
    "lang": "ru",
    "sort": "lst.d"
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Referer": "https://www.kufar.by/",
    "Origin": "https://www.kufar.by"
}

session = requests.Session()
session.headers.update(HEADERS)


# ================= ССЫЛКА =================

def get_ad_url(ad):
    link = ad.get("ad_link")

    if not link:
        ad_id = ad.get("ad_id")
        if ad_id:
            return f"https://www.kufar.by/item/{ad_id}"
        return None

    if link.startswith("//"):
        return "https:" + link

    if link.startswith("/"):
        return "https://www.kufar.by" + link

    return link


# ================= ДАТА =================

def get_date(ad):
    return ad.get("list_time") or ""


def get_datetime(ad):
    try:
        value = get_date(ad)
        date = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        return date.astimezone(timezone.utc)

    except (ValueError, TypeError):
        return None


# ================= ЗАГРУЗКА KUFAР =================

def get_all_ads():
    all_ads = []
    collected_ids = set()
    cursor = None

    for page_number in range(1, MAX_PAGES + 1):
        params = PARAMS.copy()

        if cursor:
            params["cursor"] = cursor

        print(f"\nЗагружаем страницу: {page_number}")

        try:
            response = session.get(
                API_URL,
                params=params,
                timeout=35
            )

            print("HTTP:", response.status_code)
            response.raise_for_status()

            data = response.json()

        except (requests.RequestException, ValueError) as error:
            print("Ошибка Kufar:", error)
            break

        ads = data.get("ads", [])

        if not isinstance(ads, list):
            print("Неожиданный формат ответа Kufar.")
            break

        if page_number == 1:
            print("Адрес запроса:", response.url)
            print("Всего по данным API:", data.get("total", "не указано"))

        print("Получено:", len(ads))

        for ad in ads:
            ad_id = str(ad.get("ad_id") or "")

            if not ad_id or ad_id in collected_ids:
                continue

            collected_ids.add(ad_id)
            all_ads.append(ad)

        cursor = None

        for page in data.get("pagination", {}).get("pages", []):
            if page.get("label") == "next":
                cursor = page.get("token")
                break

        if not cursor or not ads:
            break

        time.sleep(1)

    all_ads.sort(
        key=lambda ad: get_datetime(ad) or datetime.min.replace(
            tzinfo=timezone.utc
        ),
        reverse=True
    )

    print("\nВсего уникальных объявлений:", len(all_ads))

    return all_ads


# ================= ОПИСАНИЕ =================

def get_description(ad):
    link = get_ad_url(ad)

    if not link:
        return None

    try:
        response = session.get(
            link,
            timeout=25
        )

        if response.status_code == 429:
            print("Kufar ограничил запросы. Попробуем позже.")
            return None

        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        description = soup.find(
            attrs={"itemprop": "description"}
        )

        if description:
            text = description.get_text(" ", strip=True)
            if text:
                return text

        # Поиск описания в JSON-LD
        for script in soup.find_all(
            "script",
            type="application/ld+json"
        ):
            try:
                raw = script.string or script.get_text()
                data = json.loads(raw)

                objects = data if isinstance(data, list) else [data]

                for obj in objects:
                    if isinstance(obj, dict):
                        text = obj.get("description")
                        if text:
                            return BeautifulSoup(
                                str(text),
                                "html.parser"
                            ).get_text(" ", strip=True)

            except (ValueError, TypeError):
                continue

        # Поиск описания в Next.js
        next_data = soup.find("script", id="__NEXT_DATA__")

        if next_data:
            try:
                data = json.loads(next_data.string or next_data.get_text())

                ad_view = (
                    data.get("props", {})
                    .get("initialState", {})
                    .get("adView", {})
                    .get("data", {})
                )

                text = ad_view.get("body") or ad_view.get("description")

                if text:
                    return BeautifulSoup(
                        str(text),
                        "html.parser"
                    ).get_text(" ", strip=True)

            except (ValueError, TypeError, AttributeError):
                pass

        meta = soup.find(
            "meta",
            attrs={"name": "description"}
        )

        if meta and meta.get("content"):
            return meta["content"]

        return None

    except requests.RequestException as error:
        print("Ошибка загрузки описания:", error)
        return None


# ================= NANO GPT =================

def analyze_with_ai(ad, description):
    if not API_KEY:
        raise RuntimeError(
            "Не найден NANOGPT_API_KEY в GitHub Secrets"
        )

    title = ad.get("subject") or "Без названия"
    card_price = ad.get("price_byn")

    prompt = f"""
Ты профессиональный аналитик рынка смартфонов Беларуси.

Название: {title}
Цена карточки: {card_price} BYN
Описание продавца: {description}

Определи:

1. Продаёт ли продавец телефон или предлагает обмен?
2. Реальную цену покупки.
3. Совпадает ли цена карточки с описанием?
4. Точную модель и модификацию.
5. Состояние, дефекты, износ аккумулятора и ремонт.
6. Возможную цену перепродажи в Беларуси.
7. Потенциальную прибыль.

ПРАВИЛА:

- Обмен не является продажей.
- "Цену предлагайте" не является подтверждённой ценой.
- Запчасти и партии неизвестных телефонов не подходят.
- Цена 1, 2, 3 или 0.99 BYN обычно является заглушкой.
- Если цена в карточке и описании отличается, укажи mismatch.
- Не придумывай модель, характеристики или цену.
- Учитывай неисправности и стоимость ремонта.
- Не считай неисправный телефон полностью рабочим.
- Оценивай перепродажу консервативно.
- Не обещай гарантированную прибыль.
- Если цена неизвестна, используй null.
- Если модель неизвестна, не выдумывай цену перепродажи.
- Не исключай потенциально интересные объявления без цены.

Верни только JSON:

{{
  "transaction_type": "sale/exchange/unclear",
  "real_price_byn": null,
  "price_status": "confirmed/mismatch/unclear",
  "condition_summary": "состояние телефона",
  "defects": [],
  "resale_price_byn": null,
  "profit_byn": null,
  "confidence": "low/medium/high",
  "reason": "объяснение"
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
                    "content": (
                        "Ты осторожный аналитик рынка смартфонов. "
                        "Не выдумывай цены и характеристики."
                    )
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.1,
            "max_tokens": 900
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

    content = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        content.strip()
    )

    match = re.search(r"\{.*\}", content, re.DOTALL)

    if not match:
        raise ValueError("ИИ вернул некорректный JSON")

    return json.loads(match.group(0))


# ================= КАТЕГОРИИ =================

def classify_ad(result):
    transaction = result.get("transaction_type")
    price_status = result.get("price_status")

    real_price = result.get("real_price_byn")
    resale_price = result.get("resale_price_byn")

    reason = str(result.get("reason", "")).lower()
    condition = str(result.get("condition_summary", "")).lower()

    if transaction == "exchange":
        return "rejected", None

    if any(word in reason + " " + condition for word in [
        "только запчасти",
        "на запчасти",
        "партия телефонов",
        "скупает телефоны"
    ]):
        return "rejected", None

    try:
        real_price = float(real_price)
        resale_price = float(resale_price)
        profit = resale_price - real_price

    except (TypeError, ValueError):
        profit = None

    if (
        transaction == "sale"
        and price_status == "confirmed"
        and real_price is not None
        and real_price <= MAX_PRICE
        and real_price > 0
        and profit is not None
        and profit >= MIN_PROFIT
    ):
        return "good", profit

    if transaction in ("sale", "unclear"):
        return "prospective", profit

    return "rejected", profit


# ================= ИСТОРИЯ =================

def load_seen():
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

            if isinstance(data, list):
                return set(str(x) for x in data)

            return set()

    except (FileNotFoundError, ValueError, TypeError):
        return set()


def save_seen(seen):
    with open(SEEN_FILE, "w", encoding="utf-8") as file:
        json.dump(
            list(seen)[-5000:],
            file,
            ensure_ascii=False
        )


# ================= ВЫВОД =================

def print_result(ad, result, category, profit):
    print("\n================================")
    print("НАЗВАНИЕ:", ad.get("subject"))
    print("ЦЕНА КАРТОЧКИ:", ad.get("price_byn"), "BYN")
    print("ДАТА:", get_date(ad))
    print("КАТЕГОРИЯ:", category)

    print("Тип сделки:", result.get("transaction_type"))
    print("Реальная цена:", result.get("real_price_byn"))
    print("Проверка цены:", result.get("price_status"))
    print("Состояние:", result.get("condition_summary"))
    print("Неисправности:", result.get("defects"))
    print("Перепродажа:", result.get("resale_price_byn"), "BYN")

    if profit is not None:
        print("Разница:", round(profit, 2), "BYN")
    else:
        print("Разница: пока неизвестна")

    print("Уверенность:", result.get("confidence"))
    print("Причина:", result.get("reason"))
    print("ССЫЛКА:", get_ad_url(ad))


# ================= ОСНОВНАЯ ПРОГРАММА =================

def main():
    print("KUFAЯ PROFIT — NANO GPT")
    print("Поиск по всей Беларуси...")
    print("ИСПОЛЬЗУЕМЫЙ API:", API_URL)
    print("Максимальная цена:", MAX_PRICE, "BYN")
    print("Сортировка: сначала новые")

    ads = get_all_ads()
    seen = load_seen()

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=MAX_AD_AGE_HOURS)

    print("\nТОП-15 ОБЪЯВЛЕНИЙ:")

    for ad in ads[:15]:
        ad_id = str(ad.get("ad_id"))
        status = "УЖЕ ПРОВЕРЕНО" if ad_id in seen else "НОВОЕ"

        print(
            get_date(ad),
            "|",
            status,
            "|",
            ad.get("subject")
        )

    recent_ads = []

    for ad in ads:
        date = get_datetime(ad)

        if date and cutoff <= date <= now:
            recent_ads.append(ad)

    new_ads = [
        ad for ad in recent_ads
        if str(ad.get("ad_id")) not in seen
    ]

    print("\nОбъявлений за последние 48 часов:", len(recent_ads))
    print("Новых непроверенных:", len(new_ads))

    analyzed = 0
    good_count = 0
    prospective_count = 0
    rejected_count = 0

    for ad in new_ads:
        if analyzed >= MAX_AI_PER_RUN:
            break

        title = ad.get("subject") or "Без названия"
        ad_id = str(ad.get("ad_id"))

        try:
            card_price = float(ad.get("price_byn"))
        except (TypeError, ValueError):
            card_price = None

        if card_price is not None and card_price > MAX_PRICE:
            seen.add(ad_id)
            continue

        print("\n--------------------------------")
        print("Объявление:", title)
        print("Цена карточки:", card_price)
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

        category, profit = classify_ad(result)

        if category == "good":
            good_count += 1
            label = "ВЫГОДНАЯ ПОКУПКА"

        elif category == "prospective":
            prospective_count += 1
            label = "ПЕРСПЕКТИВНОЕ ОБЪЯВЛЕНИЕ"

        else:
            rejected_count += 1
            label = "ОТСЕЯНО"

        print_result(ad, result, label, profit)
        time.sleep(2)

    save_seen(seen)

    print("\n================================")
    print("ПРОВЕРКА ЗАВЕРШЕНА")
    print("Обработано ИИ:", analyzed)
    print("Выгодных:", good_count)
    print("Перспективных:", prospective_count)
    print("Отсеяно:", rejected_count)


if __name__ == "__main__":
    main()
