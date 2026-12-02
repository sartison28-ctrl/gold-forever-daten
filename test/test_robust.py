"""#68 Test-Sperre (Alex 02.12.: „wieso taucht es immer wieder auf?“): Entscheidungen rechnen mit robusten Preisen (Regel #12).
Jede Stelle, die den Mindestpreis ("min") einer Stunde liest, braucht am Zeilenende eine Begründung
'# MINDESTPREIS-OK: <grund>' – sonst schlägt dieser Test fehl und es wird nicht ausgeliefert. Erlaubt ist der Mindestpreis nur,
wo wirklich „billigstes Angebot jetzt“ gemeint ist (Flip/Kauf-Meldung mit Menge) oder als vorsichtige Untergrenze."""
import os, re

DATEIEN = ["waechter.py", "melden.py", "verkaufen.py", "prognose.py", "fokus.py", "kennzahlen.py", "datendatei.py"]
MUSTER = re.compile(r"""(\[\s*["']min["']\s*\]|get\(\s*["']min["']|["']min["']\s*,\s*["']p10|F\[\s*["']min["']\s*\]|\(\s*["']p25["']\s*,\s*["']median["']\s*,\s*["']min["'])""")


def test_mindestpreis_nur_mit_begruendung():
    basis = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fehler = []
    for f in DATEIEN:
        p = os.path.join(basis, f)
        if not os.path.exists(p):
            continue
        for n, zeile in enumerate(open(p, encoding="utf-8"), 1):
            code = zeile.split("#", 1)[0] if "MINDESTPREIS-OK" not in zeile else ""
            if MUSTER.search(code):
                fehler.append(f"{f}:{n}: {zeile.strip()[:100]}")
    assert not fehler, "Mindestpreis ohne Begründung (Regel #12 robuste Preise):\n" + "\n".join(fehler)
