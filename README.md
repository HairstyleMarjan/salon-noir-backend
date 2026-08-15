# Salon Noir — gedeelde boekingsagenda

Een werkend prototype van het "echte" boekingssysteem: één centrale database
die zowel de publieke boekingspagina (`boeken.html`) als het interne
baliescherm (`balie.html`) gebruiken. Een boeking — online of aan de balie —
bezet een tijdslot meteen voor iedereen; annuleren maakt het meteen weer vrij.
Kappers kunnen per klant een behandelgeschiedenis bijhouden (allergieën,
kleurcodes, tondeuse-standjes).

Dit document heeft twee delen:
1. **Gratis hosten, zodat de salon gewoon een link opent** (geen terminal
   nodig, alleen klikken in je browser) — dit is de aanbevolen route.
2. Lokaal testen op je eigen computer (technische appendix, alleen nodig als
   je zelf aan de code wilt sleutelen).

---

## Deel 1 — Gratis hosten (aanbevolen, alleen klikken)

Je hebt hiervoor drie gratis accounts nodig: **GitHub** (bewaart de
bestanden), **Supabase** (de database die alles onthoudt) en **Render** (het
"brein" dat continu draait). Alle drie zijn gratis voor dit gebruik. Geen
terminal nodig — alles gaat via de browser.

### Stap A — Database aanmaken (Supabase)

1. Ga naar [supabase.com](https://supabase.com) en maak een gratis account.
2. Klik op **New project**. Geef het een naam (bv. "salon-noir") en kies een
   wachtwoord voor de database — bewaar dit wachtwoord goed.
3. Zodra het project klaar is: klik bovenin op de knop **Connect**.
4. Kies de optie **Session pooler** (werkt het meest betrouwbaar vanaf gratis
   hosting) en kopieer de connectiestring die daar staat. Die ziet er ongeveer
   zo uit:
   `postgresql://postgres.xxxx:[JOUW-WACHTWOORD]@aws-...pooler.supabase.com:5432/postgres`
5. Vervang `[JOUW-WACHTWOORD]` in die tekst door het wachtwoord dat je in
   stap 2 hebt gekozen. Bewaar deze volledige regel — die heb je zo nodig.

*(Let op: gratis Supabase-projecten kunnen na een week zonder gebruik even
"pauzeren"; de eerste keer laden na een lange stilte kan dan een paar seconden
extra duren. Voor een salon die dagelijks boekingen krijgt is dat in de
praktijk geen probleem.)*

### Stap B — Bestanden op GitHub zetten

1. Ga naar [github.com](https://github.com) en maak een gratis account (of log
   in als je er al een hebt).
2. Klik rechtsboven op **+** → **New repository**. Geef het een naam (bv.
   `salon-noir-backend`) en klik **Create repository**.
3. Klik op de link **uploading an existing file** (of **Add file → Upload
   files**).
4. Sleep alle bestanden en mappen uit de uitgepakte zip (dus `main.py`,
   `db.py`, `requirements.txt`, `render.yaml`, `Procfile`, de map `static/`,
   dit `README.md`) in het uploadvak, en klik **Commit changes**.

### Stap C — Live zetten (Render)

1. Ga naar [render.com](https://render.com) en maak een gratis account (dit
   kan met je GitHub-account, dat scheelt een stap).
2. Klik op **New** → **Blueprint**.
3. Koppel je GitHub-account (indien nog niet gedaan) en selecteer de
   repository die je in stap B hebt aangemaakt.
4. Render herkent automatisch het bestand `render.yaml` uit deze map en laat
   zien welke dienst het gaat aanmaken. Bij het veld **DATABASE_URL** plak je
   de connectiestring uit stap A.
5. Klik op **Deploy Blueprint**. Na een paar minuten bouwen krijg je een link
   zoals `https://salon-noir-backend.onrender.com`.

### Stap D — Testen

Open:
- `https://salon-noir-backend.onrender.com/boeken.html` — de klant-pagina
- `https://salon-noir-backend.onrender.com/balie.html` — het baliescherm

Zet ze naast elkaar (of open er één op je telefoon) en boek iets aan de balie
— je ziet het tijdslot binnen enkele seconden verdwijnen bij de klantpagina.
Dit zijn nu **echte, blijvende links** — niemand hoeft nog iets te "aanzetten",
dat doet Render voortaan zelf, 24/7.

Loop je vast in een van deze stappen (een knop heet net iets anders, een
foutmelding), stuur me gerust een screenshot — dan help ik je er doorheen.

---

## Deel 2 — Lokaal testen (technische appendix)

Wil je zelf aan de code sleutelen en eerst lokaal uitproberen voordat je live
gaat? Dat kan zonder Supabase — dan gebruikt het automatisch een lokaal
bestand (`salon.db`) in plaats van een echte database.

```bash
pip install -r requirements.txt
python main.py
```

Ga daarna naar `http://localhost:8000/boeken.html` en
`http://localhost:8000/balie.html`. Zolang dit terminalvenster openstaat,
werkt het — sluit je het af, dan stopt het. Dat is precies waarom Deel 1
(hosten) de manier is waarop de salon het straks moet gebruiken.

## Hoe dubbele boekingen worden voorkomen

Elke boeking (online én balie) gaat via dezelfde `POST /api/appointments`.
Vlak voor het wegschrijven checkt de server nogmaals of het tijdslot voor die
kapper nog vrij is; is dat niet zo, dan krijgt de aanvrager een duidelijke
foutmelding in plaats van een dubbele afspraak — ook niet als twee mensen
op exact hetzelfde moment boeken.

## Wat er nog bij kan (vervolgstappen, apart te factureren)

1. **Instant updates i.p.v. elke 4 seconden verversen** — via een
   websocket/SSE-kanaal of Supabase's ingebouwde realtime-functie.
2. **Inloggen voor de balie** — nu is `balie.html` een open pagina; voor
   productie is een simpel personeelslogin (pincode of account per kapper)
   verstandig.
3. **Bevestigingsmail/sms** naar de klant, en/of een koppeling met Google
   Agenda voor de kappers.
4. **Eigen domeinnaam** in plaats van de gratis `onrender.com`-link (bv.
   `boeken.salonnoir.nl`) — dit regel je via Render's instellingen zodra de
   salon een domeinnaam heeft.
