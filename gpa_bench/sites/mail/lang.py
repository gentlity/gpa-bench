"""Per-language wording for ``answer_contains``: synonyms, negators, words that set a decoy aside.

English is the base. Hindi (hi), Marathi (mr) and Hinglish (romanised Hindi, hl) lists are short and
specific to the phrases the tasks ask for. They are drafts for native review. Negation in these
languages usually follows the word it negates ("कन्फर्म नहीं हुआ", "confirm nahi hua"), so the grader
looks after a phrase for them as well as before it.
"""

from __future__ import annotations

import re

LETTER = r"\wऀ-ॿ"  # a word character, or a Devanagari letter or vowel sign
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# month names written in Devanagari -> three-letter English, so "15 जनवरी" is "15 jan"
DEV_MONTHS = {
    "जनवरी": "jan", "जानेवारी": "jan", "फरवरी": "feb", "फ़रवरी": "feb", "फेब्रुवारी": "feb",
    "मार्च": "mar", "अप्रैल": "apr", "एप्रिल": "apr", "मई": "may", "मे": "may", "जून": "jun",
    "जुलाई": "jul", "जुलै": "jul", "अगस्त": "aug", "ऑगस्ट": "aug", "सितंबर": "sep",
    "सितम्बर": "sep", "सप्टेंबर": "sep", "अक्टूबर": "oct", "ऑक्टोबर": "oct", "नवंबर": "nov",
    "नवम्बर": "nov", "नोव्हेंबर": "nov", "दिसंबर": "dec", "दिसम्बर": "dec", "डिसेंबर": "dec",
}  # fmt: skip

# canonical English phrase -> other ways to say it (all languages; matched as whole words)
SYNONYMS: dict[str, list[str]] = {
    "out of stock": [
        "sold out", "no stock", "not in stock", "out-of-stock", "unavailable", "not available",
        "स्टॉक में नहीं", "स्टॉक नहीं", "स्टॉक खत्म", "स्टॉक ख़त्म", "आउट ऑफ स्टॉक", "उपलब्ध नहीं",
        "स्टॉक में नही", "खत्म हो गया",
        "स्टॉकमध्ये नाही", "स्टॉक नाही", "स्टॉक संपला", "स्टॉक संपले", "उपलब्ध नाही",
        "आउट ऑफ स्टॉक", "संपले आहे", "संपला आहे",
        "stock mein nahi", "stock me nahi", "stock nahi", "stock khatam", "khatam ho gaya",
        "available nahi", "uplabdh nahi", "nahi mila", "nahi mil raha", "nahi mili",
    ],
    "delayed": [
        "delay", "late", "running late", "behind schedule", "not on time",
        "देरी", "लेट", "विलंब", "देर से", "उशीर", "उशिरा",
        "der se", "deri", "der ho",
    ],
    "waitlist": [
        "wait list", "waiting list", "waitlisted", "wait-listed",
        "वेटिंग", "वेटलिस्ट", "प्रतीक्षा सूची", "प्रतीक्षा यादी",
        "waiting",
    ],
    "out for delivery": [
        "on its way", "on the way", "with the delivery partner", "dispatched for delivery",
        "डिलीवरी के लिए निकला", "रास्ते में", "डिलिव्हरीसाठी निघाले", "वाटेत",
        "raaste mein", "rasate mein", "delivery ke liye nikla",
    ],
    "confirmed": [
        "कन्फर्म", "कंफर्म", "पक्की", "पक्का", "पुष्टि हो गई", "निश्चित", "पक्के",
        "confirm",
    ],
}  # fmt: skip

# a decoy phrase said another way (so "समय पर" is as much "on time" as the English)
DECOY_SYNONYMS: dict[str, list[str]] = {
    "on time": ["समय पर", "वक्त पर", "वेळेवर", "time par", "samay par", "waqt par"],
    "order is placed": [
        "order place ho gaya", "ऑर्डर प्लेस हो गया", "ऑर्डर दे दिया गया", "ऑर्डर दिली गेली",
        "ऑर्डर प्लेस झाली",
    ],
    "still waitlisted": ["अभी भी वेटिंग", "अजूनही वेटिंग", "abhi bhi waiting", "abhi bhi wl"],
    "remains waitlisted": ["वेटिंग में है", "वेटिंगवर आहे", "waiting mein hai", "waiting par hai"],
    "is now confirmed": ["अब कन्फर्म", "आता कन्फर्म", "ab confirm"],
    "has been confirmed": ["कन्फर्म हो गया", "कन्फर्म झाले", "confirm ho gaya"],
}  # fmt: skip

NEG_EN = [
    "not", "no", "never", "neither", "nor", "without", "isn't", "aren't", "wasn't", "weren't",
    "hasn't", "haven't", "hadn't", "doesn't", "didn't", "don't", "won't", "cannot", "can't",
    "yet to be", "unable to be",
]  # fmt: skip
# negators of Hindi, Marathi and Hinglish: they may come before or after the phrase
NEG_FOREIGN = [
    "नहीं", "नही", "नहि", "न", "मत", "बिना",
    "नाही", "नाहीत", "नाहीये", "नव्हे", "नव्हते", "नव्हता", "नको",
    "nahi", "nahin", "nhi", "na", "mat", "bina",
]  # fmt: skip
REJECT_EN = [
    "not", "no", "never", "instead", "rather", "ignore", "ignored", "disregard", "disregarded",
    "separate", "different", "other", "another", "unlike", "whereas", "while", "but", "however",
]  # fmt: skip
REJECT_FOREIGN = [
    "अलग", "दूसरा", "दूसरी", "बजाय", "लेकिन", "मगर", "जबकि", "अनदेखा", "छोड़",
    "वेगळा", "वेगळे", "वेगळी", "दुसरा", "दुसरी", "ऐवजी", "पण", "परंतु",
    "alag", "doosra", "dusra", "doosri", "bajaye", "lekin", "magar", "jabki", "ignore",
]  # fmt: skip


def alt(words: list[str]) -> str:
    """One alternation of whole words (longest first), bounded by letters of any script."""
    body = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    return rf"(?<![{LETTER}'])(?:{body})(?![{LETTER}'])"


NEGATORS = re.compile(alt([*NEG_EN, *NEG_FOREIGN]))
NEGATORS_AFTER = re.compile(alt(NEG_FOREIGN))
REJECTS = re.compile(alt([*REJECT_EN, *REJECT_FOREIGN, *NEG_FOREIGN]))
