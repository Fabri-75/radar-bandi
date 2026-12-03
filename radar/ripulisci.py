"""Riapplica le regole attuali (impostazioni.yml) ai risultati già salvati, senza rifare la ricerca.
Uso: python -m radar.ripulisci"""
import glob
import json

import yaml

from .filtro import Filtro
from .indice import scrivi_indice
from .testo import frase_buona

DATI = "docs/dati"


def tieni(flt, r):
    t = r["titolo"]
    if flt.scartato(t):
        return False
    dal_sito = (r.get("fonti") or [{}])[0].get("nome", "sito").startswith("sito")
    if dal_sito and not flt.opportunita(t):
        return False
    if flt.mestiere(t):
        return True
    motivi = [m for m in r.get("motivi") or [] if not m.startswith("CPV")]
    if flt.titolo_esperti(t) and flt.mestiere_testo(" ".join(motivi)):
        return True
    return any(m.startswith("CPV") for m in r.get("motivi") or []) and bool(flt.argomenti(t))


def main():
    flt = Filtro(yaml.safe_load(open("impostazioni.yml", encoding="utf-8")))
    for f in sorted(glob.glob(f"{DATI}/??.json")):
        d = json.load(open(f, encoding="utf-8"))
        prima = len(d["righe"])
        d["righe"] = [r for r in d["righe"] if tieni(flt, r)]
        for r in d["righe"]:
            prima_s = r.get("sintesi") or []
            r["sintesi"] = [x for x in prima_s if frase_buona(x["testo"])]
            if len(r["sintesi"]) * 2 < len(prima_s):     # testo preso da una pagina-elenco: inaffidabile
                r["sintesi"] = []
        json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        print(f, prima, "->", len(d["righe"]))
    scrivi_indice(DATI)


if __name__ == "__main__":
    main()
