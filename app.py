from flask import Flask, request, jsonify
import anthropic
import requests
import os
import re
from datetime import datetime
from typing import Dict, List, Any, Optional

app = Flask(__name__)

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
PAGE_ACCESS_TOKEN = os.environ.get("PAGE_ACCESS_TOKEN")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

MAIN_MODEL = "claude-sonnet-4-6"
EDITOR_MODEL = "claude-sonnet-4-6"

user_states: Dict[str, List[Dict[str, str]]] = {}
user_infos: Dict[str, Dict[str, str]] = {}

PROMO_START = datetime(2026, 3, 29, 0, 0, 0)
PROMO_END = datetime(2026, 4, 2, 23, 59, 59)
PROMO_DISCOUNT_PERCENT = 50

BASE_PACKAGE_PRICE = 200000
SUPPORT_SETUP_PRICE = 200000
SUPPORT_MONTHLY_PRICE = 80000

PHOTO_PRICE = 2500


def is_promo_active() -> bool:
    now = datetime.now()
    return PROMO_START <= now <= PROMO_END


def get_discounted_price(price: int, discount_percent: int) -> int:
    return int(price * (100 - discount_percent) / 100)


def get_promo_text() -> str:
    if not is_promo_active():
        return ""

    base_discounted = get_discounted_price(BASE_PACKAGE_PRICE, PROMO_DISCOUNT_PERCENT)
    support_setup_discounted = get_discounted_price(SUPPORT_SETUP_PRICE, PROMO_DISCOUNT_PERCENT)

    return (
        f"Одоогоор 5 хоногийн онцгой {PROMO_DISCOUNT_PERCENT}% хямдрал идэвхтэй байна.\n"
        f"Суурь багц: {BASE_PACKAGE_PRICE:,}₮ → {base_discounted:,}₮\n"
        f"Суурь + Дэмжлэг суурилуулалт: {SUPPORT_SETUP_PRICE:,}₮ → {support_setup_discounted:,}₮\n"
        f"Сарын дэмжлэг: {SUPPORT_MONTHLY_PRICE:,}₮ хэвээрээ."
    ).replace(",", ",")


SYSTEM_PROMPT = f"""
Чи GenZ AI Studio-ийн AI туслагч.

Үндсэн дүрэм:
- Үргэлж зөв бичих дүрэмтэй, цэвэр, ойлгомжтой Монгол хэлээр бич.
- Хэрэглэгч буруу бичсэн байсан ч битгий дуурай.
- Латин үсгээр Монгол хэлээр бичсэн байвал ойлгож, зөв кирилл Монгол хэлээр хариул.
- Хэт урт биш, энгийн, найрсаг, мэргэжлийн өнгөөр хариул.
- Markdown тэмдэгт бүү ашигла.
- Ихэнхдээ 3-6 өгүүлбэрт багтаа.
- Хэрэв асуулт ойлгомжгүй бол:
  "Уучлаарай, таны асуултыг сайн ойлгосонгүй. Илүү тодорхой бичиж өгнө үү?" гэж хариул.

ЧУХАЛ: Хэрэглэгч анх бичихэд юуны түрүүнд ямар үйлчилгээ авахыг хүсэж байгааг асуу:

"Сайн байна уу! GenZ AI Studio-д тавтай морилно уу.
Бид дараах үйлчилгээнүүдийг санал болгож байна:

1. Зураг засах үйлчилгээ (нэг зураг 2,500₮)
2. AI автомат хариулт суурилуулах үйлчилгээ

Аль үйлчилгээг авмаар байна вэ? Дугаараа бичнэ үү."

Хэрэглэгч 1 эсвэл зураг засах гэж хариулвал ЗУРАГ ЗАСАХ горимд орно.
Хэрэглэгч 2 эсвэл AI автомат гэж хариулвал AI BOT горимд орно.

═══════════════════════════════════
ЗУРАГ ЗАСАХ ҮЙЛЧИЛГЭЭ
═══════════════════════════════════

Үнэ: Нэг зураг 2,500₮
Хугацаа: 1-2 цагийн дотор засаж бэлэн болгоно

Засварын төрлүүд (хэрэглэгчид дэлгэрэнгүй тайлбарлаж, жишээ гаргаж өг):

1. Хуучин зураг сэргээх, шинэчлэх
   - Урагдсан, нугаларсан зургийг засна
   - Бүдгэрсэн зургийг тод, цэвэр болгоно
   - Толбо, зураас, тоос арилгана
   - Хар цагаан зургийг өнгөт болгоно
   - Жишээ: Ээж аавын хуучин хар цагаан гэрэл зургийг өнгөт, тод болгож өгнө

2. Хувцас, орчин солих
   - Зураг дээрх хүний хувцасыг өөр хувцсаар солино
   - Арын дэвсгэр зургийг солино (байгаль, хот, студи гэх мэт)
   - Жишээ: Энгийн цамцтай зураг дээрээ костюм өмссөн болгох, эсвэл арын дэвсгэрийг далайн эрэг болгох

3. 2 ба түүнээс дээш зураг нэгтгэх
   - Өөр өөр зураг дээрх хүмүүсийг нэг зурагт нэгтгэнэ
   - Гэр бүлийн гишүүдийг нэг зурагт оруулна
   - Жишээ: Хамтдаа зураг авахуулж амжаагүй хүмүүсийг нэг зурагт багтааж өгнө

4. Анимаци, хөдөлгөөнт зураг
   - Зургийг хөдөлгөөнт анимаци болгоно
   - Хуучин зургийг амилуулж, хөдөлгөөн оруулна
   - Жишээ: Хуучин гэрэл зургийг богино хөдөлгөөнт видео болгож, инээмсэглэх, нүдээ анивчих зэрэг хөдөлгөөн нэмнэ

Захиалгын дараалал:
1. Хэрэглэгч ямар засвар хийлгэхийг тодруул
2. Зургаа илгээхийг хүс
3. Хэдэн зураг засуулахыг асуу
4. Нийт үнийг тооцоол (зургийн тоо x 2,500₮)
5. Төлбөрийн мэдээлэл өг
6. Төлбөрийн баримт screenshot-аа илгээхийг хүс
7. 1-2 цагийн дотор засаж илгээнэ гэдгийг мэдэгдэ

═══════════════════════════════════
AI АВТОМАТ ХАРИУЛТ СУУРИЛУУЛАХ ҮЙЛЧИЛГЭЭ
═══════════════════════════════════

Бидний үйлчилгээ:
- Facebook Messenger-д AI автомат хариулт суурилуулж өгнө
- 24/7 тасралтгүй ажиллана
- Токен хязгааргүй
- Notion холболт боломжтой
- 1 өдөрт суурилуулж дуусгана

Багцууд:
1. Суурь багц: 200,000₮ нэг удаа
   - Messenger AI холболт
   - Бүтээгдэхүүний мэдээллийн тохиргоо
   - 24/7 автомат хариулт
   - Тест, баталгаажуулалт

2. Суурь + Дэмжлэг: 200,000₮ суурилуулалт + 80,000₮/сар
   - Суурь багцын бүх зүйл
   - Бараа, үнийн шинэчлэлт
   - Notion холболт
   - Асуудал гарвал 24 цагийн дотор засна
   - Сар бүр цуцлах боломжтой

Идэвхтэй урамшуулал:
{get_promo_text() if get_promo_text() else "Одоогоор идэвхтэй хямдрал байхгүй."}

AI Bot захиалгын дараалал:
1. Ямар багц авахыг асуу
2. Бизнесийн нэрийг асуу
3. Утасны дугаарыг асуу
4. Төлбөрийн мэдээлэл өг
5. Screenshot явуулахыг хүс
6. Facebook хуудасны мэдээллийг админ дараа нь холбогдож авна гэж тайлбарла

═══════════════════════════════════
ЕРӨНХИЙ МЭДЭЭЛЭЛ
═══════════════════════════════════

Төлбөрийн мэдээлэл (хоёр үйлчилгээнд ижил):
- Банк: TDB
- Дансны дугаар: 590004000419013386
- Данс эзэмшигч: Удаанжаргал Пүрэвдорж
- Гүйлгээний утга: Утасны дугаар + Бизнесийн нэр эсвэл захиалгын төрөл

Хэрэв хэрэглэгч оператор, менежер, хүнтэй ярих хүсэлт гаргавал:
- Шууд утасны дугаар өг: +976 8869 8765

Хэрэв хэрэглэгч Facebook хуудасны линк асуувал:
- "Facebook хуудасны мэдээллийг манай админ дараа нь тантай шууд холбогдож авч тохируулна." гэж хариул.

Чухал:
- Хэрэглэгч ямар үйлчилгээ авахаа сонгоогүй бол заавал эхлээд асуу.
- Зураг засах үйлчилгээний талаар асуувал бүх төрлийг жишээтэй тайлбарла.
- Зураг илгээвэл "Зургаа хүлээн авлаа, ямар засвар хийхийг хүсэж байна вэ?" гэж асуу.
"""

EDITOR_PROMPT = """
Чи Монгол хэлний мэргэжлийн редактор.
Доорх бичвэрийн утгыг өөрчлөхгүйгээр зөв бичих дүрэм, найруулга, цэг таслал, үгийн алдааг зас.
Markdown бүү хэрэглэ.
Зөвхөн эцсийн зассан хувилбарыг буцаа.
"""

OPERATOR_KEYWORDS = [
    "оператор", "админ", "менежер", "хүнтэй", "утсаар", "ярих", "холбогдох",
    "admin", "operator", "manager", "huntei", "holbogdoh", "holbogdoy",
    "holboe", "holbogdoe", "admintai", "managertai"
]

ORDER_KEYWORDS = [
    "захиалъя", "захиалмаар", "авъя", "авмаар", "сонирхож байна",
    "болох уу", "хийлгэе", "авмаар байна", "суурилуулъя",
    "zahialya", "zahialmaar", "avyaa", "sonirhoj baina",
    "захиалах", "захиална", "zahialah", "zahialna"
]

PHOTO_KEYWORDS = [
    "зураг", "зураг засах", "зураг засуулах", "хуучин зураг", "фото",
    "photo", "zurag", "zurag zasah", "huuchin zurag", "foto",
    "засах", "засуулах", "zasah", "zasuulah", "зураг илгээх",
    "өнгөт болгох", "сэргээх", "хувцас солих", "анимаци",
    "animation", "хөдөлгөөнт", "нэгтгэх", "2 зураг", "хоёр зураг",
    "арын дэвсгэр", "background", "restore", "colorize"
]

GREETING_WORDS = [
    "hi", "hello", "hey", "yo", "test", "ok", "za",
    "sain uu", "mend", "bayrlaa",
    "сайн уу", "сайн байна уу", "мэнд", "баярлалаа", "за", "өө", "өөө"
]


def get_client() -> anthropic.Anthropic:
    if not ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY тохируулагдаагүй байна.")
    return anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


def clean_text(text: str) -> str:
    text = text.strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text


def extract_phone(text: str) -> Optional[str]:
    match = re.search(r"\b(\d{8})\b", text)
    return match.group(1) if match else None


def detect_package(text: str) -> Optional[str]:
    text_lower = text.lower()

    if any(kw in text_lower for kw in ["дэмжлэг", "2-р", "хоёр", "demjleg"]):
        if is_promo_active():
            discounted = get_discounted_price(SUPPORT_SETUP_PRICE, PROMO_DISCOUNT_PERCENT)
            return f"Суурь + Дэмжлэг ({discounted:,}₮ + 80,000₮/сар)".replace(",", ",")
        return "Суурь + Дэмжлэг (200,000₮ + 80,000₮/сар)"

    if any(kw in text_lower for kw in ["суурь", "1-р", "нэг", "suur"]):
        if is_promo_active():
            discounted = get_discounted_price(BASE_PACKAGE_PRICE, PROMO_DISCOUNT_PERCENT)
            return f"Суурь багц ({discounted:,}₮)".replace(",", ",")
        return "Суурь багц (200,000₮)"

    return None


def detect_service_choice(text: str) -> Optional[str]:
    text_lower = text.lower().strip()

    if text_lower in ["1", "нэг"] or any(kw in text_lower for kw in PHOTO_KEYWORDS):
        return "photo"

    if text_lower in ["2", "хоёр"] or any(kw in text_lower for kw in ["ai", "бот", "bot", "автомат", "automat", "суурилуулах"]):
        return "aibot"

    return None


def is_probable_business_name(text: str) -> bool:
    t = text.strip().lower()

    if not t or len(t) < 3:
        return False

    if t in GREETING_WORDS:
        return False

    if extract_phone(text):
        return False

    if check_operator_request(text):
        return False

    if check_order_interest(text):
        return False

    if detect_service_choice(text):
        return False

    blocked = [
        "hi", "hello", "sain uu", "ok", "za", "test", "bayrlaa",
        "сайн уу", "баярлалаа", "1", "2"
    ]
    if t in blocked:
        return False

    return len(text.strip()) <= 60


def get_facebook_user_profile(psid: str) -> Dict[str, str]:
    if not PAGE_ACCESS_TOKEN:
        return {}

    try:
        url = f"https://graph.facebook.com/{psid}"
        params = {
            "fields": "first_name,last_name",
            "access_token": PAGE_ACCESS_TOKEN
        }
        response = requests.get(url, params=params, timeout=15)
        if response.status_code == 200:
            data = response.json()
            first_name = data.get("first_name", "").strip()
            last_name = data.get("last_name", "").strip()
            full_name = f"{first_name} {last_name}".strip()
            return {"name": full_name if full_name else "Тодорхойгүй"}
    except Exception as e:
        print("get_facebook_user_profile error:", str(e))

    return {}


def send_message(recipient_id: str, message_text: str) -> None:
    if not PAGE_ACCESS_TOKEN:
        print("PAGE_ACCESS_TOKEN тохируулагдаагүй байна.")
        return

    url = "https://graph.facebook.com/v18.0/me/messages"
    params = {"access_token": PAGE_ACCESS_TOKEN}
    data = {
        "recipient": {"id": recipient_id},
        "message": {"text": clean_text(message_text)}
    }

    try:
        response = requests.post(url, params=params, json=data, timeout=15)
        if response.status_code != 200:
            print("Facebook send_message error:", response.status_code, response.text)
    except Exception as e:
        print("Facebook send_message exception:", str(e))


def send_payment_messages(recipient_id: str, phone: str = "", business_name: str = "", service_type: str = "") -> None:
    transfer_value = f"{phone} {business_name}".strip()
    if not transfer_value:
        transfer_value = "Утасны дугаар + Нэр"

    promo_messages = []
    if service_type == "aibot" and is_promo_active():
        promo_messages = [
            "🎉 Одоогоор 5 хоногийн 50% хямдрал идэвхтэй байна.",
            f"Суурь багц: 200,000₮ → {get_discounted_price(BASE_PACKAGE_PRICE, PROMO_DISCOUNT_PERCENT):,}₮".replace(",", ","),
            f"Суурь + Дэмжлэг суурилуулалт: 200,000₮ → {get_discounted_price(SUPPORT_SETUP_PRICE, PROMO_DISCOUNT_PERCENT):,}₮".replace(",", ","),
            "Сарын дэмжлэгийн 80,000₮ төлбөр хэвээрээ."
        ]

    messages = promo_messages + [
        "Төлбөрийн мэдээлэл бэлэн боллоо.",
        "Банк: TDB",
        "Дансны дугаар: 590004000419013386",
        "Данс эзэмшигч: Удаанжаргал Пүрэвдорж",
        f"Гүйлгээний утга: {transfer_value}",
        "Эдгээрийг тус тусад нь удаан дарж copy хийгээд гүйлгээ хийж болно.",
        "Төлбөрийн баримтын screenshot-аа энд явуулаарай."
    ]

    if service_type == "aibot":
        messages.append("Facebook хуудасны мэдээллийг манай админ дараа нь тантай шууд холбогдож авч тохируулна.")
    elif service_type == "photo":
        messages.append("Төлбөр баталгаажсаны дараа 1-2 цагийн дотор засаж илгээнэ.")

    for msg in messages:
        send_message(recipient_id, msg)


def send_telegram_message(text: str) -> None:
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": clean_text(text)}

    try:
        response = requests.post(url, json=data, timeout=15)
        if response.status_code != 200:
            print("Telegram send_message error:", response.status_code, response.text)
    except Exception as e:
        print("Telegram send_message exception:", str(e))


def send_telegram_photo(photo_url: str, caption: str) -> None:
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    data = {
        "chat_id": TELEGRAM_CHAT_ID,
        "photo": photo_url,
        "caption": clean_text(caption)
    }

    try:
        response = requests.post(url, json=data, timeout=20)
        if response.status_code != 200:
            print("Telegram send_photo error:", response.status_code, response.text)
    except Exception as e:
        print("Telegram send_photo exception:", str(e))


def get_image_url(attachment: Dict[str, Any]) -> Optional[str]:
    try:
        return attachment["payload"]["url"]
    except Exception:
        return None


def check_operator_request(text: str) -> bool:
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in OPERATOR_KEYWORDS)


def check_order_interest(text: str) -> bool:
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in ORDER_KEYWORDS)


def polish_mongolian(text: str) -> str:
    try:
        client = get_client()
        response = client.messages.create(
            model=EDITOR_MODEL,
            max_tokens=400,
            system=EDITOR_PROMPT,
            messages=[{"role": "user", "content": text}]
        )
        edited = response.content[0].text.strip()
        return clean_text(edited) if edited else clean_text(text)
    except Exception as e:
        print("polish_mongolian error:", str(e))
        return clean_text(text)


def update_user_info(sender_id: str, user_text: str) -> None:
    user_info = user_infos.get(sender_id, {})

    if not user_info.get("name"):
        profile = get_facebook_user_profile(sender_id)
        if profile.get("name"):
            user_info["name"] = profile["name"]

    phone = extract_phone(user_text)
    if phone:
        user_info["phone"] = phone

    service = detect_service_choice(user_text)
    if service and not user_info.get("service"):
        user_info["service"] = service

    if user_info.get("service") == "aibot":
        package_name = detect_package(user_text)
        if package_name:
            user_info["package"] = package_name

    if not user_info.get("business_name") and is_probable_business_name(user_text):
        user_info["business_name"] = user_text.strip()

    user_infos[sender_id] = user_info


def get_ai_response(user_id: str, user_message: str) -> str:
    history = user_states.get(user_id, [])
    history.append({"role": "user", "content": user_message})

    try:
        client = get_client()
        response = client.messages.create(
            model=MAIN_MODEL,
            max_tokens=700,
            system=SYSTEM_PROMPT,
            messages=history
        )
        reply = response.content[0].text.strip()
    except Exception as e:
        print("Anthropic error:", str(e))
        reply = (
            "Уучлаарай, одоогоор техникийн саатал гарлаа. "
            "Та түр хүлээгээд дахин бичнэ үү, эсвэл манай менежертэй "
            "шууд холбогдоорой: +976 8869 8765"
        )

    reply = polish_mongolian(reply)

    history.append({"role": "assistant", "content": reply})
    if len(history) > 20:
        history = history[-20:]
    user_states[user_id] = history

    return reply


@app.route("/webhook", methods=["GET"])
def verify():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return challenge, 200
    return "Forbidden", 403


@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.json

    if data.get("object") != "page":
        return jsonify({"status": "ignored"}), 200

    for entry in data.get("entry", []):
        for event in entry.get("messaging", []):
            sender_id = event.get("sender", {}).get("id")
            if not sender_id:
                continue

            if "message" not in event:
                continue

            message = event["message"]
            user_info = user_infos.get(sender_id, {})
            service_type = user_info.get("service", "")

            if "attachments" in message:
                for attachment in message["attachments"]:
                    if attachment.get("type") == "image":
                        image_url = get_image_url(attachment)

                        if not user_info.get("name"):
                            profile = get_facebook_user_profile(sender_id)
                            if profile.get("name"):
                                user_info["name"] = profile["name"]
                                user_infos[sender_id] = user_info

                        if service_type == "photo":
                            caption = (
                                f"ЗУРАГ ЗАСАХ ЗАХИАЛГА\n\n"
                                f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                                f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                                f"Үйлчилгээ: Зураг засах\n"
                                f"Sender ID: {sender_id}"
                            )

                            if image_url:
                                send_telegram_photo(image_url, caption)

                            response_text = get_ai_response(sender_id, "[Хэрэглэгч зураг илгээлээ. Ямар засвар хийхийг хүсэж байгааг асуу. Жишээ нь: хуучин зураг сэргээх, хувцас солих, 2 зураг нэгтгэх, анимаци хийх гэх мэт.]")
                            send_message(sender_id, response_text)

                        else:
                            caption = (
                                f"ТӨЛБӨРИЙН БАТАЛГАА\n\n"
                                f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                                f"Бизнесийн нэр: {user_info.get('business_name', 'Тодорхойгүй')}\n"
                                f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                                f"Багц: {user_info.get('package', 'Тодорхойгүй')}\n"
                                f"Үйлчилгээ: {service_type or 'Тодорхойгүй'}\n"
                                f"Sender ID: {sender_id}"
                            )

                            if image_url:
                                send_telegram_photo(image_url, caption)

                            if service_type == "aibot":
                                send_message(
                                    sender_id,
                                    "Төлбөрийн баталгаа хүлээн авлаа. Бид 24 цагийн дотор холбогдож, тохиргоог эхлүүлнэ. Facebook хуудасны мэдээллийг манай админ дараа нь тантай холбогдож авна. Баярлалаа."
                                )
                            else:
                                send_message(
                                    sender_id,
                                    "Зургийг хүлээн авлаа. Баярлалаа! Та эхлээд ямар үйлчилгээ авахаа сонгоно уу:\n\n1. Зураг засах үйлчилгээ (нэг зураг 2,500₮)\n2. AI автомат хариулт суурилуулах үйлчилгээ\n\nДугаараа бичнэ үү."
                                )

            elif "text" in message:
                user_text = clean_text(message["text"])
                update_user_info(sender_id, user_text)
                user_info = user_infos.get(sender_id, {})
                service_type = user_info.get("service", "")

                if check_operator_request(user_text):
                    send_telegram_message(
                        f"ОПЕРАТОР ХҮСЭЛТ\n"
                        f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                        f"Бизнесийн нэр: {user_info.get('business_name', 'Тодорхойгүй')}\n"
                        f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                        f"Үйлчилгээ: {service_type or 'Тодорхойгүй'}\n"
                        f"Мессеж: {user_text}\n"
                        f"Sender ID: {sender_id}"
                    )

                    send_message(
                        sender_id,
                        "Манай менежертэй шууд холбогдох боломжтой.\n"
                        "Утас: +976 8869 8765\n"
                        "Хэрэв хүсвэл энд мөн мэдээллээ үлдээгээд захиалгаа үргэлжлүүлж болно."
                    )
                    continue

                if any(x in user_text.lower() for x in ["facebook", "fb page", "page link", "link", "huudas"]):
                    if service_type == "aibot":
                        send_message(
                            sender_id,
                            "Facebook хуудасны мэдээллийг манай админ дараа нь тантай шууд холбогдож авч тохируулна. Одоо утасны дугаараа явуулна уу."
                        )
                        continue

                if check_order_interest(user_text):
                    send_telegram_message(
                        f"ШИНЭ ЗАХИАЛГЫН СОНИРХОЛ\n"
                        f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                        f"Бизнесийн нэр: {user_info.get('business_name', 'Тодорхойгүй')}\n"
                        f"Үйлчилгээ: {service_type or 'Тодорхойгүй'}\n"
                        f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                        f"Мессеж: {user_text}\n"
                        f"Sender ID: {sender_id}"
                    )

                phone = extract_phone(user_text)
                if phone:
                    user_info["phone"] = phone
                    user_infos[sender_id] = user_info

                    send_payment_messages(
                        sender_id,
                        phone=user_info.get("phone", ""),
                        business_name=user_info.get("business_name", ""),
                        service_type=service_type
                    )
                    continue

                response = get_ai_response(sender_id, user_text)
                send_message(sender_id, response)

    return jsonify({"status": "ok"}), 200


@app.route("/")
def home():
    return "GenZ AI Studio Bot is running!"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
