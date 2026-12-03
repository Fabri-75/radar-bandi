"""Estrazione di date, scadenze, importi e destinatari dai testi (pagine e PDF)."""
import io
import re
import unicodedata
from datetime import date

MESI = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7,
        "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
        "gen": 1, "feb": 2, "mar": 3, "apr": 4, "mag": 5, "giu": 6, "lug": 7, "ago": 8, "set": 9,
        "ott": 10, "nov": 11, "dic": 12}


def semplice(t):
    """Minuscolo, senza accenti, spazi compattati."""
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"(?<=[a-z])['’](?![a-z])", "", t.lower())   # MOBILITA' -> mobilita (apostrofo usato come accento)
    return re.sub(r"\s+", " ", t).strip()


_RE_NUM = re.compile(r"\b(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})\b")
_RE_ISO = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})")
_RE_LET = re.compile(r"\b(\d{1,2})(?:°|º)?\s+(" + "|".join(sorted(MESI, key=len, reverse=True)) + r")\.?\s+(\d{4})\b")


def _mk(g, m, a):
    try:
        a = int(a)
        if a < 100:
            a += 2000
        d = date(a, int(m), int(g))
        if 2015 <= d.year <= 2035:
            return d
    except ValueError:
        pass
    return None


def trova_date(t):
    """Tutte le date nel testo, con la loro posizione: [(pos, date)]."""
    s = semplice(t)
    out = []
    for m in _RE_NUM.finditer(s):
        d = _mk(m.group(1), m.group(2), m.group(3))
        if d:
            out.append((m.start(), d))
    for m in _RE_ISO.finditer(s):
        d = _mk(m.group(3), m.group(2), m.group(1))
        if d:
            out.append((m.start(), d))
    for m in _RE_LET.finditer(s):
        d = _mk(m.group(1), MESI[m.group(2)], m.group(3))
        if d:
            out.append((m.start(), d))
    return sorted(out)


_RE_SCAD = re.compile(
    r"(scadenz\w*|scade\b|entro (?:e non oltre )?(?:le ore|il|la data|e non oltre)|non oltre|termine (?:ultimo |perentorio )?(?:per|di|della|delle|entro)"
    r"|data (?:di )?(?:fine|chiusura)|termine di presentazione|pervenire entro|fino al|al giorno|presentazione delle (?:domande|candidature|offerte))")


def trova_scadenza(t, dopo=None):
    """Prima data che segue (entro ~160 caratteri) una parola di scadenza. None se non c'è."""
    s = semplice(t)
    date_ = trova_date(t)
    for m in _RE_SCAD.finditer(s):
        for pos, d in date_:
            if m.start() <= pos <= m.end() + 160:
                if dopo is None or d >= dopo:
                    return d
                break
    return None


_RE_EURO = re.compile(r"(?:€|euro|eur\.?)\s*([0-9]{1,3}(?:[.\s][0-9]{3})*(?:,[0-9]{1,2})?|[0-9]+(?:,[0-9]{1,2})?)"
                      r"|([0-9]{1,3}(?:\.[0-9]{3})*(?:,[0-9]{1,2})?)\s*(?:€|euro)")
_RE_IMP_CTX = re.compile(r"importo|base d.asta|compenso|corrispettivo|valore|budget|massimo|complessiv|lordo|onnicomprensiv|spesa|contributo|finanziament")


def trova_importo(t):
    """Importo più plausibile (vicino a parole come importo/compenso). Ritorna testo tipo '€ 2.500,00' o None."""
    s = semplice(t)
    migliori = []
    for m in _RE_EURO.finditer(s):
        num = (m.group(1) or m.group(2) or "").replace(" ", "")
        try:
            v = float(num.replace(".", "").replace(",", "."))
        except ValueError:
            continue
        if v < 50 or v > 5_000_000:
            continue
        ctx = s[max(0, m.start() - 120): m.start()]
        punti = 2 if _RE_IMP_CTX.search(ctx) else 0
        migliori.append((punti, -m.start(), v))
    if not migliori:
        return None
    migliori.sort(reverse=True)
    if migliori[0][0] == 0:
        return None
    v = migliori[0][2]
    return "€ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


DESTINATARI = [
    ("Associazioni / ETS", r"associazion\w* (?:culturali|di promozione|senza scopo|no.?profit)|enti del terzo settore|\bets\b|terzo settore|\baps\b|\bodv\b"),
    ("Cooperative", r"cooperativ\w* social\w*|cooperative\b"),
    ("Esperti / persone fisiche", r"persone fisiche|esperti esterni|esperto esterno|liberi professionisti|lavoratori autonomi|professionisti"),
    ("Operatori economici", r"operatori economici|imprese|ditte|societa"),
    ("Personale interno / altre scuole", r"personale interno|collaborazioni plurime|personale in servizio presso altre"),
]
_RE_CHI = re.compile(r"possono (?:partecipare|presentare|candidarsi)|sono ammess|rivolt[oa] a|riservat[oa] a|soggetti (?:ammessi|interessati|destinatari)|destinatari|requisiti di partecipazione|chi puo")


def trova_destinatari(t):
    s = semplice(t)
    pezzi = [s[m.start(): m.start() + 500] for m in _RE_CHI.finditer(s)]
    if not pezzi:
        return None
    zona = " ".join(pezzi)
    trovati = [nome for nome, rx in DESTINATARI if re.search(rx, zona)]
    if not trovati:
        return None
    if re.search(r"(esclusivamente|solo|unicamente|riservat[oa]) (?:a |ad |agli |alle )?(?:associazion|enti del terzo|ets)", zona):
        return "solo Associazioni / ETS"
    return ", ".join(trovati)


_RE_CIG = re.compile(r"\bcig\s*[:n.°]*\s*([0-9A-Z]{10})\b", re.I)


def trova_cig(t):
    m = _RE_CIG.search(t or "")
    return m.group(1).upper() if m else None


import threading
_OCR = threading.Semaphore(1)   # una lettura ottica alla volta: consuma molta memoria


def testo_pdf(dati, max_pagine=8):
    """Testo di un PDF (prime pagine): pdftotext, poi lettura ottica (OCR) per le scansioni.
    Tutto in programmi separati con tempo massimo: un PDF rovinato non può bloccare la ricerca."""
    import os
    import shutil
    import subprocess
    import sys
    import tempfile
    if len(dati) > 12_000_000:      # PDF enormi (planimetrie, scansioni pesanti): li salto
        return ""
    t = ""
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "a.pdf")
        open(f, "wb").write(dati)
        try:
            if shutil.which("pdftotext"):
                t = subprocess.run(["pdftotext", "-l", str(max_pagine), "-layout", f, "-"], capture_output=True,
                                   timeout=60).stdout.decode("utf-8", "replace")
            else:   # sul computer di sviluppo: pypdf in un processo separato
                codice = ("import sys;from pypdf import PdfReader;r=PdfReader(sys.argv[1]);"
                          f"print('\\n'.join((p.extract_text() or '') for p in r.pages[:{max_pagine}]))")
                t = subprocess.run([sys.executable, "-c", codice, f], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")
        except Exception:
            t = ""
        if len(t.strip()) < 200 and len(dati) < 6_000_000 and shutil.which("pdftoppm") and shutil.which("tesseract"):
            try:
                with _OCR:
                    subprocess.run(["pdftoppm", "-r", "150", "-scale-to", "1800", "-l", "2", "-gray", "-png", f,
                                    os.path.join(d, "p")], timeout=90, capture_output=True)
                    pezzi = []
                    for img in sorted(x for x in os.listdir(d) if x.endswith(".png")):
                        pezzi.append(subprocess.run(["tesseract", os.path.join(d, img), "-", "-l", "ita"], capture_output=True,
                                                    timeout=90, env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout.decode("utf-8", "replace"))
                if len("".join(pezzi).strip()) > len(t.strip()):
                    t = "\n".join(pezzi)
            except Exception:
                pass
    return t


# ---------------------------------------------------------------------------
# "In breve": frasi copiate tali e quali dal documento, una per voce.
# Nessun riassunto inventato: se una voce non si trova, non compare.
VOCI_SINTESI = [
    ("Cosa chiedono", r"ha (?:per|come) oggetto|\boggetto\b|intende (?:affidare|selezionare|individuare|acquisire|reperire|avvalersi|realizzare|promuovere)"
                      r"|si (?:intende|rende necessario) (?:acquisire|affidare|individuare|selezionare|reperire)|e indett|finalizzat\w+ a(?:ll)?|per la realizzazione d"
                      r"|per l.affidamento|per l.individuazione|manifestazion\w+ di interesse (?:per|a)"),
    ("Attività", r"laborator|spettacol|lettur\w* animat|concert|rassegna|percors\w+ (?:di|formativ|didattic)|incontri con|animazion|conferenz"),
    ("Per chi / quante ore", r"\b\d+\s*ore\b|\bore complessiv|classi (?:prime|seconde|terze|quarte|quinte)|alunni (?:della|delle|dell|di)|scuola (?:dell.infanzia|primaria|secondaria)|bambini|ragazzi|famiglie|cittadin"),
    ("Quando", r"\bdurata\b|nel periodo|\bperiodo\b|da svolgersi|si svolger|calendario|entro (?:il|la fine)|anno scolastico \d|a\.s\.? ?\d|estate \d{4}|mesi di"),
    ("Requisiti", r"requisiti|titoli (?:richiesti|di accesso|valutabili)|in possesso d|esperienza (?:documentata|pregressa|professionale|almeno|nel)|curricul"),
    ("Compenso", r"compenso|corrispettivo|importo (?:massimo|complessivo|a base|orario|lordo|previsto)|costo orario|retribuzion|contributo (?:massimo|di|pari)|€|\beuro\b"),
    ("Come partecipare", r"modalita di (?:presentazione|partecipazione|invio)|dovr\w+ pervenire|devono pervenire|(?:a mezzo|tramite|via|all.indirizzo) pec|posta elettronica certificata"
                         r"|piattaforma (?:sintel|mepa|telematica)|presentare (?:la propria )?(?:domanda|candidatura|offerta|proposta)"),
]
_RX_VOCI = [(n, re.compile(rx)) for n, rx in VOCI_SINTESI]
# premesse giuridiche delle determine: non dicono cosa si chiede
_RX_PREMESSA = re.compile(r"^(?:\d+[.)]\s*)?(?:vist[oaie]|richiamat|considerat|dato atto|preso atto|atteso|rilevat|ritenut|accertat|premess|in esecuzione|ai sensi"
                          r"|il dirigente|la dirigente|il responsabile|determina|decreta|di (?:stabilire|imputare|approvare|dare atto|nominare|individuare|pubblicare|trasmettere|procedere|impegnare|avviare))\w*")
_RX_ABBR = re.compile(r"(?:\b(?:n|nn|art|artt|co|comma|lett|pag|prot|d|lgs|dlgs|l|dm|dpr|sig|dott|prof|ecc|es|ss|rif|tel)\.|\b[A-Z]\.)$", re.I)
_RX_FRASI = re.compile(r"(?<=[.;!?])\s+(?=[A-ZÀ-Ý0-9«\"(])")


def _frasi(t):
    t = re.sub(r"-\n(?=[a-zà-ý])", "", t or "")             # parole spezzate a fine riga nei PDF
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t)
    for blocco in t.split("\n\n"):
        blocco = re.sub(r"\s*\n\s*", " ", blocco).strip()
        pezzi, buf = [], ""
        for f in _RX_FRASI.split(blocco):
            buf = (buf + " " + f) if buf else f
            if not _RX_ABBR.search(buf):     # "n. 20", "art. 5", "D.Lgs. 36": non è fine frase
                pezzi.append(buf)
                buf = ""
        if buf:
            pezzi.append(buf)
        for f in pezzi:
            f = f.strip(" -•·*•")
            if 35 <= len(f):
                yield f


def _taglia(f, pos, n=260):
    if len(f) <= n:
        return f
    ini = max(0, min(pos - 60, len(f) - n))
    pezzo = f[ini: ini + n]
    if ini > 0:
        pezzo = "…" + pezzo[pezzo.find(" ") + 1:]
    if ini + n < len(f):
        pezzo = pezzo[: pezzo.rfind(" ")] + "…"
    return pezzo


def frase_buona(f):
    """Scarta premesse giuridiche, righe di elenchi (molte date, "Terminato") e pezzi di tabelle dei PDF."""
    s = semplice(f.lstrip("…"))
    if _RX_PREMESSA.match(s) or len(re.findall(r"\d", s)) > len(s) / 4 or len(trova_date(f)) >= 2:
        return False
    return not re.search(r"[\uf000-\uf8ff\ufffd]|\bterminat[oa]\b", f, re.I)


def sintesi(*testi):
    """Fino a una frase per voce, copiata dal documento. Ritorna [{'voce':..,'testo':..}]."""
    out, usate = [], set()
    frasi = [f for t in testi if t for f in _frasi(t[:60000])]
    for nome, rx in _RX_VOCI:
        for f in frasi:
            s = semplice(f)
            if f in usate or len(f) > 450 or not frase_buona(f):
                continue
            m = rx.search(s)
            if m:
                out.append({"voce": nome, "testo": _taglia(f, m.start())})
                usate.add(f)
                break
    return out
