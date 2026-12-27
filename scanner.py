import os
import re
import json
import time
import requests

from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup

# ============== НАСТРОЙКИ ==============

API_URL = "https://api.kufar.by/search-api/v2/search/rendered-paginated"
AI_URL = "https://api.nano-gpt.com/api/v1/chat/completions"

AI_MODEL = "z-ai/glm-5.3"
API_KEY = os.getenv("NANOGPT_API_KEY")

MAX_PRICE = 300
MIN_PROFIT = 30

PAGE_SIZE = 100
MAX_PAGES = 5
MAX_AI_PER_CYCLE = 2

SCAN_INTERVAL = 60
RUN_SECONDS = 270
MAX_AD_AGE_HOURS = 48

SEEN_FILE = "seen_ads.json"

PARAMS = {
    "cat": "17010",
    "typ": "sell",
    "cur": "BYR",
    "size": str(PAGE_SIZE),
    "lang": "ru",
    "sort": "lst.d"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Referer": "https://www.kufar.by/",
    "Origin": "https://www.kufar.by"
}

session = requests.Session()
session.headers.update(HEADERS)


# ============== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==============

def get_ad_url(ad):
    link = ad.get("ad_link")

    if not link:
        ad_id = ad.get("ad_id")
        return f"https://www.kufar.by/item/{ad_id}" if ad_id else None

    if link.startswith("//"):
        return "https:" + link

    if link.startswith("/"):
        return "https://www.kufar.by" + link

    return link


def get_datetime(ad):
    value = ad.get("list_time") or ""

    try:
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))

        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        return date.astimezone(timezone.utc)

    except (ValueError, TypeError):
        return None


def get_price(ad):
    try:
        value = ad.get("price_byn")

        if value is None:
            return None

        return float(value)

    except (TypeError, ValueError):
        return None


# ============== ЗАГРУЗКА KUFAР ==============

def get_all_ads():
    all_ads = []
    collected = set()
    cursor = None

    for page_number in range(1, MAX_PAGES + 1):
        params = PARAMS.copy()

        if cursor:
            params["cursor"] = cursor

        print(f"Загружаем страницу {page_number}...")

        try:
            response = session.get(
                API_URL,
                params=params,
                timeout=25
            )

            print("HTTP:", response.status_code)
            response.raise_for_status()
            data = response.json()

        except (requests.RequestException, ValueError) as error:
            print("Ошибка Kufar:", error)
            break

        ads = data.get("ads", [])

        if not isinstance(ads, list):
            print("Неверный формат ответа Kufar")
            break

        if page_number == 1:
            print("Всего объявлений по API:", data.get("total"))
            print("Адрес запроса:", response.url)

        print("Получено:", len(ads))

        for ad in ads:
            ad_id = str(ad.get("ad_id") or "")

            if ad_id and ad_id not in collected:
                collected.add(ad_id)
                all_ads.append(ad)

        cursor = None

        for page in data.get("pagination", {}).get("pages", []):
            if page.get("label") == "next":
                cursor = page.get("token")
                break

        if not cursor or not ads:
            break

        time.sleep(0.5)

    all_ads.sort(
        key=lambda ad: get_datetime(ad) or datetime.min.replace(
            tzinfo=timezone.utc
        ),
        reverse=True
    )

    print("Всего уникальных объявлений:", len(all_ads))
    return all_ads


# ============== ЗАГРУЗКА ОПИСАНИЯ ==============

def get_description(ad):
    url = get_ad_url(ad)

    if not url:
        return None

    try:
        response = session.get(url, timeout=20)

        if response.status_code == 429:
            print("Kufar ограничил запросы")
            return None

        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        description = soup.find(attrs={"itemprop": "description"})

        if description:
            text = description.get_text(" ", strip=True)
            if text:
                return text

        for script in soup.find_all(
            "script",
            type="application/ld+json"
        ):
            try:
                raw = script.string or script.get_text()
                data = json.loads(raw)
                objects = data if isinstance(data, list) else [data]

                for obj in objects:
                    if isinstance(obj, dict) and obj.get("description"):
                        return BeautifulSoup(
                            str(obj["description"]),
                            "html.parser"
                        ).get_text(" ", strip=True)

            except (ValueError, TypeError):
                continue

        next_data = soup.find("script", id="__NEXT_DATA__")

        if next_data:
            try:
                data = json.loads(
                    next_data.string or next_data.get_text()
                )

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

        meta = soup.find("meta", attrs={"name": "description"})

        if meta and meta.get("content"):
            return meta["content"]

        return None

    except requests.RequestException as error:
        print("Ошибка описания:", error)
        return None


# ============== АНАЛИЗ GLM-5.3 ==============

def analyze_with_ai(ad, description):
    if not API_KEY:
        raise RuntimeError("Не найден NANOGPT_API_KEY")

    title = ad.get("subject") or "Без названия"
    card_price = get_price(ad)

    prompt = f"""
Ты профессиональный аналитик рынка подержанных смартфонов Беларуси.

Название: {title}
Цена карточки: {card_price if card_price is not None else "Не указана"} BYN
Описание продавца: {description}

Твоя задача — определить:

1. Продаётся ли телефон или предлагается обмен.
2. Реальную цену покупки.
3. Совпадает ли цена карточки с описанием.
4. Точную модель и объём памяти.
5. Состояние телефона.
6. Все неисправности, повреждения и следы ремонта.
7. Возможную консервативную цену перепродажи в Беларуси.
8. Потенциальную прибыль после расходов на ремонт.

ОСОБО ВАЖНЫЕ ПРАВИЛА:

- Обмен не является продажей.
- "Цену предлагайте" означает неизвестную цену.
- Договорная цена не должна выдумываться.
- Если карточка показывает цену, а описание ей не противоречит,
  можно считать цену подтверждённой.
- Если цена в карточке и описании отличается, status = mismatch.
- Цены 1, 2, 3 и 0.99 BYN обычно являются заглушками.
- Не включай кнопочные телефоны.
- Не включай запчасти и партии неизвестных телефонов.
- Учитывай стоимость ремонта.
- Неисправный телефон нельзя оценивать как полностью рабочий.
- Не выдумывай модель, характеристики и рыночные цены.
- Если данных недостаточно, используй null.
- Не обещай гарантированную прибыль.
- Оценивай перепродажу осторожно.
- Не считай торг подтверждённой скидкой.

Верни только JSON:

{{
  "transaction_type": "sale/exchange/unclear",
  "real_price_byn": null,
  "price_status": "confirmed/mismatch/unclear",
  "model": "модель телефона",
  "condition_summary": "состояние",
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
                        "Ты осторожный аналитик смартфонов. "
                        "Никогда не выдумывай данные."
                    )
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.1,
            "max_tokens": 1000
        },
        timeout=75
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


# ============== ПРОВЕРКА РЕЗУЛЬТАТА ==============

def classify_ad(result):
    transaction = result.get("transaction_type")
    price_status = result.get("price_status")

    try:
        price = float(result.get("real_price_byn"))
        resale = float(result.get("resale_price_byn"))
        profit = resale - price
    except (TypeError, ValueError):
        profit = None
        price = None

    reason = str(result.get("reason", "")).lower()
    condition = str(result.get("condition_summary", "")).lower()

    if transaction == "exchange":
        return "rejected", profit

    if any(word in reason + " " + condition for word in [
        "только запчасти",
        "на запчасти",
        "партия телефонов",
        "скупает телефоны"
    ]):
        return "rejected", profit

    if (
        transaction == "sale"
        and price_status == "confirmed"
        and price is not None
        and 0 < price <= MAX_PRICE
        and profit is not None
        and profit >= MIN_PROFIT
    ):
        return "good", profit

    if transaction in ("sale", "unclear"):
        return "prospective", profit

    return "rejected", profit


# ============== ИСТОРИЯ ==============

def load_seen():
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        if isinstance(data, list):
            return set(str(item) for item in data)

    except (FileNotFoundError, ValueError, TypeError):
        pass

    return set()


def save_seen(seen):
    with open(SEEN_FILE, "w", encoding="utf-8") as file:
        json.dump(
            list(seen)[-10000:],
            file,
            ensure_ascii=False
        )


# ============== ВЫВОД ==============

def print_result(ad, result, category, profit):
    print("\n================================")
    print("НАЗВАНИЕ:", ad.get("subject"))
    print("МОДЕЛЬ:", result.get("model"))
    print("ЦЕНА КАРТОЧКИ:", get_price(ad))
    print("ДАТА:", ad.get("list_time"))
    print("РЕЗУЛЬТАТ:", category)
    print("ТИП СДЕЛКИ:", result.get("transaction_type"))
    print("ЦЕНА ПОКУПКИ:", result.get("real_price_byn"))
    print("ПРОВЕРКА ЦЕНЫ:", result.get("price_status"))
    print("СОСТОЯНИЕ:", result.get("condition_summary"))
    print("НЕИСПРАВНОСТИ:", result.get("defects"))
    print("ПЕРЕПРОДАЖА:", result.get("resale_price_byn"))

    if profit is not None:
        print("ПОТЕНЦИАЛЬНАЯ ПРИБЫЛЬ:", round(profit, 2), "BYN")
    else:
        print("ПОТЕНЦИАЛЬНАЯ ПРИБЫЛЬ: неизвестна")

    print("УВЕРЕННОСТЬ:", result.get("confidence"))
    print("ПРИЧИНА:", result.get("reason"))
    print("ССЫЛКА:", get_ad_url(ad))


# ============== ОДИН ЦИКЛ ==============

def scan_cycle(seen):
    ads = get_all_ads()

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=MAX_AD_AGE_HOURS)

    fresh = []

    for ad in ads:
        ad_id = str(ad.get("ad_id") or "")

        if not ad_id or ad_id in seen:
            continue

        date = get_datetime(ad)

        if date is None or not (cutoff <= date <= now):
            continue

        price = get_price(ad)

        if price is not None and price > MAX_PRICE:
            seen.add(ad_id)
            continue

        fresh.append(ad)

    print("\nНовых объявлений для проверки:", len(fresh))

    analyzed = 0

    for ad in fresh:
        if analyzed >= MAX_AI_PER_CYCLE:
            break

        ad_id = str(ad.get("ad_id"))
        print("\nПроверяем:", ad.get("subject"))

        description = get_description(ad)

        if not description:
            print("Описание недоступно. Повторим позже.")
            continue

        try:
            result = analyze_with_ai(ad, description)
            category, profit = classify_ad(result)

        except Exception as error:
            print("Ошибка анализа:", error)
            continue

        analyzed += 1
        seen.add(ad_id)

        if category == "good":
            label = "ВЫГОДНАЯ ПОКУПКА"
        elif category == "prospective":
            label = "ПЕРСПЕКТИВНОЕ ОБЪЯВЛЕНИЕ"
        else:
            label = "ОТСЕЯНО"

        print_result(ad, result, label, profit)

        save_seen(seen)

    print("\nОбработано ИИ за цикл:", analyzed)
    print("Выгодных за цикл:", sum(
        1 for ad_id in seen
    ) if False else "см. результаты выше")


# ============== ЗАПУСК ==============

def main():
    if not API_KEY:
        raise RuntimeError("Нет NANOGPT_API_KEY в GitHub Secrets")

    print("KUFAЯ PROFIT — GLM-5.3")
    print("Поиск смартфонов по всей Беларуси")
    print("Бюджет:", MAX_PRICE, "BYN")
    print("Минимальная прибыль:", MIN_PROFIT, "BYN")
    print("Интервал проверки:", SCAN_INTERVAL, "секунд")
    print("Продолжительность задания:", RUN_SECONDS, "секунд")

    seen = load_seen()
    started = time.monotonic()
    cycle = 0

    while time.monotonic() - started < RUN_SECONDS:
        cycle += 1
        cycle_started = time.monotonic()

        print("\n\n========== ЦИКЛ", cycle, "==========")

        try:
            scan_cycle(seen)
        except Exception as error:
            print("Ошибка цикла:", error)

        save_seen(seen)

        elapsed = time.monotonic() - cycle_started
        remaining = SCAN_INTERVAL - elapsed

        if remaining > 0 and time.monotonic() - started < RUN_SECONDS:
            print(
                "Следующая проверка через",
                round(remaining),
                "сек."
            )
            time.sleep(remaining)

    save_seen(seen)

    print("\n================================")
    print("ЗАДАНИЕ ЗАВЕРШЕНО")
    print("Всего циклов:", cycle)


if __name__ == "__main__":
    main()
