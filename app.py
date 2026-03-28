from flask import Flask, request, jsonify
import anthropic
import requests
import os
import re

app = Flask(__name__)

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
PAGE_ACCESS_TOKEN = os.environ.get("PAGE_ACCESS_TOKEN")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

user_states = {}

SYSTEM_PROMPT = """Чи GenZ AI Studio-ийн AI туслагч. Монгол хэлээр найрсаг, товч хариул.

Чухал дүрмүүд:
- Зөвхөн GenZ AI Studio-ийн үйлчилгээний талаар мэдээлэл өг
- Хэрэглэгч өөр сэдвээр асуувал: "Уучлаарай, би зөвхөн AI бот автоматжуулалтын үйлчилгээний талаар мэдээлэл өгч чадна. Өөр асуулт байвал манай менежертэй холбогдоорой: +976 8869 8765" гэж хэл
- Markdown бүү ашигла — **, ##, --- бүү хэрэглэ
- Товч, энгийн текстээр хариул — 3-5 өгүүлбэр хангалттай
- Emoji зөвхөн 1-2 л хэрэглэ
- Хэрэглэгч латин үсгээр монгол бичвэл ойлгож монголоор хариул

Бидний үйлчилгээ:
- Facebook Messenger-т AI автомат хариулт суурилуулж өгнө
- 24/7 тасралтгүй ажиллана
- Токен хязгааргүй
- Notion холболт боломжтой
- 1 өдөрт бүгдийг дуусгана

Багцууд:
1. Суурь багц: 200,000₮ нэг удаа
- Messenger AI холболт
- Бүтээгдэхүүн мэдээллийн тохиргоо
- 24/7 автомат хариулт
- Тест, баталгаажуулалт

2. Суурь + Дэмжлэг: 200,000₮ + 80,000₮/сар
- Суурь багцын бүх зүйл
- Барaa үнэ шинэчлэлт
- Notion холболт
- Асуудал гарвал 24 цагт засна
- Сар бүр цуцлах боломжтой

Давуу талууд:
- Токен хязгааргүй — өрсөлдөгчид 199,000₮/сар, бидэнд 80,000₮/сар
- Notion холболт — клиент өөрөө барааны жагсаалтаа засна
- Тусгай тохируулга — таны бизнесийн онцлогт яг тохируулна
- Telegram бот нэмэх боломжтой

Хэрэглэгч захиалахыг хүсвэл:
1. Ямар багц сонгосныг асуу
2. Бизнесийн нэр, Facebook хуудасны линк асуу
3. Утасны дугаар асуу
4. Төлбөрийн мэдээлэл өгч screenshot явуулахыг хүс

Төлбөрийн мэдээлэл:
- Банк: TDB
- Дансны дугаар: 590004000419013386
- Данс эзэмшигч: Удаанжаргал Пүрэвдорж
- Гүйлгээний утга: Утасны дугаар + Facebook нэр

Төлбөрийн screenshot явуулсны дараа 24 цагт холбогдоно гэж хэл."""

OPERATOR_KEYWORDS = ["оператор", "хүнтэй", "админ", "менежер", "холбогдмоор", "утсаар", "хүн", "ярих"]

def send_message(recipient_id, message_text):
    url = "https://graph.facebook.com/v18.0/me/messages"
    params = {"access_token": PAGE_ACCESS_TOKEN}
    data = {
        "recipient": {"id": recipient_id},
        "message": {"text": message_text}
    }
    requests.post(url, params=params, json=data)

def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
    requests.post(url, json=data)

def send_telegram_photo(photo_url, caption):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    data = {"chat_id": TELEGRAM_CHAT_ID, "photo": photo_url, "caption": caption}
    requests.post(url, json=data)

def get_image_url(attachment):
    try:
        return attachment["payload"]["url"]
    except:
        return None

def check_operator_request(text):
    return any(kw in text.lower() for kw in OPERATOR_KEYWORDS)

def get_ai_response(user_id, user_message):
    history = user_states.get(user_id, [])
    history.append({"role": "user", "content": user_message})
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1000,
        system=SYSTEM_PROMPT,
        messages=history
    )
    reply = response.content[0].text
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
    if data.get("object") == "page":
        for entry in data.get("entry", []):
            for event in entry.get("messaging", []):
                sender_id = event["sender"]["id"]
                if "message" in event:
                    message = event["message"]
                    if "attachments" in message:
                        for attachment in message["attachments"]:
                            if attachment["type"] == "image":
                                image_url = get_image_url(attachment)
                                user_info = user_states.get(f"info_{sender_id}", {})
                                caption = (
                                    f"ТӨЛБӨРИЙН БАТАЛГАА\n\n"
                                    f"Нэр: {user_info.get('name', 'Тодорхойгүй')}\n"
                                    f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                                    f"Багц: {user_info.get('package', 'Тодорхойгүй')}\n"
                                    f"Facebook: {user_info.get('facebook', 'Тодорхойгүй')}\n"
                                    f"Sender ID: {sender_id}"
                                )
                                if image_url:
                                    send_telegram_photo(image_url, caption)
                                send_message(sender_id,
                                    "Төлбөрийн баталгаа хүлээн авлаа!\n"
                                    "Бид 24 цагт багтаан таны системийг тохируулж холбогдох болно. Баярлалаа!")
                    elif "text" in message:
                        user_text = message["text"]
                        user_info = user_states.get(f"info_{sender_id}", {})
                        phone = re.findall(r'\d{8}', user_text)
                        if phone:
                            user_info["phone"] = phone[0]
                        if any(kw in user_text.lower() for kw in ["дэмжлэг", "хоёр", "2-р"]):
                            user_info["package"] = "Суурь + Дэмжлэг (200,000₮ + 80,000₮/сар)"
                        elif any(kw in user_text.lower() for kw in ["суурь", "нэг", "1-р"]):
                            user_info["package"] = "Суурь багц (200,000₮)"
                        user_states[f"info_{sender_id}"] = user_info
                        if check_operator_request(user_text.lower()):
                            send_telegram_message(
                                f"ОПЕРАТОР ХҮСЭЛТ\n"
                                f"Хэрэглэгч менежертэй холбогдохыг хүсч байна!\n"
                                f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                                f"Мессеж: {user_text}\n"
                                f"Sender ID: {sender_id}")
                            send_message(sender_id,
                                "Манай менежертэй холбогдохыг хүсвэл:\n"
                                "Утас: +976 8869 8765\n"
                                "Бид удахгүй холбогдох болно!")
                        else:
                            if any(kw in user_text.lower() for kw in ["захиалъя", "авъя", "болох уу", "сонирхож"]):
                                send_telegram_message(
                                    f"ШИНЭ ЗАХИАЛГЫН СОНИРХОЛ\n"
                                    f"Багц: {user_info.get('package', 'Сонгоогүй')}\n"
                                    f"Утас: {user_info.get('phone', 'Тодорхойгүй')}\n"
                                    f"Sender ID: {sender_id}")
                            response = get_ai_response(sender_id, user_text)
                            send_message(sender_id, response)
    return jsonify({"status": "ok"}), 200

@app.route("/")
def home():
    return "GenZ AI Studio Bot is running!"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
