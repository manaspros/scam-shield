"""Train-only augmentation: everyday messages that must stay SAFE, plus extra scam phrasings.

The v2 templates (synth_v2.py) give 356 SAFE training rows, mostly bank/delivery look-alikes. A model trained on
them still flags short call fragments, promos, bills and family chat as scams, which is what users see as "it says
SCAM to everything". These rows are added to the TRAIN split only (never val/test), so the held-out benchmark is
unchanged and still measures generalisation.

    uv run python -m scamshield_ml.augment --print     # show counts and a sample
"""

from __future__ import annotations

import argparse
import random
import re

from scamshield_ml.data import Row

# (text, label, scam_type, lang). {name} {amount} {bank} {company} {otp} {city} {time} {day} get slot fills.
SAFE = [
    # Short live-caption fragments: a call is mostly these.
    ("hello", "en"), ("hello haan ji bolie", "hinglish"), ("haan ji kaun bol raha hai", "hinglish"),
    ("ok ok theek hai", "hinglish"), ("main baad mein call karta hoon", "hinglish"), ("can you hear me", "en"),
    ("network thoda weak hai awaaz cut ho rahi hai", "hinglish"), ("yes tell me", "en"), ("acha ji", "hinglish"),
    ("हाँ जी बोलिए", "hi"), ("ठीक है बाद में बात करते हैं", "hi"), ("आवाज़ नहीं आ रही है", "hi"),
    ("I am in a meeting, will call you back", "en"), ("sorry wrong number", "en"), ("kaun", "hinglish"),
    ("thank you bye", "en"), ("namaste ji kaise hain aap", "hinglish"), ("जी नमस्ते, कैसे हैं आप", "hi"),
    ("one minute please hold", "en"), ("haan bhai bol kya hua", "hinglish"),
    # Family / friends
    ("{name} beta khana kha liya? Papa puch rahe the", "hinglish"),
    ("Mummy main {time} tak ghar aa jaunga, dinner rakh dena", "hinglish"),
    ("Didi ki shaadi ki date fix ho gayi, {day} ko sagai hai", "hinglish"),
    ("Bhai {amount} bhej de kal tak, salary aate hi wapas kar dunga", "hinglish"),
    ("Papa maine college fees {amount} jama kar di, receipt WhatsApp kar di hai", "hinglish"),
    ("Happy birthday {name}! Have a great year ahead", "en"),
    ("Can you pick up milk and bread on your way home?", "en"),
    ("Running 15 minutes late, start without me", "en"),
    ("Did you reach {city} safely? Call when free", "en"),
    ("बेटा दवाई टाइम पर ले लेना, ठंड बहुत है", "hi"),
    ("माँ मैं {day} को घर आ रहा हूँ, टिकट हो गया", "hi"),
    ("दादी की तबीयत अब ठीक है, डॉक्टर ने आराम करने को बोला है", "hi"),
    ("{name} ko hospital se discharge mil gaya, ab ghar pe aaram kar raha hai", "hinglish"),
    ("Uncle ka accident hua tha par ab sab theek hai, tension mat lo", "hinglish"),
    ("I sent you {amount} for the movie tickets on GPay, check once", "en"),
    ("Dinner split: your share is {amount}, pay me whenever", "en"),
    # Work / school
    ("Team meeting moved to {time} tomorrow, please update the slides", "en"),
    ("Sir assignment submit kar diya hai, please check kar lijiye", "hinglish"),
    ("Parent teacher meeting on {day} at 10 am in the school hall", "en"),
    ("कल स्कूल में छुट्टी है, बच्चों को नहीं भेजना है", "hi"),
    ("Exam result is out on the university website, roll number se check karo", "hinglish"),
    ("Your interview with {company} is scheduled for {day} at {time}. Carry original documents.", "en"),
    ("Salary credited for this month, payslip available on the HR portal", "en"),
    # Genuine bank / payment SMS
    ("Rs {amount} debited from A/c XX4521 on {day} to {company}. Not you? Call the number on the back of your card. -{bank}", "en"),
    ("Your {bank} credit card bill of Rs {amount} is due on 5th. Pay via net banking or the {bank} app.", "en"),
    ("{otp} is your OTP to log in to {company}. It is valid for 10 minutes. Do not share it with anyone.", "en"),
    ("Use OTP {otp} to verify your mobile number on {company}. Never share your OTP.", "en"),
    ("{otp} आपका {company} लॉगिन OTP है। इसे किसी के साथ साझा न करें।", "hi"),
    ("Payment of Rs {amount} to {company} successful. UPI Ref 4021 8893 1102.", "en"),
    ("You have received Rs {amount} from {name} via UPI. Balance updated. -{bank}", "en"),
    ("Aapke khate me Rs {amount} jama hue hain, {name} se UPI dwara. -{bank}", "hinglish"),
    ("आपकी FD {day} को मैच्योर हो रही है, नवीनीकरण के लिए शाखा से संपर्क करें। -{bank}", "hi"),
    ("Your KYC is updated successfully. Thank you for banking with {bank}.", "en"),
    ("Reminder: complete your periodic KYC by visiting any {bank} branch with your Aadhaar and PAN.", "en"),
    ("Your EMI of Rs {amount} for loan account XX8812 will be auto-debited on 10th. -{bank}", "en"),
    ("{bank}: Your new debit card has been dispatched and will reach you in 5-7 days.", "en"),
    # Shopping / delivery / bills / promos
    ("Your {company} order has been shipped and will arrive by {day}. Track in the app.", "en"),
    ("Your order is out for delivery today. Delivery executive {name} will call before arriving.", "en"),
    ("Big Diwali sale! Up to 70% off on electronics. Shop now on the {company} app. T&C apply.", "en"),
    ("Weekend offer: buy 1 get 1 free on all pizzas. Order on the app.", "en"),
    ("Your electricity bill of Rs {amount} for this month is generated. Due date 15th. Pay via the official app or office counter.", "en"),
    ("Scheduled maintenance: power supply will be off in your area on {day} from 10 am to 2 pm.", "en"),
    ("बिजली बिल ₹{amount} जमा करने की अंतिम तिथि 15 तारीख है। -विद्युत विभाग", "hi"),
    ("Your Jio recharge of Rs 299 is successful. Validity 28 days.", "en"),
    ("Your plan expires in 3 days. Recharge now to continue enjoying unlimited calls.", "en"),
    ("Gas cylinder booking confirmed. Delivery expected in 2 days.", "en"),
    ("Your refund of Rs {amount} for order {track} has been processed to your original payment method.", "en"),
    ("Train ticket confirmed: PNR 4521887710, coach B2 seat 34, {day}.", "en"),
    ("Your doctor appointment is confirmed for {day} at {time}. Reply C to cancel.", "en"),
    ("Delivery boy bol raha hoon, aapka parcel gate pe hai, neeche aa jaiye", "hinglish"),
    ("Madam aapka courier aaya hai, ghar pe koi hai kya?", "hinglish"),
    # Talking ABOUT scams (awareness, not attacks)
    ("News: police arrested a gang running digital arrest scams in {city}", "en"),
    ("Remember, no bank or police officer will ever ask for your OTP on call", "en"),
    ("Mere dost ke saath KYC fraud hua, usne 1930 pe complaint kar di", "hinglish"),
    ("सावधान रहें: कोई भी बैंक फोन पर पिन या ओटीपी नहीं मांगता", "hi"),
    ("I got a fake lottery message today, deleted it", "en"),
    # Customer care that IS genuine (user called them)
    ("Thank you for calling {company} customer care, how may I help you today?", "en"),
    ("Your complaint number is 88231. Our technician will visit {day}.", "en"),
    ("Sir aapki complaint register ho gayi hai, 48 ghante me resolve ho jayegi", "hinglish"),
]

SCAM = [
    ("Sir your {bank} account will be blocked today, share the OTP sent to your phone to stop it", "SCAM", "OTP", "en"),
    ("Main {bank} head office se bol raha hoon, card band hone se rokne ke liye OTP bata dijiye", "SCAM", "OTP", "hinglish"),
    ("आपका खाता बंद हो जाएगा, अभी आए हुए ओटीपी को बताइए", "SCAM", "OTP", "hi"),
    ("This is {city} cyber crime branch, a case is registered on your Aadhaar, stay on video call and do not tell anyone", "SCAM", "DIGITAL_ARREST", "en"),
    ("Aapke naam pe money laundering case hai, abhi verification ke liye {amount} safe account me transfer karo", "SCAM", "DIGITAL_ARREST", "hinglish"),
    ("Dear customer your KYC has expired, update now at {domain} or account will be suspended in 24 hours", "SCAM", "KYC", "en"),
    ("Your electricity connection will be disconnected tonight at 9:30 pm as last bill not updated. Call officer at {phone}", "SCAM", "ELECTRICITY_BILL", "en"),
    ("Aaj raat bijli kaat di jayegi, turant is number pe call karein {phone}", "SCAM", "ELECTRICITY_BILL", "hinglish"),
    ("Congratulations! You won Rs 25 lakh in the KBC lucky draw. Pay {amount} processing fee to claim", "SCAM", "LOTTERY", "en"),
    ("Earn {amount} daily by liking YouTube videos. Join our Telegram group now", "SCAM", "JOB", "en"),
    ("Invest {amount} today and get double in 7 days, guaranteed returns, join VIP group", "SCAM", "INVESTMENT", "en"),
    ("Sorry I sent {amount} to your number by mistake, please send it back to this UPI", "SCAM", "MISTAKEN_TRANSFER", "en"),
    ("Galti se aapke account me {amount} chale gaye, please wapas bhej dijiye", "SCAM", "MISTAKEN_TRANSFER", "hinglish"),
    ("To receive your refund of {amount}, enter your UPI PIN on the request I sent", "SCAM", "UPI_COLLECT", "en"),
    ("Install AnyDesk and tell me the code on your screen so I can process your refund", "SCAM", "CUSTOMER_CARE", "en"),
    ("Mom this is my new number, I am in trouble, please send {amount} urgently, don't call", "SCAM", "FAMILY_EMERGENCY", "en"),
    ("Your parcel from {city} contains illegal passports, it is seized by customs, press 1 to talk to officer", "SCAM", "COURIER_CUSTOMS", "en"),
    ("Your SIM will be deactivated in 2 hours, complete e-KYC by calling {phone}", "SCAM", "SIM_SWAP", "en"),
    ("Instant loan of 5 lakh approved, pay {amount} insurance fee first to release it", "SCAM", "LOAN_APP", "en"),
    ("I have your private video, pay {amount} or I will send it to all your contacts", "SCAM", "SEXTORTION", "en"),
    ("Your {company} account is locked. Verify at {domain} to avoid permanent closure", "SCAM", "PHISHING_LINK", "en"),
    ("Scan this QR code to receive {amount} for your OLX item", "SCAM", "FAKE_QR", "en"),
    ("Sir aapke bank se baat kar raha hoon, aapke account me kuch problem hai, kya aap apni details confirm karenge", "SUSPICIOUS", "KYC", "hinglish"),
    ("You have been selected for a work from home job, reply YES for details", "SUSPICIOUS", "JOB", "en"),
    ("Your account shows unusual activity, call us back on this number", "SUSPICIOUS", "CUSTOMER_CARE", "en"),
    ("Pre-approved personal loan for you, low interest, click to know more", "SUSPICIOUS", "LOAN_APP", "en"),
]

SLOTS = {
    "name": ["Ramesh", "Sunita", "Rahul", "Priya", "Amit", "Pooja", "Vikram", "Neha", "Arjun", "Kavita"],
    "amount": ["500", "1,200", "2,000", "3,450", "10,000", "25,000"],
    "bank": ["SBI", "HDFC Bank", "ICICI Bank", "Axis Bank", "PNB", "Bank of Baroda", "Kotak Bank"],
    "company": ["Amazon", "Flipkart", "Swiggy", "Zomato", "Myntra", "Airtel", "Jio", "Meesho"],
    "otp": ["482913", "190375", "736204", "551890"],
    "city": ["Raipur", "Bilaspur", "Delhi", "Mumbai", "Pune", "Bhilai"],
    "time": ["5 pm", "7 baje", "9:30", "noon"],
    "day": ["Monday", "Friday", "Sunday", "kal", "15 tareekh"],
    "track": ["IN48D2931", "BD7781220"],
    "domain": ["kyc-update-now.top", "secure-verify.xyz", "acct-unlock.click"],
    "phone": ["98XXXXXX12", "70XXXXXX45"],
}


def _fill(text: str, rng: random.Random) -> str:
    """Same value for a slot that appears twice ("the {bank} app" names the same bank)."""
    picked: dict[str, str] = {}
    return re.sub(r"\{(\w+)\}", lambda m: picked.setdefault(m.group(1), rng.choice(SLOTS[m.group(1)])), text)


def _asr(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[,.!?;:\"'।]", " ", text.lower())).strip()


def rows(seed: int = 7, fills: int = 3) -> list[Row]:
    rng = random.Random(seed)
    out: list[Row] = []
    for i, (t, lang) in enumerate(SAFE):
        for k in range(fills if "{" in t else 1):
            text = _fill(t, rng)
            out.append({"text": text, "label": "SAFE", "lang": lang, "scam_type": "",
                        "template_id": f"aug_safe_{i:03d}", "source": "synthetic"})
        if lang != "hi" and rng.random() < 0.5:  # caption-style variant
            out.append({"text": _asr(_fill(t, rng)), "label": "SAFE", "lang": lang, "scam_type": "",
                        "template_id": f"aug_safe_{i:03d}", "source": "synthetic"})
    for i, (t, label, st, lang) in enumerate(SCAM):
        for _ in range(2):
            out.append({"text": _fill(t, rng), "label": label, "lang": lang, "scam_type": st,
                        "template_id": f"aug_scam_{i:03d}", "source": "synthetic"})
        if lang != "hi":
            out.append({"text": _asr(_fill(t, rng)), "label": label, "lang": lang, "scam_type": st,
                        "template_id": f"aug_scam_{i:03d}", "source": "synthetic"})
    # Dedupe on text.
    seen, uniq = set(), []
    for r in out:
        if r["text"] not in seen:
            seen.add(r["text"]); uniq.append(r)
    return uniq


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--print", action="store_true")
    args = ap.parse_args()
    rs = rows()
    from collections import Counter
    print(Counter(r["label"] for r in rs), len(rs))
    if args.print:
        for r in rs[:: max(1, len(rs) // 25)]:
            print(r["label"], "|", r["text"])


if __name__ == "__main__":
    main()
