"""English + Hinglish (Roman Hindi) + Devanagari lexicon used by the offline NLU and the triage engine.

Farmers may type in any of the three; replies are always English or Hindi (see ``responses``).

Patterns are case-insensitive regular expressions. Spellings vary a lot in Roman Hindi, so
patterns are deliberately permissive ("sujan|soojan|sujaan").
"""

from __future__ import annotations

import re

# --------------------------------------------------------------------------- symptoms
SYMPTOMS: dict[str, dict] = {
    "fever": {"en": "fever", "hi": "बुखार",
              "rx": r"bukh?aa?r|fever|\btaap\b|\btap\b|badan garam|sharir garam|kaan garam|बुखार|ताप|शरीर गरम|temperature"},
    "high_fever": {"en": "very high fever", "hi": "बहुत तेज़ बुखार",
                   "rx": r"(bahut|kaafi|bohot)?\s*\btez\s*bukh?aa?r|high fever|तेज़? बुखार|बहुत तेज़? बुखार|\b10[5-7](\.\d)?\s*(f|°f|degree)?\b|\b4[1-2](\.\d)?\s*(°c|c|degree)\b"},
    "not_eating": {"en": "not eating", "hi": "चारा नहीं खा रही",
                   "rx": r"(chara|chaara|khana|khaana|daana|dana|kuch|ghaas|ghas)\s*(bhi\s*)?(bilkul\s*)?(nahi|nhi|nahin|na|band|chhod)|\bkam\s*kha\w*|कम\s*खा|"
                         r"(nahi|nhi|nahin)\s*(kha|khaa)|\bkha\s*(nahi|nhi|nahin)|not eating|stopped eating|"
                         r"bhookh?\s*(nahi|nhi|band|kam)|भूख नहीं|खा नहीं|नहीं खा|चारा नहीं|खाना नहीं|खाना बंद|चारा छोड़"},
    "reduced_milk": {"en": "reduced milk", "hi": "दूध कम",
                     "rx": r"(doodh|dudh)\W+(?:[\w\u0900-\u097F]+\W+){0,4}?(kam|ghat\w*|gir\w*|ruk\w*)\b|milk\s*(drop|less|reduced|down)|दूध\s*(?:\S+\s+){0,4}?(कम|घट|गिर)"},
    "udder_swelling": {"en": "udder swelling", "hi": "थनों में सूजन",
                       "rx": r"(than|thann|thaan|thano|thanon|thanoon|thaanon|udder|aayan|ayan)\w*\s*(mein|me|par)?\s*(sujan|soojan|sujaan|sooj|sooja|sakht|kada|kadak|garam|dard|lal)|"
                             r"थन\w*\s*(में|पर)?\s*(सूजन|सख्त|कड़ा|गरम|दर्द|लाल)|thanela|thanaila|mastitis|थनैला"},
    "milk_clots": {"en": "clots / watery milk", "hi": "दूध में छिछड़े",
                   "rx": r"(doodh|dudh)\s*(mein|me)\s*(chh?ichh?a?de|chichde|chhichhda|thakk?e|thakka|gaanth|pani|paani|phat|fat)|"
                         r"(doodh|dudh)\s*(phat|fat)|clots?|छिछड़े|थक्के|दूध फट|फटा दूध|दूध में पानी"},
    "blood_in_milk": {"en": "blood in milk", "hi": "दूध में खून",
                      "rx": r"(doodh|dudh)\s*(mein|me)\s*khoo?n|blood in milk|दूध में खून|lal doodh|gulabi doodh"},
    "bloat": {"en": "bloat", "hi": "पेट फूलना (अफारा)",
              "rx": r"pet\s*(bahut\s*)?(phool|fool|phul|ful)|afaa?ra|aphara|bloat|पेट\s*(बहुत\s*)?फूल|अफारा|(baayi|bayi|left)\s*(taraf|side)\s*(phool|fool)"},
    "breathing_difficulty": {"en": "difficulty breathing", "hi": "सांस लेने में दिक्कत",
                             "rx": r"saa?ns\W+(?:\w+\W+){0,3}?(dikkat|takleef|pareshani|tez|nahi|phool)|haa?nf|breath|सांस|हांफ|saa?ns\s*phool"},
    "cannot_stand": {"en": "unable to stand", "hi": "उठ नहीं पा रही",
                     "rx": r"uth?\s*(nahi|nhi|nahin|na)\s*(pa|paa|rahi|raha|sak)|utth?\s*(nahi|nhi)|khadi?\s*(nahi|nhi)\s*(ho|hu)|"
                           r"gir\s*(gayi|gai|padi)|baith\s*gayi\s*(uth|aur)|cannot stand|can't stand|down cow|उठ नहीं|खड़ी नहीं|गिर गई|गिर पड़ी"},
    "after_calving": {"en": "recently calved", "hi": "हाल में ब्याई",
                      "rx": r"bya(a|h)?ne?\s*ke\s*baad|byaa?yi|byaai|byahi|bachcha\s*(diya|dene)|calving ke baad|after calving|ब्याने के बाद|ब्याई|prasav"},
    "retained_placenta": {"en": "placenta not expelled", "hi": "जेर नहीं गिरी",
                          "rx": r"jer\s*(nahi|nhi|atak|ruk)|jhilli\s*(nahi|atak)|placenta|जेर\s*(नहीं|अटक)|aa?nwa?l\s*(nahi|atak)"},
    "difficult_calving": {"en": "difficult calving", "hi": "ब्याने में दिक्कत",
                          "rx": r"bachch?a\s*(atak|phas|fans|fas)|bya(a|h)?ne\s*(mein|me)\s*(dikkat|pareshani|takleef)|difficult calving|dystocia|"
                                r"बच्चा\s*(अटक|फंस)|ब्याने में दिक्कत|(zor|jor)\s*laga\s*rahi"},
    "heavy_bleeding": {"en": "heavy bleeding", "hi": "बहुत खून बह रहा",
                       "rx": r"khoo?n\s*(beh|bah|ja\s*raha|nikal|ruk\s*nahi)|bahut\s*khoo?n|bleeding|खून\s*(बह|निकल)"},
    "diarrhoea": {"en": "diarrhoea", "hi": "दस्त / पतला गोबर",
                  "rx": r"\bdast\b|patla\s*gobar|loose motion|diarr|दस्त|पतला गोबर|pichkari"},
    "blood_in_dung": {"en": "blood in dung", "hi": "गोबर में खून",
                      "rx": r"gobar\s*(mein|me)\s*khoo?n|गोबर में खून|kaa?la\s*gobar|blood in dung"},
    "mouth_lesions": {"en": "mouth blisters / drooling", "hi": "मुंह में छाले, लार",
                      "rx": r"munh?\s*(mein|me)\s*(chh?aa?le|ghaa?v|zakhm)|laa?r\s*(tapak|gir|beh|bah)|\blaar\b|drool|मुंह में छाले|लार"},
    "foot_lesions": {"en": "foot lesions / lameness", "hi": "खुर में घाव, लंगड़ापन",
                     "rx": r"khur\s*(mein|me)?\s*(ghaa?v|zakhm|chh?aa?le|keede|sujan)|langd(a|i|aa)|lang(a|aa)\s*(rahi|kar)|lame|खुर|लंगड़"},
    "skin_nodules": {"en": "skin lumps", "hi": "चमड़ी पर गांठें",
                     "rx": r"(chamdi|chamadi|skin|sharir|badan|body)\s*(par|pe)\s*(gaa?nth|daa?ne|ubhaar)|gaa?nth(ein|e|en)|lump(y|i|s)|nodule|गांठ|ढेले"},
    "throat_swelling": {"en": "throat swelling", "hi": "गले में सूजन",
                        "rx": r"gal[ae]?\s*(mein|me|par)?\s*(sujan|soojan|sooj)|गले?\s*(में)?\s*सूज|गला\s*सूज|galghotu|गलघोटू|jaw swelling|throat swelling"},
    "cough": {"en": "cough", "hi": "खांसी", "rx": r"khaa?nsi|cough|खांसी|khaa?s\s*rahi"},
    "nasal_discharge": {"en": "nasal discharge", "hi": "नाक से पानी",
                        "rx": r"naa?k\s*(se)?\s*(paa?ni|beh|bah|mawad)|नाक से"},
    "eye_discharge": {"en": "eye discharge", "hi": "आंख से पानी",
                      "rx": r"aa?nkh\s*(se)?\s*(paa?ni|keechad|lal)|आंख से|eye discharge"},
    "ticks": {"en": "ticks", "hi": "किलनी / चिचड़ी",
              "rx": r"kilni|chichd?i|chichadi|\bticks?\b|किलनी|चिचड़ी|jooe?in"},
    "wound": {"en": "wound / injury", "hi": "घाव / चोट",
              "rx": r"ghaa?v|zakhm|\bchot\b|wound|injur|घाव|चोट|ज़ख्म"},
    "convulsions": {"en": "convulsions / trembling", "hi": "दौरे / कांपना",
                    "rx": r"\bdaur(a|e)\b|kaa?mp|kaa?np|convuls|jhatk|दौरे|झटके|कांप"},
    "poisoning": {"en": "suspected poisoning", "hi": "ज़हर खा लिया",
                  "rx": r"ze?h(e|a)r|jahar|poison|kee?tnashak|urea\s*kha|यूरिया|जहर|ज़हर|कीटनाशक"},
    "abortion": {"en": "abortion", "hi": "गर्भ गिर गया",
                 "rx": r"garbh\s*(gir|giraa?)|bachcha\s*gir\s*gaya|abort|गर्भ\s*गिर"},
    "prolapse": {"en": "prolapse", "hi": "बच्चेदानी बाहर",
                 "rx": r"bach+h?edaa?ni\s*bahar|prolapse|बच्चेदानी\s*बाहर|(phool|gubbara)\s*bahar\s*(nikal|aa)"},
    "calf_weak": {"en": "weak calf", "hi": "बछड़ा कमज़ोर",
                  "rx": r"bach+h?(da|di|ra|ri)\s*(bahut\s*)?(kamzor|kamjor|doodh\s*nahi\s*pee|nahi\s*pee)|calf\s*weak|बछ(ड़ा|ड़ी)\s*कमज़?ोर"},
    "repeat_breeding": {"en": "not conceiving", "hi": "गर्भ नहीं ठहर रहा",
                        "rx": r"garbh\s*(nahi|nhi)\s*(thah?ar|theh?ar|tik|ruk)|repeat\s*breed|(\d+|teen|char|kai)\s*baar\s*(ai|a\.i\.?|garbhadhan|bharwa\w*)\b|baar\s*baar\s*(garmi|heat)|गर्भ नहीं ठहर"},
    "no_heat": {"en": "not coming into heat", "hi": "गर्मी में नहीं आ रही",
                "rx": r"(garmi|heat)\s*(mein|me)?\s*(nahi|nhi)\s*aa|गर्मी में नहीं आ"},
    "heat_stress_signs": {"en": "panting in hot weather", "hi": "गर्मी से हांफ रही",
                          "rx": r"garmi\s*se\s*(pareshan|haa?nf|behal)|garmi\s*(mein|me|se)\s*(\w+\s+){0,2}haa?nf|munh\s*khol\s*kar\s*saa?ns|गर्मी से (परेशान|हांफ)|गर्मी में हांफ"},
    "dehydration": {"en": "dehydration / sunken eyes", "hi": "आंखें धंसी",
                    "rx": r"aa?nkh(ein|e)?\s*(andar|dhans)|dehydrat|sunken eye|आंखें धंस|paa?ni\s*ki\s*kami"},
}

# Not auto-detected: set by the NLU when a health complaint is clear but no known symptom matched.
SYMPTOMS["unclear_complaint"] = {"en": "health complaint (unclear)", "hi": "तकलीफ़ (साफ़ समझ नहीं आई)", "rx": r"(?!x)x"}
# Plain-English phrasings, added to the patterns above (Hinglish/Devanagari patterns already cover a few English words).
EN_SYMPTOM_RX: dict[str, str] = {
    "fever": r"\bhot\s+(ears|body)\b|\b(feels?|is)\s+(very\s+)?hot\s+to\s+(the\s+)?touch\b",
    "high_fever": r"\b(very\s+)?high\s+temperature\b",
    "not_eating": r"\bnot\s+(feeding|taking\s+(feed|food|fodder))\b|\boff\s+(her\s+|his\s+|its\s+)?(feed|food)\b|"
                  r"\b(won'?t|will\s+not|does\s*n[o']t|is\s*n[o']t)\s+eat|\brefus\w*\s+(to\s+eat|feed|food|fodder)\b|"
                  r"\b(no|lost|loss\s+of)\s+appetite\b|\beating\s+(less|very\s+little)\b|"
                  r"\b(has\s*n[o']t|has\s+not|have\s+not|did\s*n[o']t|did\s+not|has\s+stopped|stopped)\s+eat(en|ing)?\b|\bnot\s+eaten\b",
    "reduced_milk": r"\b(less|low|lower|reduced|little)\s+milk\b|\bgiving\s+less\b|"
                    r"\bmilk\s+(has\s+|is\s+)?(dropped|decreased|reduced|gone\s+down|going\s+down|falling|fallen|low|less)\b",
    "udder_swelling": r"\b(swollen|hard|hot|painful|red)\s+(udder|teats?)\b|\budder\s+(swelling|infection)\b|"
                      r"\b(udder|teats?)\s+(is\s+|are\s+|has\s+become\s+)?(very\s+)?(swollen|hard|hot|painful|red)\b",
    "milk_clots": r"\bwatery\s+milk\b|\bmilk\s+(is\s+)?watery\b|\bflakes?\s+in\s+(the\s+|her\s+)?milk\b",
    "blood_in_milk": r"\bblood\s+in\s+(the\s+|her\s+)?milk\b|\b(pink|bloody)\s+milk\b",
    "bloat": r"\b(belly|stomach|abdomen|rumen)\s+(is\s+)?(very\s+)?(swollen|bloated|tight|distended|blown)\b|\b(swollen|bloated)\s+(belly|stomach)\b",
    "cannot_stand": r"\b(can'?t|cannot|can\s+not|unable\s+to|not\s+able\s+to)\s+(get\s+up|stand|rise)\b|\bnot\s+(getting|standing)\s+up\b|"
                    r"\b(fell|has\s+fallen)\s+down\b|\bcollapsed\b",
    "after_calving": r"\b(after|since)\s+(she\s+)?calv\w*|\b(recently|just)\s+calved\b|\bafter\s+(giving\s+birth|delivery)\b",
    "retained_placenta": r"\bafterbirth\b",
    "difficult_calving": r"\bcalf\s+(is\s+)?stuck\b|\b(trouble|difficulty|problem)\s+(in\s+)?calving\b|\bcan'?t\s+deliver\b",
    "heavy_bleeding": r"\bbleeding\s+(a\s+lot|heavily|badly)\b",
    "diarrhoea": r"\bloose\s+(dung|stools?)\b|\bwatery\s+dung\b|\bscour",
    "blood_in_dung": r"\bblood\s+in\s+(the\s+|her\s+)?(dung|stool)\b|\bbloody\s+(dung|stool)\b|\bblack\s+dung\b",
    "mouth_lesions": r"\b(blisters?|ulcers?|sores?)\s+(in|on)\s+(the\s+|her\s+|his\s+|its\s+)?(mouth|tongue|gums)\b|\bmouth\s+(blisters?|ulcers?|sores?)\b|\bsalivat",
    "foot_lesions": r"\blimp\w*|\b(hoof|hooves|feet|foot)\s+(wounds?|sores?|blisters?|injur\w*)\b|"
                    r"\b(wounds?|sores?|blisters?)\s+(on|in)\s+(the\s+|her\s+|his\s+)?(hoof|hooves|feet|foot)\b",
    "skin_nodules": r"\blumps?\b|\bnodules?\b",
    "throat_swelling": r"\bswollen\s+(throat|neck|jaw)\b|\b(throat|neck|jaw)\s+(is\s+)?swollen\b",
    "nasal_discharge": r"\brunny\s+nose\b|\bnasal\s+discharge\b|\bdischarge\s+from\s+(the\s+)?nose\b|\bnose\s+(is\s+)?(running|dripping)\b",
    "eye_discharge": r"\bwatery\s+eyes?\b|\beyes?\s+(are\s+|is\s+)?(watering|red|swollen)\b",
    "convulsions": r"\bfits\b|\bseizures?\b|\btrembl\w*|\bshaking\b|\bshivering\b",
    "poisoning": r"\b(pesticide|insecticide|weedicide)\b|\bate\s+(urea|fertili[sz]er)\b",
    "abortion": r"\bmiscarr\w*",
    "prolapse": r"\b(uterus|womb)\s+(is\s+)?(out|coming\s+out)\b",
    "calf_weak": r"\b(very\s+)?weak\s+calf\b|\bcalf\s+(is\s+)?(very\s+)?weak\b|\bcalf\s+(is\s+)?not\s+(drinking|suckling|feeding)\b",
    "repeat_breeding": r"\bnot\s+conceiving\b|\b(won'?t|does\s*n[o']t|did\s*n[o']t)\s+conceive\b|\bnot\s+getting\s+pregnant\b|"
                       r"\b(\d+|two|three|four|many)\s+times?\s+(ai|inseminated|insemination)\b",
    "no_heat": r"\bnot\s+(coming\s+|come\s+)?(in|into|on)\s+heat\b|\bno\s+heat\b(?!\s*stress)|\bnot\s+showing\s+heat\b",
    "heat_stress_signs": r"\bpanting\b|\bopen[-\s]mouth(ed)?\s+breathing\b",
    "breathing_difficulty": r"\bgasp\w*|\bstruggling\s+to\s+breathe\b",
    "wound": r"\binjured\b|\bhurt\b",
}
COMPILED_SYMPTOMS = {k: re.compile(v["rx"] + (f"|{EN_SYMPTOM_RX[k]}" if k in EN_SYMPTOM_RX else ""), re.IGNORECASE)
                     for k, v in SYMPTOMS.items() if k != "unclear_complaint"}

# Single words that name a symptom, used to catch misspellings ("bhkhar", "fevr", "thanila", "बूखार") that the patterns
# above miss. A typed word counts only if it starts with the same letter and is one typo away (two for words of 10+ letters);
# see nlu.typo_symptoms. Short words are left out: with only 3-4 letters, one typo turns them into other words.
TYPO_SYMPTOM_WORDS: dict[str, str] = {
    "bukhar": "fever", "fever": "fever", "temperature": "fever",
    "thanela": "udder_swelling", "thanaila": "udder_swelling", "mastitis": "udder_swelling",
    "afara": "bloat", "aphara": "bloat", "bloat": "bloat", "bloating": "bloat",
    "diarrhoea": "diarrhoea", "diarrhea": "diarrhoea",
    "khansi": "cough", "khaansi": "cough", "coughing": "cough",
    "langda": "foot_lesions", "langdi": "foot_lesions", "limping": "foot_lesions",
    "lumpy": "skin_nodules", "nodules": "skin_nodules",
    "galghotu": "throat_swelling",
    "breathing": "breathing_difficulty",
    "placenta": "retained_placenta",
    "bleeding": "heavy_bleeding",
    "zehar": "poisoning", "poison": "poisoning", "poisoning": "poisoning",
    "kilni": "ticks", "chichdi": "ticks",
    "seizure": "convulsions", "convulsions": "convulsions",
    "prolapse": "prolapse",
    # Hindi, written without the nukta dot (it is stripped before comparing)
    "बुखार": "fever", "थनैला": "udder_swelling", "अफारा": "bloat", "खांसी": "cough",
    "लंगडा": "foot_lesions", "लंगडी": "foot_lesions", "गलघोटू": "throat_swelling", "किलनी": "ticks",
}
# Phrases that say a sign is NORMAL or ABSENT ("breathing is normal", "no fever", "bukhar nahi hai",
# "सांस ठीक है"). They are blanked out before symptom detection so they cannot raise a false emergency.
# Deliberately narrow, because "nahi" often means the problem is still there: "saans nahi le pa rahi"
# (cannot breathe), "bukhar nahi utar raha" (fever not going down), "not breathing well" and
# "saans theek se nahi le rahi" must all still count. Hinglish/Hindi "X nahi (hai)" counts as absent only at
# the end of a clause.
_CLAUSE_END = r"(?=\s*(?:[.,;:!?।]|$|\s(?:aur|or|par|lekin|but|and|और|पर|लेकिन)(?:\s|$)))"
NEGATED_SIGN_RX = re.compile(
    # English: the sign is normal
    r"(?<!\bnot\s)(?<!n't\s)(?<!\bno\s)\b(?:breath\w*|temperature|temp)\s+(?:is\s+|seems\s+|looks\s+|was\s+|feels\s+)?"
    r"(?:normal|fine|ok|okay|good|alright|all\s+right|regular|steady)\b(?!\s*\?)(?!\s+or\b)|"
    r"(?<!\bnot\s)(?<!n't\s)\b(?:normal|fine|regular|easy)\s+breathing\b|"
    r"(?<!\bnot\s)(?<!n't\s)\bbreathing\s+(?:normally|fine|easily|ok|okay)\b|"
    # English: the sign is absent
    r"\b(?:no|without|not\s+any|no\s+signs?\s+of)\s+(?:fever|temperature|high\s+temperature|"
    r"breathing\s+(?:problems?|trouble|difficult(?:y|ies)|issues?)|trouble\s+breathing|difficulty\s+breathing|"
    r"bloat\w*|cough\w*|diarrh\w*|loose\s+(?:dung|motions?)|bleeding|blood|limp\w*|lumps?|nodules?|swelling|discharge|ticks?|wounds?)\b|"
    r"\b(?:is\s*n[o']t|not)\s+(?:bloated|limping|coughing|bleeding|feverish|panting|shivering|trembling)\b|"
    # Hinglish: the sign is normal ("saans theek hai"), but not "saans theek nahi" / "saans theek se nahi le rahi"
    r"\b(?:saa?ns|bukh?aa?r|taap|tapman|khaa?nsi|gobar)\s+(?:(?:to|toh|bhi|ab|bilkul|lena|lene|ki|ka)\s+){0,2}"
    r"(?:theek|thik|sahi|normal)\b(?!\s*(?:se|nahi|nahin|nhi|na)\b)|"
    # Hinglish: the sign is absent, at the end of a clause ("bukhar nahi hai", "saans lene mein dikkat nahi")
    r"\b(?:saa?ns(?:\s+lene)?\s+(?:mein|me|ki|ka)\s+(?:koi\s+)?(?:dikkat|takleef|taklif|pareshani|problem)|"
    r"bukh?aa?r|taap|khaa?nsi|dast|afaa?ra|khoo?n|sujan|soojan)\s+(?:(?:to|toh|bilkul|koi|bhi)\s+)?(?:nahi|nahin|nhi)"
    r"(?:\s+(?:hai|h|he|tha|thi))?" + _CLAUSE_END + "|"
    # Hindi: the sign is normal ("सांस ठीक है"), but not "सांस ठीक नहीं" / "सांस ठीक से नहीं ले रही"
    r"(?:सांस|साँस|बुखार|तापमान|गोबर)\s+(?:(?:तो|भी|अब|बिल्कुल|लेना|लेने)\s+){0,2}(?:ठीक|सामान्य|नॉर्मल)(?!\s*(?:से|नहीं|नही|ना))|"
    # Hindi: the sign is absent, at the end of a clause ("बुखार नहीं है", "सांस लेने में दिक्कत नहीं")
    r"(?:(?:सांस|साँस)(?:\s+लेने)?\s+(?:में|की)\s+(?:कोई\s+)?(?:दिक्कत|तकलीफ़?|परेशानी)|बुखार|खांसी|खाँसी|दस्त|अफारा|सूजन|खून)"
    r"\s+(?:(?:तो|बिल्कुल|कोई|भी)\s+)?(?:नहीं|नही)(?:\s+(?:है|था|थी))?" + _CLAUSE_END,
    re.IGNORECASE,
)

# Real words that are one typo away from a symptom word and must not be read as one.
TYPO_STOPWORDS = frozenset({
    "never", "fewer", "fiver", "float", "blot", "couch", "couching", "breeding", "prison", "bukhari", "khani", "बुहार",
    "kitni", "कितनी",  # "how much", next to kilni / किलनी (ticks)
    "boat", "boating", "bleat", "bleating", "blending", "liming", "afar", "temperate",
})

# Generic signs that a message is about the animal's health, used only when no symptom matched.
HEALTH_CUE_RX = (r"\b(bimar|beemar|bimaar|beemaar|bemar|takleef|taklif|pareshan|sust|kamzor|dard|ajeeb|bechain|sujan|soojan|ghaav|ghav|zakhm|"
                 r"chot|khoon|laal|lal|peela|tight|sakht|awaaz|aawaz)\b|th?ee?k\s*(nahi|nhi|nahin)|thik\s*nahi|"
                 # "tabiyat (thodi) kharab hai", "haalat bigad gayi", "sehat theek nahi"
                 r"\b(tab(i|ee)y?a+t|tabiyet|haa?lat|sehat|sehet)\w*\s+(?:\w+\s+){0,2}?(kharaa?b|bigad\w*|bigd\w*|th?ee?k\s*n(a)?hi|sahi\s*n(a)?hi)|"
                 r"\b(pet|than|thano|thanon|muh|munh|aankh|ankh|gala|gale|khur|khuron|naak|chamdi|jer|saans|sharir|poonch)\b|"
                 r"बीमार|तकलीफ|तकलीफ़|परेशान|सुस्त|दर्द|सूजन|घाव|खून|ठीक\s*नहीं|ठीक\s*नही|"
                 r"(तबीयत|तबियत|हालत|सेहत)\s*(?:\S+\s+){0,2}?(खराब|ख़राब|बिगड़|बिगड)|"
                 r"\b(sick|ill|unwell|weak|dull|lethargic|restless|pain|painful|swollen|swelling|injured|hurt|bleeding)\b|"
                 r"\bnot\s+(well|okay|ok|normal|herself|himself|itself)\b|\bnot\s+feeling\s+(good|fine|right)\b|\bunder\s+the\s+weather\b|"
                 r"\b(poor|bad)\s+health\b|\bhealth\s+(is\s+)?(bad|poor|not\s+good)\b|"
                 r"\b(udder|teats?|legs?|belly|stomach|eyes?|mouth|nose|skin|hoof|hooves|neck|throat)\b")
ANIMAL_WORD_RX = r"\b(gaa?y|gai|bhains|bhens|bachh?(da|di|ra|ri)|pashu|janwar|kat(ra|ri))\b|गाय|भैंस|बछ|पशु|\b(cows?|buffalo(es)?|calf|calves|heifers?|animals?|cattle)\b"

# --------------------------------------------------------------------------- follow-up questions
# polarity: what a "yes" answer means for `symptom`. "present" -> yes adds it; "absent" -> yes rules it out.
QUESTIONS: dict[str, dict] = {
    "q_udder": {"symptom": "udder_swelling", "polarity": "present",
                "en": "Is the udder swollen, hot or painful, or do you see clots or blood in the milk?",
                "hi": "क्या थनों में सूजन, गर्मी या दर्द है, या दूध में छिछड़े/खून दिख रहा है?"},
    "q_fever": {"symptom": "fever", "polarity": "present",
                "en": "Does the animal have a fever (ears or body feel hot to touch)?",
                "hi": "क्या उसे बुखार है (कान या शरीर छूने पर गरम)?"},
    "q_eating": {"symptom": "not_eating", "polarity": "absent",
                 "en": "Is the animal eating fodder and feed normally?",
                 "hi": "क्या वह चारा-दाना ठीक से खा रही है?"},
    "q_stand": {"symptom": "cannot_stand", "polarity": "absent",
                "en": "Can the animal stand up on its own?",
                "hi": "क्या वह अपने आप खड़ी हो पा रही है?"},
    "q_breathing": {"symptom": "breathing_difficulty", "polarity": "present",
                    "en": "Is there trouble breathing, or is the belly (left side) very swollen?",
                    "hi": "क्या सांस लेने में दिक्कत है या पेट (बाईं तरफ) बहुत फूला हुआ है?"},
    "q_dung": {"symptom": "blood_in_dung", "polarity": "present",
               "en": "Is there blood in the dung, or is the dung very thin or black?",
               "hi": "क्या गोबर में खून है या बहुत पतला/काला गोबर है?"},
    "q_mouth_foot": {"symptom": "mouth_lesions", "polarity": "present",
                     "en": "Are there blisters in the mouth, drooling, or wounds on the hooves?",
                     "hi": "क्या मुंह में छाले, लार टपकना या खुर में घाव है?"},
    "q_since": {"symptom": "duration_over_1_day", "polarity": "present",
                "en": "Has this been going on for more than 1 day?",
                "hi": "क्या यह 1 दिन से ज़्यादा से हो रहा है?"},
    "q_calving": {"symptom": "after_calving", "polarity": "present",
                  "en": "Did the animal give birth (calve) in the last 3 days?",
                  "hi": "क्या उसने पिछले 3 दिन में बच्चा दिया (ब्याई) है?"},
}

QUESTION_PLAN: dict[str, list[str]] = {
    "reduced_milk": ["q_udder", "q_fever", "q_eating"],
    "not_eating": ["q_fever", "q_breathing", "q_since"],
    "fever": ["q_eating", "q_breathing", "q_mouth_foot"],
    "udder_swelling": ["q_fever", "q_eating"],
    "milk_clots": ["q_fever", "q_eating"],
    "blood_in_milk": ["q_fever", "q_eating"],
    "diarrhoea": ["q_eating", "q_dung", "q_fever"],
    "skin_nodules": ["q_fever", "q_eating"],
    "cough": ["q_breathing", "q_fever", "q_eating"],
    "nasal_discharge": ["q_fever", "q_breathing"],
    "foot_lesions": ["q_mouth_foot", "q_fever", "q_eating"],
    "mouth_lesions": ["q_fever", "q_eating"],
    "wound": ["q_eating", "q_fever"],
    "retained_placenta": ["q_fever", "q_eating"],
    "eye_discharge": ["q_fever"],
    "_default": ["q_fever", "q_eating", "q_breathing"],
    "unclear_complaint": ["q_stand", "q_breathing", "q_fever"],
}

# --------------------------------------------------------------------------- yes / no
YES_RX = re.compile(r"^\s*(haa?n?|hm+|yes|yeah|yep|sure|correct|right|go ahead|please save|save( it)?|ji(\s*haa?n)?|bilkul|sahi|theek hai|ok|okay|haan ji|हाँ|हां|जी|जी हाँ|हाँ जी|बिल्कुल|ठीक है|save karo|kar do|karo)\b", re.IGNORECASE)
NO_RX = re.compile(r"^\s*(na+|nahi+|nahin|nhi|no|nope|nah|don'?t|do not|not now|wrong|mat|bilkul nahi|नहीं|ना|मत|रहने दो|rehne do|cancel)\b", re.IGNORECASE)


UNSURE_RX = re.compile(
    r"\b(pa?ta\s*nahi+n?|nahi+n?\s*pa?ta|maa?lo*om\s*nahi+n?|nahi+n?\s*maa?lo*om|shayad|sure\s*nahi|"
    r"don'?t\s*know|not\s*sure|no\s*idea|maybe|can'?t\s*say|samajh\s*nahi)\b|पता\s*नहीं|नहीं\s*पता|मालूम\s*नहीं|शायद", re.IGNORECASE)


def yes_no(text: str) -> str | None:
    """'haan' -> yes, 'nahi' -> no; 'pata nahi' (don't know) -> None, never 'no'."""
    t = text.strip().lower()
    if UNSURE_RX.search(t):
        return None
    if NO_RX.search(t):
        return "no"
    if YES_RX.search(t):
        return "yes"
    if re.search(r"\b(nahi|nhi|nahin|no)\b|नहीं", t):
        return "no"
    if re.search(r"\b(haa?n|yes|hai)\b|हाँ|हां|है", t):
        return "yes"
    return None


# --------------------------------------------------------------------------- numbers
HINDI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
NUMBER_WORDS = {
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6, "che": 6,
    "saat": 7, "sat": 7, "aath": 8, "aat": 8, "nau": 9, "das": 10, "dus": 10, "gyarah": 11, "barah": 12, "baarah": 12,
    "terah": 13, "chaudah": 14, "pandrah": 15, "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "बीस": 20,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20,
}
FRACTION_WORDS = {"dedh": 1.5, "dhai": 2.5, "dhaai": 2.5, "डेढ़": 1.5, "ढाई": 2.5, "aadha": 0.5, "आधा": 0.5,
                  "one and a half": 1.5, "two and a half": 2.5, "half a": 0.5, "half": 0.5}
PREFIX_MODIFIERS = {"saadhe": 0.5, "sadhe": 0.5, "साढ़े": 0.5, "sava": 0.25, "savaa": 0.25, "सवा": 0.25, "paune": -0.25, "पौने": -0.25}

UNIT_RX = r"(?:litre|liter|ltr|lit|l\b|lt\b|लीटर|ली\.?|kilo|kg|किलो)"

# --------------------------------------------------------------------------- vocab
SESSION_MORNING = r"subah|subha|savere|sawere|morning|\bam\b|सुबह|सवेरे|prabhat"
SESSION_EVENING = r"shaam|sham|evening|\bpm\b|raat|\bnight\b|tonight|शाम|रात"
TODAY = r"\baaj\b|today|आज"
YESTERDAY = r"\bkal\b|yesterday|\bkl\b|कल"
DAY_BEFORE = r"parso|परसों|day\s+before\s+yesterday"

VACCINE_WORDS = {
    "FMD": r"fmd|khurpaka|khur\s*pak|munhpaka|मुंहपका|खुरपका",
    "HS": r"\bhs\b|galghotu|gal\s*ghotu|गलघोटू",
    "BQ": r"\bbq\b|lungdi|langdi\s*bukhar|ektangiya|लंगड़ी|एकटंगिया",
    "LSD": r"\blsd\b|lumpy|lumpi|लम्पी",
    "BRU": r"brucell?a|brucellosis|ब्रुसेला",
    "DEWORM": r"deworm|keede\s*ki\s*dawa|kide\s*ki\s*dawa|pet\s*ke\s*keede|कीड़े की दवा|कृमि",
}
VACCINE_EVENT_RX = r"tee?ka|vaccin|tika|teeka|टीका|लगा|lagwa|lagaya|laga|deworm|keede ki dawa|कीड़े"
# a vaccination/deworming *happened* (past tense), in any of the three languages
VACCINE_DONE_RX = (r"\blag(a|aya|waya|wa|i|e)\b|\bdiya\b|\bdi\b|lagwa|लगा|लगवाया|दिया|ho gaya|hua|"
                   r"\b(got|given|gave|done|received|had|vaccinated|dewormed|completed)\b")

INSEMINATION_RX = (r"\bai\b|a\.i\.|insemin|gaa?bhin\s*karaya|bhar(a|wa)ya|bharai|kritrim\s*garbh|कृत्रिम गर्भाधान|गर्भाधान|सांड|saand\s*se|bull\s*se|cross\s*karaya|"
                   r"\bmated\b|\bbred\s+(with|by|to)\b|\bcrossed\s+with\b")
CALVING_EVENT_RX = (r"bya(a|h)?\s*(gayi|gai|di|yi)|byaa?yi|bachch?(a|i|da|di|ra|ri)\s*(diya|di|hua|hui)|calv(ed|ing)|ब्याई|ब्या गई|बच्चा दिया|bachhda diya|bachhdi di|"
                    r"\bgave\s+birth\b|\bdelivered\s+(a\s+|her\s+)?calf\b|\bhad\s+(a\s+|her\s+)?calf\b|\bcalf\s+(was\s+|is\s+)?born\b")
HEAT_EVENT_RX = (r"(garmi|heat)\s*(mein|me|par)\s*(hai|aayi|aai|aa\s*gayi|aa\s*gai|aa\s*rahi)|garmi\s*mein\s*(hai)|गर्मी में (है|आई|आ गई)|bol\s*rahi|rambha\s*rahi|ramb(h)?aa?na|"
                 r"\b(is|was|came|comes|has\s+come|got)\s+(in|into|on)\s+heat\b|\bin\s+heat\s+(today|now|since|this)\b|\bshowing\s+(heat|signs\s+of\s+heat)\b|\bbulling\b")
PREG_POSITIVE_RX = (r"gaa?bhin\s*(hai|ho\s*gayi|nikli)|pregnan(t|cy)\s*(positive|confirm|hai)|garbh\s*(thahar|thehar)\s*gaya|गाभिन (है|हो गई)|"
                    r"\b(is|was)\s+(found\s+|confirmed\s+)?pregnant\b|\bpregnancy\s+(test\s+|check\s+)?(is\s+|was\s+)?(positive|confirmed)\b")
PREG_NEGATIVE_RX = (r"gaa?bhin\s*nahi|pregnan(t|cy)\s*(negative|nahi)|garbh\s*nahi\s*(thahar|thehar)|गाभिन नहीं|"
                    r"\bnot\s+pregnant\b|\bisn'?t\s+pregnant\b|\bpregnancy\s+(test\s+|check\s+)?(is\s+|was\s+)?negative\b")
TREATMENT_EVENT_RX = (r"(doctor|daktar|vet|dr\.?|डॉक्टर|पशु चिकित्सक)\s*(ne|ko)?\s*(ilaaj|ilaj|dekha|injection|dawai|dekh\s*liya|treat)|ilaa?j\s*(kiya|karaya|hua)|इलाज (किया|कराया)|"
                      r"\btreated\s+by\b|\b(vet|doctor)\s+(examined|checked|saw|visited)\b|\bwas\s+treated\b|\bgot\s+treatment\b")

QUESTION_RX = r"\?|kitn(a|e|i)|kaun|kaunsi|kaunsa|kab|kya\b|kaise|kahan|batao|bataiye|bataye|dikhao|how|what|which|when|\b(why|where|who)\b|कितन|कौन|कब|क्या|कैसे|बताओ|बताइए"
MILK_RX = r"doo?dh|dudh|milk|दूध"
GREETING_RX = r"^\s*(namaste|namaskar|ram ram|hello|hi|hey|jai\s*shri\s*krishna|नमस्ते|नमस्कार|राम राम|सुप्रभात|good morning|good evening|good afternoon)\b"
HELP_RX = r"\bhelp\b|madad|kya kar sakte|kya kya|मदद|सहायता|what\s+can\s+you\s+do|what\s+do\s+you\s+do|how\s+(do\s+i|to)\s+use"

INTENT_KEYWORDS = {
    "weather_query": r"mausam|mosam|weather|baarish|barish|tapman|temperature kal|garmi kitni|loo\b|मौसम|बारिश|तापमान",
    "scheme_query": r"yojana|yojna|scheme|subsidy|anudan|loan|karz|karj|kcc|kisan credit|bima|insurance|beema|sarkar|sarkari|"
                    r"gokul|nlm|pashudhan mission|योजना|सब्सिडी|अनुदान|लोन|बीमा|सरकारी|ऋण",
    "ration_query": r"ration|aahar|chara\s*kitna|kitna\s*chara|daana\s*kitna|kitna\s*daana|feed|khurak|khilau|khilaun|khilana|diet|"
                    r"संतुलित आहार|आहार|कितना चारा|कितना दाना|खुराक|खिलाऊं|khal|bhusa kitna",
    "earnings_query": r"kamai|kamaai|aamdani|aamdani|income|munafa|munaafa|profit|faayda|fayda|faydemand|nuksan|loss|kharcha|kharch|paisa|rupay|"
                      r"कमाई|आमदनी|मुनाफा|फायदा|फायदेमंद|नुकसान|खर्च",
    "breeding_query": r"garmi\s*(mein\s*)?kab|heat\s*kab|kab\s*byayegi|byane\s*(ki|wali)|calving\s*kab|gaa?bhin\s*(check|jaanch|janch)|"
                      r"pregnancy\s*check|doodh\s*kab\s*band|sukhana|dry\s*kab|अगली गर्मी|कब ब्याएगी|ब्यांत",
    "vaccine_query": r"(tee?k[ae]|tik[ae]|vaccin|टीक[ाे])\w*\s*(kab|baaki|baki|due|kaun|kaunsa|kaunse|bacha|bache|list|लग|बाकी)|(kaun\s*se|kaunse|konse|कौन\s*से)\s*(tee?ke|tike|टीके)|kaun\s*sa\s*tee?ka|kaunse\s*tee?ke|"
                     r"tee?ke\s*(kab|baaki)|deworm\w*\s*kab|टीका कब|कौन सा टीका|बाकी टीके",
    "herd_overview": r"sab\s*(gaay|janwar|pashu)|saare\s*pashu|herd|jhund|kitne\s*(janwar|pashu|gaay)|list\s*dikhao|सब पशु|सारे पशु",
    "vet_knowledge_query": r"kya hai\b|kya hota|kaise bachaye|kaise bachayein|bachav|rokthaam|kaise roke|lakshan|symptoms of|kyon hota|"
                           r"क्या है|कैसे बचाएं|बचाव|लक्षण",
}
# English phrasings for the same intents
for _intent, _rx in {
    "weather_query": r"\bforecast\b|\brain\w*|\bheat\s*stress\b|\bhot\s+weather\b|\bhumidity\b|\btemperature\b",
    "scheme_query": r"\bgovernment\b|\bgrants?\b|\bear\s*tags?\b|\bhelpline\b|\b1962\b|\bambulance\b",
    "ration_query": r"\bfodder\b|\bconcentrate\b|\bbalanced\s+(diet|ration)\b",
    "earnings_query": r"\bearn\w*|\bmoney\b|\brevenue\b|\bexpenses?\b",
    "breeding_query": r"\bnext\s+heat\b|\bheat\s+(date|due)\b|\bwhen\b.*\b(heat|calve|calving|due\s+to\s+calve|dry\s*off)\b|\bcalving\s+(date|due)\b|\bdue\s+to\s+calve\b|\bexpected\s+calving\b|\bdry\s*off\b|\bbreeding\s+(calendar|status|plan|schedule)\b|\bpregnan\w*",
    "vaccine_query": r"\bvaccin\w*\s+(are\s+|is\s+)?(due|pending|left|remaining|needed|schedule|list|plan|status)\b|\b(which|what)\s+vaccin|\bdeworm\w*\s+(is\s+|are\s+)?(due|pending)\b|\bwhen\b.*\b(vaccin|deworm)|\bnext\s+(vaccin|deworm)",
    "herd_overview": r"\ball\s+(my\s+)?(animals|cows|buffaloes|cattle)\b|\bmy\s+(animals|herd|cows|cattle)\b|\blist\s+(of\s+)?(my\s+)?animals\b|\bhow\s+many\s+(animals|cows|buffaloes)\b",
    "vet_knowledge_query": r"\bwhat\s+(is|are)\b|\bhow\s+to\s+(prevent|avoid|stop|control|treat|care)\b|\bprevent\w*|\b(symptoms?|signs?|causes?)\s+of\b|\bwhy\s+(do|does|is|are)\b",
}.items():
    INTENT_KEYWORDS[_intent] += "|" + _rx

MEDICINE_REQUEST_RX = re.compile(
    r"(kaun\s*s[ia]|kaunsi|konsi|which|kya|naam)\s*(dawa|dawai|dawaai|medicine|tablet|injection|goli|antibiotic)|"
    r"(dawa|dawai|dawaai|medicine|injection|goli|tablet|antibiotic|painkiller|syrup|bolus)\w*\s*(batao|bataiye|do|dena|de\s*du|lagau|lagaun|lagana|kitna|kitni|ka\s*naam|suggest|likh)|"
    r"\bdose\b|\bdosage\b|kitne\s*ml|kitna\s*ml|kitne\s*mg|\bmg\b\s*(dena|de)|"
    r"कौन सी दवा|दवा बताओ|दवाई बताओ|इंजेक्शन (लगा|बता)|कितनी खुराक|dawa\s*(ka|ki)\s*naam|"
    r"\bwhat\s+(\w+\s+)?(medicines?|drugs?|tablets?|injections?|antibiotics?|painkillers?)\b|"
    r"\b(give|use|inject|prescribe|suggest|recommend)\s+(\w+\s+){0,2}(medicines?|drugs?|antibiotics?|injections?|tablets?|painkillers?)\b|"
    r"\b(medicines?|drugs?|antibiotics?|injections?|tablets?|painkillers?)\s+(should|can|to\s+give|do\s+i)\b",
    re.IGNORECASE,
)

# "yaad rakhna ki Gauri ko berseem pasand hai" -> long-term animal note
REMEMBER_RX = (r"\b(yaad|yad)\s*(rakh\w*|kar\w*)\b|\bnote\s*(kar\w*|karo|kijiye|likh\w*)\b|याद\s*रख\S*|नोट\s*कर\S*|"
               r"^\s*(please\s+)?remember\b|\bmake\s+a\s+note\b|\bnote\s+(that|down)\b|\bkeep\s+in\s+mind\b")
