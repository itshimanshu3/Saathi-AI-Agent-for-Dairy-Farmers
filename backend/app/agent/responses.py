"""Reply templates in English and Hindi (Devanagari).

Every farmer picks one reply language: ``en`` (English, the default) or ``hi`` (Hindi).
Each template is a pair ``(english, hindi)``. Numbers in replies always come from code;
templates only phrase them.
"""

from __future__ import annotations

LANGS = ("en", "hi")
DEFAULT_LANG = "en"


def norm(lang: str | None) -> str:
    """Any stored/legacy value that is not Hindi (e.g. the old 'hinglish') means English."""
    return "hi" if lang == "hi" else DEFAULT_LANG


T: dict[str, tuple[str, str]] = {
    "greeting": ("Hello {name}! I am Saathi, your dairy helper. Tell me the milk, describe a sick animal, or ask about vaccines, heat or weather.",
                 "नमस्ते {name} जी! मैं साथी हूँ, आपका डेयरी सहायक। दूध लिखवाइए, पशु की तकलीफ बताइए, या टीका/गर्मी/मौसम पूछिए।"),
    "help": (("I can help with:\n• Record milk — 'Gauri gave 6 litres this morning'\n• Health advice — 'Gauri is not eating'\n"
             "• Heat / AI / calving dates — 'When is Lakshmi's next heat?'\n• Vaccines — 'Which vaccines are due?'\n• Feed — 'How much feed for Gauri?'\n"
             "• Earnings — 'This month's earnings'\n• Weather, government schemes\nI do not suggest medicines or doses — for that, call a vet or 1962."),
             ("मैं यह कर सकता हूँ:\n• दूध लिखना — 'गौरी ने आज सुबह 6 लीटर दिया'\n• बीमारी में सलाह — 'गौरी चारा नहीं खा रही'\n"
             "• गर्मी/AI/ब्याने की तारीख — 'लक्ष्मी की अगली गर्मी कब?'\n• टीके — 'कौन से टीके बाकी हैं?'\n• आहार — 'गौरी को कितना चारा दें?'\n"
             "• कमाई — 'इस महीने की कमाई'\n• मौसम, सरकारी योजना\nदवा/खुराक मैं नहीं बताता — उसके लिए डॉक्टर या 1962।")),
    "unknown": ("Sorry, I did not understand. Try: 'Gauri gave 6 litres this morning' or 'Gauri has a fever'. Type 'help' to see everything I can do.",
                "माफ़ कीजिए, मैं समझ नहीं पाया। ऐसे लिखिए: 'गौरी ने सुबह 6 लीटर दिया' या 'गौरी को बुखार है'। 'मदद' लिखें तो सब विकल्प दिखाऊँगा।"),
    "which_animal": ("Which animal? Your animals: {names}", "कौन सा पशु? आपके पशु: {names}"),
    "save_q": ("Shall I save this? (yes / no)", "सेव करूँ? (हाँ / नहीं)"),
    "saved": ("✅ Saved: {what}", "✅ सेव हो गया: {what}"),
    "cancelled": ("OK, I did not save it.", "ठीक है, सेव नहीं किया।"),
    "confirm_dropped": ("(The earlier record was not saved — send it again if you want to save it.)",
                        "(पिछला रिकॉर्ड अभी सेव नहीं हुआ है — सेव करना हो तो दोबारा लिखें।)"),
    "session_guess": (" (time guessed — if wrong, send it again with 'morning' or 'evening')",
                      " (समय का अंदाज़ा — गलत हो तो 'शाम' या 'सुबह' लिखकर दोबारा भेजें)"),
    "milk_line": ("{animal} — {day} ({session}): {litres} L{extra}", "{animal} — {day} {session}: {litres} ली{extra}"),
    "vacc_line": ("{animal} — {vaccine} ({date})", "{animal} — {vaccine} ({date})"),
    "vacc_unknown": ("Which vaccine was given? Write it like: 'Gauri got the FMD vaccine' (FMD, HS, BQ, lumpy, brucella, deworming).",
                     "कौन सा टीका लगा? ऐसे लिखिए: 'गौरी को FMD का टीका लगा' (FMD, गलघोटू, लंगड़ी, लम्पी, ब्रुसेला, कृमि)।"),
    "ai_line": ("{animal} — AI (insemination) {date}. Pregnancy check: {check}. If pregnant, expected calving: {calving}.",
                "{animal} — गर्भाधान {date}। गाभिन जाँच: {check}। गाभिन हुई तो ब्याने की संभावित तारीख: {calving}।"),
    "calving_line": ("{animal} calved — {date}, lactation no. {lact}. Give the calf colostrum within 1-2 hours; tell me if the placenta does not drop within 12 hours.",
                     "{animal} ने बच्चा दिया — {date}, ब्यांत नं. {lact}। बछड़े को 1-2 घंटे में खीस पिलाएँ; जेर 12 घंटे में न गिरे तो बताएँ।"),
    "heat_line": ("{animal} in heat — {date}. Best time for AI: {when}.", "{animal} गर्मी में — {date}। AI का सही समय: {when}।"),
    "ai_evening": ("this evening", "आज शाम"),
    "ai_morning": ("tomorrow morning", "कल सुबह"),
    "preg_pos_line": ("{animal} is pregnant ✅. Expected calving {calving}; start drying off from {dry}.",
                      "{animal} गाभिन है ✅। ब्याने की संभावित तारीख {calving}; {dry} से दूध सुखाना शुरू करें।"),
    "preg_neg_line": ("{animal} is not pregnant. Watch for the next heat around {heat}.", "{animal} गाभिन नहीं है। अगली गर्मी लगभग {heat} को देखें।"),
    "preg_result_pos": ("{animal} — pregnant ✅ ({date})", "{animal} — गाभिन ✅ ({date})"),
    "preg_result_neg": ("{animal} — not pregnant ({date})", "{animal} — गाभिन नहीं ({date})"),
    "treat_line": ("{animal} — treatment record ({date}): {cond}", "{animal} — इलाज का रिकॉर्ड ({date}): {cond}"),
    "note_saved": ("📝 Noted: {animal} — {note}", "📝 याद रख लिया: {animal} — {note}"),
    # triage
    "triage_ask": ("{animal}{question}", "{animal}{question}"),
    "triage_emergency": ("🚨 This may be an EMERGENCY{animal}. Call 1962 (free animal ambulance) now or call the nearest vet immediately.",
                         "🚨 यह इमरजेंसी हो सकती है{animal}। अभी 1962 (मुफ़्त पशु एम्बुलेंस) पर कॉल करें या नज़दीकी पशु डॉक्टर को तुरंत बुलाएँ।"),
    "triage_vet_24h": ("⚠️ {animal}Show the animal to a vet within 24 hours (or call 1962).",
                       "⚠️ {animal}24 घंटे के अंदर पशु डॉक्टर को दिखाएँ (या 1962 पर कॉल करें)।"),
    "triage_monitor": ("👀 {animal}Watch the animal at home for now. If the animal gets worse (fever, stops eating, trouble breathing), contact a vet or 1962.",
                       "👀 {animal}अभी घर पर ध्यान रखें। हालत बिगड़े (बुखार, चारा बंद, साँस में दिक्कत) तो डॉक्टर या 1962 से संपर्क करें।"),
    "triage_seen": ("Signs: {symptoms}.", "लक्षण: {symptoms}।"),
    "triage_steps": ("What to do now:", "अभी क्या करें:"),
    "triage_disclaimer": ("I am not a vet — only a doctor can decide medicines and doses.", "मैं डॉक्टर नहीं हूँ — दवा और खुराक केवल डॉक्टर बताएँगे।"),
    "triage_followup": ("Tomorrow I will ask how {animal} is doing.", "कल मैं {animal} का हाल पूछूँगा।"),
    "triage_history": ("Record: {animal}'s last case — {when} ({urgency}).", "रिकॉर्ड: {animal} का पिछला केस — {when} ({urgency})।"),
    "medicine_refusal": ("Sorry, I cannot tell you a medicine name or dose — only a veterinarian can decide that. Tell me the signs and I will tell you how soon a vet is needed. If needed, call 1962 for free.",
                         "माफ़ कीजिए, मैं दवा का नाम या खुराक नहीं बता सकता — यह केवल पशु चिकित्सक तय करेंगे। लक्षण बताएँ तो मैं बताऊँगा कि कितनी जल्दी डॉक्टर ज़रूरी है। ज़रूरत हो तो 1962 पर मुफ़्त कॉल करें।"),
    "kb_from": ("📖 Source: {title}", "📖 स्रोत: {title}"),
    "kb_none": ("I do not have reliable information on this. Ask the nearest veterinary hospital or call 1962.",
                "इस बारे में मेरे पास पक्की जानकारी नहीं है। नज़दीकी पशु चिकित्सालय या 1962 से पूछें।"),
    # breeding
    "breed_pregnant": ("{animal}: pregnant ({days} days). Expected calving {calving}; start drying off from {dry}.",
                       "{animal}: गाभिन ({days} दिन)। ब्याने की संभावित तारीख {calving}; दूध सुखाएँ {dry} से।"),
    "breed_inseminated": ("{animal}: AI done on {ai}. Pregnancy check {check}. If not pregnant, heat should return around {heat}.",
                          "{animal}: AI {ai} को हुआ। गाभिन जाँच {check}। गर्भ न ठहरा तो गर्मी लगभग {heat} को लौटेगी।"),
    "breed_inseminated_noheat": ("{animal}: AI done on {ai}. Pregnancy check {check}.", "{animal}: AI {ai} को हुआ। गाभिन जाँच {check}।"),
    "breed_open": ("{animal}: next heat around {heat} (between {w1} and {w2}). Watch carefully morning and evening.",
                   "{animal}: अगली गर्मी लगभग {heat} ({w1} से {w2} के बीच)। सुबह-शाम ध्यान से देखें।"),
    "breed_unknown": ("{animal}: no heat record. Tell me when you see heat ('{animal} is in heat').",
                      "{animal}: गर्मी का कोई रिकॉर्ड नहीं। गर्मी दिखे तो बताएँ ('{animal} गर्मी में है')।"),
    "breed_repeat": (" ⚠️ Not pregnant even after 3 AIs — get a vet check-up.", " ⚠️ 3 बार AI के बाद भी गर्भ नहीं — डॉक्टर से जाँच कराएँ।"),
    "breed_calendar_head": ("Breeding calendar for the next {days} days:", "अगले {days} दिन का प्रजनन कैलेंडर:"),
    "breed_none": ("No breeding events in the next {days} days.", "अगले {days} दिन में कोई प्रजनन घटना नहीं।"),
    # vaccines
    "vacc_head": ("💉 Vaccines / deworming (next 14 days + overdue):", "💉 टीके / कृमिनाशक (अगले 14 दिन + बाकी):"),
    "vacc_none": ("💉 No vaccines due in the next 14 days. 👍", "💉 अगले 14 दिन में कोई टीका बाकी नहीं। 👍"),
    "vacc_note": ("(Check against your state's vaccine schedule — this is a demo schedule.)", "(राज्य की टीका सूची से मिलान करें — यह डेमो सूची है।)"),
    "overdue": (" (overdue)", " (बाकी)"),
    # ration
    "ration_head": ("🌾 Balanced daily ration for {animal} ({weight} kg, {milk} L milk, fat {fat}%):",
                    "🌾 {animal} का संतुलित आहार ({weight} किलो, {milk} ली दूध, फैट {fat}%) — रोज़:"),
    "ration_cost": ("Cost about ₹{cost}/day{per_litre}. Needs: dry matter {dm} kg, protein {cp} kg, TDN {tdn} kg.",
                    "खर्च लगभग ₹{cost}/दिन{per_litre}। ज़रूरत: सूखा पदार्थ {dm} किलो, प्रोटीन {cp} किलो, TDN {tdn} किलो।"),
    "ration_tip": ("Give the concentrate in two parts, and always keep fodder and water available. Change feed slowly.",
                   "दाना दो बार में दें, चारा-पानी हमेशा उपलब्ध रखें। आहार बदलाव धीरे-धीरे करें।"),
    "ration_infeasible": ("The available feeds cannot meet the animal's needs. Add green fodder or oil cake/concentrate, or ask a feed centre for advice.",
                          "उपलब्ध चारे से ज़रूरत पूरी नहीं हो रही। हरा चारा या खल/दाना जोड़ें, या पशु आहार केंद्र से सलाह लें।"),
    # earnings / milk
    "earn_head": ("💰 {start} to {end}: milk {litres} L, income ₹{income}, feed cost ~₹{feed}, profit ~₹{profit}.",
                  "💰 {start} से {end}: दूध {litres} ली, आमदनी ₹{income}, चारे का खर्च ~₹{feed}, मुनाफ़ा ~₹{profit}।"),
    "earn_best": ("Most profitable: {best}.", "सबसे फ़ायदेमंद: {best}।"),
    "earn_loss": ("Making a loss: {loss} — check feed and health.", "घाटे में: {loss} — आहार और स्वास्थ्य जाँचें।"),
    "milk_head": ("🥛 {start} to {end}: total {total} L.", "🥛 {start} से {end}: कुल {total} ली।"),
    "milk_row": ("• {animal}: {litres} L (≈{avg} L/day)", "• {animal}: {litres} ली (≈{avg} ली/दिन)"),
    "herd_head": ("🐄 Your {n} animals:", "🐄 आपके {n} पशु:"),
    "herd_row": ("• {name} ({breed}, {species}, {status}) — {avg}", "• {name} ({breed}, {species}, {status}) — {avg}"),
    "per_day": ("{avg} L/day", "{avg} ली/दिन"),
    "animal_head": ("🐄 {name} — tag {tag}, {breed} {species}, lactation {lact}, {status}",
                    "🐄 {name} — टैग {tag}, {breed} {species}, ब्यांत {lact}, {status}"),
    "animal_milk": ("🥛 yesterday: {yesterday} L, 7-day average: {avg} L", "🥛 कल: {yesterday} ली, 7-दिन औसत: {avg} ली"),
    "animal_drop": ("⚠️ milk {pct}% below normal ({base} L)", "⚠️ दूध {pct}% कम (आम {base} ली)"),
    "animal_case": ("🩺 open case: {urgency}", "🩺 खुला केस: {urgency}"),
    "animal_word": ("the animal", "पशु"),
    # weather
    "weather_head": ("🌤️ Weather ({provider}):", "🌤️ मौसम ({provider}):"),
    "weather_day": ("{date}: {tmax}°C, humidity {rh}%, THI {thi} — {stress}", "{date}: {tmax}°C, नमी {rh}%, THI {thi} — {stress}"),
    "heat_alert": ("🔥 Heat stress ({level}) — milk may drop. Give shade and air, cool water all day, bathe 2-3 times a day, and feed in the cool hours.",
                   "🔥 गर्मी का तनाव ({level}) — दूध घट सकता है। छाँव और हवा, दिन भर ठंडा पानी, दिन में 2-3 बार नहलाना, ठंडे समय खिलाना।"),
    "no_heat_alert": ("No heat-stress risk. 👍", "गर्मी का कोई खतरा नहीं। 👍"),
    "mock_note": ("(demo weather — turn on internet/API for a real forecast)", "(डेमो मौसम — असली पूर्वानुमान के लिए इंटरनेट/API चालू करें)"),
    # digest
    "digest_head": ("🌅 Good morning {name}! Today's update:", "🌅 सुप्रभात {name} जी! आज की खबर:"),
    "digest_drop": ("⚠️ {animal}'s milk is {pct}% lower for {days} days ({recent} L vs usual {base} L). Is there any udder swelling? (yes/no)",
                    "⚠️ {animal} का दूध {days} दिन से {pct}% कम है ({recent} ली बनाम आम {base} ली)। क्या थनों में सूजन है? (हाँ/नहीं)"),
    "digest_vacc": ("💉 {items}", "💉 {items}"),
    "digest_heat": ("🐄 May come into heat: {items} — watch carefully.", "🐄 गर्मी (हीट) की संभावना: {items} — ध्यान से देखें।"),
    "digest_breeding": ("📅 {items}", "📅 {items}"),
    "digest_weather": ("🔥 Heat stress today ({level}, THI {thi}): arrange shade and water.",
                       "🔥 आज गर्मी का तनाव ({level}, THI {thi}): छाँव और पानी का इंतज़ाम करें।"),
    "digest_followup": ("🩺 Follow-up: {items} — any better today?", "🩺 फ़ॉलो-अप: {items} — आज हाल कैसा है?"),
    "digest_milk": ("🥛 Yesterday's milk: {litres} L (≈ ₹{income}).", "🥛 कल का दूध: {litres} ली (≈ ₹{income})।"),
    "digest_missing": ("📝 Yesterday's milk not recorded for {names}.", "📝 {names} का कल का दूध नहीं लिखा।"),
    "digest_quiet": ("All is well, nothing urgent today. 👍", "सब ठीक है, कोई ज़रूरी काम नहीं। 👍"),
    # alerts (built when shown, so they follow the farmer's current language)
    "telegram_link_help": ("Send this to the Telegram bot: /link {code}", "टेलीग्राम बॉट को भेजें: /link {code}"),
    "alert_yield_drop": ("{animal}: milk {pct}% lower ({recent} L vs {base} L)", "{animal}: दूध {pct}% कम ({recent} ली बनाम {base} ली)"),
    "alert_heat_stress": ("Heat stress: {level} (THI {thi})", "गर्मी का तनाव: {level} (THI {thi})"),
    "alert_missing_records": ("Yesterday's milk not recorded: {names}", "कल का दूध नहीं लिखा: {names}"),
    # reminder titles (built when shown, so they follow the farmer's current language)
    "rem_heat": ("{name}: expected heat", "{name}: गर्मी आने की संभावना"),
    "rem_pregnancy_check": ("{name}: pregnancy check due", "{name}: गाभिन जाँच का समय"),
    "rem_dry_off": ("{name}: stop milking (dry-off)", "{name}: दूध सुखाना शुरू करें"),
    "rem_calving": ("{name}: expected calving", "{name}: ब्याने की संभावित तारीख"),
    "rem_vaccine": ("{name}: {vaccine}", "{name}: {vaccine}"),
    "rem_ai": ("{name}: get AI done (heat on {date})", "{name}: AI कराएँ (गर्मी {date})"),
    "rem_follow_up": ("Follow-up: ask how {name} is doing", "फ़ॉलो-अप: {name} का हाल पूछें"),
}

SESSION = {"morning": ("morning", "सुबह"), "evening": ("evening", "शाम")}
URGENCY = {"emergency": ("emergency", "इमरजेंसी"), "vet_24h": ("vet within 24 hours", "24 घंटे में डॉक्टर"),
           "monitor": ("watch at home", "घर पर ध्यान")}
STRESS = {"none": ("normal", "ठीक"), "mild": ("mild stress", "हल्का तनाव"), "moderate": ("moderate stress", "मध्यम तनाव"),
          "severe": ("severe stress", "गंभीर तनाव")}
BREED_EVENT = {"heat": ("heat", "गर्मी"), "pregnancy_check": ("pregnancy check", "गाभिन जाँच"),
               "dry_off": ("dry-off", "दूध सुखाना"), "calving": ("calving", "ब्याना")}
SPECIES = {"cow": ("cow", "गाय"), "buffalo": ("buffalo", "भैंस")}
STATUS = {"milking": ("milking", "दूध दे रही"), "dry": ("dry", "सूखी"), "heifer": ("heifer", "बछिया"), "calf": ("calf", "बछड़ा/बछिया"),
          "sold": ("sold", "बेची"), "dead": ("dead", "मृत")}
MONTHS_HI = ["जन", "फर", "मार्च", "अप्रै", "मई", "जून", "जुल", "अग", "सित", "अक्टू", "नव", "दिस"]
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def idx(lang: str | None) -> int:
    return 1 if lang == "hi" else 0


def t(key: str, lang: str | None = DEFAULT_LANG, **kw) -> str:
    return T[key][idx(lang)].format(**kw)


def pick(table: dict, key: str, lang: str | None) -> str:
    """Translate a code from one of the tables above; unknown codes are shown as they are."""
    return table[key][idx(lang)] if key in table else str(key)


def fmt_date(d, lang: str | None = DEFAULT_LANG, today=None) -> str:
    """'today' / 'tomorrow' / '12 Dec' style dates."""
    from datetime import date as _date

    if isinstance(d, str):
        d = _date.fromisoformat(d)
    if today is not None:
        delta = (d - today).days
        rel = {0: ("today", "आज"), 1: ("tomorrow", "कल"), -1: ("yesterday", "बीता कल"), 2: ("day after tomorrow", "परसों")}
        if delta in rel:
            return rel[delta][idx(lang)]
    months = MONTHS_HI if lang == "hi" else MONTHS_EN
    return f"{d.day} {months[d.month - 1]}"


def symptom_names(codes: list[str], lang: str | None) -> str:
    from app.agent.lexicon import SYMPTOMS

    key = "hi" if lang == "hi" else "en"
    names = [SYMPTOMS[c][key] for c in codes if c in SYMPTOMS and c != "after_calving"]
    return ", ".join(names)


def vaccine_name(code: str, lang: str | None) -> str:
    from app.services import vaccines

    item = vaccines.item_by_code(code) or {}
    return item.get("name_hi" if lang == "hi" else "name_en") or code


def feed_name(item: dict, lang: str | None) -> str:
    """Feed / supplement display name from a feed-library row (``name_en`` / ``name_hi``)."""
    return item.get("name_hi" if lang == "hi" else "name_en") or item.get("code", "")
