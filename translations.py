def choose_language(lang: str = "en"):
    return lang

MESSAGES = {
    "Book not found": ("किताब नहीं मिली", "புத்தகம் கிடைக்கவில்லை"),
    "Return your overdue books first": ("पहले देर हो चुकी किताबें लौटाएँ", "முதலில் தாமதமான புத்தகங்களைத் திருப்பித் தரவும்"),
    "You already have this book": ("यह किताब आपके पास पहले से है", "இந்தப் புத்தகம் ஏற்கனவே உங்களிடம் உள்ளது"),
    "Borrowing limit reached": ("आप और किताबें नहीं ले सकते", "புத்தகம் எடுக்கும் வரம்பை அடைந்துவிட்டீர்கள்"),
    "No free copy. You can join the waitlist": ("कोई प्रति उपलब्ध नहीं है। आप प्रतीक्षा सूची में जुड़ सकते हैं", "பிரதி இல்லை. காத்திருப்புப் பட்டியலில் சேரலாம்"),
    "You are already on the waitlist": ("आप पहले से प्रतीक्षा सूची में हैं", "நீங்கள் ஏற்கனவே காத்திருப்புப் பட்டியலில் உள்ளீர்கள்"),
    "Wrong email or password": ("गलत ईमेल या पासवर्ड", "தவறான மின்னஞ்சல் அல்லது கடவுச்சொல்"),
    "Please log in again": ("कृपया फिर से लॉग इन करें", "மீண்டும் உள்நுழையவும்"),
    "Staff only": ("केवल कर्मचारियों के लिए", "பணியாளர்களுக்கு மட்டும்"),
    "Students only": ("केवल विद्यार्थियों के लिए", "மாணவர்களுக்கு மட்டும்"),
    "Email already registered": ("यह ईमेल पहले से पंजीकृत है", "இந்த மின்னஞ்சல் ஏற்கனவே பதிவாகியுள்ளது"),
}

def translate(message, lang):
    if lang in ("hi", "ta") and message in MESSAGES:
        return MESSAGES[message][0 if lang == "hi" else 1]
    return message