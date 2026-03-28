from flask import Flask, request, jsonify
import anthropic
import requests
import os
import re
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

SYSTEM_PROMPT = """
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
- Зөвхөн GenZ AI Studio-ийн AI автомат хариултын үйлчилгээний талаар мэдээлэл өг.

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

Хэрэглэгч захиалах сонирхолтой бол дараах дарааллаар асуу:
1. Ямар багц сонгосныг асуу
2. Бизнесийн нэрийг асуу
3. Facebook хуудасны линкийг асуу
4. Утасны дугаарыг асуу
5. Төлбөрийн мэдээлэл өгч, баримтын screenshot явуулахыг хүс

Төлбөрийн мэдээлэл:
- Банк: TDB
- Дансны дугаар: 590004000419013386
- Данс эзэмшигч: Удаанжаргал Пүрэвдорж
- Гүйлгээний утга: Утасны дугаар + Facebook нэр

Хэрэв хэрэглэгч оператор, менежер, хүнтэй ярих хүсэлт гаргавал:
- Шууд утасны дугаар өг
- Telegram руу мэдэгдэл явуул
"""

EDITOR_PROMPT = """
Чи Монгол хэлний мэргэжлийн редактор.
Доорх бичвэрийн утгыг өөрчлөхгүйгээр зөв бичих дүрэм, найруулга, цэг таслал, үгийн алдааг зас.
Markdown бүү хэрэглэ.
Зөвхөн эцсийн зассан хувилбарыг буцаа.
"""

OPERATOR_KEYWORDS = [
    "оператор", "админ", "менежер", "хүнтэй", "утсаар", "ярих", "холбогдох",
    "admin", "operator", "manager", "huntei", "huntei yarimaar", "holbogdoh",
    "holbogdoy", "holboe", "holbogdoe", "admintai", "huntei", "huntei holbogdoy"
]

ORDER_KEYWORDS = [
    "захиалъя", "захиалмаар", "авъя", "авмаар", "сонирхож байна",
    "болох уу", "хийлгэе", "авмаар байна", "суурилуулъя",
    "zahialya", "zahialmaar", "sonirhoj baina", "avyaa"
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


def normalize_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        return url
    if url.lower().startswith("www."):
        url = "https://" + url
    elif not url.lower().startswith(("http://", "https://")):
        # facebook.com/... эсвэл m.facebook.com/... гэх мэт
        if "." in url:
            url = "https://" + url
    return url


def looks_like_url(text: str) -> bool:
    return bool(re.search(r"(https?://|www\.|facebook\.com|fb\.com|m\.facebook\.com)", text, re.IGNORECASE))


def extract_facebook_link(text: str) -> Optional[str]:
    pattern = r"((?:https?://|www\.)[^\s]+|(?:m\.)?facebook\.com/[^\s]+|fb\.com/[^\s]+)"
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        return normalize_url(match.group(1))
    return None


def extract_phone(text: str) -> Optional[str]:
    match = re.search(r"\b(\d{8})\b", text)
    return match.group(1) if match else None


def detect_package(text: str) -> Optional[str]:
    text_lower = text.lower()

    if any(kw in text_lower for kw in ["дэмжлэг", "2-р", "хоёр", "2", "demjleg"]):
        return "Суурь + Дэмжлэг (200,000₮ + 80,000₮/сар)"

    if any(kw in text_lower for kw in ["суурь", "1-р", "нэг", "1", "suur"]):
        return "Суурь багц (200,000₮)"

    return None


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
            return {
                "name": full_name if full_name else "Тодорхойгүй"
            }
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


def send_payment_messages(recipient_id: str, phone: str = "", fb_name: str = "") -> None:
    """
    Copy хийхэд амар байлгахын тулд тусдаа message-үүдээр явуулна.
    Messenger дээр clipboard button байхгүй тул энэ нь хамгийн practical арга.
    """
    guliigee = f"{phone} {fb_name}".strip()
    if not guliigee:
        guliigee = "Утасны дугаар + Facebook нэр"

    messages = [
        "Төлбөрийн мэдээлэл бэлэн боллоо.",
        "Банк: TDB",
        "Дансны дугаар: 590004000419013386",
        "Данс эзэмшигч: Удаанжаргал Пүрэвдорж",
        f"Гүйлгээний утга: {guliigee}",
        "Эдгээрийг тус тусад нь удаан дарж copy хийгээд гүйлгээ хийж болно. Төлбөрийн баримтын screenshot-аа энд явуулаарай."
    ]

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

    # Messenger profile-оос нэр татна
    if not user_info.get("name"):
        profile = get_facebook_user_profile(sender_id)
        if profile.get("name"):
            user_info["name"] = profile["name"]

    phone = extract_phone(user_text)
    if phone:
        user_info["phone"] = phone

    package_name = detect_package(user_text)
    if package_name:
        user_info["package"] = package_name

    fb_link = extract_facebook_link(user_text)
    if fb_link:
        user_info["facebook"] = fb_link

    # Бизнесийн нэр гэж ойлгож болох богино текст
    if (
        not user_info.get("business_name")
        and len(user_text) <= 50
        and not phone
        and not fb_link
        and not check_operator_request(user_text)
        and not check_order_interest(user_text)
        and "http" not in user_text.lower()
        and "www." not in user_text.lower()
    ):
        user_info["business_name"] = user_text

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

            if "attachments" in message:
                for attachment in message["attachments"]:
                    if attachment.get("type") == "image":
                        image_url = get_image_url(attachment)

                        # profile дахин шалгаж нэр дутуу байвал татна
                        if not user_info.get("name"):
                            profile = get_facebook_user_profile(sender_id)
                            if profile.get("name"):
                                user_info["name"] = profile["name"]
                                user_infos[sender_id] = user_info

                        caption = (
                            f"ТӨЛБӨРИЙН БАТАЛГАА\n\n"
                            f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                            f"Бизнесийн нэр: {user_info.get('business_name', 'Тодорхойгүй')}\n"
                            f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                            f"Багц: {user_info.get('package', 'Тодорхойгүй')}\n"
                            f"Facebook хуудас: {user_info.get('facebook', 'Тодорхойгүй')}\n"
                            f"Sender ID: {sender_id}"
                        )

                        if image_url:
                            send_telegram_photo(image_url, caption)

                        send_message(
                            sender_id,
                            "Төлбөрийн баталгаа хүлээн авлаа. Бид 24 цагийн дотор холбогдож, тохиргоог эхлүүлнэ. Баярлалаа."
                        )

            elif "text" in message:
                user_text = clean_text(message["text"])
                update_user_info(sender_id, user_text)
                user_info = user_infos.get(sender_id, {})

                # Operator request
                if check_operator_request(user_text):
                    send_telegram_message(
                        f"ОПЕРАТОР ХҮСЭЛТ\n"
                        f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                        f"Бизнесийн нэр: {user_info.get('business_name', 'Тодорхойгүй')}\n"
                        f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                        f"Facebook хуудас: {user_info.get('facebook', 'Тодорхойгүй')}\n"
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

                # User sent a likely page link
                if looks_like_url(user_text):
                    fb_link = extract_facebook_link(user_text)
                    if fb_link:
                        user_info["facebook"] = fb_link
                        user_infos[sender_id] = user_info
                        send_message(
                            sender_id,
                            f"Баярлалаа. Facebook хуудасны холбоос хадгалагдлаа:\n{fb_link}\nОдоо утасны дугаараа явуулна уу."
                        )
                        continue

                # Order interest notification
                if check_order_interest(user_text):
                    send_telegram_message(
                        f"ШИНЭ ЗАХИАЛГЫН СОНИРХОЛ\n"
                        f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                        f"Бизнесийн нэр: {user_info.get('business_name', 'Тодорхойгүй')}\n"
                        f"Багц: {user_info.get('package', 'Сонгоогүй')}\n"
                        f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                        f"Facebook хуудас: {user_info.get('facebook', 'Тодорхойгүй')}\n"
                        f"Мессеж: {user_text}\n"
                        f"Sender ID: {sender_id}"
                    )

                # Phone received → payment info in separate messages
                phone = extract_phone(user_text)
                if phone:
                    user_info["phone"] = phone
                    user_infos[sender_id] = user_info

                    send_payment_messages(
                        sender_id,
                        phone=user_info.get("phone", ""),
                        fb_name=user_info.get("business_name", "") or user_info.get("name", "")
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
