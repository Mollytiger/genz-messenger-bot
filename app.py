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

# Anthropic 4.6 загвар
MAIN_MODEL = "claude-sonnet-4-6"
EDITOR_MODEL = "claude-sonnet-4-6"

# Хэрэглэгчийн ярианы түүх
user_states: Dict[str, List[Dict[str, str]]] = {}
# Захиалгын мэдээлэл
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
- Хамгийн ихдээ 1-2 emoji хэрэглэж болно.
- Хэрэв асуулт ойлгомжгүй бол таамаглаж буруу хариулахгүй.
- Ийм үед: "Уучлаарай, таны асуултыг сайн ойлгосонгүй. Илүү тодорхой бичиж өгнө үү?" гэж хариул.
- Зөвхөн GenZ AI Studio-ийн AI автомат хариултын үйлчилгээний талаар мэдээлэл өг.
- Хэрэв хэрэглэгч өөр сэдвээр асуувал:
  "Уучлаарай, би зөвхөн GenZ AI Studio-ийн AI автомат хариултын үйлчилгээний талаар мэдээлэл өгч чадна. Дэлгэрэнгүй мэдээлэл авах бол манай менежертэй холбогдоорой: +976 8869 8765" гэж хариул.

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

Давуу талууд:
- Токен хязгааргүй
- Notion холболттой
- Тусгай тохируулга хийх боломжтой
- Telegram бот нэмж холбох боломжтой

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
- Түүнд шууд утасны дугаар өг.
- Мөн Telegram руу мэдэгдэл явуул.

Төлбөрийн screenshot явуулсны дараа:
"Төлбөрийн баталгаа хүлээн авлаа. Бид 24 цагийн дотор холбогдож, тохиргоог эхлүүлнэ. Баярлалаа." гэж хэл.
"""

EDITOR_PROMPT = """
Чи Монгол хэлний мэргэжлийн редактор.

Даалгавар:
- Доорх бичвэрийн утгыг өөрчлөхгүйгээр зөв бичих дүрэм, найруулга, цэг таслал, үгийн алдааг зас.
- Бичвэрийг хэт сунгахгүй.
- Энгийн, цэвэр, бизнесийн өнгө аяс хадгал.
- Markdown бүү хэрэглэ.
- Зөвхөн эцсийн зассан хувилбарыг буцаа.
"""

OPERATOR_KEYWORDS = [
    "оператор", "хүнтэй", "админ", "менежер", "холбогдмоор",
    "утсаар", "ярих", "шууд ярих", "холбогдох"
]

ORDER_KEYWORDS = [
    "захиалъя", "захиалмаар", "авъя", "авмаар", "сонирхож байна",
    "болох уу", "хийлгэе", "авмаар байна", "суурилуулъя"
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
    """
    AI-аар гарсан хариуг нэг удаа редакцалж цэвэрлэнэ.
    """
    try:
        client = get_client()
        response = client.messages.create(
            model=EDITOR_MODEL,
            max_tokens=500,
            system=EDITOR_PROMPT,
            messages=[{"role": "user", "content": text}]
        )
        edited = response.content[0].text.strip()
        return clean_text(edited) if edited else clean_text(text)
    except Exception as e:
        print("polish_mongolian error:", str(e))
        return clean_text(text)


def extract_phone(text: str) -> Optional[str]:
    match = re.search(r"\b(\d{8})\b", text)
    return match.group(1) if match else None


def extract_facebook_link(text: str) -> Optional[str]:
    match = re.search(r"(https?://[^\s]+)", text)
    return match.group(1) if match else None


def detect_package(text: str) -> Optional[str]:
    text_lower = text.lower()

    if any(kw in text_lower for kw in ["дэмжлэг", "2-р", "хоёр", "2"]):
        return "Суурь + Дэмжлэг (200,000₮ + 80,000₮/сар)"

    if any(kw in text_lower for kw in ["суурь", "1-р", "нэг", "1"]):
        return "Суурь багц (200,000₮)"

    return None


def update_user_info(sender_id: str, user_text: str) -> None:
    user_info = user_infos.get(sender_id, {})

    phone = extract_phone(user_text)
    if phone:
        user_info["phone"] = phone

    package_name = detect_package(user_text)
    if package_name:
        user_info["package"] = package_name

    fb_link = extract_facebook_link(user_text)
    if fb_link:
        user_info["facebook"] = fb_link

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
                        caption = (
                            f"ТӨЛБӨРИЙН БАТАЛГАА\n\n"
                            f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                            f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                            f"Багц: {user_info.get('package', 'Тодорхойгүй')}\n"
                            f"Facebook хуудас: {user_info.get('facebook', 'Тодорхойгүй')}\n"
                            f"Sender ID: {sender_id}"
                        )

                        if image_url:
                            send_telegram_photo(image_url, caption)

                        send_message(
                            sender_id,
                            "Төлбөрийн баталгаа хүлээн авлаа. "
                            "Бид 24 цагийн дотор холбогдож, тохиргоог эхлүүлнэ. Баярлалаа."
                        )

            elif "text" in message:
                user_text = clean_text(message["text"])
                update_user_info(sender_id, user_text)
                user_info = user_infos.get(sender_id, {})

                if check_operator_request(user_text):
                    send_telegram_message(
                        f"ОПЕРАТОР ХҮСЭЛТ\n"
                        f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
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

                if check_order_interest(user_text):
                    send_telegram_message(
                        f"ШИНЭ ЗАХИАЛГЫН СОНИРХОЛ\n"
                        f"Багц: {user_info.get('package', 'Сонгоогүй')}\n"
                        f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                        f"Facebook хуудас: {user_info.get('facebook', 'Тодорхойгүй')}\n"
                        f"Мессеж: {user_text}\n"
                        f"Sender ID: {sender_id}"
                    )

                response = get_ai_response(sender_id, user_text)
                send_message(sender_id, response)

    return jsonify({"status": "ok"}), 200


@app.route("/")
def home():
    return "GenZ AI Studio Bot is running!"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
