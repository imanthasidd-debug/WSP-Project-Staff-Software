"""Sinhala text for the letters, written from the English records so it need not be typed.

* name_si("W.V.L. Fernando")                  → "ඩබ්.වී.එල්. ප්‍රනාන්දු"
* designation_si("Engineering Assistant (Civil)") → "ඉංජිනේරු සහකාර (සිවිල්)"
* region_si("Ampara") / office_si("Ampara")   → "නියෝජ්‍ය සාමාන්‍යාධිකාරී (නැගෙනහිර)" / "කළමනාකරු (අම්පාර)"
* project_si("Ampara Integrated Water Supply Project") and its short form

Common names, designations and places come from the lists below; anything else is written phonetically, so a
person should glance at it before a letter is issued (the program shows these values for checking)."""
from __future__ import annotations

import re

ZWJ = "‍"
HAL = "්"

# ------------------------------------------------------------------------------------------------ names
# initials as the office writes them (e.g. ඩබ්.වී.එල්. ප්‍රනාන්දු, එච්.කේ.පී.කේ. ජිනදාස)
INITIALS = {"A": "ඒ", "B": "බී", "C": "සී", "D": "ඩී", "E": "ඊ", "F": "එෆ්", "G": "ජී", "H": "එච්", "I": "අයි",
            "J": "ජේ", "K": "කේ", "L": "එල්", "M": "එම්", "N": "එන්", "O": "ඕ", "P": "පී", "Q": "කිව්", "R": "ආර්",
            "S": "එස්", "T": "ටී", "U": "යූ", "V": "වී", "W": "ඩබ්", "X": "එක්ස්", "Y": "වයි", "Z": "සෙඩ්"}

# whole names (surnames and given names) with their usual Sinhala spelling
NAMES = {
    "perera": "පෙරේරා", "fernando": "ප්‍රනාන්දු", "silva": "සිල්වා", "de": "ද", "dias": "ඩයස්",
    "mendis": "මෙන්ඩිස්", "rodrigo": "රොද්‍රිගෝ", "peiris": "පීරිස්", "pieris": "පීරිස්", "costa": "කොස්තා",
    "cooray": "කුරේ", "alwis": "අල්විස්", "soysa": "සොයිසා", "zoysa": "සොයිසා", "fonseka": "ෆොන්සේකා",
    "jayasinghe": "ජයසිංහ", "wijesinghe": "විජේසිංහ", "weerasinghe": "වීරසිංහ", "ranasinghe": "රණසිංහ",
    "gunasinghe": "ගුණසිංහ", "karunasinghe": "කරුණාසිංහ", "samarasinghe": "සමරසිංහ", "abeysinghe": "අබේසිංහ",
    "amarasinghe": "අමරසිංහ", "edirisinghe": "එදිරිසිංහ", "munasinghe": "මුණසිංහ", "rupasinghe": "රූපසිංහ",
    "kumarasinghe": "කුමාරසිංහ", "marasinghe": "මාරසිංහ", "wickramasinghe": "වික්‍රමසිංහ",
    "wickremasinghe": "වික්‍රමසිංහ", "wijayasinghe": "විජයසිංහ", "dissanayake": "දිසානායක",
    "dissanayaka": "දිසානායක", "rathnayake": "රත්නායක", "ratnayake": "රත්නායක", "rathnayaka": "රත්නායක",
    "senanayake": "සේනානායක", "gunanayake": "ගුණනායක", "bandaranayake": "බණ්ඩාරනායක",
    "wickramanayake": "වික්‍රමනායක", "ekanayake": "ඒකනායක", "ekanayaka": "ඒකනායක", "attanayake": "අත්තනායක",
    "basnayake": "බස්නායක", "dasanayake": "දසනායක", "herath": "හේරත්", "gunawardena": "ගුණවර්ධන",
    "gunawardana": "ගුණවර්ධන", "jayawardena": "ජයවර්ධන", "jayawardana": "ජයවර්ධන", "siriwardena": "සිරිවර්ධන",
    "siriwardana": "සිරිවර්ධන", "wijayawardena": "විජයවර්ධන", "seneviratne": "සෙනෙවිරත්න",
    "karunaratne": "කරුණාරත්න", "karunarathna": "කරුණාරත්න", "karunarathne": "කරුණාරත්න",
    "jayaratne": "ජයරත්න", "gunaratne": "ගුණරත්න", "wijeratne": "විජේරත්න", "abeyratne": "අබේරත්න",
    "nawaratne": "නවරත්න", "nawarathna": "නවරත්න", "somaratne": "සෝමරත්න", "wimalaratne": "විමලරත්න",
    "ariyaratne": "ආරියරත්න", "wickramaratne": "වික්‍රමරත්න", "bandara": "බණ්ඩාර", "kumara": "කුමාර",
    "kumari": "කුමාරි", "rajapaksha": "රාජපක්ෂ", "rajapakse": "රාජපක්ෂ", "rajapaksa": "රාජපක්ෂ",
    "pathirana": "පතිරණ", "gamage": "ගමගේ", "liyanage": "ලියනගේ", "withanage": "විතානගේ", "vithanage": "විතානගේ",
    "hewage": "හේවගේ", "hettiarachchi": "හෙට්ටිආරච්චි", "wanniarachchi": "වන්නිආරච්චි",
    "wijesekara": "විජේසේකර", "wijesekera": "විජේසේකර", "gunasekara": "ගුණසේකර", "gunasekera": "ගුණසේකර",
    "chandrasekara": "චන්ද්‍රසේකර", "jayasekara": "ජයසේකර", "weerasekara": "වීරසේකර", "amarasekara": "අමරසේකර",
    "wanigasekara": "වනිගසේකර", "malalasekara": "මලලසේකර", "sumanasekara": "සුමනසේකර", "ubeysekara": "උබේසේකර",
    "sirisena": "සිරිසේන", "jayasena": "ජයසේන", "wimalasena": "විමලසේන", "dharmasena": "ධර්මසේන",
    "premadasa": "ප්‍රේමදාස", "dharmadasa": "ධර්මදාස", "jinadasa": "ජිනදාස", "jayasuriya": "ජයසූරිය",
    "jayasooriya": "ජයසූරිය", "balasuriya": "බාලසූරිය", "weerasooriya": "වීරසූරිය", "weerasuriya": "වීරසූරිය",
    "warnakulasuriya": "වර්ණකුලසූරිය", "kulatunga": "කුලතුංග", "wijetunga": "විජේතුංග", "wijethunga": "විජේතුංග",
    "kodituwakku": "කොඩිතුවක්කු", "nanayakkara": "නානායක්කාර", "nissanka": "නිශ්ශංක", "weerakoon": "වීරකෝන්",
    "samarakoon": "සමරකෝන්", "tennakoon": "තෙන්නකෝන්", "thennakoon": "තෙන්නකෝන්", "illangakoon": "ඉලංගකෝන්",
    "yapa": "යාපා", "adikari": "අධිකාරි", "adhikari": "අධිකාරි", "galagedara": "ගලගෙදර", "gamlath": "ගම්ලත්",
    "gunathilaka": "ගුණතිලක", "gunathilake": "ගුණතිලක", "gunatilleke": "ගුණතිලක", "jayathilaka": "ජයතිලක",
    "jayatilleke": "ජයතිලක", "jayakody": "ජයකොඩි", "jayalath": "ජයලත්", "jayamaha": "ජයමහ",
    "kariyawasam": "කාරියවසම්", "palihawadana": "පලිහවඩන", "pathiraja": "පතිරාජ", "ranaweera": "රණවීර",
    "samaraweera": "සමරවීර", "senarath": "සෙනරත්", "walpola": "වල්පොල", "weerakkody": "වීරක්කොඩි",
    "chandrasiri": "චන්ද්‍රසිරි", "udayakumara": "උදයකුමාර", "baradidasan": "බාරදිදාසන්",
    # given names often written in full
    "dilshan": "දිල්ශාන්", "imantha": "ඉමන්ත", "nimal": "නිමල්", "sunil": "සුනිල්", "kamal": "කමල්",
    "ruwan": "රුවන්", "chaminda": "චමින්ද", "nuwan": "නුවන්", "sampath": "සම්පත්", "upul": "උපුල්",
    "asanka": "අසංක", "tharanga": "තරංග", "dinesh": "දිනේෂ්", "mahesh": "මහේෂ්", "suresh": "සුරේෂ්",
    "kasun": "කසුන්", "chathura": "චතුර", "lahiru": "ලහිරු", "buddhika": "බුද්ධික", "nalaka": "නාලක",
    "saman": "සමන්", "ajith": "අජිත්", "prasad": "ප්‍රසාද්", "pradeep": "ප්‍රදීප්", "priyantha": "ප්‍රියන්ත",
    "priyanka": "ප්‍රියංකා", "priyadarshana": "ප්‍රියදර්ශන", "sanjeewa": "සංජීව", "sandaruwan": "සඳරුවන්",
    "lakmal": "ලක්මාල්", "madushanka": "මධුශංක", "dilani": "දිලානි", "nadeesha": "නදීෂා", "sanduni": "සඳුනි",
    "chamari": "චාමරි", "ishara": "ඉෂාරා", "thilini": "තිළිනි", "lasantha": "ලසන්ත",
    "mohamed": "මොහොමඩ්", "mohammed": "මොහොමඩ්", "ahamed": "අහමඩ්", "ahmed": "අහමඩ්", "fathima": "ෆාතිමා",
    "rahman": "රහුමාන්", "kumar": "කුමාර්", "sivakumar": "සිවකුමාර්",
}
# parts of compound names, longest first when matching
PARTS = {
    "singhe": "සිංහ", "singha": "සිංහ", "nayake": "නායක", "nayaka": "නායක", "ratne": "රත්න", "rathne": "රත්න",
    "rathna": "රත්න", "ratna": "රත්න", "wardena": "වර්ධන", "wardana": "වර්ධන", "sekara": "සේකර", "sekera": "සේකර",
    "suriya": "සූරිය", "sooriya": "සූරිය", "koon": "කෝන්", "kody": "කොඩි", "kodi": "කොඩි", "gedara": "ගෙදර",
    "gamage": "ගමගේ", "arachchi": "ආරච්චි", "pathirana": "පතිරණ", "tilaka": "තිලක", "thilaka": "තිලක",
    "tilleke": "තිලක", "thilake": "තිලක", "bandara": "බණ්ඩාර", "kumara": "කුමාර", "siri": "සිරි", "sena": "සේන",
    "dasa": "දාස", "pala": "පාල", "wickrama": "වික්‍රම", "jaya": "ජය", "wije": "විජේ", "wijaya": "විජය",
    "weera": "වීර", "guna": "ගුණ", "karuna": "කරුණා", "samara": "සමර", "abey": "අබේ", "amara": "අමර",
    "rana": "රණ", "chandra": "චන්ද්‍ර", "wimala": "විමල", "dharma": "ධර්ම", "prema": "ප්‍රේම", "udaya": "උදය",
    "nawa": "නව", "maha": "මහ", "sri": "ශ්‍රී", "priya": "ප්‍රිය", "tunga": "තුංග", "thunga": "තුංග",
    "wansa": "වංශ", "lath": "ලත්", "nanda": "නන්ද", "kanthi": "කාන්ති", "lal": "ලාල්", "pura": "පුර",
}
TITLES_EN = {"mr", "mrs", "ms", "miss", "dr", "eng", "engr", "rev", "prof"}

# ------------------------------------------------------------------------------------------------ phonetic
_VOWELS = [  # (roman, after a consonant, at the start of a word)
    ("aa", "ා", "ආ"), ("ae", "ැ", "ඇ"), ("ai", "ෛ", "ඓ"), ("au", "ෞ", "ඖ"), ("ee", "ී", "ඊ"), ("ii", "ී", "ඊ"),
    ("oo", "ූ", "ඌ"), ("uu", "ූ", "ඌ"), ("a", "", "අ"), ("e", "ෙ", "එ"), ("i", "ි", "ඉ"), ("o", "ො", "ඔ"),
    ("u", "ු", "උ")]
_CONS = [("ksh", "ක්ෂ"), ("nk", "ංක"), ("ng", "ංග"), ("th", "ත"), ("dh", "ද"), ("sh", "ෂ"), ("ch", "ච"),
         ("kh", "ක"), ("gh", "ග"), ("ph", "ප"), ("bh", "භ"), ("k", "ක"), ("g", "ග"), ("j", "ජ"), ("t", "ට"),
         ("d", "ඩ"), ("n", "න"), ("p", "ප"), ("b", "බ"), ("m", "ම"), ("y", "ය"), ("r", "ර"), ("l", "ල"),
         ("w", "ව"), ("v", "ව"), ("s", "ස"), ("h", "හ"), ("f", "ෆ"), ("c", "ක"), ("q", "ක"), ("z", "ස"),
         ("x", "ක්ස")]


def phonetic(word: str) -> str:
    """A Sri Lankan romanised word in Sinhala letters (best effort: 'Kumarasinghe' → 'කුමරසින්ගෙ')."""
    w = re.sub(r"[^a-z]", "", word.lower())
    out, i, prev_cons = [], 0, False
    while i < len(w):
        v = next((t for t in _VOWELS if w.startswith(t[0], i)), None)
        if v:
            if prev_cons:
                sign = v[1]
                if v[0] == "e" and i + 1 == len(w):
                    sign = "ේ"                       # final e is long: Gamage → ගමගේ
                elif v[0] == "o" and i + 1 == len(w):
                    sign = "ෝ"
                out.append(sign)
            else:
                out.append(v[2])
            i += len(v[0])
            prev_cons = False
            continue
        c = next((t for t in _CONS if w.startswith(t[0], i)), None)
        if not c:
            i += 1
            continue
        if c[0] == "d" and (i == 0 or w[i - 1] == "n"):
            c = ("d", "ද")                           # d at the start and nd are dental: Dambulla, Chaminda
        if prev_cons:
            if c[0] in ("r", "y"):
                out.append(HAL + ZWJ)                # rakaransaya / yansaya: ප්‍ර, ද්‍ය
            else:
                out.append(HAL)
        out.append(c[1])
        i += len(c[0])
        prev_cons = True
        if i < len(w) and w[i] == w[i - 1] and c[0] in "kgtdnpbmlsr":
            out.append(HAL + c[1])                   # doubled: Hettiarachchi → හෙට්ට…
            i += 1
    if prev_cons:
        out.append(HAL)
    return "".join(out).replace("ං" + HAL, "ං")


def _compound(word: str) -> str:
    """A surname from known parts where it can be (Weerakkody → වීර + ක්කොඩි), phonetic elsewhere."""
    w = word.lower()
    if w in NAMES:
        return NAMES[w]
    best = {0: (0, "")}                              # position -> (letters covered by known parts, text)
    for i in range(len(w)):
        if i not in best:
            continue
        cov, txt = best[i]
        for part, si in PARTS.items():
            if w.startswith(part, i):
                j = i + len(part)
                cand = (cov + len(part), txt + si)
                if j not in best or cand[0] > best[j][0]:
                    best[j] = cand
        for j in range(i + 1, len(w) + 1):           # or a phonetic stretch up to the next known part
            cand = (cov, txt + phonetic(w[i:j]))
            if j not in best or cand[0] > best[j][0]:
                best[j] = cand
    cov, txt = best.get(len(w), (0, ""))
    return txt if cov >= len(w) // 2 else phonetic(w)


def name_si(name: str | None) -> str | None:
    """Name with initials in Sinhala: 'A.B. PERERA' → 'ඒ.බී. පෙරේරා'. Titles are left out (මයා / මිය is
    added in the letters)."""
    if not name or not name.strip():
        return None
    s = re.sub(r"\s+", " ", name.replace(",", " ")).strip()
    tokens = re.findall(r"[A-Za-z]+\.?|[A-Za-z](?=\.)", s)
    initials, words = [], []
    for t in tokens:
        bare = t.rstrip(".")
        if bare.lower() in TITLES_EN and t.endswith("."):
            continue
        if bare.lower() in TITLES_EN and not words and not initials:
            continue
        if len(bare) == 1:
            initials.append(INITIALS.get(bare.upper(), bare))
        elif re.fullmatch(r"[A-Z]{2,3}", bare) and not words and len(tokens) > 1 and "." not in s:
            initials += [INITIALS.get(ch, ch) for ch in bare]           # "AB PERERA" → ඒ.බී.
        else:
            words.append(_compound(bare))
    if not words and not initials:
        return None
    head = ".".join(initials) + "." if initials else ""
    return (head + " " + " ".join(words)).strip()


# ------------------------------------------------------------------------------------------------ designations
DESIGNATIONS = {
    "engineering assistant": "ඉංජිනේරු සහකාර", "assistant engineer": "සහකාර ඉංජිනේරු",
    "chief engineer": "ප්‍රධාන ඉංජිනේරු", "deputy project director": "නියෝජ්‍ය ව්‍යාපෘති අධ්‍යක්ෂ",
    "project director": "ව්‍යාපෘති අධ්‍යක්ෂ", "engineer": "ඉංජිනේරු", "assistant accountant": "සහකාර ගණකාධිකාරී",
    "accountant": "ගණකාධිකාරී", "accounts assistant": "ගිණුම් සහකාර", "account assistant": "ගිණුම් සහකාර",
    "quantity surveyor": "ප්‍රමාණ සමීක්ෂක", "technical officer": "තාක්ෂණ නිලධාරී",
    "management assistant": "කළමනාකරණ සහකාර", "clerk/typist": "ලිපිකරු/ය.ලේඛක", "clerk cum typist": "ලිපිකරු/ය.ලේඛක",
    "clerk": "ලිපිකරු", "typist": "යතුරු ලේඛක", "project secretary": "ව්‍යාපෘති ලේකම්", "secretary": "ලේකම්",
    "stenographer": "කෙටිරූප ලේඛක", "driver": "රියදුරු", "labourer": "කම්කරු", "labour": "කම්කරු",
    "worker": "සේවක", "office assistant": "කාර්යාල සහායක", "office aide": "කාර්යාල සහායක",
    "karyala karya sahayaka": "කාර්යාල කාර්ය සහායක", "watcher": "මුරකරු", "security officer": "ආරක්ෂක නිලධාරී",
    "plumber": "ජලනළ කාර්මික", "electrician": "විදුලි කාර්මික", "mechanic": "යාන්ත්‍රික ශිල්පී", "fitter": "ෆිටර්",
    "welder": "වෑල්ඩර්", "pump operator": "පොම්ප ක්‍රියාකරු", "plant operator": "පිරිපහදු ක්‍රියාකරු",
    "chemist": "රසායනඥ", "laboratory assistant": "රසායනාගාර සහායක", "lab assistant": "රසායනාගාර සහායක",
    "surveyor": "මිනින්දෝරු", "draughtsman": "සැලසුම් ශිල්පී", "draftsman": "සැලසුම් ශිල්පී",
    "work supervisor": "වැඩ අධීක්ෂක", "works supervisor": "වැඩ අධීක්ෂක", "supervisor": "අධීක්ෂක",
    "assistant manager": "සහකාර කළමනාකරු", "manager": "කළමනාකරු", "human resource manager": "මානව සම්පත් කළමනාකරු",
    "human resource officer": "මානව සම්පත් නිලධාරී", "procurement officer": "ප්‍රසම්පාදන නිලධාරී",
    "sociologist": "සමාජ විද්‍යාඥ", "environmental officer": "පරිසර නිලධාරී",
    "development officer": "සංවර්ධන නිලධාරී", "store keeper": "ගබඩා භාරකරු", "storekeeper": "ගබඩා භාරකරු",
    "data entry operator": "දත්ත ඇතුළත් කිරීමේ ක්‍රියාකරු", "computer operator": "පරිගණක ක්‍රියාකරු",
    "it officer": "තොරතුරු තාක්ෂණ නිලධාරී", "ict officer": "තොරතුරු හා සන්නිවේදන තාක්ෂණ නිලධාරී",
    "meter reader": "මීටර් කියවන්නා", "legal officer": "නීති නිලධාරී", "consultant": "උපදේශක",
    "coordinator": "සම්බන්ධීකාරක", "co-ordinator": "සම්බන්ධීකාරක", "technician": "කාර්මික ශිල්පී",
    "receptionist": "පිළිගැනීමේ නිලධාරී", "telephone operator": "දුරකථන ක්‍රියාකරු", "valve operator": "කපාට ක්‍රියාකරු",
    "caretaker": "භාරකරු", "officer": "නිලධාරී", "assistant": "සහකාර",
}
FIELDS = {"civil": "සිවිල්", "mechanical": "යාන්ත්‍රික", "electrical": "විදුලි", "electronic": "ඉලෙක්ට්‍රොනික",
          "chemical": "රසායනික", "environmental": "පාරිසරික", "environment": "පරිසර", "accounts": "ගිණුම්",
          "finance": "මුදල්", "survey": "මිනින්දෝරු", "it": "තොරතුරු තාක්ෂණ", "ict": "තොරතුරු හා සන්නිවේදන තාක්ෂණ", "sociology": "සමාජ විද්‍යා",
          "procurement": "ප්‍රසම්පාදන", "hydrogeology": "ජල භූ විද්‍යා", "laboratory": "රසායනාගාර",
          "quantity surveying": "ප්‍රමාණ සමීක්ෂණ", "mechanical & electrical": "යාන්ත්‍රික හා විදුලි",
          "m&e": "යාන්ත්‍රික හා විදුලි", "gis": "භූගෝලීය තොරතුරු පද්ධති", "hr": "මානව සම්පත්", "admin": "පරිපාලන",
          "administration": "පරිපාලන", "o&m": "මෙහෙයුම් හා නඩත්තු", "contract": "කොන්ත්‍රාත්",
          "project contract": "ව්‍යාපෘති කොන්ත්‍රාත්",
          # words around a designation
          "senior": "ජ්‍යෙෂ්ඨ", "junior": "කනිෂ්ඨ", "chief": "ප්‍රධාන", "deputy": "නියෝජ්‍ය", "field": "ක්ෂේත්‍ර",
          "site": "ස්ථාන", "project": "ව්‍යාපෘති", "office": "කාර්යාල", "technical": "තාක්ෂණ", "regional": "ප්‍රාදේශීය",
          "area": "ප්‍රදේශ", "water": "ජල", "plant": "පිරිපහදු", "pump": "පොම්ප", "special": "විශේෂ",
          "management": "කළමනාකරණ", "public relations": "මහජන සම්බන්ධතා", "customer": "පාරිභෝගික"}


def designation_si(designation: str | None) -> str | None:
    """'Engineering Assistant (Civil)' → 'ඉංජිනේරු සහකාර (සිවිල්)'. None when the main part is not known."""
    if not designation or not designation.strip():
        return None
    s = re.sub(r"\s+", " ", designation).strip().rstrip(".")
    m = re.match(r"^(.*?)\s*[\(\-–]\s*([^)]*)\)?\s*$", s) if re.search(r"[\(\-–]", s) else None
    main, field = (m.group(1), m.group(2)) if m else (s, None)
    grade = re.search(r"\b(?:grade|gr\.?)\s*([IVX]+|\d+)\b", main, re.I)
    if grade:
        main = (main[:grade.start()] + main[grade.end():]).strip()
    key = main.lower().strip()
    out = DESIGNATIONS.get(key)
    if out is None:                                    # a known designation with words around it
        words = key.split()
        for n in range(len(words), 0, -1):
            for i in range(0, len(words) - n + 1):
                phrase = " ".join(words[i:i + n])
                if phrase in DESIGNATIONS:
                    before = " ".join(FIELDS.get(w, phonetic(w)) for w in words[:i])
                    after = " ".join(FIELDS.get(w, phonetic(w)) for w in words[i + n:])
                    out = " ".join(x for x in (before, DESIGNATIONS[phrase], after) if x)
                    break
            if out:
                break
    if out is None:
        return None
    if field:
        f = field.strip().lower()
        out += f" ({FIELDS.get(f, ' '.join(FIELDS.get(w, phonetic(w)) for w in f.split()))})"
    if grade:
        out += f" {grade.group(1).upper()} ශ්‍රේණිය"
    return out


# ------------------------------------------------------------------------------------------------ places
# NWSDB regions (regional support centres) and the Sinhala used for their Deputy General Managers
REGIONS = {"wc": "බස්නාහිර මධ්‍යම", "wn": "බස්නාහිර උතුර", "ws": "බස්නාහිර දකුණ", "c": "මධ්‍යම", "s": "දකුණ",
           "sab": "සබරගමුව", "u": "ඌව", "nc": "උතුරු මැද", "nw": "වයඹ", "e": "නැගෙනහිර", "n": "උතුර"}
REGION_NAMES = {"wc": "Western Central", "wn": "Western North", "ws": "Western South", "c": "Central",
                "s": "Southern", "sab": "Sabaragamuwa", "u": "Uva", "nc": "North Central", "nw": "North Western",
                "e": "Eastern", "n": "Northern"}
DISTRICTS = {  # English -> (Sinhala, region)
    "colombo": ("කොළඹ", "wc"), "gampaha": ("ගම්පහ", "wn"), "kalutara": ("කළුතර", "ws"),
    "kandy": ("මහනුවර", "c"), "matale": ("මාතලේ", "c"), "nuwara eliya": ("නුවරඑළිය", "c"),
    "galle": ("ගාල්ල", "s"), "matara": ("මාතර", "s"), "hambantota": ("හම්බන්තොට", "s"),
    "jaffna": ("යාපනය", "n"), "kilinochchi": ("කිලිනොච්චිය", "n"), "mannar": ("මන්නාරම", "n"),
    "vavuniya": ("වවුනියාව", "n"), "mullaitivu": ("මුලතිව්", "n"), "mullaithivu": ("මුලතිව්", "n"), "batticaloa": ("මඩකලපුව", "e"),
    "ampara": ("අම්පාර", "e"), "trincomalee": ("ත්‍රිකුණාමලය", "e"), "kurunegala": ("කුරුණෑගල", "nw"),
    "puttalam": ("පුත්තලම", "nw"), "anuradhapura": ("අනුරාධපුරය", "nc"), "polonnaruwa": ("පොළොන්නරුව", "nc"),
    "badulla": ("බදුල්ල", "u"), "monaragala": ("මොණරාගල", "u"), "moneragala": ("මොණරාගල", "u"),
    "ratnapura": ("රත්නපුරය", "sab"), "rathnapura": ("රත්නපුරය", "sab"), "kegalle": ("කෑගල්ල", "sab"),
}
TOWNS = {  # English -> (Sinhala, district)
    "kalmunai": ("කල්මුණේ", "ampara"), "akkaraipattu": ("අක්කරෙයිපත්තුව", "ampara"),
    "dehiattakandiya": ("දෙහිඅත්තකණ්ඩිය", "ampara"), "pottuvil": ("පොතුවිල්", "ampara"),
    "mahiyanganaya": ("මහියංගනය", "badulla"), "bandarawela": ("බණ්ඩාරවෙල", "badulla"),
    "welimada": ("වැලිමඩ", "badulla"), "haputale": ("හපුතලේ", "badulla"), "wellawaya": ("වැල්ලවාය", "monaragala"),
    "bibile": ("බිබිල", "monaragala"), "embilipitiya": ("ඇඹිලිපිටිය", "ratnapura"),
    "balangoda": ("බලංගොඩ", "ratnapura"), "pelmadulla": ("පැල්මඩුල්ල", "ratnapura"),
    "avissawella": ("අවිස්සාවේල්ල", "colombo"), "homagama": ("හෝමාගම", "colombo"),
    "moratuwa": ("මොරටුව", "colombo"), "dehiwala": ("දෙහිවල", "colombo"), "ratmalana": ("රත්මලාන", "colombo"),
    "kotte": ("කෝට්ටේ", "colombo"), "maharagama": ("මහරගම", "colombo"), "kaduwela": ("කඩුවෙල", "colombo"),
    "negombo": ("මීගමුව", "gampaha"), "ja-ela": ("ජා-ඇල", "gampaha"), "kelaniya": ("කැලණිය", "gampaha"),
    "wattala": ("වත්තල", "gampaha"), "minuwangoda": ("මිනුවන්ගොඩ", "gampaha"), "panadura": ("පානදුර", "kalutara"),
    "horana": ("හොරණ", "kalutara"), "beruwala": ("බේරුවල", "kalutara"), "matugama": ("මතුගම", "kalutara"),
    "peradeniya": ("පේරාදෙණිය", "kandy"), "gampola": ("ගම්පොළ", "kandy"), "katugastota": ("කටුගස්තොට", "kandy"),
    "kundasale": ("කුණ්ඩසාලේ", "kandy"), "digana": ("දිගන", "kandy"), "dambulla": ("දඹුල්ල", "matale"),
    "hatton": ("හැටන්", "nuwara eliya"), "talawakele": ("තලවාකැලේ", "nuwara eliya"),
    "hikkaduwa": ("හික්කඩුව", "galle"), "ambalangoda": ("අම්බලන්ගොඩ", "galle"), "elpitiya": ("ඇල්පිටිය", "galle"),
    "akuressa": ("අකුරැස්ස", "matara"), "weligama": ("වැලිගම", "matara"), "tangalle": ("තංගල්ල", "hambantota"),
    "tissamaharama": ("තිස්සමහාරාමය", "hambantota"), "ambalantota": ("අම්බලන්තොට", "hambantota"),
    "point pedro": ("පේදුරුතුඩුව", "jaffna"), "chavakachcheri": ("චාවකච්චේරිය", "jaffna"),
    "kinniya": ("කින්නියා", "trincomalee"), "kantale": ("කන්තලේ", "trincomalee"), "muttur": ("මුතූර්", "trincomalee"),
    "eravur": ("එරාවූර්", "batticaloa"), "valaichchenai": ("වාලච්චේන", "batticaloa"),
    "kattankudy": ("කාත්තන්කුඩි", "batticaloa"), "kuliyapitiya": ("කුලියාපිටිය", "kurunegala"),
    "wariyapola": ("වාරියපොළ", "kurunegala"), "nikaweratiya": ("නිකවැරටිය", "kurunegala"),
    "chilaw": ("හලාවත", "puttalam"), "wennappuwa": ("වෙන්නප්පුව", "puttalam"), "kalpitiya": ("කල්පිටිය", "puttalam"),
    "medawachchiya": ("මැදවච්චිය", "anuradhapura"), "kekirawa": ("කැකිරාව", "anuradhapura"),
    "thambuttegama": ("තඹුත්තේගම", "anuradhapura"), "kaduruwela": ("කදුරුවෙල", "polonnaruwa"),
    "hingurakgoda": ("හිඟුරක්ගොඩ", "polonnaruwa"), "medirigiriya": ("මැදිරිගිරිය", "polonnaruwa"),
    "mawanella": ("මාවනැල්ල", "kegalle"), "warakapola": ("වරකාපොළ", "kegalle"), "ruwanwella": ("රුවන්වැල්ල", "kegalle"),
    "aluthgama": ("අලුත්ගම", "kalutara"), "mathugama": ("මතුගම", "kalutara"), "agalawatta": ("අගලවත්ත", "kalutara"),
    "aththanagalla": ("අත්තනගල්ල", "gampaha"), "paliyagoda": ("පෑලියගොඩ", "gampaha"),
    "peliyagoda": ("පෑලියගොඩ", "gampaha"), "polgahawela": ("පොල්ගහවෙල", "kurunegala"),
    "pothuhera": ("පොතුහැර", "kurunegala"), "alawwa": ("අලව්ව", "kurunegala"), "anamaduwa": ("ආනමඩුව", "puttalam"),
    "wilgamuwa": ("විල්ගමුව", "matale"), "laggala": ("ලග්ගල", "matale"), "ambatale": ("අඹතලේ", "colombo"),
    "battaramulla": ("බත්තරමුල්ල", "colombo"), "jayawadanagama": ("ජයවඩනගම", "colombo"),
    "sooriyawewa": ("සූරියවැව", "hambantota"), "ranna": ("රන්න", "hambantota"), "kataragama": ("කතරගම", "monaragala"),
    "ahangama": ("අහංගම", "galle"), "gallella": ("ගල්ලැල්ල", "polonnaruwa"),
    "thambuthegama": ("තඹුත්තේගම", "anuradhapura"), "haragama": ("හාරගම", "kandy"),
    "pathadumbara": ("පාතදුම්බර", "kandy"), "pahathadumbara": ("පාතදුම්බර", "kandy"),
    "kotmale": ("කොත්මලේ", "nuwara eliya"), "hettipola": ("හෙට්ටිපොළ", "kurunegala"),
}
REGION_WORDS = {"western central": "wc", "western north": "wn", "western south": "ws", "north central": "nc",
                "north western": "nw", "north-western": "nw", "north-central": "nc", "central": "c", "southern": "s",
                "south": "s", "sabaragamuwa": "sab", "uva": "u", "eastern": "e", "east": "e", "northern": "n"}


def _find_place(text: str | None):
    """(English place, Sinhala, region key) of the first district or town named in the text."""
    t = (text or "").lower()
    if not t:
        return None
    hits = []
    for table, is_town in ((TOWNS, True), (DISTRICTS, False)):
        for en in table:
            m = re.search(r"\b" + re.escape(en) + r"\b", t)
            if m:
                si = table[en][0]
                region = DISTRICTS[table[en][1]][1] if is_town else table[en][1]
                hits.append((m.start(), -len(en), en, si, region))
    if not hits:
        return None
    _pos, _l, en, si, region = sorted(hits)[0]
    return en, si, region


def place_si(text: str | None) -> str | None:
    p = _find_place(text)
    if p:
        return p[1]
    w = (text or "").strip()
    return " ".join(phonetic(x) for x in w.split()) if w else None


def region_key(*texts) -> str | None:
    for t in texts:
        low = (t or "").lower()
        for words, key in sorted(REGION_WORDS.items(), key=lambda kv: -len(kv[0])):
            if re.search(r"\b" + re.escape(words) + r"\b", low) and ("rsc" in low or "region" in low):
                return key
        p = _find_place(t)
        if p:
            return p[2]
    return None


def region_label(key: str) -> str:
    return f"නියෝජ්‍ය සාමාන්‍යාධිකාරී ({REGIONS[key]})"


def region_choices() -> list[str]:
    return [region_label(k) for k in REGIONS]


def region_si(*texts) -> str | None:
    """The regional DGM for a work place / project: 'Ampara' → 'නියෝජ්‍ය සාමාන්‍යාධිකාරී (නැගෙනහිර)'."""
    k = region_key(*texts)
    return region_label(k) if k else None


# who heads an O&M office, from the words of the work place (otherwise the manager)
OFFICE_HEADS = [(r"\bregional\s+manager\b|\brm\b", "ප්‍රාදේශීය කළමනාකරු"),
                (r"\boic\b|officer\s+in\s+charge", "භාර නිලධාරී"),
                (r"\bae\b|area\s+engineer", "ප්‍රදේශ ඉංජිනේරු"), (r"\bde\b|district\s+engineer", "දිස්ත්‍රික් ඉංජිනේරු")]


def office_si(*texts) -> str | None:
    """The office attached to: 'Ampara' → 'කළමනාකරු (අම්පාර)', 'OIC (Kaduwela)' → 'භාර නිලධාරී (කඩුවෙල)'."""
    for t in texts:
        p = _find_place(t)
        if p:
            head = next((si for pat, si in OFFICE_HEADS if re.search(pat, (t or "").lower())), "කළමනාකරු")
            return f"{head} ({p[1]})"
    return None


def office_choices() -> list[str]:
    return [f"කළමනාකරු ({si})" for si, _r in DISTRICTS.values()] + [f"කළමනාකරු ({si})" for si, _d in TOWNS.values()]


# ------------------------------------------------------------------------------------------------ projects
PROJECT_WORDS = [  # phrases are matched before the words in them
    ("additional general manager", "අතිරේක සාමාන්‍යාධිකාරී"), ("assistant general manager", "සහකාර සාමාන්‍යාධිකාරී"),
    ("deputy general manager", "නියෝජ්‍ය සාමාන්‍යාධිකාරී"), ("general manager", "සාමාන්‍යාධිකාරී"),
    ("regional manager", "ප්‍රාදේශීය කළමනාකරු"), ("regional support centre", "ප්‍රාදේශීය සහාය මධ්‍යස්ථානය"),
    ("addl gm", "අතිරේක සාමාන්‍යාධිකාරී"), ("head office", "ප්‍රධාන කාර්යාලය"), ("water for all", "සැමට ජලය"),
    ("waste water", "අපජල"), ("wastewater", "අපජල"), ("house connection", "නිවාස සම්බන්ධතා"),
    ("energy saving", "බලශක්ති ඉතිරි කිරීමේ"), ("corporate planning", "ආයතනික සැලසුම්"),
    ("non revenue water reduction", "ආදායම් නොලබන ජලය අඩු කිරීමේ"), ("nrw reduction", "ආදායම් නොලබන ජලය අඩු කිරීමේ"),
    ("non revenue water", "ආදායම් නොලබන ජල"), ("kalu ganga", "කළු ගඟ"),
    ("north central", "උතුරු මැද"), ("north western", "වයඹ"), ("western central", "බස්නාහිර මධ්‍යම"),
    ("western south", "බස්නාහිර දකුණ"), ("western north", "බස්නාහිර උතුර"),
    ("water supply and sanitation", "ජල සම්පාදන හා සනීපාරක්ෂක"), ("water supply", "ජල සම්පාදන"),
    # abbreviations used in NWSDB project and office names
    ("iwsp", "ඒකාබද්ධ ජල සම්පාදන ව්‍යාපෘතිය"), ("wssp", "ජල සම්පාදන හා සනීපාරක්ෂක ව්‍යාපෘතිය"),
    ("wsp", "ජල සම්පාදන ව්‍යාපෘතිය"), ("wss", "ජල සම්පාදන යෝජනා ක්‍රමය"), ("rsc", "ප්‍රාදේශීය සහාය මධ්‍යස්ථානය"),
    ("pmu", "ව්‍යාපෘති කළමනාකරණ ඒකකය"), ("dgm", "නියෝජ්‍ය සාමාන්‍යාධිකාරී"), ("agm", "සහකාර සාමාන්‍යාධිකාරී"),
    ("gm", "සාමාන්‍යාධිකාරී"), ("oic", "භාර නිලධාරී"), ("ae", "ප්‍රදේශ ඉංජිනේරු"), ("de", "දිස්ත්‍රික් ඉංජිනේරු"),
    ("ce", "ප්‍රධාන ඉංජිනේරු"), ("nrw", "ආදායම් නොලබන ජල"), ("addl", "අතිරේක"),
    ("manager", "කළමනාකරු"), ("office", "කාර්යාලය"), ("unit", "ඒකකය"), ("division", "අංශය"), ("section", "අංශය"),
    ("chairman", "සභාපති"), ("planning", "සැලසුම්"), ("designs", "නිර්මාණ"), ("design", "නිර්මාණ"),
    ("monitoring", "අධීක්ෂණ"), ("procurement", "ප්‍රසම්පාදන"), ("production", "නිෂ්පාදන"),
    ("management", "කළමනාකරණ"), ("mapping", "සිතියම්කරණ"), ("package", "පැකේජය"), ("city", "නගර"),
    ("ganga", "ගඟ"), ("intergrated", "ඒකාබද්ධ"), ("of", ""), ("&", "හා"),
    ("southern", "දකුණු"), ("northern", "උතුරු"), ("eastern", "නැගෙනහිර"), ("western", "බස්නාහිර"),
    ("uva", "ඌව"), ("sabaragamuwa", "සබරගමුව"),
    ("integrated", "ඒකාබද්ධ"), ("greater", "මහා"), ("rural", "ග්‍රාමීය"), ("urban", "නාගරික"),
    ("town", "නගර"), ("district", "දිස්ත්‍රික්"), ("phase", "අදියර"), ("stage", "අදියර"), ("scheme", "යෝජනා ක්‍රමය"),
    ("project", "ව්‍යාපෘතිය"), ("sewerage", "මලාපවහන"), ("drainage", "ජලාපවහන"), ("sanitation", "සනීපාරක්ෂක"),
    ("rehabilitation", "ප්‍රතිසංස්කරණ"), ("augmentation", "ධාරිතා වර්ධන"), ("expansion", "ව්‍යාප්ති"),
    ("improvement", "වැඩිදියුණු කිරීමේ"), ("reduction", "අඩු කිරීමේ"), ("funded", "අරමුදල් සපයන"), ("treatment plant", "පිරිපහදු මධ්‍යස්ථානය"), ("and", "හා"),
    ("for", "සඳහා"), ("o&m", "මෙහෙයුම් හා නඩත්තු"), ("region", "කලාපය"), ("regional", "ප්‍රාදේශීය"),
    ("valley", "නිම්න"), ("coastal", "වෙරළබඩ"), ("hills", "කඳුකර"), ("north", "උතුරු"), ("south", "දකුණු"),
    ("east", "නැගෙනහිර"), ("west", "බටහිර"), ("central", "මධ්‍යම"), ("new", "නව"), ("water", "ජල"),
    ("supply", "සම්පාදන"), ("i", "I"), ("ii", "II"), ("iii", "III"), ("iv", "IV"), ("v", "V"),
]


def project_si(name: str | None) -> str | None:
    """'Ampara Integrated Water Supply Project – Phase III' → 'අම්පාර ඒකාබද්ධ ජල සම්පාදන ව්‍යාපෘතිය – අදියර III'."""
    if not name or not name.strip():
        return None
    words = re.findall(r"[A-Za-z&]+|\d+|[–\-/,()]", re.sub(r"[’']s\b", "", name))
    out, i = [], 0
    low = [w.lower() for w in words]
    phrases = sorted(PROJECT_WORDS, key=lambda t: -len(t[0].split()))
    while i < len(words):
        done = False
        for en, si in phrases:
            parts = en.split()
            if low[i:i + len(parts)] == parts:
                out.append(si)
                i += len(parts)
                done = True
                break
        if done:
            continue
        w = words[i]
        two = " ".join(low[i:i + 2])
        if two in DISTRICTS or two in TOWNS:
            out.append((DISTRICTS.get(two) or TOWNS.get(two))[0])
            i += 2
            continue
        if low[i] in DISTRICTS or low[i] in TOWNS:
            out.append((DISTRICTS.get(low[i]) or TOWNS.get(low[i]))[0])
        elif re.fullmatch(r"\d+|[–\-/,()]", w):
            out.append(w)
        elif w.isupper() and len(w) <= 5:              # an abbreviation, letter by letter: ADB → ඒ.ඩී.බී.
            letters = list(w)
            while len(w) == 1 and i + 1 < len(words) and len(words[i + 1]) == 1 and words[i + 1].isupper():
                i += 1                                 # "A F D" → ඒ.එෆ්.ඩී.
                letters.append(words[i])
            out.append(".".join(INITIALS.get(ch, ch) for ch in letters) + ".")
        else:
            out.append(phonetic(w))
        i += 1
    s = " ".join(x for x in out if x)
    s = re.sub(r"\s+([,)])", r"\1", re.sub(r"\(\s+", "(", s))
    s = re.sub(r"\((උතුරු|දකුණු)\)", lambda m: f"({m.group(1)[:-1]})", s)      # (North) → (උතුර)
    s = re.sub(r"අදියර ([IVX]+)\b", r"\1 අදියර", s)                              # Phase II → II අදියර
    return re.sub(r"(පුර)ය(?= [^\s(])", r"\1", s)                                  # අනුරාධපුර උතුරු …


_SIGNS = set("්ාැෑිීුූෘෙේෛොෝෞංඃ" + ZWJ)


def _first_letter(word: str) -> str:
    """First letter with its vowel sign and joined letters: 'ව්‍යාපෘතිය' → 'ව්‍යා', 'සම්පාදන' → 'ස'."""
    out = word[:1]
    i = 1
    while i < len(word) and (word[i] in _SIGNS or (out.endswith(HAL + ZWJ))):
        if word[i] == HAL and not (i + 1 < len(word) and word[i + 1] == ZWJ):
            break
        out += word[i]
        i += 1
    return out


def short_si(name_si_text: str | None) -> str | None:
    """Sinhala short form from the first letters: 'සාම්පල් නිම්න ජල සම්පාදන ව්‍යාපෘතිය' → 'සා.නි.ජ.ස.ව්‍යා.'"""
    if not name_si_text:
        return None
    parts = []
    for w in name_si_text.split():
        w = w.strip("()–-,/")
        if not w or w in ("හා", "සහ"):                 # "and" is left out of short forms
            continue
        if re.fullmatch(r"[IVX]+|\d+", w):
            parts.append(w)
        elif "." in w:                                 # already short: කේ.ආර්.බී.
            parts.append(w.strip("."))
        elif "඀" <= w[0] <= "෿":
            parts.append(_first_letter(w))
    return ".".join(parts) + "." if parts else None


# ------------------------------------------------------------------------------------------------ in the program
def suggest_for(emp: dict, project: dict | None = None, db=None) -> dict:
    """Sinhala values the records can give for one staff member (only the ones that are missing)."""
    out = {}
    if not emp.get("name_si"):
        v = name_si(emp.get("name"))
        if v:
            out["name_si"] = v
    if not emp.get("designation_si"):
        v = (db.sinhala_designation(emp.get("designation")) if db else None) or designation_si(emp.get("designation"))
        if v:
            out["designation_si"] = v
    return out


def fill_missing(main):
    """Data & work page action: shows the Sinhala names and designations the program would write, for every
    active staff member who has none, lets the officer correct them, and saves them."""
    from .sinhala_dialog import SinhalaFillDialog
    d = SinhalaFillDialog(main)
    if d.rows:
        d.exec()
    else:
        from .dialogs import info
        info(main, "Sinhala details", "Every active staff member already has a Sinhala name and designation.")
