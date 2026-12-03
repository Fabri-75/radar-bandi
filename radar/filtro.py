"""Decide se un avviso riguarda l'attività e perché."""
import re
from .testo import semplice


RE_ATTO = re.compile(r"avvis|bando|bandi\b|selezion|reclutament|manifestazion\w* (?:di )?interess|indagine|affidament|determin|"
                     r"decisione a contrarre|incaric|procedura|preventiv|contribut|patrocini|convenzion|\bcig\b|decreto|sponsor|"
                     r"candidatur|elenco (?:di )?operatori|albo (?:dei )?fornitori|concession|esperti?\b|co-?progettazione|call\b|invito|"
                     r"proposte progettuali|richiesta di offerta|\brdo\b|servizio di|servizi di|realizzazione")


# Il titolo annuncia un'opportunità ancora aperta (non un atto già deciso)
RE_OPP = re.compile(r"avvis|bando|bandi\b|selezion|reclutament|manifestazion\w* (?:di )?interess|indagine (?:di )?mercato|candidatur|"
                    r"\bcall\b|open call|invito a (?:presentare|partecipare)|proposte|richiesta di (?:preventiv|offert|proposte)|"
                    r"ricerca (?:di )?(?:esperti|espert|associazion|operatori|soggetti|artisti|compagnie|professionisti|figure)|"
                    r"procedura (?:comparativa|negoziata|aperta|selettiva)|co-?progettazione|elenco (?:di |degli )?(?:operatori|esperti|fornitori)|"
                    r"albo (?:dei |degli )?(?:fornitori|esperti|operatori)|esperti? (?:estern|interno|per)|cercasi|si cercano|gara|\brdo\b|trattativa")
# Determine e delibere: scartate, tranne quando il titolo dice che contengono un avviso
RE_ATTO_INTERNO = re.compile(r"\b(?:determin[ae]|determinazion\w*|delibera|deliberazion\w*)\b")
RE_ATTO_CON_AVVISO = re.compile(r"\be avviso|avviso (?:pubblico )?(?:di |per (?:la |il |l.)?)?(?:selezion|reclutament|individuazion|reperimento|manifestazion|indagine)"
                                r"|manifestazion\w* (?:di )?interess|indagine di mercato|proroga dei termini")
# Titoli vaghi per cui vale la pena cercare il mestiere nel testo: selezioni di esperti, progetti, laboratori, proposte
RE_TITOLO_ESPERTI = re.compile(r"espert|tutor|incaric|selezion|reclutament|reperimento|individuazion|progett|laborator|modul|percors|"
                               r"proposte|manifestazion\w* (?:di )?interess|indagine di mercato|ptof|piano estate|diritto allo studio|"
                               r"agenda (?:nord|sud)|\bpn\b|pnrr|dm ?\d|co-?progettazion|attivita (?:culturali|educative|extrascolastiche)")


class Filtro:
    def __init__(self, imp):
        def rx(lista):
            return [(p, re.compile(r"(?<![a-z])" + re.escape(semplice(p)))) for p in (lista or [])]
        temi = imp.get("temi") or {}
        if not temi and imp.get("parole_argomento"):
            temi = {"Argomenti": imp["parole_argomento"]}
        self.temi_rx = {nome: rx(parole) for nome, parole in temi.items()}
        self.arg = [x for regole in self.temi_rx.values() for x in regole]
        self.forma = rx(imp.get("parole_forma"))
        self.deboli = {semplice(x) for x in (imp.get("parole_deboli") or [])}
        self.escl = rx(imp.get("parole_escludi"))
        self.esito = rx(imp.get("parole_esito"))
        self.cpv = [str(c).strip() for c in (imp.get("cpv") or [])]
        self.mest = rx(imp.get("parole_mestiere"))
        self.mest_spec = rx(imp.get("parole_mestiere_specifiche"))

    @staticmethod
    def _trova(regole, s):
        return [p for p, r in regole if r.search(s)]

    def scartato(self, titolo):
        """Parola da escludere nel titolo -> motivo, altrimenti None."""
        s = semplice(titolo)
        t = self._trova(self.escl, s)
        if t and RE_ATTO_CON_AVVISO.search(s):
            t = [x for x in t if not RE_ATTO_INTERNO.fullmatch(semplice(x))]
        return t[0] if t else None

    def mestiere(self, testo):
        """Parole del mestiere (teatro, spettacolo, letture...) presenti nel testo."""
        return self._trova(self.mest, semplice(testo))

    def mestiere_testo(self, testo):
        """Nel testo lungo (PDF): servono due parole diverse o una molto specifica."""
        s = semplice(testo)
        spec = self._trova(self.mest_spec, s)
        tutte = list(dict.fromkeys(spec + self._trova(self.mest, s)))
        return tutte if spec or len(tutte) >= 2 else []

    def titolo_esperti(self, titolo):
        return bool(RE_TITOLO_ESPERTI.search(semplice(titolo)))

    def opportunita(self, titolo):
        return bool(RE_OPP.search(semplice(titolo)))

    def argomenti(self, testo):
        return self._trova(self.arg, semplice(testo))

    def argomenti_forti(self, testo):
        """Come argomenti(), ma senza le parole generiche: per il testo degli allegati."""
        return [p for p in self.argomenti(testo) if semplice(p) not in self.deboli]

    def temi(self, testo):
        s = semplice(testo)
        return [nome for nome, regole in self.temi_rx.items() if any(r.search(s) for _, r in regole)]

    def forme(self, testo):
        return self._trova(self.forma, semplice(testo))

    def e_esito(self, titolo):
        return bool(self._trova(self.esito, semplice(titolo)))

    def generico(self, titolo):
        """Titolo vago (es. 'Avviso pubblico', 'Determina n. 123'): vale la pena leggere l'allegato."""
        s = semplice(titolo)
        return bool(self.forme(s)) or bool(re.search(r"determin|decreto|avviso|bando|incaric|espert|selezion|reclutament|manifestazion|indagine|affidament|procedura|preventiv|progett|contribut|patrocini|convenzion", s))

    def e_atto(self, titolo):
        """Il titolo descrive un'opportunità o un atto (avviso, bando, affidamento...), non una notizia o un evento."""
        return bool(RE_ATTO.search(semplice(titolo))) or bool(self.forme(titolo))

    def cpv_utile(self, cpv):
        c = re.sub(r"\D", "", str(cpv or ""))
        return any(c.startswith(x) for x in self.cpv) if c else False
