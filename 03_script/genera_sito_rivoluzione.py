import json
import re
import subprocess
import ast
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import openpyxl


ROOT = Path(__file__).resolve().parents[1]
SECTIONS_DIR = ROOT / "sezioni"
CSS_DIR = ROOT / "css"

HERO_IMAGE = "https://upload.wikimedia.org/wikipedia/commons/5/5d/Falcon_1_Flight_4_launch.jpg"
CSS_VERSION = "20260830-f13-f14"
FLIGHT15_DOSSIER = "../documenti%20per%20sito/spacex_starship_flight15_preparazione.html"
# Unica configurazione del countdown: usare sempre istanti UTC espliciti.
# La fine della finestra non prova che il razzo sia decollato.
FLIGHT15_WINDOW = {
    "start": "2026-11-13T22:45:00Z",
    "end": "2026-11-14T00:00:00Z",
    "article": "../documenti%20per%20sito/spacex_starship_flight15_ufficiale.html",
    "source": "https://www.spacex.com/launches/starship-flight-15",
    "checked": "2026-11-08",
}
# Starship Flight 16: riferimento NOTAM, NON un T-0 annunciato da SpaceX. Il countdown e
# separato dai lanci Falcon: non entra in agenda, manifesto, storico o conteggi.
# Per rinvii aggiornare il NOTAM fonte, "start", "end" (UTC) e "checked".
FLIGHT16_COUNTDOWN = {
    "start": "2026-12-20T21:00:00Z",
    "end": "2026-12-20T22:55:00Z",
    "checked": "2026-12-13",
    "note": ("Il timer indica l'apertura della prima finestra di sicurezza NOTAM, non l'ora del decollo. "
             "Il NOTAM A4573/26 sostituisce A4529/26: aree di pericolo per un lancio da Boca Chica "
             "il 20, 21, 22, 23, 28, 29 e 30 dicembre, 21:00–22:55 UTC (22:00–23:55 italiane). "
             "Il calendario è compatibile con un tentativo non prima del 20 dicembre, ma non ne garantisce l'esecuzione. "
             "Sul Pacifico, P6288/26 decorre dalle 23:45 UTC del 20: in Italia sono le 00:45 del 21, "
             "con termine della prima finestra alle 04:16. A0119/26 riguarda invece un rientro/ammaraggio "
             "di Flight 16 nell'Oceano Indiano il 20–26 dicembre, 21:08–23:30 UTC; A1608/26 un'area "
             "di rientro nel Pacifico il 21–27 dicembre, 06:27–09:52 UTC. Sono avvisi per zone e fasi "
             "diverse, non un unico intervallo di lancio e non ordini di chiusura di Highway 4 o della spiaggia."),
    "fcc_note": ("Le pratiche FCC riguardano le comunicazioni radio, non fissano il T-0 e non sostituiscono "
                 "la licenza FAA. Lo stato aggiornato della pratica 2050-EX-ST-2026 non è stato verificabile "
                 "direttamente: il portale FCC ha negato l'accesso alla consultazione. Non viene quindi "
                 "presentato come un nuovo via libera al lancio. T-0 ufficiale ancora da confermare."),
    "sources": (
        ("NOTAM A4573/26 · lancio", "https://notams.aim.faa.gov/notamSearch/createNotamPdf?transactionid=83410077"),
        ("P6288/26 · Pacifico", "https://notams.aim.faa.gov/notamSearch/createNotamPdf?transactionid=83403507"),
        ("A0119/26 · Oceano Indiano", "https://notams.aim.faa.gov/notamSearch/createNotamPdf?transactionid=83424225"),
        ("A1608/26 · Pacifico", "https://notams.aim.faa.gov/notamSearch/createNotamPdf?transactionid=83412360"),
        ("FCC ELS · ricerca pratiche", "https://apps.fcc.gov/oetcf/els/reports/GenericSearch.cfm"),
        ("SpaceX · lanci", "https://www.spacex.com/launches"),
    ),
}
# Starship Flight 17: data indicativa, NON un T-0 annunciato da SpaceX.
FLIGHT17_COUNTDOWN = {
    "start": "2027-01-26T23:00:00Z",
    "end": "2027-01-27T22:59:59Z",
    "checked": "2026-12-28",
    "note": ("Starship Flight 17 (Starlink Group 30-1) · primo lancio dalla Florida, LC-39A · "
             "NET 27 gennaio 2027 secondo la lista FAA/CADENA, data non confermata da SpaceX"),
}

ROME_TZ = ZoneInfo("Europe/Rome")
MONTHS_IT = {
    1: "gennaio",
    2: "febbraio",
    3: "marzo",
    4: "aprile",
    5: "maggio",
    6: "giugno",
    7: "luglio",
    8: "agosto",
    9: "settembre",
    10: "ottobre",
    11: "novembre",
    12: "dicembre",
}

MAIN_SECTIONS = [
    {
        "title": "SpaceX",
        "slug": "spacex",
        "status": "Attiva",
        "copy": "Cadenza Falcon, riuso, agenda lanci e sviluppo Starship.",
        "active": True,
    },
    {
        "title": "Blue Origin",
        "slug": "blue-origin",
        "status": "Archivio dei lanci",
        "copy": "Dai primi prototipi ai voli suborbitali di New Shepard e ai lanci orbitali di New Glenn.",
        "active": True,
    },
    {
        "title": "ULA",
        "slug": "ula",
        "status": "In costruzione",
        "copy": "Vulcan, sicurezza nazionale e transizione dalla stagione Atlas/Delta.",
    },
    {
        "title": "Electron Lab",
        "slug": "electron-lab",
        "status": "Attiva",
        "copy": "Il programma Electron di Rocket Lab: agenda dei prossimi voli e statistiche complete.",
        "active": True,
    },
    {
        "title": "Arianespace",
        "slug": "arianespace",
        "status": "In costruzione",
        "copy": "Ariane 6, Vega C e la ricerca europea di autonomia d'accesso.",
    },
    {
        "title": "Cina",
        "slug": "cina",
        "status": "In costruzione",
        "copy": "Lunga Marcia, stazione spaziale, Luna e nuovo ecosistema commerciale.",
    },
]

THEME_SECTIONS = [
    {
        "title": "Luna",
        "slug": "luna",
        "status": "In costruzione",
        "copy": "Artemis, lander commerciali, basi, risorse e competizione geopolitica.",
    },
    {
        "title": "Marte",
        "slug": "marte",
        "status": "In costruzione",
        "copy": "Dalla retorica della colonizzazione alle tecnologie davvero necessarie.",
    },
    {
        "title": "Infrastrutture orbitali",
        "slug": "infrastrutture-orbitali",
        "status": "In costruzione",
        "copy": "Stazioni private, rifornimento, cargo, servicing e logistica in orbita.",
    },
    {
        "title": "Cronologia",
        "slug": "cronologia",
        "status": "In costruzione",
        "copy": "Una linea del tempo per seguire la rivoluzione spaziale senza perdere il filo.",
    },
]

UTILITY_SECTIONS = [
    {
        "title": "Lanci imminenti",
        "slug": "lanci-imminenti",
        "status": "Attiva",
        "copy": "Agenda SpaceX con countdown e fonti missione.",
    },
    {
        "title": "Storico lanci",
        "slug": "storico-lanci",
        "status": "Attiva",
        "copy": "Dashboard Falcon: cadenza, famiglie, pad e recupero booster.",
    },
    {
        "title": "Starship",
        "slug": "starship",
        "status": "Attiva",
        "copy": "Sviluppo Starship, voli integrati e temi tecnici principali.",
    },
    {
        "title": "Pad di lancio",
        "slug": "pad-di-lancio",
        "status": "Attiva",
        "copy": "Mappa dei complessi SpaceX, schede operative e infografiche dei pad.",
    },
    {
        "title": "Localita SpaceX",
        "slug": "localita-spacex",
        "status": "Attiva",
        "copy": "Mappa delle principali localita SpaceX negli Stati Uniti, inclusa Starbase Louisiana annunciata e non ancora operativa.",
    },
    {
        "title": "Vedere un lancio da SLC-40",
        "slug": "guida-lancio-slc40",
        "status": "Attiva",
        "copy": "Guida pratica per organizzare il viaggio, scegliere il punto di osservazione e gestire rinvii e logistica.",
    },
]

PLACEHOLDER_SECTIONS = MAIN_SECTIONS + THEME_SECTIONS

# Sezioni di primo livello fuori dalle compagnie (nav globale, non griglia home compagnie).
NAV_UTILITY_SECTIONS = [
    {
        "title": "Notizie",
        "slug": "notizie",
        "status": "Attiva",
        "copy": "Archivio delle notizie del sito: dossier e aggiornamenti con data.",
        "active": True,
    },
]

# Archivio notizie del sito (ordine: piu recenti prima). date ISO per ordinamento.
# breaking=True + company: mostra anche come Breaking news sulla pagina compagnia (mai in home).
SITE_NEWS = [
    {
        "date": "2027-01-01",
        "date_label": "1 gennaio 2027",
        "tag": "SpaceX · Intelligenza artificiale",
        "title": "SpaceX lancia Grok 5: la sfida ai modelli di OpenAI, Google e Anthropic",
        "summary": "SpaceX Super Intelligence apre la beta di Grok 5: 60 punti sull’indice di Artificial Analysis, primo posto sui test di ingegneria di SpaceX e Tesla, prezzi API di 2 e 6 dollari per milione di token, scontati del 50% durante la prova. Musk: «There is now a clear path to #1».",
        "href": "../documenti%20per%20sito/spacex_grok5_beta.html",
        "image": "../documenti%20per%20sito/assets_grok5/g5-scena-3d.jpg",
        "image_alt": "Lombard Street a San Francisco ricostruita da Grok 5 in un videogioco di guida",
        "badge": "Breaking",
        "breaking": True,
        "company": "spacex",
    },
    {
        "date": "2026-12-31",
        "date_label": "31 dicembre 2026",
        "tag": "SpaceX · Intelligenza artificiale",
        "title": "SpaceX, Claude e Grok: l’inchiesta del New York Times e la replica di Musk",
        "summary": "Il New York Times scrive che gli ingegneri di SpaceX hanno usato per oltre un anno i modelli Claude di Anthropic per addestrare Grok. Musk replica che è stato lui a tagliare l’accesso per una disputa sui dati e annuncia Grok 5 in beta. Il titolo SPCX chiude a 151 dollari, in calo del 2,27%.",
        "href": "../documenti%20per%20sito/spacex_anthropic_claude_grok.html",
        "image": "../documenti%20per%20sito/assets_anthropic_grok/ag-musk-2025.jpg",
        "image_alt": "Elon Musk, amministratore delegato di SpaceX, fotografato nel febbraio 2025",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-30",
        "date_label": "30 dicembre 2026",
        "tag": "SpaceX · Lunarlink",
        "title": "Lunarlink: SpaceX chiede alla FCC 605 satelliti per portare internet e GPS sulla Luna",
        "summary": "SpaceX presenta Lunarlink, una rete basata sulla tecnologia Starlink con fino a 288 satelliti in orbita lunare e 317 nello spazio cislunare: internet, navigazione e immagini per gli equipaggi di Starship e le future città sulla Luna. La domanda alla FCC, datata 28 dicembre, attende l'esame; non ci sono ancora date né velocità.",
        "href": "../documenti%20per%20sito/spacex_lunarlink_luna.html",
        "image": "../documenti%20per%20sito/assets_lunarlink/lnk-satellite-luna-spacex.jpg",
        "image_alt": "Render SpaceX di un satellite Lunarlink in orbita attorno alla Luna, con collegamenti verso la Terra",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-22",
        "date_label": "22 dicembre 2026",
        "tag": "Starship",
        "title": "Starship Flight 16, doppia cattura riuscita: booster e Ship tornano alla torre",
        "summary": "La torre di Starbase ha preso Booster 23 il 21 dicembre e Ship 43 il 22 dicembre, dopo circa 14 orbite. È il primo recupero completo di un sistema di lancio orbitale. In orbita ci sono 24 nuovi Starlink V3.",
        "href": "../documenti%20per%20sito/spacex_starship_flight16_recupero_completo.html",
        "image": "../documenti%20per%20sito/assets_starship_flight16_doppia_cattura/f16-pad2-stacking.jpg",
        "image_alt": "Starship di Flight 16 durante lo spostamento verso il pad di Starbase, prima del lancio.",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-20",
        "date_label": "20 dicembre 2026",
        "tag": "Starship",
        "title": "Starship Flight 16: SpaceX prova la doppia cattura di Booster 23 e Ship 43",
        "summary": "Dopo il primo recupero della nave con Ship 42, SpaceX prepara il volo 16 da Starbase: Booster 23 e Ship 43 tentano per la prima volta la cattura di entrambi gli stadi nella stessa missione. La data resta legata al meteo.",
        "href": "../documenti%20per%20sito/spacex_starship_flight16_doppia_cattura.html",
        "image": "../documenti%20per%20sito/assets_starship_flight16_doppia_cattura/f16-pad2-stacking.jpg",
        "image_alt": "Starship di Flight 16 durante lo spostamento verso il pad di Starbase.",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-19",
        "date_label": "19 dicembre 2026",
        "tag": "SpaceX · Starlink",
        "title": "Starlink rinuncia ai sussidi BEAD: SpaceX offre 400.000 connessioni a costo zero e sfida il Senato USA",
        "summary": "Con una lettera ufficiale di tre pagine del 18 dicembre, SpaceX risponde a 13 senatori democratici, rinuncia a oltre 600 milioni di dollari di fondi federali BEAD e si impegna a collegare circa 400.000 sedi rurali a costo zero per i contribuenti, chiedendo la cancellazione del programma. Nel documento anche i nuovi numeri: oltre 12.000 satelliti lanciati, più di 13 milioni di utenti nel mondo e 1 Gbps con i V3 già dal 2029.",
        "href": "../documenti%20per%20sito/spacex_starlink_bead_rinuncia_sussidi.html",
        "image": "../documenti%20per%20sito/assets_spacex_starlink_bead_rinuncia_sussidi/bead-starlink-orbita.jpg",
        "image_alt": "Stack di satelliti Starlink in orbita bassa sopra la Terra",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-17",
        "date_label": "17 dicembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Booster 24 verso la rampa 39A: il primo Super Heavy sulla piattaforma Starship in Florida",
        "summary": "Nella notte del 17 dicembre SpaceX porta Booster 24 dalla Gigabay al complesso 39A del Kennedy Space Center: è il primo Super Heavy a raggiungere la nuova rampa di Starship in Florida, per il primo caricamento di propellente senza motori. Poi i 33 Raptor, lo static fire a gennaio e, nelle stime, il primo lancio dalla Florida non prima di metà febbraio 2027.",
        "href": "../documenti%20per%20sito/spacex_starship_b24_rollout_39a.html",
        "image": "../documenti%20per%20sito/assets_spacex_b24_rollout_39a/b24-gigabay-verticale-1.jpg",
        "image_alt": "Booster 24 sollevato in verticale dalla gru dentro la Gigabay della Florida",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-15",
        "date_label": "15 dicembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship Flight 16 il 20 dicembre: SpaceX tenta il recupero completo di booster e nave",
        "summary": "SpaceX fissa il Flight 16 per domenica 20 dicembre, in attesa del via libera regolatorio: per la prima volta proverà a riprendere con la torre sia Super Heavy sia Starship. Motori spenti un secondo prima, più propellente di riserva e 24 Starlink V3 a bordo, due in meno. Intanto Booster 24 è arrivato in Florida.",
        "href": "../documenti%20per%20sito/spacex_starship_flight16_annuncio.html",
        "image": "../documenti%20per%20sito/assets_starship_flight16_annuncio/f16-b23-static-fire.jpg",
        "image_alt": "Super Heavy Booster 23 acceso sulla rampa di Starbase accanto alla torre di lancio durante lo static fire del 12 dicembre 2026, fotogramma del video SpaceX",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-11",
        "date_label": "11 dicembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship come un aereo di linea: SpaceX presenta Cleared e punta a 10.000 lanci l’anno",
        "summary": "SpaceX pubblica il suo piano per far convivere Starship e aviazione: Cleared, strumento gratuito che dice in tempo reale alle compagnie aeree quando il cielo è libero, e corridoi di lancio attivi solo al passaggio del razzo. Obiettivo oltre 10.000 lanci e rientri l’anno negli USA dal 2030; il CFO Bret Johnsen promette Starship più volte a settimana entro fine 2027.",
        "href": "../documenti%20per%20sito/spacex_starship_spazio_aereo.html",
        "image": "../documenti%20per%20sito/assets_starship_spazio_aereo/ssa-booster-catch.jpg",
        "image_alt": "Un Super Heavy afferrato dai bracci della torre di lancio a Starbase, ottobre 2024",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-10",
        "date_label": "10 dicembre 2026",
        "tag": "SpaceX · Intelligenza artificiale",
        "title": "Doppio sì al supercalcolo SpaceX: Colossus 3 passa in Arizona, Starbase firma lo sconto fiscale",
        "summary": "Nella notte del 9 dicembre la commissione urbanistica della contea di Cochise approva con 7 voti a 2 il permesso per Colossus 3, il campus da 50 miliardi e 6 gigawatt, con acqua a saldo zero e niente raffreddamento evaporativo. Starbase approva lo sconto fiscale per il sito da 24 miliardi e promette tasse comunali a zero nel 2027. Restano ricorsi, accordi e permessi.",
        "href": "../documenti%20per%20sito/spacex_cochise_starbase_voti.html",
        "image": "../documenti%20per%20sito/assets_spacex_cochise_starbase_voti/colossus3-rendering-cochise.jpg",
        "image_alt": "Rendering SpaceX del campus di supercalcolo Colossus 3 nella contea di Cochise, Arizona, accanto alla Willcox Playa",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-08",
        "date_label": "8 dicembre 2026",
        "tag": "SpaceX · Tesla · Borsa",
        "title": "SpaceX e Tesla rinunciano alla fusione: nessun accordo sul prezzo",
        "summary": "Il 7 dicembre le due società di Musk hanno comunicato alla SEC la fine delle trattative: i comitati speciali non hanno trovato un accordo sulla valutazione e sono stati sciolti. Tesla perde il 10 per cento in Borsa, SpaceX quasi il 3 e prosegue con la sua strategia da sola.",
        "href": "../documenti%20per%20sito/spacex_tesla_fusione_saltata.html",
        "image": "../documenti%20per%20sito/assets_spacex_tesla_fusione/stf-starman-roadster.jpg",
        "image_alt": "Il Roadster Tesla con il manichino Starman nello spazio dopo il primo lancio del Falcon Heavy, foto SpaceX CC0",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-05",
        "date_label": "5 dicembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Ship 43 accende il primo Raptor per Flight 16, Booster 24 si prepara a partire per la Florida",
        "summary": "Static fire a un motore per Ship 43, che simula la frenata di rientro: Flight 16 è indicato non prima del 16 dicembre. Booster 24 diventa il primo Super Heavy coricato per il viaggio via mare verso il Kennedy Space Center, in vista del primo lancio di Starship dal 39A.",
        "href": "../documenti%20per%20sito/spacex_starship_s43_b24_florida.html",
        "image": "../documenti%20per%20sito/assets_starship_s43_b24/s43-static-fire-1.jpg",
        "image_alt": "Ship 43 durante lo static fire a un motore a Massey's, avvolta dal vapore",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-04",
        "date_label": "4 dicembre 2026",
        "tag": "SpaceX · Starbase",
        "title": "Boca Chica, SpaceX presenta l’offerta per il parco statale: seduta speciale l’11 dicembre",
        "summary": "SpaceX conferma un’offerta formale per comprare circa 1.300 acri del Boca Chica State Park attorno a Starbase: prezzo «premium», un nuovo parco statale nella valle del Rio Grande e 5 milioni di dollari per i parchi locali. La commissione dei parchi del Texas convoca una seduta speciale per l’11 dicembre, senza voto, contro la richiesta della governatrice eletta Gina Hinojosa di aspettare.",
        "href": "../documenti%20per%20sito/spacex_boca_chica_offerta_parco.html",
        "image": "../documenti%20per%20sito/assets_boca_chica_offerta/bco-spiaggia-torre.jpg",
        "image_alt": "Boca Chica Beach con la torre di lancio di Starship dietro le dune",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-03",
        "date_label": "3 dicembre 2026",
        "tag": "SpaceX · Starlink",
        "title": "Starlink fa rientrare mille satelliti: nuova regola di sicurezza, contatto continuo con Terra",
        "summary": "Il 1° dicembre Starlink alza i propri criteri di sicurezza: ogni satellite dovrà restare sempre in contatto con il suolo. Circa mille satelliti, quasi il nove per cento della flotta operativa, vengono comandati verso un rientro controllato, con evitamento delle collisioni attivo fino alla fine e rientri sopra l’oceano aperto in coordinamento con lo US Space Command.",
        "href": "../documenti%20per%20sito/spacex_starlink_deorbit_mille_satelliti.html",
        "image": "../documenti%20per%20sito/assets_starlink_deorbit/starlink-stack-orbita.jpg",
        "image_alt": "Stack di satelliti Starlink in orbita poco prima del rilascio",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-12-02",
        "date_label": "2 dicembre 2026",
        "tag": "SpaceX · Starmind",
        "title": "NVIDIA porta Vera Rubin in orbita: Kyber Galaxy, il supercomputer progettato con SpaceX per i satelliti Starmind",
        "summary": "Alla GTC di Washington NVIDIA presenta la piattaforma Space Computing e Kyber Galaxy, un sistema Vera Rubin NVL72 riprogettato con SpaceX per i centri dati orbitali: 72 GPU Rubin e 36 CPU Vera in un terzo di massa e volume, tolleranza alle radiazioni, alimentazione solare e radiatori nel vuoto. Disponibilità prevista nel 2027, a bordo dei satelliti Starmind lanciati da Starship.",
        "href": "../documenti%20per%20sito/spacex_nvidia_kyber_galaxy_spazio.html",
        "image": "../documenti%20per%20sito/assets_nvidia_kyber_galaxy/nvidia-space-computing-orbita.jpg",
        "image_alt": "Illustrazione NVIDIA di un satellite per il calcolo orbitale sopra il Nord America illuminato di notte",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-30",
        "date_label": "30 novembre 2026",
        "tag": "SpaceX · Starlink",
        "title": "Starlink e l’Iran: SpaceX e Pentagono smentiscono il Washington Post, il Congresso vuole risposte",
        "summary": "Il Washington Post scrive che l’Iran avrebbe usato Starlink per coordinare le truppe e guidare droni contro le basi americane. SpaceX risponde che non è mai successo e chiede rettifica e scuse, il Pentagono nega l’esistenza del rapporto riservato citato, Trump non lo esclude. Il democratico Jim Himes, prossimo presidente della commissione Intelligence, annuncia domande a SpaceX.",
        "href": "../documenti%20per%20sito/spacex_starlink_iran_washington_post.html",
        "image": "../documenti%20per%20sito/assets_starlink_iran/starlink-terminale-militare.jpg",
        "image_alt": "Militari statunitensi della Task Force 61/2 collegano un terminale Starlink durante un’esercitazione nel settembre 2023",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-29",
        "date_label": "29 novembre 2026",
        "tag": "SpaceX · Stazione Spaziale",
        "title": "Falcon 9 lancia Cygnus XL verso la ISS: NG-25 porta cinque tonnellate e un pezzo di Torino",
        "summary": "Oggi alle 16:47 ora italiana è previsto il decollo da Cape Canaveral della missione NG-25: la Cygnus XL di Northrop Grumman, con il modulo pressurizzato costruito a Torino da Thales Alenia Space, porta circa 5.000 kg di rifornimenti ed esperimenti alla Stazione. Booster B1096 al nono volo con rientro a Landing Zone 40, arrivo martedì 1 dicembre. Nella notte il Falcon 9 di USSF-380 da Vandenberg.",
        "href": "../documenti%20per%20sito/spacex_ng25_cygnus_xl_iss.html",
        "image": "../documenti%20per%20sito/assets_ng25_cygnus_xl/ng24-falcon9-lancio-slc40.jpg",
        "image_alt": "Un Falcon 9 con la Cygnus XL della missione NG-24 decolla dal complesso SLC-40 di Cape Canaveral nell’aprile 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-27",
        "date_label": "27 novembre 2026",
        "tag": "SpaceX · Azionisti",
        "title": "Due azioni SpaceX a ogni bambino americano: la società entra nei Trump Accounts",
        "summary": "Il 25 novembre SpaceX si impegna a emettere una nuova azione di Classe A per ogni Trump Account attivo, e Elon Musk pareggia con un’azione personale: quasi 18 miliardi di dollari al prezzo di chiusura. Quota societaria a dicembre, quota di Musk a giugno 2027 dopo il lockup. Il giorno del Ringraziamento Musk promette un’azione in più ogni anno; il titolo sale del 7,47% nel trading notturno.",
        "href": "../documenti%20per%20sito/spacex_due_azioni_bambini_trump_accounts.html",
        "image": "../documenti%20per%20sito/assets_due_azioni_bambini/trump-accounts-studio-ovale.jpg",
        "image_alt": "Bambini e famiglie nello Studio Ovale durante l’annuncio sui Trump Accounts del 7 ottobre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-26",
        "date_label": "26 novembre 2026",
        "tag": "SpaceX · Starmind",
        "title": "La FCC autorizza un milione di satelliti Starmind per il calcolo IA in orbita",
        "summary": "Il 25 novembre la Federal Communications Commission dà il via libera a SpaceX per costruire e gestire fino a un milione di satelliti Starmind, centri dati orbitali per l’intelligenza artificiale. Primo satellite entro il 25 novembre 2033, metà entro il 2038, costellazione completa entro il 2040. Respinte le opposizioni di Amazon Leo, Viasat e astronomi; rinviato lo smaltimento fuori atmosfera.",
        "href": "../documenti%20per%20sito/spacex_starmind_fcc_milione_satelliti.html",
        "image": "../documenti%20per%20sito/assets_starmind_fcc/starmind-ai1-rendering.jpg",
        "image_alt": "Rendering SpaceX del satellite Starmind AI1 in orbita, con le grandi ali solari illuminate sopra la Terra",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-25",
        "date_label": "25 novembre 2026",
        "tag": "SpaceX · Starlink",
        "title": "Starlink rinuncia ai sussidi BEAD e tratta l’accordo a costo zero negli USA",
        "summary": "Tra il 23 e il 25 novembre SpaceX rinuncia a 636–738 milioni di dollari di contributi federali BEAD per la banda larga rurale, ma mantiene le circa 476.000 località assegnate grazie a un nuovo contratto modello «a costo zero» pubblicato dalla NTIA. Scompaiono audit finanziari, penali e regole statali sulle tariffe, mentre i concorrenti in fibra denunciano il blocco delle aree per anni.",
        "href": "../documenti%20per%20sito/spacex_starlink_bead_sussidi.html",
        "image": "../documenti%20per%20sito/assets_starlink_bead_sussidi/bead-starlink-terminale.jpg",
        "image_alt": "Terminale d’utente Starlink installato all’aperto su prato, marzo 2025, foto BugWarp",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-23",
        "date_label": "23 novembre 2026",
        "tag": "SpaceX · Falcon 9",
        "title": "NROL-136, due Falcon 9 dallo stesso pad in 32 ore",
        "summary": "Domenica 22 novembre alle 13:23 ora italiana un Falcon 9 ha lanciato i satelliti spia NROL-136 da SLC-4E, a Vandenberg, solo 32 ore, 3 minuti e 21 secondi dopo USSF-317 dalla stessa rampa. È il giro di pad più rapido di sempre per SpaceX: battuti di quasi 24 ore il record della rampa e di circa 13 quello di Cape Canaveral.",
        "href": "../documenti%20per%20sito/spacex_nrol136_record.html",
        "image": "../documenti%20per%20sito/assets_nrol136_record/nrol136-decollo-spacex.jpg",
        "image_alt": "Il Falcon 9 di NROL-136 decolla di notte da Space Launch Complex 4E a Vandenberg, 22 novembre 2026, foto SpaceX",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-22",
        "date_label": "22 novembre 2026",
        "tag": "SpaceX · Dragon",
        "title": "CRS-35, il Dragon torna a casa con la ricerca della ISS",
        "summary": "Il 21 novembre alle 23:03 ora italiana il Dragon cargo di CRS-35 è ammarato nel Pacifico al largo di Los Angeles. Dopo più di cinque settimane alla ISS, e la posa degli ultimi pannelli iROSA, riporta vasi sanguigni biostampati, organoidi tumorali, batteri resistenti agli antibiotici e il giunto guasto del Canadarm2.",
        "href": "../documenti%20per%20sito/spacex_crs35_rientro.html",
        "image": "../documenti%20per%20sito/assets_crs35_rientro/crs35r-dragon-avvicinamento.jpg",
        "image_alt": "Il Dragon cargo CRS-35 si avvicina alla Stazione spaziale internazionale, 15 ottobre 2026, foto NASA",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-21",
        "date_label": "21 novembre 2026",
        "tag": "SpaceX · Starshield",
        "title": "Starshield, il Congresso minaccia i fondi a SpaceX",
        "summary": "Jim Himes, che a gennaio guiderà la commissione Intelligence della Camera, scrive a Musk: spiegate chi ha limitato Starshield in Ucraina e se lo ha deciso SpaceX da sola. Senza risposte, avverte, sarà difficile autorizzare i fondi per i sistemi militari costruiti da SpaceX. Un messaggio classificato simile è arrivato al direttore dell'intelligence Jay Clayton.",
        "href": "../documenti%20per%20sito/spacex_starshield_himes_fondi.html",
        "image": "../documenti%20per%20sito/assets_starshield_himes/sh-starshield-terminale-usaf.jpg",
        "image_alt": "Un aviere dell'US Air Force installa un terminale Starshield alla base australiana di Tindal, agosto 2024",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-20",
        "date_label": "20 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Detriti di Flight 15 in Messico: la Profepa chiede conto, SpaceX risponde",
        "summary": "Dal 17 novembre frammenti chiari e porosi arrivano a Playa Bagdad, in Tamaulipas, dopo la distruzione in mare di Booster 22. L’agenzia ambientale messicana li sequestra e chiede a SpaceX di farsene carico; SpaceX si dice pronta ad aiutare ma sostiene che i pochi resti trovati non sono chiaramente suoi e che molte denunce online sono false. Intanto Ship 44 e Booster 24 vanno alle prove criogeniche.",
        "href": "../documenti%20per%20sito/spacex_starship_flight15_detriti_messico.html",
        "image": "../documenti%20per%20sito/assets_starship_flight15_detriti_messico/f15-b22-relitto-golfo.jpg",
        "image_alt": "Una sezione di Booster 22 galleggia nel Golfo del Messico dopo lo splashdown di Starship Flight 15, novembre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-19",
        "date_label": "19 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Ship 42 non rivolerà: Musk la mette in mostra e svela i piani di SpaceX tra DealBook e TomorrowX",
        "summary": "Collegato da Shenzhen con New York e Austin, Elon Musk ha detto che la prima nave Starship ripresa dalla torre resterà in esposizione invece di tornare in volo. E ha dato i numeri del nuovo corso di SpaceX: mezzo gigawatt di calcolo al mese, altri 10 GW chiesti da Anthropic, i satelliti Starmind, le microcelle a 800 MHz e una fusione con Tesla «probabilmente» utile.",
        "href": "../documenti%20per%20sito/spacex_musk_dealbook_ship42.html",
        "image": "../documenti%20per%20sito/assets_musk_dealbook_ship42/ship42-megabay-tramonto.jpg",
        "image_alt": "Ship 42 in piedi a terra accanto alla Mega Bay di Starbase al tramonto dopo il Flight 15, novembre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-18",
        "date_label": "18 novembre 2026",
        "tag": "SpaceX · Supercalcolo",
        "title": "Starbase, via libera alle 35 turbine a gas: il Texas autorizza la centrale del supercalcolo SpaceX",
        "summary": "Il 16 novembre l'agenzia ambientale del Texas ha rilasciato a SpaceX il permesso per le emissioni della centrale da 35 turbine e circa 750 MW che alimenterà, fuori rete, il centro di supercalcolo da 24 miliardi di Starbase. Il tetto agli ossidi di azoto resta appena sotto la soglia federale; pesa una denuncia per lavori iniziati senza autorizzazione.",
        "href": "../documenti%20per%20sito/spacex_starbase_permesso_turbine.html",
        "image": "../documenti%20per%20sito/assets_starbase_permesso_turbine/starbase-sito-supercalcolo.jpg",
        "image_alt": "Operai rimuovono pneumatici abbandonati sul terreno di Starbase destinato al supercalcolo e alla centrale a gas, novembre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-17",
        "date_label": "17 novembre 2026",
        "tag": "SpaceX · Starlink",
        "title": "Starlink gratis alla FAA? Musk riapre lo scontro dopo il blocco dei voli negli Stati Uniti",
        "summary": "Tre giorni dopo il ground stop che ha fermato tutti i decolli negli Stati Uniti, Elon Musk scrive che i terminali Starlink erano stati offerti gratis al segretario ai Trasporti Sean Duffy, che li aveva rifiutati. La FAA indaga su un router installato da L3Harris in Arkansas; il governo non ha commentato l'offerta.",
        "href": "../documenti%20per%20sito/spacex_starlink_faa_ground_stop.html",
        "image": "../documenti%20per%20sito/assets_starlink_faa/faa-ohare-ground-stop.jpg",
        "image_alt": "Aerei in fila su una via di rullaggio di Chicago O'Hare durante il ground stop della FAA, 13 novembre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-16",
        "date_label": "16 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship V4: 70 metri e nove motori. E Ship 42 potrebbe rivolare in poche settimane",
        "summary": "Dopo aver ispezionato la nave ripresa dalla torre, Elon Musk scrive che lo scudo termico e i motori di Ship 42 sono in ottime condizioni e che la nave potrebbe tornare a volare con qualche settimana di lavori. Poche ore dopo descrive Starship V4: circa 70 metri, oltre il 60% di propellente in più, nove motori. Nessuna data ufficiale da SpaceX.",
        "href": "../documenti%20per%20sito/spacex_starship_v4_ship42.html",
        "image": "../documenti%20per%20sito/assets_starship_v4_ship42/v4-ship42-flip-starbase.jpg",
        "image_alt": "Ship 42 si raddrizza e accende i Raptor sopra le torri di Starbase prima del catch, 14 novembre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-15",
        "date_label": "15 novembre 2026",
        "tag": "SpaceX · Starlink / Starshield",
        "title": "Starshield, il limite torna sopra i territori occupati: Kiev accusa, SpaceX nega",
        "summary": "Per la seconda volta in un mese i terminali Starshield usati dall'Ucraina perdono il collegamento oltre i 161 km/h, ora sopra le zone occupate e lungo il fronte. Zelensky parla di un limite sistematico che frena gli intercettori, SpaceX nega cambiamenti e cita un problema tecnico, al Senato USA si chiedono documenti e responsabili.",
        "href": "../documenti%20per%20sito/spacex_starshield_ucraina_novembre.html",
        "image": "../documenti%20per%20sito/assets_starshield_ucraina_novembre/ssn-zelensky-dublino.jpg",
        "image_alt": "Volodymyr Zelensky a Dublino al vertice della Comunità politica europea, 12 novembre 2026",
        "badge": "",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-14",
        "date_label": "14 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Mechazilla prende Starship: Ship 42 ripresa dalla torre di Starbase dopo 22 ore in orbita",
        "summary": "Alle 22:20 italiane del 14 novembre i bracci della torre di Starbase afferrano al volo Ship 42, rientrata dopo circa 22 ore e mezza e 14 orbite: è la prima Starship recuperata intera dopo un volo spaziale. Flight 15 chiude con nave, carico e catch riusciti; resta da capire il problema del booster finito nel Golfo.",
        "href": "../documenti%20per%20sito/spacex_starship_flight15_catch_ship.html",
        "image": "../documenti%20per%20sito/assets_starship_flight15_catch_ship/f15-ship-catch-torre.jpg",
        "image_alt": "Ship 42 accende i Raptor accanto alla torre di Starbase un istante prima del catch, 14 novembre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-14",
        "date_label": "14 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship Flight 15 in orbita: 26 Starlink V3 rilasciati, booster nel Golfo, catch della Ship atteso stasera",
        "summary": "Booster 22 e Ship 42 decollano da Starbase alle 23:47 del 13 novembre. La nave entra in orbita, rilascia tutti i 26 Starlink V3 e batte il record di durata di un volo Starship; il booster rinuncia al catch per un problema di guida e finisce nel Golfo. Il primo tentativo di riprendere la Ship con la torre è previsto verso le 22:17 italiane del 14 novembre.",
        "href": "../documenti%20per%20sito/spacex_starship_flight15_orbita.html",
        "image": "../documenti%20per%20sito/assets_starship_flight15_orbita/f15-liftoff.jpg",
        "image_alt": "Starship Flight 15 decolla dal Pad 2 di Starbase il 13 novembre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-13",
        "date_label": "13 novembre 2026",
        "tag": "SpaceX · Intelligenza artificiale",
        "title": "SpaceX, 74 miliardi per il supercalcolo a terra: Arizona e Starbase, e cosa promette alle comunità",
        "summary": "SpaceX dà per la prima volta un prezzo al campus di supercalcolo in Arizona, circa 50 miliardi di dollari, e lo presenta con il sito da 24 miliardi di Starbase e un pacchetto di benefici: 220 milioni per l'acqua di Brownsville, bonifica dei terreni, reti elettriche pagate dall'azienda. Il 9 dicembre le due udienze decisive.",
        "href": "../documenti%20per%20sito/spacex_supercalcolo_arizona_starbase.html",
        "image": "../documenti%20per%20sito/assets_spacex_supercalcolo_comunita/cochise-campus-rendering.jpg",
        "image_alt": "Rendering SpaceX del campus di supercalcolo nel deserto della contea di Cochise, Arizona",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-12",
        "date_label": "12 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship Flight 15, ultimi giorni: Booster 22 sulla rampa, Ship 42 carica gli Starlink V3",
        "summary": "Booster 22 è sul Pad 2 dopo l'ultima prova di presa con i bracci della torre, Ship 42 riceve i 26 satelliti Starlink V3 e sono state pubblicate le chiusure aeree per il lancio di venerdì 13 (23:45 in Italia) e per il possibile catch della nave di sabato 14. Manca ancora la licenza FAA.",
        "href": "../documenti%20per%20sito/spacex_starship_flight15_vigilia.html",
        "image": "../documenti%20per%20sito/assets_starship_flight15_vigilia/b22-pad2-notte.jpg",
        "image_alt": "Booster 22 trattenuto di notte dai bracci della torre del Pad 2 di Starbase",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-11",
        "date_label": "11 novembre 2026",
        "tag": "SpaceX · Starlink",
        "title": "Starlink Mini 2: batteria rimovibile, USB-C e Wi-Fi 6 per l'antenna portatile di SpaceX",
        "summary": "SpaceX presenta la seconda generazione del terminale portatile Starlink: batteria a sgancio rapido da 71 Wh con fino a 4,5 ore di connessione, ricarica USB-C da 60 W, Wi-Fi 6 e un corpo più sottile del 40%. Preordini solo su invito negli Stati Uniti a 999 dollari con un anno di servizio, consegne da metà dicembre, nessuna data per l'Italia.",
        "href": "../documenti%20per%20sito/spacex_starlink_mini2.html",
        "image": "../documenti%20per%20sito/assets_starlink_mini2/mini2-montagna.jpg",
        "image_alt": "Il terminale Starlink Mini 2 appoggiato sul cavalletto in un paesaggio di montagna",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-10",
        "date_label": "10 novembre 2026",
        "tag": "SpaceX · Starship / Falcon 9",
        "title": "SpaceX si dichiara società di infrastrutture: l'AI in fabbrica, Falcon 9 al tramonto, Starship in Florida",
        "summary": "All'UP.Summit del Kennedy Space Center il vicepresidente del lancio Kiko Dontchev racconta la nuova SpaceX: Grok trova i detriti nei componenti con il 99,9% di precisione, Falcon 9 va verso il pensionamento perché il secondo stadio si butta ancora, il pad 39A di Starship è di fatto pronto e il primo volo dalla Florida potrebbe arrivare entro fine anno.",
        "href": "../documenti%20per%20sito/spacex_infrastruttura_dontchev.html",
        "image": "../documenti%20per%20sito/assets_infrastruttura_dontchev/torre-starship-39a.jpg",
        "image_alt": "La torre di lancio di Starship al Launch Complex 39A del Kennedy Space Center con l'equipaggio di Artemis III in primo piano",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-09",
        "date_label": "9 novembre 2026",
        "tag": "SpaceX · Starship / Moon Base",
        "title": "Starship verso la Luna per la NASA: nel 2028 porterà i satelliti di comunicazione della Moon Base",
        "summary": "Al MAX POWER del Kennedy Space Center la NASA assegna a SpaceX la Cislunar Communications Deployment Demonstration: nel 2028 una Starship lancerà satelliti di comunicazione nello spazio fra Terra e Luna. SpaceX entra anche fra le otto aziende di CLPS 2, il contratto da 10 miliardi per i lander cargo. Valore dell'ordine e numero dei satelliti non dichiarati.",
        "href": "../documenti%20per%20sito/spacex_starship_comunicazioni_cislunari.html",
        "image": "../documenti%20per%20sito/assets_starship_comunicazioni_cislunari/moon-base-concetto.jpg",
        "image_alt": "Concetto artistico NASA della Moon Base al Polo Sud lunare, con moduli abitativi e la Terra sottile all'orizzonte",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-08",
        "date_label": "8 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship Flight 15: SpaceX fissa il 13 novembre e spiega come riporterà a casa la Ship",
        "summary": "Il 7 novembre SpaceX pubblica la pagina ufficiale di Flight 15 e un aggiornamento sul ritorno della nave: lancio non prima di venerdì 13 novembre, alle 16:45 ora del Texas (23:45 in Italia), in attesa del via libera regolatorio. Per la prima volta Super Heavy e Starship dovrebbero tornare entrambi alla torre, dopo più di 22 ore e il rilascio di 26 Starlink V3.",
        "href": "../documenti%20per%20sito/spacex_starship_flight15_ufficiale.html",
        "image": "../documenti%20per%20sito/assets_starship_flight15_ufficiale/catch-booster-ift5-bracci.jpg",
        "image_alt": "Il Super Heavy dell'IFT-5 fermo tra i bracci della torre di Starbase dopo il catch del 13 ottobre 2024",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-07",
        "date_label": "7 novembre 2026",
        "tag": "SpaceX · Falcon 9 / Starshield",
        "title": "USSF-432: Falcon 9 porta in orbita la quarta tornata di satelliti segreti della Space Force",
        "summary": "Alle 01:48 ora italiana del 7 novembre un Falcon 9 è partito da Vandenberg con la missione classificata USSF-432, quarta della serie R. A bordo, con ogni probabilità, 23 satelliti Starshield per il programma Space Based Sensing and Targeting. Il booster B1095, all'ottavo volo, è atterrato nel Pacifico; il rilascio dei satelliti non è stato comunicato.",
        "href": "../documenti%20per%20sito/spacex_ussf432_starshield.html",
        "image": "../documenti%20per%20sito/assets_ussf432_starshield/ussf432-decollo-tramonto.jpg",
        "image_alt": "Falcon 9 della missione USSF-432 decolla da Vandenberg al tramonto, con il sole basso sul Pacifico",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-06",
        "date_label": "6 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship Flight 15: SpaceX punta al 13 novembre per il primo catch della Ship",
        "summary": "Kiko Dontchev indica il venerdì 13 novembre come data obiettivo per Flight 15. Resta in programma la doppia presa: Super Heavy e, per la prima volta, la Ship. Booster 22 e Ship 42 hanno chiuso gli static fire; manca ancora la licenza FAA.",
        "href": "../documenti%20per%20sito/spacex_starship_flight15_catch.html",
        "image": "../documenti%20per%20sito/assets_starship_flight15_catch/catch-booster-ift5-avvicinamento.jpg",
        "image_alt": "Super Heavy in avvicinamento alla torre di Starbase per il catch, IFT-5",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-05",
        "date_label": "5 novembre 2026",
        "tag": "SpaceX · Starlink Mobile",
        "title": "Starlink Mobile sceglie Qualcomm: la rete 5G terrestre americana prende forma",
        "summary": "Qualcomm fornisce le piattaforme Dragonwing QRU100 e QDU100 per decine di migliaia di macro celle 5G di Starlink Mobile. Dispiegamento dal 2027, Massive MIMO 64T64R fino a 2 GHz, rete ibrida satellitare e terrestre. Valore dell’accordo non divulgato.",
        "href": "../documenti%20per%20sito/spacex_starlink_qualcomm_5g.html",
        "image": "../documenti%20per%20sito/assets_starlink_qualcomm_5g/qcom-annuncio.jpg",
        "image_alt": "Grafica ufficiale Qualcomm sull’accordo Dragonwing per Starlink Mobile",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-04",
        "date_label": "4 novembre 2026",
        "tag": "SpaceX · Starlink Mobile",
        "title": "Starlink Mobile bussa a Boost: SpaceX tratta con EchoStar per entrare nella telefonia americana",
        "summary": "Musk ha incontrato Charlie Ergen per comprare Boost Mobile o usarne la rete: 7,38 milioni di abbonati e una struttura commerciale già pronta per Starlink Mobile. Ma i contratti di Boost dipendono da AT&T e T-Mobile, che hanno già detto no a SpaceX. Nessun accordo è stato annunciato.",
        "href": "../documenti%20per%20sito/spacex_starlink_boost_mobile.html",
        "image": "../documenti%20per%20sito/assets_starlink_boost_mobile/boost-negozio.jpg",
        "image_alt": "Facciata di un negozio Boost Mobile con insegna blu e arancione",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-03",
        "date_label": "3 novembre 2026",
        "tag": "SpaceX · Starfall",
        "title": "Starfall esce dall’ombra: SpaceX mette in vendita i voli in microgravità",
        "summary": "SpaceX ha aperto la pagina commerciale di Starfall, la sua capsula di rientro: fino a 1.000 kg di carico, 1 kW di potenza, settimane in orbita con esperimenti sempre collegati via Starlink e lanci su Starship. Tre missioni sono già firmate; l’Aeronautica americana racconta il suo test di consegna dallo spazio con il volo di ottobre.",
        "href": "../documenti%20per%20sito/spacex_starfall_vetrina.html",
        "image": "../documenti%20per%20sito/assets_starfall_vetrina/starfall-zattera.jpg",
        "image_alt": "Una zattera di salvataggio arancione sollevata con cinghie gialle sopra l’hardware della capsula Starfall, in un capannone con la bandiera americana",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-02",
        "date_label": "2 novembre 2026",
        "tag": "SpaceX · Intelligenza artificiale",
        "title": "Musk: il calcolo in orbita supererà quello a terra entro fine 2028",
        "summary": "Nel fine settimana Elon Musk ha definito «noccioline» i centri dati terrestri rispetto ai satelliti Starmind, ha difeso l’efficienza degli investimenti contro una stima da 470 miliardi e rivendicato il primato di Colossus 2. Cosa sono i satelliti per l’IA in orbita, quanto costano e perché servono migliaia di voli di Starship.",
        "href": "../documenti%20per%20sito/spacex_calcolo_orbitale_2028.html",
        "image": "../documenti%20per%20sito/assets_spacex_calcolo_orbitale/starmind-orbita.jpg",
        "image_alt": "Rendering di un satellite Starmind con le ali solari illuminate sopra la Terra",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-11-01",
        "date_label": "1 novembre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship, Flight 15 punta al 12 novembre: settimana record a Starbase e il ruolo in Artemis III",
        "summary": "Booster 22 e Ship 42 hanno chiuso gli static fire, Ship 43 ha fatto le prove di presa con la torre del Pad 2 e il calendario della contea di Cameron sposta la prima data possibile del volo della doppia presa al 12 novembre, in attesa della licenza FAA. Isaacman spiega che in Artemis III Starship partirà dopo Blue Moon e lo SLS.",
        "href": "../documenti%20per%20sito/spacex_starship_flight15_12novembre.html",
        "image": "../documenti%20per%20sito/assets_starship_flight15_12novembre/s43-prova-presa-pad2.jpg",
        "image_alt": "Ship 43 sollevata di notte dalle braccia della torre del Pad 2 di Starbase durante le prove di presa, con la luna fra le nuvole",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-31",
        "date_label": "31 ottobre 2026",
        "tag": "SpaceX · Azionisti",
        "title": "Shotwell regala oltre 2 milioni di azioni SpaceX ai ragazzi: a dicembre nei Trump Accounts",
        "summary": "La presidente di SpaceX e il marito Robert hanno messo in deposito oltre 2 milioni di azioni, circa 270 milioni di dollari: a dicembre andranno nei Trump Accounts di ragazzi fra gli 11 e i 17 anni delle zone a basso reddito, circa un’azione a testa. È il primo regalo di azioni SpaceX che arriva davvero nei conti dei minori, e una prova generale per la promessa di Musk.",
        "href": "../documenti%20per%20sito/spacex_shotwell_azioni_trump_accounts.html",
        "image": "../documenti%20per%20sito/assets_shotwell_azioni_trump_accounts/trump-accounts-1227.jpg",
        "image_alt": "Ragazzi con il cartello Thank you for Trump Accounts nello Studio Ovale, 7 ottobre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-30",
        "date_label": "30 ottobre 2026",
        "tag": "SpaceX · Super Intelligence",
        "title": "Anthropic è il «Cliente B»: un terzo dei ricavi di SpaceX arriva dal calcolo per l’intelligenza artificiale",
        "summary": "Nel terzo trimestre 2026 un solo cliente ha pagato il 34,5% dei ricavi di SpaceX, circa 5 miliardi di dollari, superando il governo americano. Secondo Bloomberg è Anthropic, che affitta i data center Colossus di Memphis con contratti fino a 120,5 miliardi al 2029, disdettabili con 90 giorni di preavviso da inizio 2027.",
        "href": "../documenti%20per%20sito/spacex_anthropic_cliente_b.html",
        "image": "../documenti%20per%20sito/assets_anthropic_cliente_b/acb-amodei.jpg",
        "image_alt": "Dario Amodei, amministratore delegato di Anthropic, sul palco di TechCrunch Disrupt 2023",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-29",
        "date_label": "29 ottobre 2026",
        "tag": "SpaceX · Starlink Mobile",
        "title": "Starlink Mobile in soccorso a Urda, e a Washington la FCC vota sullo spettro satellitare",
        "summary": "Dopo lo scontro tra due treni ad alta velocità in provincia di Toledo, Orange e Movistar attivano gratis la copertura satellitare di Starlink dove dodici antenne sono fuori uso. Musk: «Standard practice». Oggi la FCC vota la proposta che apre altri 482 MHz al direct-to-device, contestata da AT&T, Verizon e T-Mobile.",
        "href": "../documenti%20per%20sito/spacex_starlink_mobile_spagna.html",
        "image": "../documenti%20per%20sito/assets_starlink_mobile_spagna/slsp-falcon9-starlink.jpg",
        "image_alt": "Un Falcon 9 decolla da Cape Canaveral con un carico di satelliti Starlink",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-28",
        "date_label": "28 ottobre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship, Ship 42 accende i sei Raptor: Flight 15 ha superato tutte le prove a terra",
        "summary": "Il 27 ottobre lo stadio superiore di Flight 15 ha completato a Massey's gli static fire con uno e con sei motori, dopo quello di Booster 22. Il volo della doppia presa è atteso a novembre, senza data ufficiale. Ship 43 e Booster 23 avanzano verso Flight 16 dal 39A, e SpaceX qualifica l'adattatore di aggancio con Orion.",
        "href": "../documenti%20per%20sito/spacex_starship_s42_static_fire.html",
        "image": "../documenti%20per%20sito/assets_starship_s42_static_fire/s42-static-fire-sei-motori.jpg",
        "image_alt": "Starship Ship 42 accende i sei motori Raptor sul banco di Massey's durante lo static fire del 27 ottobre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-26",
        "date_label": "26 ottobre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship, Booster 22 accende i 33 motori: superato lo static fire di Flight 15",
        "summary": "Il 25 ottobre il Super Heavy di Flight 15 ha completato sul Pad 2 di Starbase un'accensione statica di durata piena con tutti i 33 Raptor, confermata da SpaceX. Ora tocca allo static fire di Ship 42, arrivata a Massey's nella notte. Prima data possibile 8 novembre; Flight 16 prepara il debutto dal complesso 39A in Florida.",
        "href": "../documenti%20per%20sito/spacex_starship_b22_static_fire.html",
        "image": "../documenti%20per%20sito/assets_starship_b22_static_fire/b22-static-fire-pad2.jpg",
        "image_alt": "Starship Booster 22 accende i 33 motori Raptor sul Pad 2 di Starbase durante lo static fire del 25 ottobre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-25",
        "date_label": "25 ottobre 2026",
        "tag": "SpaceX · Starship",
        "title": "Starship, Booster 22 sul Pad 2: comincia il conto alla rovescia per Flight 15",
        "summary": "Il 24 ottobre il Super Heavy di Flight 15 è arrivato alla rampa di Starbase ed è stato issato dalle braccia della torre sul supporto di lancio, in vista dello static fire. SpaceX punta a riprendere con la torre booster e Ship; prima data possibile 8 novembre. Ship 43, candidata a Flight 16, ha iniziato le prove criogeniche.",
        "href": "../documenti%20per%20sito/spacex_starship_b22_pad2.html",
        "image": "../documenti%20per%20sito/assets_starship_b22_pad2/b22-chopstick-olm.jpg",
        "image_alt": "Starship Booster 22 sollevato dalle braccia della torre sul supporto di lancio del Pad 2 di Starbase",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-24",
        "date_label": "24 ottobre 2026",
        "tag": "SpaceX · Starship / Artemis",
        "title": "Artemis, la NASA ridisegna il viaggio di Starship verso la Luna",
        "summary": "Nella conferenza stampa del 23 ottobre la NASA ha spiegato come andranno Artemis III e IV, con Blue Moon e Starship. La Starship lunare si aggancerà a Orion vicino alla Terra e la spingerà fino all’orbita lunare; il primo travaso di propellente fra due Starship è previsto a inizio 2027.",
        "href": "../documenti%20per%20sito/spacex_artemis_briefing_starship.html",
        "image": "../documenti%20per%20sito/assets_artemis_briefing_starship/briefing-ksc.jpg",
        "image_alt": "Jared Isaacman e i dirigenti NASA alla conferenza stampa Artemis Acceleration al Kennedy Space Center",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-23",
        "date_label": "23 ottobre 2026",
        "tag": "SpaceX · Starship / Artemis",
        "title": "Starship e la Luna: 22 lanci o 6-8? Il numero su cui NASA e Musk non sono d’accordo",
        "summary": "Al pannello di sicurezza della NASA è stata citata una stima di circa 22 lanci di Starship per rifornire in orbita il lander di Artemis IV. Musk replica su X: «Troppo alto, saranno più come 6-8». Perché il numero conta per lo sbarco al Polo Sud previsto nel 2028.",
        "href": "../documenti%20per%20sito/spacex_starship_rifornimenti_luna.html",
        "image": "../documenti%20per%20sito/assets_starship_rifornimenti_luna/starship-hls-luna.jpg",
        "image_alt": "Illustrazione NASA della Starship lunare di SpaceX sulla superficie della Luna",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-22",
        "date_label": "22 ottobre 2026",
        "tag": "SpaceX · Starlink / Aviazione",
        "title": "Starlink sugli aerei: United dice che i passeggeri cambiano compagnia per il Wi-Fi",
        "summary": "United Airlines ha Starlink su oltre 640 aerei, circa metà dei suoi voli, e nella teleconferenza sui conti l’amministratore delegato Scott Kirby ha detto che clienti fedeli ad altre compagnie passano a United solo per il Wi-Fi satellitare di SpaceX. Musk commenta: «Starlink moves the needle». Flotta completa entro la fine del 2027.",
        "href": "../documenti%20per%20sito/spacex_starlink_united.html",
        "image": "../documenti%20per%20sito/assets_starlink_united/united-737max-boston.jpg",
        "image_alt": "Un Boeing 737-9 MAX di United Airlines in decollo nel cielo azzurro sopra Boston",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-21",
        "date_label": "21 ottobre 2026",
        "tag": "SpaceX · Conti / Starship",
        "title": "Conti record e doppio catch: il terzo trimestre che cambia SpaceX",
        "summary": "Ricavi a 14,6 miliardi di dollari, più 161 per cento, e 4,4 miliardi di utile, trainati dall’intelligenza artificiale e da Starlink. Musk annuncia che il Flight 15, atteso a novembre, proverà a riportare alla torre sia il Super Heavy sia la Ship, e definisce «una buona idea» la fusione con Tesla, ancora tutta da negoziare.",
        "href": "../documenti%20per%20sito/spacex_conti_q3_2026.html",
        "image": "../documenti%20per%20sito/assets_conti_q3_2026/flight15-catch-animazione.jpg",
        "image_alt": "La Ship di Starship trattenuta dai bracci della torre di lancio in un fotogramma dell’animazione SpaceX del Flight 15",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-20",
        "date_label": "20 ottobre 2026",
        "tag": "SpaceX · Azionisti / Trump Accounts",
        "title": "Un’azione SpaceX a ogni bambino americano: la promessa di Musk e il nodo delle regole",
        "summary": "Musk promette che nel 2027 regalerà una delle sue azioni SpaceX a ogni bambino degli Stati Uniti, «la prima di molte»: circa 72 milioni di titoli, oltre 10 miliardi di dollari ai prezzi di venerdì. Trump ringrazia e parla di Trump Accounts, ma regole del Tesoro, azioni vincolate e lock-up rendono il percorso ancora da costruire.",
        "href": "../documenti%20per%20sito/spacex_musk_azioni_bambini.html",
        "image": "../documenti%20per%20sito/assets_musk_azioni_bambini/trump-accounts-bambini.jpg",
        "image_alt": "Bambini nello Studio Ovale con un cartello colorato con la scritta Thank you for Trump Accounts, foto Casa Bianca",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-19",
        "date_label": "19 ottobre 2026",
        "tag": "SpaceX · Falcon 9 / Starfall",
        "title": "Bandwagon-5: Starfall torna in orbita, SpaceX prova di nuovo la sua capsula di rientro",
        "summary": "Rinviato per maltempo nella zona di recupero del booster il lancio del 19 ottobre: il Falcon 9 della missione rideshare Bandwagon-5 ora punta a martedì 20 ottobre da Cape Canaveral, finestra dalle 12:30 ora italiana, con 32 carichi. In cima c'è la seconda capsula Starfall, il disco con cui SpaceX vuole riportare a terra merci prodotte in orbita; a bordo anche la capsula W-7 di Varda. Meteo favorevole al 90%.",
        "href": "../documenti%20per%20sito/spacex_bandwagon5_starfall.html",
        "image": "../documenti%20per%20sito/assets_bandwagon5_starfall/bw5-payload-incapsulati.jpg",
        "image_alt": "I carichi della missione Bandwagon-5 impilati fra le due metà dell'ogiva del Falcon 9, con le strutture di supporto blu, foto SpaceX",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-18",
        "date_label": "18 ottobre 2026",
        "tag": "SpaceX · Starbase / Texas",
        "title": "Boca Chica, il Texas valutava di vendere a SpaceX il parco attorno a Starbase",
        "summary": "Una bozza di ordine del giorno metteva in calendario per il 5 novembre, a porte chiuse, la vendita di 1.300 acri nella contea di Cameron: per due fonti è il Boca Chica State Park e l'acquirente è SpaceX. L'agenzia dei parchi toglie il punto dalla riunione di novembre ma non dice che l'idea sia abbandonata. Intanto la FAA esamina la richiesta di 456 lanci l'anno.",
        "href": "../documenti%20per%20sito/spacex_boca_chica_parco.html",
        "image": "../documenti%20per%20sito/assets_boca_chica_parco/bcp-starbase-dalla-spiaggia.jpg",
        "image_alt": "Le strutture di Starbase, con i serbatoi e la torre di lancio, viste da lontano oltre le piane di marea e la spiaggia di Boca Chica, foto Alexander Hatley",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-17",
        "date_label": "17 ottobre 2026",
        "tag": "SpaceX · Starlink / India",
        "title": "Starlink in India: dopo lo scontro con Ambani, «pronti a collegare il Paese»",
        "summary": "Dopo dieci giorni di attacchi di Musk a Mukesh Ambani, Reliance accoglie Starlink ma chiede regole uguali per tutti e ricorda che anche Jio aspetta i permessi. Starlink risponde di avere già costruito in India gateway e infrastrutture, Musk ringrazia. Restano da ottenere nulla osta di sicurezza e spettro.",
        "href": "../documenti%20per%20sito/spacex_starlink_india.html",
        "image": "../documenti%20per%20sito/assets_starlink_india/sli-modi-musk-blair-house.jpg",
        "image_alt": "Elon Musk stringe la mano al primo ministro indiano Narendra Modi davanti alle bandiere di Stati Uniti e India, foto Prime Minister's Office",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-16",
        "date_label": "16 ottobre 2026",
        "tag": "SpaceX · Tesla / McGregor",
        "title": "Il Roadster che vola: Tesla e SpaceX presentano l'auto con i propulsori",
        "summary": "Nel centro prove SpaceX di McGregor il nuovo Tesla Roadster sale su una rampa capovolta, si gira in aria e salta sopra la gamma Tesla grazie a ventole di risucchio e propulsori a gas freddo forniti da SpaceX. Dichiarati 0,81 secondi nello 0-60, produzione nel 2028, e intanto cresce l'attesa per un legame fra Tesla e SpaceX.",
        "href": "../documenti%20per%20sito/spacex_roadster_propulsori.html",
        "image": "../documenti%20per%20sito/assets_roadster_spacex/rds-roadster-mcgregor.jpg",
        "image_alt": "Il nuovo Tesla Roadster bianco con le portiere ad ala aperte, foto Tesla",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-15",
        "date_label": "15 ottobre 2026",
        "tag": "SpaceX · Starlink / Starshield",
        "title": "Starshield in Ucraina: un tetto di velocità ferma i droni, Musk indica Washington",
        "summary": "Dalla notte del 13 ottobre i terminali Starshield usati da Kiev perdono il segnale sopra i 160 km/h, colpendo droni d'attacco e intercettori. Musk risponde che su Starshield decidono le forze armate USA e il presidente. Il collegamento migliora, ma il limite resta e nessuno ha detto chi l'ha ordinato.",
        "href": "../documenti%20per%20sito/spacex_starshield_ucraina.html",
        "image": "../documenti%20per%20sito/assets_starshield_ucraina/ssu-terminale-starlink-ucraina.jpg",
        "image_alt": "Soldato delle Forze di supporto ucraine installa un terminale Starlink, foto Support Forces of Ukraine Command",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-14",
        "date_label": "14 ottobre 2026",
        "tag": "SpaceX · Starship / FAA",
        "title": "FAA: in revisione fino a 456 lanci Starship all'anno da Starbase",
        "summary": "Il 13 ottobre la FAA deposita l'avviso di intent per una PEIS su Starbase: fino a 456 lanci e 912 atterraggi Starship-Super Heavy all'anno, in due fasi (100 poi 456). Non è un'autorizzazione. Commenti pubblici fino al 30 novembre 2026.",
        "href": "../documenti%20per%20sito/spacex_faa_starbase_456.html",
        "image": "../documenti%20per%20sito/assets_faa_starbase_456/faa-fullstack-starbase.jpg",
        "image_alt": "Starship-Super Heavy a pieno stack sulla rampa di Boca Chica, Starbase, foto Jenny Hautmann",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-13",
        "date_label": "13 ottobre 2026",
        "tag": "SpaceX · Starship",
        "title": "Ship 40 di nuovo in piedi: la prima Starship recuperata torna verticale nella Megabay 2",
        "summary": "Il 12 ottobre SpaceX ha sollevato in verticale nella Megabay 2 di Starbase la Ship del Flight 13 recuperata dall'Oceano Indiano. Alle sue spalle c'è Ship 43, candidata al primo volo dalla Florida; Flight 15 punta a novembre e la torre del LC-39A riceve la copertura.",
        "href": "../documenti%20per%20sito/spacex_ship40_verticale.html",
        "image": "../documenti%20per%20sito/assets_ship40_verticale/s40v-megabay2-nsf.jpg",
        "image_alt": "Ship 40 in posizione verticale nella Megabay 2 di Starbase, 12 ottobre 2026, foto Gage Telesz per NASASpaceflight",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-12",
        "date_label": "12 ottobre 2026",
        "tag": "SpaceX · Dragon CRS-35",
        "title": "CRS-35: il Dragon porta alla ISS gli ultimi pannelli solari iROSA",
        "summary": "Martedì 13 ottobre alle 12:33 ora italiana un Falcon 9 deve lanciare da Cape Canaveral il Dragon cargo CRS-35: 2.867 kg di carico, esperimenti su retine artificiali, cuore e cervello, e l'ultima coppia di pannelli iROSA che completa il potenziamento elettrico della Stazione.",
        "href": "../documenti%20per%20sito/spacex_crs35_irosa.html",
        "image": "../documenti%20per%20sito/assets_crs35/crs35-irosa-kennedy.jpg",
        "image_alt": "L'ultima coppia di pannelli solari iROSA per CRS-35 al Kennedy Space Center, 11 agosto 2026, foto NASA",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-11",
        "date_label": "11 ottobre 2026",
        "tag": "SpaceX · Starship Flight 14 / 15",
        "title": "Musk su Starship Flight 14: glitch del motore gestibile, Flight 15 punta al catch della Ship",
        "summary": "Il 10 ottobre, in collegamento all'X Takeover di Giga Texas, Elon Musk ridimensiona l'anomalia Raptor del Flight 14, dice che lo scudo termico ha tenuto e colloca Flight 15 fra quattro e sei settimane, con il primo tentativo di catturare lo stadio superiore.",
        "href": "../documenti%20per%20sito/spacex_starship_flight14_musk.html",
        "image": "../documenti%20per%20sito/assets_starship_f14_musk/f14m-flight14-lancio.jpg",
        "image_alt": "Starship Flight 14 decolla da Starbase il 28 settembre 2026, foto SpaceX",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-10",
        "date_label": "10 ottobre 2026",
        "tag": "SpaceX · Falcon 9 SDA T1TL-A",
        "title": "Falcon 9 lancia il quarto piano della rete militare SDA: 21 satelliti Northrop Grumman da Vandenberg",
        "summary": "Il 10 ottobre, dopo cinque giorni di rinvii, un Falcon 9 è partito dallo SLC-4E con la missione Tranche 1 Transport Layer A per la Space Development Agency. Che cosa sono i satelliti con collegamenti laser, a che punto è la costellazione e il ruolo di SpaceX nei lanci per la sicurezza nazionale USA.",
        "href": "../documenti%20per%20sito/spacex_sda_t1tla_lancio.html",
        "image": "../documenti%20per%20sito/assets_sda_t1tla/sda-t1tla-liftoff-spacex.jpg",
        "image_alt": "Falcon 9 in decollo da Vandenberg con la missione SDA T1TL-A, 10 ottobre 2026, fotogramma SpaceX",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-09",
        "date_label": "9 ottobre 2026",
        "tag": "SpaceX · Starlink Mobile",
        "title": "Starlink Mobile: SpaceX compra lo spettro a 800 MHz e punta ai grandi operatori USA",
        "summary": "L’8 ottobre SpaceX annuncia l’accordo per acquisire il portafoglio nazionale a 800 MHz di Grain Management. Con satelliti Gen2 e rete terrestre, Starlink Mobile vuole diventare un operatore mobile a pieno titolo negli Stati Uniti. L’intesa resta subordinata all’approvazione FCC.",
        "href": "../documenti%20per%20sito/spacex_starlink_mobile_spettro.html",
        "image": "../documenti%20per%20sito/assets_starlink_mobile_spettro/slm-spacex-annuncio-spettro.jpg",
        "image_alt": "Grafica ufficiale SpaceX sull’annuncio dello spettro low-band per Starlink Mobile, 8 ottobre 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-08",
        "date_label": "8 ottobre 2026",
        "tag": "SpaceX · Starship Ship 40",
        "title": "Ship 40 è tornata a casa: la prima Starship recuperata arriva in Texas dopo 75 giorni in mare",
        "summary": "La Ship del Flight 13, rimasta a galla dopo l’ammaraggio nell’Oceano Indiano, è arrivata il 7 ottobre al porto di Brownsville sulla nave semisommergibile Forte. Il viaggio da Christmas Island, che cosa cercheranno gli ingegneri a Starbase e perché conta per il riuso di Starship.",
        "href": "../documenti%20per%20sito/spacex_ship40_ritorno_starbase.html",
        "image": "../documenti%20per%20sito/assets_ship40_ritorno/s40r-starbase-2023.jpg",
        "image_alt": "L’insegna Starbase con High Bay, Mega Bay e prototipi Starship sullo sfondo, foto Jenny Hautmann CC BY-SA 4.0",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-07",
        "date_label": "7 ottobre 2026",
        "tag": "SpaceX · Crew-12 rientro",
        "title": "Crew-12 torna a casa: distacco il 7 ottobre, ammaraggio l’8 alle 17:34",
        "summary": (
            "Meir, Hathaway, Adenot e Fedyaev lasciano la ISS con Dragon Freedom. "
            "Undocking previsto alle 14:05 italiane del 7 ottobre; arrivo nel Pacifico "
            "l’8 ottobre alle 17:34. Countdown, programma e dirette ufficiali; orari soggetti a variazione."
        ),
        "href": "../documenti%20per%20sito/spacex_crew12_ritorno.html",
        "image": "../documenti%20per%20sito/assets_crew12_ritorno/crew12-return-suits.jpg",
        "image_alt": "I quattro membri di Crew-12 nelle tute per il rientro, fotografia NASA/Anil Menon sulla ISS",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-10-01",
        "date_label": "1 ottobre 2026",
        "tag": "SpaceX · NASA Crew-13",
        "title": "Crew-13: quattro astronauti verso la ISS, con countdown e dirette",
        "summary": (
            "Jessica Watkins, Luke Delaney, Joshua Kutryk e Sergey Teteryatnikov partono "
            "da SLC-40 alle 17:10 italiane. Finestra istantanea, Dragon Grace, docking rapido "
            "e collegamenti alle live SpaceX, NASA e NASASpaceflight."
        ),
        "href": "../documenti%20per%20sito/spacex_crew13.html",
        "image": "../documenti%20per%20sito/assets_crew13/crew13-portrait.jpg",
        "image_alt": "Ritratto ufficiale dei quattro membri della missione SpaceX Crew-13",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-09-28",
        "date_label": "28 settembre 2026",
        "tag": "SpaceX · Starship Flight 14",
        "title": "Starship in orbita: 26 Starlink V3 rilasciati, rientro anticipato nel Pacifico",
        "summary": (
            "La Ship ha raggiunto l'orbita nonostante lo spegnimento di un motore e ha rilasciato "
            "tutti i 26 satelliti. Booster ammarato nel Golfo; Ship rientrata dopo circa due orbite."
        ),
        "href": "../documenti%20per%20sito/spacex_starship_flight14_resoconto.html",
        "image": "assets/sviluppo-starship/starship-ift5-ignition.jpg",
        "image_alt": "Starship in volo durante il Flight 5 del 2024, fotografia d'archivio di Steve Jurvetson",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-09-22",
        "date_label": "22 settembre 2026",
        "tag": "SpaceX · Starship Flight 14",
        "title": "Starship Flight 14: orbita e 26 Starlink V3 nel piano del 28 settembre",
        "summary": (
            "Da Starbase Pad 2, SpaceX punta alla prima missione orbitale della Ship: "
            "Booster 21 e Ship 41 dovrebbero portare 26 Starlink V3 in orbita. "
            "Lancio non prima del 28 settembre; piano e orario possono cambiare."
        ),
        "href": "../documenti%20per%20sito/spacex_starship_flight14.html",
        "image": "../documenti%20per%20sito/assets_earnings/starship_pad.jpg",
        "image_alt": "Starship al pad in una precedente campagna di volo: foto d'archivio",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-08-30",
        "date_label": "30 agosto 2026",
        "tag": "SpaceX · Falcon Heavy",
        "title": "Falcon Heavy porta Roman verso L2: lancio riuscito da 39A",
        "summary": (
            "Decollo alle 13:26 italiane da LC-39A, due booster a LZ-2 e LZ-40, "
            "telescopio sganciato alle 7:57 EDT. Il tredicesimo Falcon Heavy consegna "
            "il flagship NASA da 4,3 miliardi. Centro speso, laterali recuperati."
        ),
        "href": "../documenti%20per%20sito/spacex_falcon_heavy_roman.html",
        "image": "../documenti%20per%20sito/assets_roman/fh-liftoff-still.jpg",
        "image_alt": "Falcon Heavy al decollo da LC-39A con il telescopio Roman, 30 agosto 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-08-25",
        "date_label": "25 agosto 2026",
        "tag": "SpaceX · Louisiana",
        "title": "Starbase Louisiana: SpaceX annuncia il spaceport da 100 miliardi",
        "summary": (
            "Vermilion Parish, 125.000 acri, cinque complessi e dieci pad Starship. "
            "Costruzione 2027, primo lancio 2029. Musk su X: oltre una dozzina di torri, "
            "piu di 30 voli al giorno. Aggiornato al 27 agosto."
        ),
        "href": "../documenti%20per%20sito/spacex_starbase_louisiana.html",
        "image": "../documenti%20per%20sito/assets_starbase_la/render-costa.jpg",
        "image_alt": "Rendering ufficiale SpaceX di Starbase Louisiana lungo la costa del Golfo",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-08-18",
        "date_label": "18 agosto 2026",
        "tag": "SpaceX · Starship",
        "title": "Ship 40 a Christmas Island: dopo 24 giorni SpaceX guida Flight 13 in acque calme",
        "summary": (
            "Il recovery team ha portato lo scafo da 52 m al largo di Christmas Island. "
            "Ingegneri in arrivo per ispezionare in acque piu calme prima del tentativo "
            "di rientro a Starbase. Undici giorni fa Musk diceva che il recupero non sembrava andare."
        ),
        "href": "../documenti%20per%20sito/spacex_s40_christmas_island.html",
        "image": "../documenti%20per%20sito/assets_s40/s40-christmas-1.jpg",
        "image_alt": "Ship 40 al largo di Christmas Island, foto ufficiale SpaceX del 18 agosto 2026",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-08-11",
        "date_label": "11 agosto 2026",
        "tag": "SpaceX · All-hands",
        "title": "All-hands SpaceX: Musk scommette l'azienda sull'AI per finanziare Luna e Marte",
        "summary": (
            "Video di 29 minuti agli dipendenti: i ricavi AI superano razzi e Starlink a settembre, "
            "10 GW entro fine 2027, 99% del valore in 4-5 anni. Grok sul corpus SpaceX. Promessa: "
            "chi lavora qui potra andare sulla Luna o su Marte."
        ),
        "href": "../documenti%20per%20sito/spacex_allhands_agosto_2026.html",
        "image": "../documenti%20per%20sito/assets_earnings/starship_ignition.jpg",
        "image_alt": "Starship all'accensione, archivio fotografico del sito",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-08-05",
        "date_label": "5 agosto 2026",
        "tag": "SpaceX · Luna",
        "title": "Falcon 9 sulla Luna: upper stage colpisce vicino a Einstein",
        "summary": (
            "Il 5 agosto 2026 il secondo stadio 2025-010D ha impattato la Luna a ~8.700 km/h. "
            "Predizione pubblica, spettro VLT, foto prima/dopo di Danuri. Cosa e successo e perche conta."
        ),
        "href": "../documenti%20per%20sito/spacex_falcon9_impatto_luna.html",
        "image": "../documenti%20per%20sito/assets_luna/falcon9_liftoff.jpg",
        "image_alt": "Falcon 9 al decollo, archivio fotografico del sito",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-08-04",
        "date_label": "4 agosto 2026",
        "tag": "SpaceX · Earnings",
        "title": "Prima earnings call pubblica: Starlink paga, l'AI brucia Capex",
        "summary": (
            "Q2 2026 da societa quotata: ricavi 7,81 mld (+92%), Starlink a 12M abbonati, "
            "Capex AI 15,8 mld, path verso 100 mld di ARR e proiezione 1T revenue anticipata. "
            "Numeri, citazioni call e lettura nerd."
        ),
        "href": "../documenti%20per%20sito/spacex_q2_2026_earnings.html",
        "image": "../documenti%20per%20sito/assets_earnings/falcon9_liftoff.jpg",
        "image_alt": "Falcon 9 al decollo, archivio fotografico del sito",
        "badge": "Dossier archiviato",
        "breaking": False,
        "company": "spacex",
    },
    {
        "date": "2026-08-03",
        "date_label": "3 agosto 2026",
        "tag": "SpaceX · Louisiana",
        "title": "SpaceX e Pecan Island: deal costiero in fasi finali",
        "summary": (
            "Accordo tra Stato, settlement Exxon e possibile spaceport Starship su palude "
            "costiera nel Vermilion Parish. Premesse, cronologia, mappa e ultimi aggiornamenti."
        ),
        "href": "../documenti%20per%20sito/spacex_louisiana_pecan_island.html",
        "image": "../documenti%20per%20sito/assets_louisiana/pecan_island_location_2003.jpg",
        "image_alt": "Landsat di Pecan Island, Vermilion Parish, Louisiana",
        "badge": "Dossier archiviato",
    },
]


def clean(value):
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()[:10]
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, str):
        lines = [re.sub(r"\s+", " ", line).strip() for line in value.splitlines()]
        lines = [line for line in lines if line]
        if lines:
            deduped = []
            for line in lines:
                if not deduped or deduped[-1] != line:
                    deduped.append(line)
            return re.sub(r"\s+", " ", " ".join(deduped)).strip()
        return ""
    return value


def rows_from_sheet(path, sheet_name, header_row):
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook[sheet_name]
    headers = [cell.value for cell in sheet[header_row]]
    rows = []
    for row in sheet.iter_rows(min_row=header_row + 1, values_only=True):
        if not any(value is not None for value in row):
            continue
        item = {}
        for index, header in enumerate(headers):
            if header is None or index >= len(row):
                continue
            item[str(header)] = clean(row[index])
        rows.append(item)
    return rows


def extract_upcoming_launches():
    node_code = r"""
const fs = require("fs");
const text = fs.readFileSync("spacex_lanci_fino_luglio_2026 (1).html", "utf8");
const match = text.match(/const launches = \[([\s\S]*?)\];/);
if (!match) throw new Error("launches not found");
const launches = Function("return [" + match[1] + "];")();
console.log(JSON.stringify(launches.map((launch) => ({
  id: launch.id,
  cat: launch.cat,
  name: launch.name,
  status: launch.status,
  rocket: launch.rocket,
  dateLabel: launch.dateLabel,
  iso: launch.iso,
  window: launch.window,
  site: launch.site,
  landing: launch.landing,
  orbit: launch.orbit,
  payload: launch.payload,
  summary: launch.summary,
  news: launch.news,
  sources: (launch.sources || []).map((source) => ({ label: source[0], url: source[1] }))
}))));
"""
    try:
        output = subprocess.check_output(["node", "-e", node_code], cwd=ROOT, text=True, encoding="utf-8")
        launches = json.loads(output)
    except Exception:
        return []
    now = datetime.now(timezone.utc)
    upcoming = []
    for launch in launches:
        categories = launch.get("cat") or []
        iso = launch.get("iso")
        if "exact" in categories and iso:
            try:
                launch_time = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
            except ValueError:
                launch_time = None
            if launch_time and launch_time <= now:
                continue
        upcoming.append(launch)
    return sorted(upcoming, key=lambda item: str(item.get("iso") or "9999"))


def launch_manifest_metadata():
    path = ROOT / "spacex_lanci_fino_luglio_2026 (1).html"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    updated_at = re.search(r'const launchesUpdatedAt = "([^"]+)";', text)
    version = re.search(r'const launchesDataVersion = "([^"]+)";', text)
    return {
        "updatedAt": updated_at.group(1) if updated_at else "data non disponibile",
        "version": version.group(1) if version else "non-disponibile",
    }


def falcon_data():
    path = ROOT / "01_workbook" / "lanci_spacex.xlsx"
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    dashboard = workbook["dashboard"]
    elenco = workbook["elenco"]
    current_year = datetime.now().year
    metrics = {
        "lanci": clean(dashboard["A4"].value),
        "successi": clean(dashboard["C4"].value),
        "tasso": clean(dashboard["E4"].value),
        "boosterMax": clean(dashboard["G4"].value),
        "falconHeavy": clean(dashboard["I4"].value),
        "padAttivi": clean(dashboard["K4"].value),
        "primo": clean(dashboard["A7"].value),
        "ultimo": clean(dashboard["C7"].value),
        "recordAggiuntivi": clean(dashboard["E7"].value),
        "tentativiRecupero": clean(dashboard["G7"].value),
        "recuperiRiusciti": clean(dashboard["I7"].value),
        "boosterRiutilizzati": clean(dashboard["K7"].value),
    }
    annual = [
        {
            "anno": row.get("anno"),
            "lanci": row.get("lanci principali"),
            "successi": row.get("successi"),
            "falliti": row.get("falliti o parziali"),
            "tasso": row.get("tasso successo"),
        }
        for row in rows_from_sheet(path, "serie_annuale", 3)
        if row.get("anno") is not None and int(row.get("anno")) <= current_year
    ]
    pad_sheet = workbook["per_pad_orbita"]
    pads = [
        {"pad": clean(row[0]), "lanci": clean(row[1]), "quota": row[2]}
        for row in pad_sheet.iter_rows(min_row=4, max_col=3, values_only=True)
        if row[0]
    ]
    landing_rows = rows_from_sheet(path, "booster_landing", 3)
    landing = [
        {
            "codice": row.get("codice landing"),
            "record": row.get("record"),
            "tentativi": row.get("tentativi"),
            "recuperi": row.get("recuperi riusciti"),
        }
        for row in landing_rows
        if row.get("codice landing")
    ][:8]
    headers = [clean(cell.value) for cell in elenco[1]]
    latest = {}
    launch_rows = []
    for values in elenco.iter_rows(min_row=2, values_only=True):
        row = {
            header: clean(values[index]) if index < len(values) else None
            for index, header in enumerate(headers)
            if header
        }
        if row.get('tipo_record') != 'Lancio principale' or str(row.get('id_lancio') or '').startswith('SIM-'):
            continue
        if not row.get('lanciatore'):
            continue
        if row.get('id_lancio') == 'SX-0034':
            # Amos-6: evento a terra prima del decollo, escluso dai lanci come nell'archivio.
            continue
        launch_rows.append(row)
        if (
            row.get("data")
            and row.get("lanciatore")
            and row.get("cliente")
        ):
            latest = {
                "nr": row.get("nr"),
                "data": row.get("data"),
                "lanciatore": row.get("lanciatore"),
                "cliente": row.get("cliente"),
                "stato": row.get("stato"),
                "orbita": row.get("orbita"),
                "landing": row.get("landing"),
                "booster": row.get("booster"),
                "voli": row.get("voli"),
                "pad": row.get("dove"),
            }
    # Le metriche generali seguono tutti i lanci principali effettivi dell'Excel.
    metrics['lanci'] = len(launch_rows)
    metrics['successi'] = sum(r.get('stato') == 'successo' for r in launch_rows)
    decided = sum(r.get('stato') in ('successo', 'parziale', 'fallito') for r in launch_rows)
    metrics['tasso'] = metrics['successi'] / decided if decided else None
    metrics['falconHeavy'] = sum(r.get('famiglia_lanciatore') == 'Falcon Heavy' for r in launch_rows)
    # Il dashboard Excel conta i pad per ID: il campo descrittivo "dove"
    # ha grafie storiche diverse e gonfierebbe il totale.
    metrics['ultimo'] = latest.get('data')
    # Il riepilogo Excel include anche le righe tecniche dei booster nel recupero.
    # Conserviamo questi due totali dal dashboard, senza limitarli ai lanci principali.
    by_year = {}
    by_launcher = {}
    for r in launch_rows:
        year = int(r.get('year') or 0)
        by_year.setdefault(year, []).append(r)
        by_launcher.setdefault(r['lanciatore'], []).append(r)
    annual = [{'anno': year, 'lanci': len(rows),
               'successi': sum(r.get('stato') == 'successo' for r in rows),
               'falliti': sum(r.get('stato') in ('fallito', 'parziale') for r in rows),
               'tasso': sum(r.get('stato') == 'successo' for r in rows) / max(1, sum(r.get('stato') in ('successo','fallito','parziale') for r in rows))}
              for year, rows in sorted(by_year.items()) if year <= current_year]
    launchers = [
        {'lanciatore': name, 'lanci': len(group),
         'successi': sum(r.get('stato') == 'successo' for r in group),
         'tasso': sum(r.get('stato') == 'successo' for r in group) /
                  max(1, sum(r.get('stato') in ('successo', 'parziale', 'fallito') for r in group))}
        for name, group in by_launcher.items()
    ]
    pads = [r for r in pads if r['pad'] in {x.get('dove') for x in launch_rows}]
    for p in pads:
        p['lanci'] = sum(x.get('dove') == p['pad'] for x in launch_rows)
        p['quota'] = p['lanci'] / len(launch_rows) if launch_rows else 0
    if any(r.get('landing') == 'Splashdown' for r in launch_rows):
        landing.append({'codice': 'Splashdown',
                        'record': sum(r.get('landing') == 'Splashdown' for r in launch_rows),
                        'tentativi': 0, 'recuperi': 0})
    return {"metrics": metrics, "annual": annual, "launchers": launchers, "pads": pads, "landing": landing, "latest": latest}


def operational_starship_data():
    """Voli avvenuti nel registro principale; esclude esplicitamente le prove."""
    path = ROOT / '01_workbook' / 'lanci_spacex.xlsx'
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook['elenco']
    headers = [cell.value for cell in sheet[1]]
    out = []
    if 'id_lancio' not in headers:
        return out
    for values in sheet.iter_rows(min_row=2, values_only=True):
        row = dict(zip(headers, values))
        if row.get('tipo_record') != 'Lancio principale' or not str(row.get('lanciatore') or '').startswith('Starship'):
            continue
        if str(row.get('id_lancio') or '').startswith('SIM-'):
            continue
        out.append(row)
    # Rientri di Super Heavy e Ship dal foglio recuperi_veicoli (nomi dei siti dal foglio siti).
    sites = {}
    recoveries = {}
    if 'siti' in workbook.sheetnames:
        sites_sheet = workbook['siti']
        site_headers = [cell.value for cell in sites_sheet[1]]
        for values in sites_sheet.iter_rows(min_row=2, values_only=True):
            site = dict(zip(site_headers, values))
            if site.get('id_sito'):
                sites[site['id_sito']] = site.get('nome')
    if 'recuperi_veicoli' in workbook.sheetnames:
        rec_sheet = workbook['recuperi_veicoli']
        rec_headers = [cell.value for cell in rec_sheet[1]]
        for values in rec_sheet.iter_rows(min_row=2, values_only=True):
            rec = dict(zip(rec_headers, values))
            if rec.get('id_lancio'):
                rec['sito_effettivo'] = sites.get(rec.get('sito_effettivo_id'))
                recoveries.setdefault(rec['id_lancio'], []).append(rec)
    for row in out:
        row['recuperi'] = recoveries.get(row.get('id_lancio'), [])
    return out


def electron_data():
    path = ROOT / "electronlab" / "lanci_electron.xlsx"
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook["elenco"]
    headers = [clean(cell.value) for cell in sheet[1]]
    launches = []
    for values in sheet.iter_rows(min_row=2, values_only=True):
        if not any(value is not None for value in values):
            continue
        launches.append(
            {
                header: clean(values[index]) if index < len(values) else None
                for index, header in enumerate(headers)
                if header
            }
        )
    successes = sum(row.get("stato") == "successo" for row in launches)
    failures = sum(row.get("stato") == "fallito" for row in launches)
    annual = []
    for year in sorted({int(row["anno"]) for row in launches if row.get("anno") is not None}):
        rows = [row for row in launches if int(row.get("anno") or 0) == year]
        ok = sum(row.get("stato") == "successo" for row in rows)
        annual.append({"anno": year, "lanci": len(rows), "successi": ok, "falliti": len(rows) - ok})
    pads = []
    for pad in sorted({str(row.get("pad") or "Non indicato") for row in launches}):
        count = sum(str(row.get("pad") or "Non indicato") == pad for row in launches)
        pads.append({"pad": pad, "lanci": count, "quota": count / len(launches) if launches else 0})
    pads.sort(key=lambda item: item["lanci"], reverse=True)
    orbits = []
    for orbit in sorted({str(row.get("orbita") or "Non indicata") for row in launches}):
        count = sum(str(row.get("orbita") or "Non indicata") == orbit for row in launches)
        orbits.append({"orbita": orbit, "lanci": count, "quota": count / len(launches) if launches else 0})
    orbits.sort(key=lambda item: item["lanci"], reverse=True)
    latest = launches[-1] if launches else {}
    metrics = {
        "lanci": len(launches),
        "successi": successes,
        "fallimenti": failures,
        "tasso": successes / len(launches) if launches else None,
        "primo": launches[0].get("data") if launches else None,
        "ultimo": latest.get("data"),
        "annoCorrente": sum(int(row.get("anno") or 0) == datetime.now().year for row in launches),
        "pad": len(pads),
    }
    return {"metrics": metrics, "annual": annual, "pads": pads, "orbits": orbits, "latest": latest}


def electron_upcoming_data():
    path = ROOT / "electronlab" / "prossimi_lanci_electron.json"
    if not path.exists():
        return []
    launches = json.loads(path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    upcoming = []
    for launch in launches:
        iso = launch.get("iso") or launch.get("validUntil")
        if iso:
            try:
                launch_time = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
            except ValueError:
                launch_time = None
            if launch_time and launch_time <= now:
                continue
        upcoming.append(launch)
    return sorted(upcoming, key=lambda item: str(item.get("iso") or item.get("validUntil") or "9999"))


def starship_data():
    path = ROOT / "01_workbook" / "sviluppo_starship.xlsx"
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    dashboard = workbook["Dashboard"]
    metrics = {
        "eventi": clean(dashboard["A5"].value),
        "voli": clean(dashboard["C5"].value),
        "catch": clean(dashboard["E5"].value),
        "reflight": clean(dashboard["G5"].value),
        "stato": clean(dashboard["I5"].value),
        "statoDettaglio": clean(dashboard["I6"].value),
    }
    flights = [
        {
            "flight": row.get("Flight"),
            "data": row.get("Data"),
            "veicolo": row.get("Veicolo"),
            "block": row.get("Block"),
            "milestone": row.get("Milestone"),
            "booster": row.get("Booster"),
            "ship": row.get("Ship"),
            "esito": row.get("Esito integrato"),
            "lezione": row.get("Lezione"),
        }
        for row in rows_from_sheet(path, "Voli integrati", 4)
        if row.get("Flight")
    ]
    themes = [
        {
            "tema": row.get("Tema"),
            "sintesi": row.get("Sintesi integrata"),
            "impatto": row.get("Impatto"),
        }
        for row in rows_from_sheet(path, "Temi e sintesi", 4)
        if row.get("Tema")
    ]
    timeline = [
        {
            "data": row.get("Data"),
            "anno": row.get("Anno"),
            "fase": row.get("Fase"),
            "evento": row.get("Evento"),
            "categoria": row.get("Categoria"),
            "veicolo": row.get("Veicolo/Missione"),
            "esito": row.get("Esito"),
            "dettagli": row.get("Dettagli"),
            "impatto": row.get("Impatto"),
            "fonte": row.get("Fonte"),
        }
        for row in rows_from_sheet(path, "Timeline integrata", 4)
        if row.get("Evento")
    ]
    sources = [
        {"documento": row.get("Documento"), "fonte": row.get("Fonte")}
        for row in rows_from_sheet(path, "Fonti", 4)
        if row.get("Documento") and row.get("Fonte")
    ]
    metrics["eventi"] = len(timeline)
    return {"metrics": metrics, "flights": flights, "themes": themes, "timeline": timeline, "sources": sources}


def literal_assignment(path, name):
    text = path.read_text(encoding="utf-8")
    marker = f"{name} = "
    start = text.index(marker) + len(marker)
    while start < len(text) and text[start].isspace():
        start += 1
    if text[start] not in "[{(":
        raise ValueError(f"{name} literal not found")
    opener = text[start]
    closer = {("["): "]", ("{"): "}", ("("): ")"}[opener]
    depth = 0
    in_string = None
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == in_string:
                in_string = None
            continue
        if char in ("'", '"'):
            in_string = char
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return ast.literal_eval(text[start : index + 1])
    raise ValueError(f"{name} literal not closed")


def pad_launch_data():
    coords = {
        "SLC-40": (28.5619, -80.5772, "Florida"),
        "LC-39A": (28.6084, -80.6043, "Florida"),
        "SLC-4E": (34.6320, -120.6106, "California"),
        "SLC-6": (34.5811, -120.6266, "California"),
        "BOCA CHICA PAD 1": (25.9971, -97.1567, "Texas"),
        "BOCA CHICA PAD 2": (25.9980, -97.1544, "Texas"),
    }
    images = {
        "SLC-40": "pad_slc-40.png",
        "LC-39A": "pad_lc-39a.png",
        "SLC-4E": "pad_slc-4e.png",
        "SLC-6": "pad_slc-6.png",
        "BOCA CHICA PAD 1": "pad_boca_chica_pad_1.png",
        "BOCA CHICA PAD 2": "pad_boca_chica_pad_2.png",
    }
    pads = [
        {
            "title": "SLC-37B",
            "subtitle": "Da pad storico Saturn e Delta IV a futuro sito Starship di SpaceX",
            "location": "Cape Canaveral Space Force Station, Florida",
            "full": "Space Launch Complex 37B",
            "lat": 28.5319,
            "lng": -80.5648,
            "region": "Florida",
            "image": "pad 37b.png",
            "timeline": [
                {"date": "1964-1968", "text": "SLC-37 viene usato per missioni Saturn I e Saturn IB durante l'era Apollo."},
                {"date": "2002-2024", "text": "Il complesso viene riattivato come SLC-37B per il programma Delta IV e Delta IV Heavy di ULA."},
                {"date": "9 aprile 2024", "text": "Ultimo lancio Delta IV Heavy dal pad con NROL-70: si chiude l'era Delta IV a SLC-37B."},
                {"date": "21 febbraio 2024", "text": "Il Department of the Air Force avvia l'EIS per valutare SLC-37 come futuro sito Starship/Super Heavy."},
                {"date": "Marzo 2025", "text": "SpaceX ottiene un limited Right of Entry per sopralluoghi, verifiche tecniche e attivita preliminari."},
                {"date": "6 giugno 2025", "text": "Viene pubblicato il Draft EIS: la proposta prevede la ricostruzione del sito per supportare fino a 76 lanci Starship/Super Heavy all'anno."},
                {"date": "12 giugno 2025", "text": "Demolizione della storica infrastruttura Delta IV, inclusa la Mobile Service Tower. Inizia la trasformazione fisica del complesso."},
                {"date": "20 novembre 2025", "text": "Il Department of the Air Force firma il Record of Decision: SpaceX e autorizzata a riqualificare SLC-37 per Starship/Super Heavy tramite accordi immobiliari con la U.S. Space Force."},
                {"date": "Dicembre 2025", "text": "SpaceX comunica che l'approvazione e stata ricevuta e che la costruzione e iniziata."},
            ],
            "current": [
                "SLC-37B e nella fase di assegnazione e riqualificazione a favore di SpaceX.",
                "Non si tratta di un normale affitto pubblico gia visibile come contratto privato: la forma ufficiale indicata nei documenti e un real property agreement con la U.S. Space Force.",
                "La riconversione del sito e in corso.",
                "Prima dei lanci operativi Starship da questo pad serviranno ulteriori passaggi regolatori FAA, in particolare sulle analisi dello spazio aereo.",
                "Capacita prevista: fino a 76 lanci e 152 atterraggi annui.",
            ],
            "source_note": "Sintesi cronologica basata su documentazione pubblica DAF/USSF, processo EIS e comunicazioni SpaceX.",
        }
    ]

    generated = literal_assignment(ROOT / "03_script" / "genera_infografiche_pad.py", "PADS")
    for item in generated:
        lat, lng, region = coords[item["title"]]
        pads.append(
            {
                "title": item["title"],
                "subtitle": item["subtitle"],
                "location": item["location"],
                "full": item["full"],
                "lat": lat,
                "lng": lng,
                "region": region,
                "image": images[item["title"]],
                "timeline": item["timeline"],
                "current": item["current"],
                "source_note": item["source_note"],
            }
        )
    for index, item in enumerate(pads, start=1):
        item["id"] = f"pad-{index}"
        item["imageHref"] = f"../pad_di_lancio/{quote(item['image'])}"
    return pads


def spacex_locations_data():
    return [
        {
            "id": "loc-hawthorne",
            "name": "SpaceX Hawthorne",
            "short": "Hawthorne, California",
            "region": "California",
            "status": "Operativa",
            "role": "Sede storica e produzione",
            "lat": 33.9199,
            "lng": -118.3275,
            "address": "1 Rocket Road, Hawthorne, CA 90250",
            "coords": "33.9199 N, 118.3275 W",
            "summary": "Sede storica e principale stabilimento ingegneristico-produttivo di SpaceX.",
            "details": [
                "Qui sono stati progettati e costruiti Falcon 9, Falcon Heavy e Dragon.",
                "Resta un nodo tecnico e produttivo centrale anche dopo gli annunci di trasferimento operativo in Texas.",
                "Il marker rappresenta il complesso di Rocket Road.",
            ],
            "source_note": "Punto e descrizione ripresi dal file mappa locale originario.",
        },
        {
            "id": "loc-redmond",
            "name": "SpaceX Starlink Redmond",
            "short": "Redmond, Washington",
            "region": "Washington",
            "status": "Operativa",
            "role": "Produzione satelliti Starlink",
            "lat": 47.6939,
            "lng": -122.0336,
            "address": "Redmond, Washington, area Seattle",
            "coords": "47.6939 N, 122.0336 W",
            "summary": "Stabilimento dedicato alla produzione in serie dei satelliti Starlink.",
            "details": [
                "La struttura sostiene il rapido dispiegamento della costellazione Starlink.",
                "Il punto e rappresentativo dell'area industriale Redmond usata per Starlink.",
                "La mappa locale indicava una media 2026 di circa 70 satelliti prodotti a settimana.",
            ],
            "source_note": "Punto rappresentativo e note dal file mappa locale originario.",
        },
        {
            "id": "loc-vandenberg",
            "name": "SpaceX Vandenberg SLC-4E",
            "short": "Vandenberg SFB, California",
            "region": "California",
            "status": "Operativa",
            "role": "Lanci costa ovest",
            "lat": 34.6320,
            "lng": -120.6106,
            "address": "Space Launch Complex 4 East, Vandenberg Space Force Base, CA",
            "coords": "34.6320 N, 120.6106 W",
            "summary": "Pad Falcon 9 per orbite polari, SSO e missioni dalla costa ovest.",
            "details": [
                "Usato per missioni Starlink ad alta inclinazione e payload governativi.",
                "Lavora con LZ-4 per i ritorni a terra quando il profilo missione lo consente.",
                "E il riferimento operativo SpaceX principale sulla West Coast.",
            ],
            "source_note": "Coordinate e descrizione dalla mappa locale, coerenti con la pagina pad.",
        },
        {
            "id": "loc-mcgregor",
            "name": "SpaceX McGregor Test Facility",
            "short": "McGregor, Texas",
            "region": "Texas",
            "status": "Operativa",
            "role": "Test motori e stadi",
            "lat": 31.3916,
            "lng": -97.4574,
            "address": "McGregor Rocket Development and Test Facility, McGregor, TX",
            "coords": "31.3916 N, 97.4574 W",
            "summary": "Complesso di prova per motori, propulsori e stadi prima del volo.",
            "details": [
                "Qui vengono collaudati motori Merlin e Raptor.",
                "La struttura ospita prove statiche e test di qualifica di componenti critici.",
                "Il punto indica l'area rappresentativa del grande sito di test.",
            ],
            "source_note": "Punto e sintesi derivati dal file mappa locale originario.",
        },
        {
            "id": "loc-starbase",
            "name": "SpaceX Starbase",
            "short": "Starbase, Texas",
            "region": "Texas",
            "status": "Operativa / in espansione",
            "role": "Sviluppo, produzione e lancio Starship",
            "lat": 25.9970,
            "lng": -97.1570,
            "address": "Boca Chica Blvd, Starbase, Brownsville, TX 78521",
            "coords": "25.9970 N, 97.1570 W",
            "summary": "Sito integrato di sviluppo, produzione e lancio orbitale Starship.",
            "details": [
                "Comprende fabbriche, pad orbitali, aree di test e infrastrutture di controllo.",
                "E il centro piu visibile della transizione SpaceX verso Starship.",
                "Il marker e un punto rappresentativo dell'area Starbase/Boca Chica.",
            ],
            "source_note": "Punto rappresentativo dal file mappa locale originario.",
        },
        {
            "id": "loc-lc39a",
            "name": "SpaceX LC-39A",
            "short": "Kennedy Space Center, Florida",
            "region": "Florida",
            "status": "Falcon operativo / Starship in costruzione",
            "construction": True,
            "role": "Lanci Falcon e nuovo pad Starship",
            "lat": 28.6084,
            "lng": -80.6043,
            "address": "Launch Complex 39A, Kennedy Space Center, Merritt Island, FL",
            "coords": "28.6084 N, 80.6043 W",
            "summary": "Complesso operativo per Falcon; il nuovo pad Starship è in costruzione e non viene indicato come operativo.",
            "details": [
                "L'infrastruttura Falcon esistente e il nuovo pad Starship hanno stati diversi.",
                "Il progetto Starship comprende torre, sistemi di lancio e recupero, propellenti e impianti di supporto.",
                "Completamento del pad previsto da SpaceX entro fine 2026: obiettivo, non data di lancio confermata.",
                "Il processo ambientale FAA è concluso con EIS e ROD; non sostituisce la licenza per le operazioni.",
            ],
            "source_note": "SpaceX, prospetto del 5 giugno 2026, p. 109; FAA, EIS/ROD LC-39A. Stato rivisto il 9 ottobre 2026.",
        },
        {
            "id": "loc-slc37",
            "name": "SpaceX SLC-37 · due pad Starship",
            "short": "Cape Canaveral SFS, Florida",
            "region": "Florida",
            "status": "In costruzione / non operativo per Starship",
            "construction": True,
            "role": "Due nuove piattaforme Starship / Super Heavy",
            "lat": 28.5319,
            "lng": -80.5648,
            "address": "Space Launch Complex 37, Cape Canaveral Space Force Station, FL",
            "coords": "28.5319 N, 80.5648 W · riferimento del complesso storico, non delle singole nuove torri",
            "summary": "Riqualificazione in corso dell'ex complesso Delta IV per due piattaforme orbitali Starship.",
            "details": [
                "Prima e seconda piattaforma: previste nello stesso progetto; nessuna è indicata come operativa.",
                "La FAA conferma l'avvio dello sviluppo delle infrastrutture dopo il ROD DAF del novembre 2025.",
                "Nuova analisi ambientale supplementare FAA avviata il 29 settembre 2026; commenti fino al 14 ottobre.",
                "Servono la modifica della licenza e le decisioni sullo spazio aereo prima delle operazioni commerciali.",
                "Il limite studiato di 76 lanci annui riguarda tutto SLC-37, non ciascuna piattaforma.",
            ],
            "source_note": "FAA, pagina SLC-37 aggiornata il 5 ottobre 2026; DAF EIS/ROD; SpaceX, prospetto del 5 giugno 2026. Coordinate rappresentative.",
        },
        {
            "id": "loc-slc6",
            "name": "SpaceX Vandenberg SLC-6",
            "short": "Vandenberg SFB, California",
            "region": "California",
            "status": "In riconversione / lavori in corso",
            "construction": True,
            "role": "Futuro pad Falcon 9 e Falcon Heavy",
            "lat": 34.5811,
            "lng": -120.6266,
            "address": "Space Launch Complex 6, Vandenberg Space Force Base, CA",
            "coords": "34.5811 N, 120.6266 W · punto rappresentativo del complesso",
            "summary": "Conversione dell'ex sito Delta IV per Falcon, con due nuove piazzole di atterraggio previste.",
            "details": [
                "Demolizione delle vecchie strutture documentata dalla Space Force il 16 giugno 2026.",
                "Progetto per Falcon 9 e Falcon Heavy: non un pad Starship.",
                "Previste due nuove landing zone e modifiche all'edificio di integrazione e ai collegamenti con la rampa.",
                "Fino a 100 lanci Falcon annui complessivi fra SLC-4 e SLC-6, inclusi fino a 5 Falcon Heavy da SLC-6.",
                "Le capacità analizzate non sono il numero di missioni già effettuate né un calendario di debutto.",
            ],
            "source_note": "Space Launch Delta 30, comunicato del 16 giugno 2026; DAF Final EIS e FAA ROD dell'ottobre 2025. Verifica: 9 ottobre 2026.",
        },
        {
            "id": "loc-slc40",
            "name": "SpaceX SLC-40",
            "short": "Cape Canaveral SFS, Florida",
            "region": "Florida",
            "status": "Operativa",
            "role": "Workhorse Falcon 9",
            "lat": 28.5619,
            "lng": -80.5772,
            "address": "Space Launch Complex 40, Cape Canaveral Space Force Station, FL",
            "coords": "28.5619 N, 80.5772 W",
            "summary": "Pad Falcon 9 ad altissima cadenza sulla costa est.",
            "details": [
                "Supporta gran parte dei lanci Starlink, CRS e payload commerciali.",
                "La torre Dragon ha aumentato la ridondanza rispetto a LC-39A.",
                "E il sito operativo piu regolare nella macchina Falcon 9.",
            ],
            "source_note": "Coordinate e sintesi dal file mappa locale originario.",
        },
        {
            "id": "loc-louisiana",
            "name": "Starbase Louisiana",
            "short": "Pecan Island / Freshwater City, Louisiana",
            "region": "Louisiana",
            "status": "Annunciata, non operativa",
            "role": "Secondo Starbase / mega-sito Starship",
            "lat": 29.580,
            "lng": -92.450,
            "address": "Zona costiera a sud della LA-82, Vermilion Parish",
            "coords": "29.580 N, 92.450 W, punto rappresentativo",
            "summary": "Annunciata il 25 agosto 2026: ~125.000 acri, costruzione 2027, primo lancio 2029.",
            "details": [
                "SpaceX e lo Stato della Louisiana hanno annunciato Starbase Louisiana il 25 agosto 2026.",
                "Circa 125.000 acri di palude costiera; cinque complessi da due pad, spaceport autosufficiente.",
                "Cantiere dichiarato nel 2027, primo Starship nel 2029. Nessun pad operativo oggi.",
                "La mappa mostra un poligono approssimativo: il punto non e una localita puntuale.",
            ],
            "source_note": "Annuncio SpaceX / LED del 25 agosto 2026; perimetro ancora indicativo.",
            "proposed": True,
            "polygon": [
                [29.632, -92.525],
                [29.632, -92.365],
                [29.385, -92.365],
                [29.385, -92.525],
            ],
        },
    ]


def json_for_html(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def page_path(slug):
    return f"{slug}.html"


def section_href(slug, from_section):
    return page_path(slug) if from_section else f"sezioni/{page_path(slug)}"


def nav_html(current, from_section, path_prefix=""):
    home_href = "../index.html" if from_section else "index.html"
    links = [("Home", home_href)]
    links.extend(
        (item["title"], section_href(item["slug"], from_section)) for item in NAV_UTILITY_SECTIONS
    )
    links.extend((item["title"], section_href(item["slug"], from_section)) for item in MAIN_SECTIONS)
    return "\n".join(
        f'<a class="{ "active" if key == current else "" }" href="{path_prefix}{href}">{escape(label)}</a>'
        for label, href in links
        for key in [label.lower().replace(" ", "-") if label != "Home" else "home"]
    )


def head_html(title, css_href, extra_head=""):
    return f"""<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | Rivoluzione Spaziale</title>
<link rel="stylesheet" href="{css_href}">
{extra_head}
</head>
"""


def shell(title, current, from_section, body, extra_script="", extra_head="", css_version=None, *, path_prefix=""):
    css_path = "../css/style.css" if from_section else "css/style.css"
    css_href = f"{path_prefix}{css_path}?v={css_version or CSS_VERSION}"
    return f"""{head_html(title, css_href, extra_head)}
<body>
<header class="topbar">
  <a class="brand" href="{path_prefix}{'../index.html' if from_section else 'index.html'}">Rivoluzione <span>Spaziale</span></a>
  <nav class="nav" aria-label="Navigazione principale">
{nav_html(current, from_section, path_prefix)}
  </nav>
</header>
<main>
{body}
</main>
<footer class="footer">
  Rivoluzione Spaziale. Sito statico multipagina pubblicato su GitHub Pages.
</footer>
{extra_script}
</body>
</html>
"""


def metric(value, label, href=None, title=None, variant=None):
    if href:
        title_attr = f' title="{escape(title)}"' if title else ""
        extra = f" metric-link-{variant}" if variant else ""
        return (
            f'<a class="metric metric-link{extra}" href="{escape(href)}"{title_attr}>'
            f"<b>{escape(str(value))}</b><span>{escape(label)}</span></a>"
        )
    return f'<div class="metric"><b>{escape(str(value))}</b><span>{escape(label)}</span></div>'


def flight15_pending(data):
    # Una previsione editoriale non deve restare "prossimo volo" dopo il decollo.
    try:
        completed = int(data["starship"]["metrics"]["voli"])
        latest_operational = max(
            (int(item.get("volo_programma") or 0)
             for item in data["starshipOperational"]), default=0
        )
    except (TypeError, ValueError):
        # Con dati non interpretabili non dichiarare un volo ancora futuro.
        return False
    return completed < 15 and latest_operational < 15


def flight15_completed(data):
    return any(str(item.get("volo_programma")) == "15" for item in data["starshipOperational"])


def starship_completed_count(data):
    # Il registro operativo include i voli orbitali che possono non essere
    # ancora duplicati nel vecchio workbook di sviluppo. Non sommarli due volte.
    return max(int(data["starship"]["metrics"]["voli"]), max(
        (int(item.get("volo_programma") or 0) for item in data["starshipOperational"]), default=0
    ))


def flight15_result():
    return """<section id="flight-15">
  <div class="inner">
    <div class="section-head"><h2>Flight 15: aggiornamento al 23 novembre 2026</h2><p>Volo del 13-14 novembre: seconda missione orbitale operativa e prima cattura di una Ship al ritorno dall'orbita. <a href="https://www.spacex.com/launches/starship-flight-15" style="color:#dff4ff;text-decoration:underline;text-underline-offset:3px;font-weight:800">Pagina missione SpaceX →</a></p></div>
    <article class="panel">
      <h3>Quarto volo V3: Ship catturata, booster dirottato</h3>
      <p>Flight 15 ha impiegato <strong>Booster 22</strong> e <strong>Ship 42</strong> (Block 3) da Starbase Pad 2. Il decollo è del <strong>13 novembre 2026 alle 22:47:36 UTC</strong> (23:47:36 CET). La missione, <strong>Starlink Group 31-02</strong>, ha rilasciato <strong>26 Starlink V3</strong>, tre dei quali con telecamere sullo scudo termico. SpaceX ha dichiarato il contatto con tutti i satelliti. Ship 42 è rimasta in orbita bassa (circa 276 per 278 km, inclinazione 30,5°) per <strong>22 ore, 32 minuti e 32 secondi</strong>, circa 14 orbite, la permanenza più lunga del programma. Il <strong>14 novembre alle 21:20:08 UTC</strong> (22:20:08 CET) i bracci della torre di Pad 2 l'hanno catturata: primo recupero di uno stadio superiore Starship dopo un volo orbitale. Il piano prevedeva anche il catch del booster. I criteri automatici lo hanno annullato: Elon Musk ha indicato una leggera sottoprestazione dei motori e propellente residuo insufficiente per il rientro in torre. Booster 22 ha acceso 13 motori, ha sostato in hover sul Golfo del Messico e, allo spegnimento, il sistema di terminazione del volo lo ha distrutto. Nessun recupero fisico del booster.</p>
      <div class="starship-status-grid">
        <div class="starship-status"><b>13 novembre · lancio</b><span>Pad 2; licenza FAA emessa il giorno del volo, con rientro di entrambi gli stadi.</span></div>
        <div class="starship-status"><b>26 Starlink V3</b><span>Rilasciati in circa 42 minuti; contatto stabilito con tutti i satelliti.</span></div>
        <div class="starship-status"><b>Ship 42</b><span>Circa 14 orbite, poi deorbit con un Raptor e catch alla torre di Pad 2.</span></div>
        <div class="starship-status pending"><b>Booster 22</b><span>Catch annullato; hover sul Golfo e distruzione con il flight termination system.</span></div>
      </div>
    </article>
    <article class="panel" style="margin-top:18px">
      <h3>Dopo il catch: Ship 42 non tornerà in volo</h3>
      <p>Il 18 novembre, al TomorrowX Summit, Elon Musk ha detto che Ship 42 potrebbe probabilmente rivolare dopo alcune settimane di ricondizionamento, ma che SpaceX intende conservarla per l'esposizione al pubblico, per il suo valore storico. Non è stata annunciata una sede definitiva. Il recupero del veicolo è quindi un risultato acquisito; il suo riutilizzo in un altro lancio non è avvenuto e non è il piano annunciato per questa nave. <a href="https://singjupost.com/transcript-elon-musk-on-why-the-future-should-make-you-glad-to-be-alive-tomorrowx-summit/">Trascrizione dell'intervento</a> · <a href="../documenti%20per%20sito/spacex_musk_dealbook_ship42.html">Dossier su Ship 42 in esposizione</a>.</p>
      <h3>Booster 22 e i residui sulle coste messicane</h3>
      <p>Il 17 novembre la Profepa ha comunicato la raccolta di residui a Playa Bagdad, in Tamaulipas, dopo il volo, con attività di verifica e custodia dei materiali. SpaceX, nella risposta del 19 novembre già raccolta nel dossier del sito, si è detta disponibile a collaborare e ha contestato l'attribuzione all'azienda di parte dei materiali e delle immagini diffuse online. Le dichiarazioni non equivalgono a un accertamento definitivo sull'origine di ogni frammento o sull'impatto ambientale. <a href="https://www.gob.mx/profepa/prensa/recolectan-y-aseguran-residuos-que-arribaron-a-playa-bagdad-tras-explosion-de-spacex">Comunicato Profepa</a> · <a href="https://x.com/SpaceX/status/2123516375805379040">Risposta SpaceX</a> · <a href="../documenti%20per%20sito/spacex_starship_flight15_detriti_messico.html">Dossier sui detriti</a>.</p>
    </article>
    <div class="cols" style="margin-top:18px">
      <article class="panel"><h3>Cosa ha chiuso Flight 15</h3><p>Rispetto a Flight 14, la Ship ha completato il profilo orbitale previsto e non un rientro abbreviato. È la prima volta che uno stadio superiore, dopo l'orbita, viene ripreso in volo dai bracci della torre. SpaceX descrive il volo come il passaggio che mancava al riuso dello stadio superiore.</p></article>
      <article class="panel"><h3>Cosa restava aperto al 23 novembre</h3><p>Il catch di un Super Heavy Block 3 non era ancora riuscito: le tre catture erano quelle dei voli 5, 7 e 8, su booster precedenti. <a href="#flight-16">Flight 16</a> lo ha ottenuto il 21 dicembre. Restano aperti il rilancio di una Ship già catturata e il rifornimento criogenico in orbita, necessario per Artemis.</p></article>
    </div>
  </div>
</section>
"""


def flight16_completed(data):
    return any(str(item.get("volo_programma")) == "16" for item in data["starshipOperational"])


def flight16_result(data):
    if not flight16_completed(data):
        return ""
    return """<section id="flight-16">
  <div class="inner">
    <div class="section-head"><h2>Flight 16: aggiornamento al 22 dicembre 2026</h2><p>Volo del 21-22 dicembre: terza missione orbitale operativa e primo recupero completo, con booster e Ship catturati dalla torre. <a href="https://www.spacex.com/launches/starship-flight-16" style="color:#dff4ff;text-decoration:underline;text-underline-offset:3px;font-weight:800">Pagina missione SpaceX →</a></p></div>
    <article class="panel">
      <h3>Quinto volo V3: entrambi gli stadi tornano alla torre</h3>
      <p>Flight 16 ha impiegato <strong>Booster 23</strong> e <strong>Ship 43</strong> (Block 3) da Starbase Pad 2. Il decollo è del <strong>21 dicembre 2026 alle 21:13:57 UTC</strong> (22:13:57 CET), un giorno dopo il rinvio per una perdita nell'impianto di terra del propellente. Circa sei minuti e mezzo dopo, i bracci della torre hanno preso Booster 23: è la prima cattura di un Super Heavy V3 e la quarta in totale. Ship 43 ha raggiunto un'orbita di 264 per 275 km, inclinata di 30,5°, e ha rilasciato <strong>24 Starlink V3</strong> della missione <strong>Starlink Group 31-03</strong>. Dopo circa 14 orbite è rientrata a Starbase e la stessa torre l'ha catturata il <strong>22 dicembre verso le 19:46 UTC</strong> (20:46 CET). <a href="../documenti%20per%20sito/spacex_starship_flight16_recupero_completo.html">Leggi il racconto del volo</a>.</p>
      <div class="starship-status-grid">
        <div class="starship-status"><b>21 dicembre · lancio</b><span>Pad 2, secondo tentativo dopo il rinvio del 20 dicembre.</span></div>
        <div class="starship-status"><b>24 Starlink V3</b><span>Rilasciati in orbita; tre hanno telecamere per osservare lo scudo termico.</span></div>
        <div class="starship-status"><b>Booster 23</b><span>Catturato a Pad 2. Un motore perso durante la frenata finale è stato compensato.</span></div>
        <div class="starship-status"><b>Ship 43</b><span>Circa 14 orbite, poi deorbit e cattura a Pad 2: è la seconda Ship presa dalla torre.</span></div>
      </div>
    </article>
    <div class="cols" style="margin-top:18px">
      <article class="panel"><h3>Cosa ha chiuso Flight 16</h3><p>Su Flight 15 il propellente del booster non era bastato per il ritorno. Con una riserva maggiore, Booster 23 ha completato il rientro. Per la prima volta tutti gli stadi di un sistema di lancio orbitale sono stati recuperati nella stessa missione.</p></article>
      <article class="panel"><h3>Cosa resta da dimostrare</h3><p>Nessuna Ship catturata è ancora tornata in volo. Restano aperti il rilancio di un veicolo V3, i tempi di ricondizionamento, il debutto dalla rampa LC-39A in Florida e il rifornimento criogenico in orbita, necessario per Artemis.</p></article>
    </div>
  </div>
</section>
"""


def flight15_preview(data):
    if not flight15_pending(data):
        return flight15_result()
    return f'''<section id="flight-15"><div class="inner">
    <div class="section-head"><h2>Verso Flight 15</h2><p>Aggiornamento editoriale del 13 ottobre 2026, distinto dal registro dei voli completati.</p></div>
    <article class="panel"><h3>Obiettivo: catturare anche la Ship</h3>
    <p>Musk indica quattro-sei settimane dal 10 ottobre, quindi circa il 7-21 novembre, per un tentativo di recuperare booster e Ship. È una stima, non una data confermata. Ship 42 e Booster 22 sono i veicoli associati al volo dagli osservatori; orario, carico e profilo definitivo restano da annunciare.</p>
    <div class="actions"><a class="button" href="{FLIGHT15_DOSSIER}">Flight 15: notizie, preparativi e punti ancora aperti</a></div></article>
    </div></section>'''


def flight15_window_times():
    start = datetime.fromisoformat(FLIGHT15_WINDOW["start"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(FLIGHT15_WINDOW["end"].replace("Z", "+00:00"))
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise ValueError("Finestra Flight 15 non valida: servono istanti con fuso e fine successiva all’inizio")
    italy = start.astimezone(ROME_TZ)
    texas = start.astimezone(ZoneInfo("America/Chicago"))
    date_label = f"{italy.day} {MONTHS_IT[italy.month]}"
    zones = (f"{start.astimezone(timezone.utc):%H:%M} UTC · {texas:%H:%M} in Texas ({texas.tzname()}) · "
             f"finestra di {int((end - start).total_seconds() / 60)} minuti")
    return date_label, f"{date_label} {italy.year} · {italy:%H:%M} italiane", zones, italy.strftime("%H:%M")


def flight15_window_countdown(data):
    if not flight15_pending(data):
        return ""
    window = FLIGHT15_WINDOW
    _, date_label, zones, _ = flight15_window_times()
    return f'''<div class="flight-window" data-launch-window data-start="{window['start']}" data-end="{window['end']}" data-checked="{window['checked']}" aria-labelledby="flight15-window-title">
      <div class="flight-window-heading"><h4 id="flight15-window-title">Flight 15 · apertura finestra</h4><span class="flight-window-badge">NET</span></div>
      <p class="flight-window-state" data-window-state role="status" aria-live="polite">Conto alla rovescia all’apertura</p>
      <div class="flight-window-digits" role="timer" aria-label="Tempo rimanente all’apertura della finestra" aria-live="off">
        <div><b data-window-part="days">--</b><span>giorni</span></div><div><b data-window-part="hours">--</b><span>ore</span></div><div><b data-window-part="minutes">--</b><span>minuti</span></div><div><b data-window-part="seconds">--</b><span>secondi</span></div>
      </div>
      <p class="flight-window-date"><time datetime="{window['start']}">{date_label}</time></p>
      <p class="flight-window-zones">{zones}</p>
      <p class="flight-window-note">Il timer indica l’apertura, non un decollo garantito. Lancio soggetto ad autorizzazioni e possibili rinvii.</p>
      <p class="flight-window-links"><a href="{window['article']}">Leggi la breaking news</a> · <a href="{window['source']}">Fonte SpaceX</a></p>
      <noscript><p class="flight-window-note">Per i secondi in tempo reale occorre JavaScript. Data e orario restano consultabili qui sopra.</p></noscript>
    </div>'''


def flight16_pending(data):
    # Il countdown sparisce quando Flight 16 risulta registrato come volato.
    try:
        completed = int(data["starship"]["metrics"]["voli"])
        latest = max((int(item.get("volo_programma") or 0) for item in data["starshipOperational"]), default=0)
    except (KeyError, TypeError, ValueError):
        return False
    return completed < 16 and latest < 16


def flight16_countdown(data, style="", *, compact=False):
    if not flight16_pending(data):
        return ""
    cfg = FLIGHT16_COUNTDOWN
    start = datetime.fromisoformat(cfg["start"].replace("Z", "+00:00"))
    italy = start.astimezone(ROME_TZ)
    texas = start.astimezone(ZoneInfo("America/Chicago"))
    utc = start.astimezone(timezone.utc)
    date_label = f"{italy.day} {MONTHS_IT[italy.month]} {italy.year} · {italy:%H:%M} ora italiana"
    zones = f"{utc:%H:%M} UTC del {utc.day} {MONTHS_IT[utc.month]} · {texas:%H:%M} in Texas ({texas.tzname()})"
    links = " · ".join(f'<a href="{escape(url)}">{escape(label)}</a>' for label, url in cfg["sources"])
    style_attr = f' style="{style}"' if style else ""
    title = "Starship Flight 16 · prima finestra NOTAM"
    badge = "NON È IL T-0"
    if compact:
        title = "Flight 16"
        badge = "T-0 da confermare"
    details = '<details class="sx-notices"><summary>Avvisi FAA, FCC e fonti</summary>' if compact else ""
    close_details = "</details>" if compact else ""
    return f'''<div class="flight-window flight16-window" data-launch-window data-window-kind="notice" data-start="{cfg['start']}" data-end="{cfg['end']}" data-checked="{cfg['checked']}" aria-labelledby="flight16-window-title"{style_attr}>
      <div class="flight-window-heading"><h4 id="flight16-window-title">{title}</h4><span class="flight-window-badge">{badge}</span></div>
      <p class="flight-window-state" data-window-state role="status" aria-live="polite">{"Prima finestra di sicurezza NOTAM, non l’orario di decollo" if compact else "Conto alla rovescia alla finestra di sicurezza"}</p>
      <div class="flight-window-digits" role="timer" aria-label="Tempo rimanente alla prima finestra NOTAM di Flight 16, non al decollo" aria-live="off">
        <div><b data-window-part="days">--</b><span>giorni</span></div><div><b data-window-part="hours">--</b><span>ore</span></div><div><b data-window-part="minutes">--</b><span>minuti</span></div><div><b data-window-part="seconds">--</b><span>secondi</span></div>
      </div>
      <p class="flight-window-date"><time datetime="{cfg['start']}">{date_label}</time></p>
      <p class="flight-window-zones">{zones}</p>
      {details}<p class="flight-window-note"><strong>FINESTRA TECNICA, T-0 NON CONFERMATO:</strong> {escape(cfg['note'])}</p>
      <p class="flight-window-note"><strong>FCC:</strong> {escape(cfg['fcc_note'])}</p>
      <p class="flight-window-links">Fonti (verifica {cfg['checked']}): {links}</p>{close_details}
      <noscript><p class="flight-window-note">Per i secondi in tempo reale occorre JavaScript. Data e orario restano consultabili qui sopra.</p></noscript>
    </div>'''


def flight17_pending(data):
    # Il countdown sparisce quando Flight 17 / Starlink Group 30-1 risulta registrato come volato.
    try:
        completed = int(data["starship"]["metrics"]["voli"])
        latest = max((int(item.get("volo_programma") or 0) for item in data["starshipOperational"]), default=0)
        recorded = any(
            re.search(r"\bflight[\s-]*17\b|\bstarlink[\s-]+group[\s-]*30[-\s]*0?1\b",
                      str(item.get("cliente") or ""), re.IGNORECASE)
            for item in data["starshipOperational"]
        )
    except (KeyError, TypeError, ValueError):
        return False
    return completed < 17 and latest < 17 and not recorded


def flight17_countdown(data, style="", *, compact=False):
    if not flight17_pending(data):
        return ""
    cfg = FLIGHT17_COUNTDOWN
    start = datetime.fromisoformat(cfg["start"].replace("Z", "+00:00"))
    italy = start.astimezone(ZoneInfo("Europe/Rome"))
    date_label = f"NET {italy.day} {MONTHS_IT[italy.month]} {italy.year} · data indicativa"
    style_attr = f' style="{style}"' if style else ""
    return f'''<div class="flight-window flight17-window" data-launch-window data-window-kind="default" data-start="{cfg['start']}" data-end="{cfg['end']}" data-checked="{cfg['checked']}" aria-labelledby="flight17-window-title"{style_attr}>
      <div class="flight-window-heading"><h4 id="flight17-window-title">Starship Flight 17</h4><span class="flight-window-badge">INDICATIVO</span></div>
      <p class="flight-window-note">{escape(cfg['note'])}</p>
      <p class="flight-window-state" data-window-state role="status" aria-live="polite">Conto alla rovescia all’apertura · data indicativa, non al decollo</p>
      <div class="flight-window-digits" role="timer" aria-label="Tempo rimanente alla data indicativa di Flight 17, non al decollo" aria-live="off">
        <div><b data-window-part="days">--</b><span>giorni</span></div><div><b data-window-part="hours">--</b><span>ore</span></div><div><b data-window-part="minutes">--</b><span>minuti</span></div><div><b data-window-part="seconds">--</b><span>secondi</span></div>
      </div>
      <p class="flight-window-date"><time datetime="2027-01-27">{date_label}</time></p>
      <p class="flight-window-zones">Il timer conta fino all’inizio del 27 gennaio 2027 (ora italiana), non all’orario del decollo.</p>
      <p class="flight-window-links">Fonti (verifica {cfg['checked']}): lista FAA/CADENA del 24/12/2026 · NASASpaceflight</p>
      <noscript><p class="flight-window-note">Per i secondi in tempo reale occorre JavaScript. Data e orario restano consultabili qui sopra.</p></noscript>
    </div>'''


FLIGHT16_HERO_STYLE = "background:rgba(8,12,16,.72);-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px)"
COUNTDOWN_ASSETS = ('<link rel="stylesheet" href="../css/countdown-finestra.css?v=20261108-1">'
                    '<script src="../js/countdown-finestra.js?v=20261213-notam-1" defer></script>')


def percent(value):
    if value is None:
        return "n.d."
    return f"{round(value * 1000) / 10}%"


def display_date(value):
    if not value:
        return "n.d."
    try:
        parsed = datetime.fromisoformat(str(value))
        return parsed.strftime("%d/%m/%Y")
    except ValueError:
        return str(value)


def render_css():
    return f""":root {{
  --bg:#050607;
  --ink:#f5f7fa;
  --muted:#aeb6bd;
  --line:rgba(255,255,255,.16);
  --panel:rgba(255,255,255,.07);
  --panel2:rgba(255,255,255,.105);
  --accent:#69c8ff;
  --gold:#f2b84b;
  --green:#78d58c;
}}
*,*::before,*::after{{box-sizing:border-box}}
html{{scroll-behavior:smooth;overflow-x:clip}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:Inter,Segoe UI,Roboto,Arial,sans-serif;letter-spacing:0;overflow-x:hidden}}
a{{color:inherit;text-decoration:none}}
.topbar{{position:sticky;top:0;z-index:30;display:flex;align-items:center;justify-content:space-between;gap:18px;padding:16px clamp(18px,4vw,56px);background:rgba(5,6,7,.92);border-bottom:1px solid var(--line);backdrop-filter:blur(12px)}}
.brand{{font-weight:950;letter-spacing:.18em;text-transform:uppercase;font-size:14px;white-space:nowrap}}
.brand span{{color:var(--accent)}}
.nav{{display:flex;gap:12px;flex-wrap:wrap;justify-content:flex-end;font-size:11px;text-transform:uppercase;letter-spacing:.08em;font-weight:850}}
.nav a{{color:#fff;opacity:.72}}
.nav a:hover,.nav a.active{{opacity:1;color:#fff}}
.hero{{min-height:76vh;display:grid;align-items:end;padding:110px clamp(18px,4vw,56px) 52px;background:linear-gradient(90deg,rgba(0,0,0,.92),rgba(0,0,0,.54) 45%,rgba(0,0,0,.12)),linear-gradient(180deg,rgba(0,0,0,.08),rgba(5,6,7,.96) 92%),url('{HERO_IMAGE}') center/cover no-repeat}}
.page-hero{{padding:76px clamp(18px,4vw,56px) 44px;border-bottom:1px solid var(--line);background:linear-gradient(180deg,rgba(255,255,255,.07),rgba(255,255,255,.02))}}
.hero-inner,.inner{{max-width:1240px;margin:0 auto}}
.eyebrow{{margin:0 0 14px;color:var(--gold);font-size:13px;font-weight:900;text-transform:uppercase;letter-spacing:.15em}}
h1{{margin:0;max-width:1000px;font-size:clamp(42px,8vw,106px);line-height:.9;text-transform:uppercase;font-weight:950}}
h2{{margin:0;font-size:clamp(30px,4vw,56px);line-height:.98;text-transform:uppercase}}
h3{{margin:0 0 10px;font-size:22px;line-height:1.14}}
p{{color:#d9dee3;line-height:1.64}}
.subtitle{{max-width:820px;margin:24px 0 0;color:#e6ebef;font-size:clamp(18px,2vw,24px);line-height:1.45;font-weight:560}}
.actions{{display:flex;gap:12px;flex-wrap:wrap;margin-top:30px}}
.button{{border:1px solid var(--line);padding:13px 18px;border-radius:4px;text-transform:uppercase;font-size:12px;letter-spacing:.09em;font-weight:900;background:#fff;color:#000}}
.button.secondary{{background:rgba(0,0,0,.22);color:#fff}}
.spacex-actions{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));max-width:430px}}
.spacex-actions .button{{display:flex;align-items:center;justify-content:center;text-align:center;min-height:44px;padding:12px 14px}}
.spacex-actions .button.history-link{{grid-column:1/-1}}
.spacex-doors{{display:grid;gap:20px;margin-top:22px}}
.door-group h3{{margin:0 0 4px;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--gold)}}
.door-group p{{margin:0 0 10px;color:var(--muted);font-size:13px;line-height:1.45}}
.door-group .actions{{margin-top:0;gap:8px}}
.door-group .button{{display:inline-flex;align-items:center;justify-content:center;min-height:40px;padding:10px 14px}}
.dash-label{{margin:18px 0 10px;color:var(--gold);text-transform:uppercase;letter-spacing:.1em;font-size:11px;font-weight:900}}
.split .panel .metrics.metrics-kpis{{grid-template-columns:repeat(3,minmax(0,1fr));margin-top:12px}}
.status-stack{{display:grid;gap:10px}}
.status-stack .metric{{min-height:0;padding:16px}}
section{{padding:72px clamp(18px,4vw,56px);border-top:1px solid var(--line)}}
.section-head{{display:flex;justify-content:space-between;gap:28px;align-items:end;margin-bottom:28px}}
.section-head p{{max-width:660px;color:var(--muted);line-height:1.58;margin:0}}
.grid{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}}
.card,.panel{{border:1px solid var(--line);background:linear-gradient(180deg,var(--panel2),var(--panel));border-radius:8px;padding:20px}}
.card{{min-height:182px;display:flex;flex-direction:column;justify-content:space-between;transition:transform .18s ease,border-color .18s ease}}
.card:hover{{transform:translateY(-3px);border-color:rgba(105,200,255,.55)}}
.card small,.badge{{color:var(--gold);text-transform:uppercase;letter-spacing:.1em;font-size:11px;font-weight:900}}
.card p{{margin:0;color:#cbd2d8;font-size:14px}}
.split{{display:grid;grid-template-columns:1.05fr .95fr;gap:20px;align-items:stretch}}
.metrics{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}}
.split .panel .metrics{{grid-template-columns:repeat(2,minmax(0,1fr));margin-top:12px}}
.metric{{min-width:0;border:1px solid var(--line);background:rgba(255,255,255,.065);border-radius:8px;padding:18px;min-height:112px}}
.metric b{{display:block;font-size:clamp(25px,2.6vw,34px);line-height:1.05;margin-bottom:8px;overflow-wrap:break-word}}
.metric span{{display:block;color:var(--muted);font-size:13px;line-height:1.35}}
a.metric-link{{
  display:block;color:inherit;text-decoration:none;cursor:pointer;
  border-color:rgba(105,200,255,.55);
  background:linear-gradient(145deg,rgba(105,200,255,.18),rgba(255,255,255,.07));
  box-shadow:0 0 0 1px rgba(105,200,255,.18) inset;
  transition:transform .16s ease,border-color .16s ease,box-shadow .16s ease,background .16s ease;
}}
a.metric-link:hover,a.metric-link:focus-visible{{
  transform:translateY(-2px);
  border-color:rgba(105,200,255,.9);
  background:linear-gradient(145deg,rgba(105,200,255,.28),rgba(255,255,255,.1));
  box-shadow:0 10px 28px rgba(0,0,0,.28),0 0 0 1px rgba(105,200,255,.35) inset;
  outline:none;
}}
a.metric-link b{{color:#eaf7ff;font-size:clamp(16px,1.7vw,22px);line-height:1.2}}
a.metric-link span{{color:#9fd8f5;font-weight:800}}
a.metric-link-f14{{
  border-color:rgba(240,163,90,.55);
  background:linear-gradient(145deg,rgba(240,163,90,.2),rgba(255,255,255,.07));
  box-shadow:0 0 0 1px rgba(240,163,90,.18) inset;
}}
a.metric-link-f14:hover,a.metric-link-f14:focus-visible{{
  border-color:rgba(240,163,90,.95);
  background:linear-gradient(145deg,rgba(240,163,90,.3),rgba(255,255,255,.1));
  box-shadow:0 10px 28px rgba(0,0,0,.28),0 0 0 1px rgba(240,163,90,.35) inset;
}}
a.metric-link-f14 b{{color:#fff0e0}}
a.metric-link-f14 span{{color:#ffd29a;font-weight:800}}
.story-list{{display:grid;gap:16px}}
.story-card{{display:grid;grid-template-columns:minmax(220px,320px) minmax(0,1fr);gap:20px;align-items:stretch;border:1px solid var(--line);background:linear-gradient(180deg,var(--panel2),var(--panel));border-radius:8px;padding:14px;transition:transform .18s ease,border-color .18s ease;color:inherit;text-decoration:none}}
.story-card:hover,a.story-card:hover{{transform:translateY(-3px);border-color:rgba(105,200,255,.55);text-decoration:none}}
.story-card img{{display:block;width:100%;height:100%;min-height:230px;object-fit:cover;border-radius:6px;border:1px solid rgba(255,255,255,.16);background:#090d11}}
.story-card small{{display:block;color:var(--gold);text-transform:uppercase;letter-spacing:.1em;font-size:11px;font-weight:900;margin-bottom:10px}}
.story-card h3{{margin:0;font-size:clamp(22px,3vw,32px);line-height:1.1;color:#fff}}
.story-card p{{max-width:760px;margin:10px 0 0;color:#cbd2d8}}
.story-card .button{{display:inline-flex;margin-top:18px}}
.news-list{{display:grid;gap:16px}}
.news-card{{display:grid;grid-template-columns:minmax(220px,320px) minmax(0,1fr);gap:20px;align-items:stretch;border:1px solid var(--line);background:linear-gradient(180deg,var(--panel2),var(--panel));border-radius:8px;padding:14px;transition:transform .18s ease,border-color .18s ease;color:inherit;text-decoration:none}}
.news-card:hover,a.news-card:hover{{transform:translateY(-3px);border-color:rgba(105,200,255,.55);text-decoration:none}}
.news-card img{{display:block;width:100%;height:100%;min-height:200px;object-fit:cover;border-radius:6px;border:1px solid rgba(255,255,255,.16);background:#090d11}}
.news-card-meta{{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin-bottom:10px}}
.news-card time{{display:inline-flex;color:var(--gold);text-transform:uppercase;letter-spacing:.1em;font-size:11px;font-weight:900}}
.news-card .news-tag{{display:inline-flex;color:#c8d2d9;text-transform:uppercase;letter-spacing:.08em;font-size:11px;font-weight:850}}
.news-card .news-badge{{display:inline-flex;border:1px solid rgba(105,200,255,.4);color:#dff4ff;border-radius:999px;padding:4px 8px;font-size:10px;text-transform:uppercase;letter-spacing:.08em;font-weight:900}}
.news-card h3{{margin:0;font-size:clamp(22px,3vw,32px);line-height:1.1;color:#fff}}
.news-card p{{max-width:760px;margin:10px 0 0;color:#cbd2d8}}
.news-card .button{{display:inline-flex;margin-top:18px}}
.breaking-news-section{{padding-top:36px;padding-bottom:36px;background:linear-gradient(180deg,rgba(233,95,69,.06),transparent 70%)}}
.breaking-news-section .section-head h2{{color:#ffb4a6}}
.story-list{{display:grid;gap:16px}}
.breaking-card{{border-color:rgba(233,95,69,.55)!important;background:linear-gradient(135deg,rgba(233,95,69,.16),rgba(255,255,255,.05) 42%,var(--panel))!important;box-shadow:0 0 0 1px rgba(233,95,69,.2) inset}}
.breaking-card:hover{{border-color:rgba(233,95,69,.9)!important;transform:translateY(-3px)}}
.breaking-card small{{color:#ff9b8a!important}}
.breaking-card .news-badge{{border-color:rgba(233,95,69,.55);color:#ffd0c6}}
.agenda-strip{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:22px}}
.agenda-note{{border:1px solid var(--line);background:rgba(255,255,255,.055);border-radius:8px;padding:16px;min-height:96px}}
.agenda-note b{{display:block;font-size:24px;margin-bottom:6px}}
.agenda-note span{{display:block;color:var(--muted);font-size:13px;line-height:1.4}}
.next-launch{{display:grid;grid-template-columns:minmax(0,.9fr) minmax(0,1.1fr);gap:18px;border:1px solid rgba(105,200,255,.45);background:linear-gradient(135deg,rgba(105,200,255,.16),rgba(255,255,255,.055));border-radius:8px;padding:20px;margin-top:18px}}
.next-launch h3{{font-size:30px}}
.next-launch p{{margin:8px 0 0;color:#d9e2e8}}
.launch-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}}
.launch-grid.compact{{grid-template-columns:repeat(3,minmax(0,1fr))}}
.launch{{border:1px solid var(--line);background:linear-gradient(180deg,rgba(255,255,255,.1),rgba(255,255,255,.05));border-radius:8px;padding:16px;display:flex;flex-direction:column;gap:12px;min-height:360px}}
.launch-top{{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}}
.pill{{display:inline-flex;border:1px solid rgba(105,200,255,.5);color:#dff4ff;border-radius:999px;padding:5px 8px;font-size:11px;text-transform:uppercase;letter-spacing:.08em;font-weight:900}}
.pill.net{{border-color:rgba(242,184,75,.6);color:#ffe1a3}}
.date{{color:#d6dde3;text-align:right;font-size:13px;font-weight:800;display:grid;gap:4px;justify-items:end}}
.date-local{{display:block;color:var(--accent);font-size:12px;font-weight:800;letter-spacing:.01em}}
.next-launch-local{{color:var(--accent)!important;font-weight:800}}
.launch h3{{font-size:21px}}
.launch p{{margin:0;font-size:14px;color:#cbd2d8}}
.launch-summary{{display:grid;gap:8px}}
.launch-summary p{{line-height:1.45}}
.launch-meta{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}}
.launch-meta div{{border:1px solid rgba(255,255,255,.12);border-radius:6px;padding:9px;background:rgba(0,0,0,.2);min-width:0}}
.launch-meta b{{display:block;color:var(--gold);font-size:10px;text-transform:uppercase;letter-spacing:.08em;margin-bottom:5px}}
.launch-meta span{{display:block;color:#dce4ea;font-size:12px;line-height:1.35;overflow-wrap:break-word}}
.history-meta{{grid-template-columns:repeat(4,minmax(0,1fr));margin-top:12px}}
.source-links{{display:flex;flex-wrap:wrap;gap:7px;margin-top:2px;align-items:center}}
.source-links a,.source-links .ics-btn{{border:1px solid rgba(255,255,255,.16);border-radius:999px;padding:5px 8px;color:#dcebf4;font-size:11px;text-transform:uppercase;letter-spacing:.06em;font-weight:850;background:transparent;cursor:pointer;font-family:inherit}}
.source-links .ics-btn{{border-color:rgba(105,200,255,.55);color:#dff4ff;background:rgba(105,200,255,.12)}}
.source-links .ics-btn:hover{{border-color:rgba(105,200,255,.9);background:rgba(105,200,255,.22)}}
.agenda-toolbar{{margin-top:22px;border:1px solid var(--line);border-radius:8px;background:linear-gradient(180deg,rgba(255,255,255,.08),rgba(255,255,255,.04));padding:16px}}
.agenda-toolbar-head{{display:flex;justify-content:space-between;gap:18px;align-items:flex-start;flex-wrap:wrap;margin-bottom:14px}}
.agenda-toolbar-copy{{margin:8px 0 0;color:var(--muted);font-size:14px;max-width:640px;line-height:1.45}}
.agenda-toolbar-actions{{display:flex;flex-wrap:wrap;gap:10px;align-items:center}}
.agenda-filter-count{{color:#dcebf4;font-size:12px;font-weight:850;text-transform:uppercase;letter-spacing:.06em}}
.agenda-filter-rows{{display:grid;gap:12px}}
.agenda-filter-group{{display:flex;flex-wrap:wrap;gap:8px;align-items:center}}
.agenda-filter-label{{min-width:72px;color:var(--gold);font-size:11px;text-transform:uppercase;letter-spacing:.1em;font-weight:900}}
.agenda-filter{{border:1px solid var(--line);background:rgba(0,0,0,.22);color:#fff;border-radius:999px;padding:8px 11px;font-size:11px;text-transform:uppercase;letter-spacing:.07em;font-weight:900;cursor:pointer;font-family:inherit}}
.agenda-filter:hover{{border-color:rgba(105,200,255,.55)}}
.agenda-filter.active{{background:#fff;color:#000;border-color:#fff}}
.agenda-empty{{margin:14px 0 0}}
.agenda-toolbar-actions .button:disabled{{opacity:.45;cursor:not-allowed}}
article.launch[hidden]{{display:none!important}}
.countdown{{margin-top:auto;display:grid;grid-template-columns:repeat(4,1fr);gap:6px}}
.countdown.pending{{grid-template-columns:1fr}}
.timebox{{background:rgba(0,0,0,.28);border:1px solid rgba(255,255,255,.1);border-radius:6px;padding:8px 4px;text-align:center}}
.timebox strong{{display:block;font-size:20px}}
.timebox span{{display:block;color:var(--muted);font-size:10px;text-transform:uppercase;letter-spacing:.08em}}
.dash-grid{{display:grid;grid-template-columns:1.2fr .8fr;gap:18px}}
.cols{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}}
.bars{{display:grid;gap:8px}}
.bar-row{{display:grid;grid-template-columns:72px 1fr 56px;gap:10px;align-items:center;font-size:13px;color:#dfe5ea}}
.bar{{height:9px;background:rgba(255,255,255,.1);border-radius:999px;overflow:hidden}}
.bar i{{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--green));border-radius:999px}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{border-top:1px solid var(--line);padding:12px 8px;text-align:left;vertical-align:top;line-height:1.38}}
th{{color:#fff;text-transform:uppercase;letter-spacing:.08em;font-size:11px}}
td{{color:#d8dee3}}
.theme-list{{display:grid;gap:12px}}
.theme{{border-left:3px solid var(--accent);padding:0 0 0 14px}}
.theme p{{margin:4px 0 0;font-size:14px;color:#cfd6dc}}
.starship-dossier>section{{padding-top:50px;padding-bottom:50px}}
.starship-dossier .section-head{{margin-bottom:20px}}
.starship-dossier .panel{{padding:17px}}
.starship-dossier-hero{{min-height:54vh;display:grid;align-items:end;padding:92px clamp(18px,4vw,56px) 38px;background:linear-gradient(90deg,rgba(2,5,8,.96),rgba(2,5,8,.64) 54%,rgba(2,5,8,.18)),linear-gradient(180deg,rgba(2,5,8,.08),rgba(5,6,7,.98) 96%),url('../sezioni/assets/sviluppo-starship/starship-ift5-ignition.jpg') center 46%/cover no-repeat}}
.starship-dossier-hero h1{{max-width:1050px}}
.update-stamp{{display:inline-flex;margin-top:16px;border:1px solid rgba(120,213,140,.55);background:rgba(120,213,140,.12);color:#dfffe6;border-radius:999px;padding:7px 11px;text-transform:uppercase;letter-spacing:.1em;font-size:10px;font-weight:950}}
.starship-lead-grid{{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(280px,.65fr);gap:16px;align-items:start}}
.starship-lead{{font-size:clamp(17px,1.7vw,20px);line-height:1.52;margin:0}}
.starship-index{{display:grid;gap:4px;margin-top:12px}}
.starship-index a{{display:flex;justify-content:space-between;gap:12px;border-top:1px solid var(--line);padding:8px 0;color:#dfeaf1;font-size:14px;font-weight:800}}
.starship-index a::after{{content:'→';color:var(--accent)}}
.starship-photo-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}}
.starship-photo{{margin:0;border:1px solid var(--line);background:rgba(255,255,255,.05);border-radius:8px;overflow:hidden}}
.starship-photo img{{display:block;width:100%;height:clamp(190px,22vw,285px);object-fit:cover}}
.starship-photo figcaption{{padding:10px 12px;color:#bdc8d0;font-size:11px;line-height:1.4}}
.starship-photo a{{color:#dff4ff;text-decoration:underline;text-underline-offset:3px}}
.starship-phase-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}
.starship-phase{{border:1px solid var(--line);border-radius:8px;background:linear-gradient(150deg,rgba(105,200,255,.1),rgba(255,255,255,.045));padding:15px}}
.starship-phase .phase-date{{display:block;color:var(--gold);text-transform:uppercase;letter-spacing:.11em;font-size:10px;font-weight:950;margin-bottom:6px}}
.starship-phase h3{{font-size:21px}}
.starship-phase p{{margin:6px 0 0;color:#cbd5dc;font-size:14px;line-height:1.45}}
.starship-status-grid{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;margin-top:16px}}
.starship-status{{border-top:3px solid var(--green);background:rgba(255,255,255,.055);border-radius:6px;padding:12px}}
.starship-status.pending{{border-top-color:var(--gold)}}
.starship-status b{{display:block;color:#fff;font-size:14px;line-height:1.25;margin-bottom:5px}}
.starship-status span{{display:block;color:var(--muted);font-size:11px;line-height:1.36}}
.starship-flight-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}
.starship-flight{{border:1px solid var(--line);border-radius:8px;background:linear-gradient(180deg,rgba(255,255,255,.09),rgba(255,255,255,.045));padding:14px;display:grid;gap:8px}}
.starship-flight-head{{display:flex;align-items:flex-start;justify-content:space-between;gap:14px}}
.starship-flight-head h3{{font-size:23px;margin:0}}
.starship-flight-head .pill{{flex:0 0 auto}}
.starship-flight-meta{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}}
.starship-flight-meta div{{border:1px solid rgba(255,255,255,.11);border-radius:6px;padding:7px;background:rgba(0,0,0,.2)}}
.starship-flight-meta b{{display:block;color:var(--gold);font-size:10px;text-transform:uppercase;letter-spacing:.08em;margin-bottom:4px}}
.starship-flight-meta span{{display:block;color:#d7e0e6;font-size:12px;line-height:1.36}}
.starship-flight p{{margin:0;color:#cdd6dc;font-size:13px;line-height:1.42}}
.starship-archive{{border:1px solid var(--line);border-radius:8px;background:rgba(255,255,255,.045);overflow:hidden}}
.starship-archive summary{{cursor:pointer;padding:14px 16px;color:#fff;font-size:16px;font-weight:900;list-style:none}}
.starship-archive summary::-webkit-details-marker{{display:none}}
.starship-archive summary::after{{content:' +';color:var(--accent)}}
.starship-archive[open] summary::after{{content:' −'}}
.starship-timeline{{display:grid;gap:0;padding:0 16px 18px}}
.starship-event{{position:relative;border-left:2px solid rgba(105,200,255,.42);padding:0 0 17px 18px}}
.starship-event::before{{content:'';position:absolute;left:-6px;top:5px;width:10px;height:10px;border-radius:50%;background:var(--accent);box-shadow:0 0 0 4px #0b1116}}
.starship-event:last-child{{padding-bottom:0}}
.starship-event small{{color:var(--gold);text-transform:uppercase;letter-spacing:.09em;font-weight:900}}
.starship-event h3{{font-size:17px;margin:3px 0 5px}}
.starship-event p{{margin:3px 0;color:#cbd5dc;font-size:13px;line-height:1.4}}
.starship-event .event-impact{{color:#e8eef2}}
.source-list{{display:grid;gap:9px;padding-left:20px}}
.source-list li{{color:#cbd5dc;line-height:1.5}}
.source-list a{{color:#dff4ff;text-decoration:underline;text-underline-offset:3px}}
.pad-map-wrap{{display:grid;grid-template-columns:320px 1fr;min-height:620px;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:#080b0f}}
.pad-map-side{{background:rgba(255,255,255,.055);border-right:1px solid var(--line);padding:18px;display:flex;flex-direction:column;gap:12px}}
.pad-map-side h3{{margin-bottom:2px}}
.pad-map-side p{{font-size:14px;color:var(--muted);margin:0}}
.pad-filter-row{{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}}
.pad-filter{{border:1px solid var(--line);background:rgba(0,0,0,.2);color:#fff;border-radius:999px;padding:8px 10px;font-size:11px;text-transform:uppercase;letter-spacing:.08em;font-weight:900;cursor:pointer}}
.pad-filter.active{{background:#fff;color:#000;border-color:#fff}}
.pad-side-list{{display:grid;gap:7px;margin-top:8px;overflow:auto;max-height:410px;padding-right:3px}}
.pad-side-item{{border:1px solid transparent;border-radius:8px;background:rgba(255,255,255,.045);padding:10px;text-align:left;color:#fff;cursor:pointer}}
.pad-side-item:hover,.pad-side-item.active{{border-color:rgba(105,200,255,.58);background:rgba(105,200,255,.1)}}
.pad-side-item strong{{display:block;font-size:14px;line-height:1.2}}
.pad-side-item span{{display:block;color:var(--muted);font-size:12px;line-height:1.35;margin-top:3px}}
#pad-map,#location-map{{min-height:620px;background:#07101a}}
.leaflet-container{{font-family:Inter,Segoe UI,Roboto,Arial,sans-serif;background:#07101a}}
.leaflet-popup-content-wrapper{{background:#101418;color:var(--ink);border-radius:8px;border:1px solid rgba(255,255,255,.16);box-shadow:0 18px 50px rgba(0,0,0,.42);overflow:hidden}}
.leaflet-popup-content{{margin:0!important;line-height:1.45}}
.leaflet-popup-tip{{background:#101418}}
.leaflet-control-zoom a,.leaflet-control-layers{{background:#111820!important;color:#e8edf2!important;border-color:rgba(255,255,255,.18)!important}}
.pad-marker{{background:transparent;border:0}}
.pad-marker-dot{{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;background:var(--accent);color:#051018;border:3px solid #fff;font-size:10px;font-weight:950;box-shadow:0 6px 18px rgba(0,0,0,.35)}}
.pad-popup{{width:min(360px,78vw);background:#101418}}
.pad-popup img{{display:block;width:100%;height:158px;object-fit:cover;object-position:top;border-bottom:1px solid var(--line)}}
.pad-popup-body{{padding:14px}}
.pad-popup .badge{{display:inline-block;margin-bottom:8px;color:var(--gold)}}
.pad-popup h3{{font-size:22px;margin:0 0 4px}}
.pad-popup p{{font-size:13px;color:#d7dee4;line-height:1.45;margin:8px 0}}
.pad-popup ul{{margin:8px 0 0;padding-left:18px;color:#d7dee4;font-size:13px;line-height:1.38}}
.pad-popup li{{margin-bottom:4px}}
.location-popup{{width:min(420px,calc(100vw - 52px));max-height:min(640px,78vh);overflow:auto;background:#101418}}
.location-popup-head{{padding:14px 14px 12px;border-bottom:1px solid rgba(255,255,255,.12);background:linear-gradient(135deg,rgba(105,200,255,.18),rgba(255,255,255,.045))}}
.location-popup.proposed .location-popup-head{{background:linear-gradient(135deg,rgba(242,184,75,.24),rgba(255,255,255,.045))}}
.location-popup h3{{font-size:21px;margin:7px 0 4px;line-height:1.12}}
.location-popup p{{font-size:13px;color:#d8e1e6;line-height:1.45;margin:0}}
.location-popup-body{{padding:14px;display:grid;gap:10px}}
.location-popup-box{{border:1px solid rgba(255,255,255,.12);border-radius:7px;background:rgba(0,0,0,.26);padding:11px}}
.location-popup-box b{{display:block;color:var(--gold);text-transform:uppercase;letter-spacing:.08em;font-size:10px;margin-bottom:5px}}
.location-popup-box ul{{margin:0;padding-left:17px;color:#d8e1e6;font-size:13px;line-height:1.42}}
.location-popup-box li{{margin:0 0 5px}}
.location-list-item{{width:100%;text-align:left;border:1px solid rgba(255,255,255,.12);background:rgba(255,255,255,.045);border-radius:7px;padding:11px;color:#fff;cursor:pointer}}
.location-list-item:hover,.location-list-item.active{{border-color:rgba(105,200,255,.55);background:rgba(105,200,255,.12)}}
.location-list-item.proposed:hover,.location-list-item.proposed.active{{border-color:rgba(242,184,75,.65);background:rgba(242,184,75,.13)}}
.location-list-item strong{{display:block;font-size:14px;line-height:1.25}}
.location-list-item span{{display:block;color:var(--muted);font-size:12px;line-height:1.32;margin-top:4px}}
.location-dot{{display:inline-flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:999px;border:2px solid #fff;background:#d34949;color:#fff;font-size:11px;font-weight:950;box-shadow:0 8px 18px rgba(0,0,0,.35)}}
.location-dot.proposed{{border-radius:8px;border-style:dashed;background:#d99b28;color:#130d04}}
.pad-list{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}}
.pad-card{{display:grid;grid-template-columns:220px 1fr;gap:18px;border:1px solid var(--line);border-radius:8px;background:linear-gradient(180deg,var(--panel2),var(--panel));padding:14px;min-width:0}}
.pad-card figure{{margin:0;min-width:0}}
.pad-card img{{width:100%;aspect-ratio:1055/1491;object-fit:cover;object-position:top;border-radius:6px;border:1px solid rgba(255,255,255,.16);background:#0a0f14}}
.pad-card h3{{font-size:28px}}
.pad-card p{{font-size:14px;margin:8px 0;color:#cfd7de}}
.pad-card dl{{display:grid;grid-template-columns:auto 1fr;gap:6px 10px;margin:10px 0 0;color:#dce4ea;font-size:13px}}
.pad-card dt{{color:var(--muted);text-transform:uppercase;letter-spacing:.08em;font-size:10px;font-weight:900}}
.pad-card dd{{margin:0;min-width:0}}
.pad-mini-timeline{{margin-top:12px;display:grid;gap:8px}}
.pad-mini-event{{display:grid;grid-template-columns:104px 1fr;gap:10px;border-top:1px solid rgba(255,255,255,.12);padding-top:8px;font-size:13px;color:#d9e0e6;line-height:1.38}}
.pad-mini-event strong{{color:var(--accent);font-size:12px;line-height:1.25}}
.pad-current-list{{margin:12px 0 0;padding-left:18px;color:#d7dee4;font-size:13px;line-height:1.45}}
.pad-current-list li{{margin-bottom:6px}}
.source-panel{{border:1px solid var(--line);border-radius:8px;background:rgba(255,255,255,.055);padding:18px}}
.source-panel p{{margin:0 0 10px;color:var(--muted);font-size:14px}}
.source-panel a{{color:#dff4ff;text-decoration:underline;text-underline-offset:3px}}
.construction{{border-color:rgba(242,184,75,.45);background:linear-gradient(180deg,rgba(242,184,75,.12),rgba(255,255,255,.055))}}
.muted{{color:var(--muted)}}
.footer{{padding:34px clamp(18px,4vw,56px);border-top:1px solid var(--line);color:var(--muted);font-size:13px;line-height:1.5}}
@media(max-width:1120px){{.grid,.launch-grid,.launch-grid.compact,.agenda-strip,.pad-list{{grid-template-columns:repeat(2,minmax(0,1fr))}}.split,.dash-grid,.cols,.next-launch,.pad-map-wrap,.starship-lead-grid{{grid-template-columns:1fr}}.starship-status-grid{{grid-template-columns:repeat(3,minmax(0,1fr))}}.pad-map-side{{border-right:0;border-bottom:1px solid var(--line)}}.pad-side-list{{max-height:none;grid-template-columns:repeat(2,minmax(0,1fr))}}}}
@media(max-width:900px){{.pad-list{{grid-template-columns:1fr}}.pad-card{{grid-template-columns:160px 1fr}}.story-card,.news-card{{grid-template-columns:1fr}}.story-card img,.news-card img{{height:auto;max-height:420px;min-height:0}}}}
@media(max-width:760px){{.topbar{{align-items:flex-start;flex-direction:column}}.nav{{justify-content:flex-start}}.grid,.launch-grid,.launch-grid.compact,.agenda-strip,.launch-meta,.metrics,.split .panel .metrics,.split .panel .metrics.metrics-kpis,.pad-side-list,.spacex-actions,.starship-photo-grid,.starship-phase-grid,.starship-flight-grid,.starship-status-grid{{grid-template-columns:1fr}}section{{padding:56px 18px}}.starship-dossier>section{{padding-top:38px;padding-bottom:38px}}.hero,.starship-dossier-hero{{padding:78px 18px 30px}}.starship-dossier-hero{{min-height:44vh}}.starship-photo img{{height:190px}}h1{{font-size:43px}}.section-head{{display:block}}.bar-row{{grid-template-columns:58px 1fr 44px}}.starship-flight-meta{{grid-template-columns:1fr}}#pad-map,#location-map{{min-height:460px}}.pad-map-wrap{{min-height:460px}}.pad-card{{grid-template-columns:1fr}}.pad-card img{{max-height:420px}}.pad-mini-event{{grid-template-columns:1fr;gap:2px}}.agenda-filter-label{{min-width:100%;margin-bottom:2px}}.agenda-toolbar-actions{{width:100%}}.agenda-toolbar-actions .button{{flex:1 1 auto;text-align:center}}}}
"""


def news_card_html(item, from_section=True, extra_class=""):
    """Scheda notizia con data esplicita. href/image sono path relativi da sezioni/."""
    href = item["href"]
    image = item["image"]
    if not from_section:
        href = href.replace("../", "", 1) if href.startswith("../") else href
        image = image.replace("../", "", 1) if image.startswith("../") else image
    badge = item.get("badge") or ""
    badge_html = f'<span class="news-badge">{escape(badge)}</span>' if badge else ""
    classes = " ".join(c for c in ["news-card", extra_class] if c)
    return f"""<a class="{classes}" href="{href}">
  <img src="{image}" alt="{escape(item.get('image_alt') or item['title'])}" loading="lazy" width="640" height="360">
  <div>
    <div class="news-card-meta">
      <time datetime="{escape(item['date'])}">{escape(item['date_label'])}</time>
      <span class="news-tag">{escape(item.get('tag') or '')}</span>
      {badge_html}
    </div>
    <h3>{escape(item['title'])}</h3>
    <p>{escape(item['summary'])}</p>
    <span class="button">Leggi</span>
  </div>
</a>"""


def company_breaking_items(company_slug):
    """Breaking attive per una compagnia (non home)."""
    return [
        item
        for item in SITE_NEWS
        if item.get("breaking") and item.get("company") == company_slug
    ]


def story_breaking_card_html(item):
    """Gancio breaking stile Louisiana: story-card grande, subito sotto l'hero compagnia."""
    href = item["href"]
    image = item["image"]
    meta = f"{item['date_label']} · {item.get('tag') or ''}"
    return f"""<a class="story-card breaking-card" href="{href}">
  <img src="{image}" alt="{escape(item.get('image_alt') or item['title'])}" loading="lazy" width="640" height="360">
  <div>
    <small>{escape(meta)}</small>
    <h3>{escape(item['title'])}</h3>
    <p>{escape(item['summary'])}</p>
    <span class="button">Apri il dossier</span>
  </div>
</a>"""


def render_company_breaking(company_slug):
    """Breaking attive: stesso layout-lancio di Louisiana (story-card sotto l'hero)."""
    items = company_breaking_items(company_slug)
    if not items:
        return ""
    cards = "\n".join(story_breaking_card_html(item) for item in items)
    if company_slug == "spacex":
        return f'''<section class="sx-news" id="breaking-news" aria-labelledby="sx-news-title">
  <div class="sx-heading"><h2 id="sx-news-title"><span class="sx-flash">{sx_icon("news")}</span>Breaking news</h2><a href="notizie.html">Tutte le notizie</a></div>
  <div class="story-list">{cards}</div>
</section>'''
    return f"""
<section class="breaking-news-section" id="breaking-news">
  <div class="inner">
    <div class="section-head">
      <h2>Breaking news</h2>
      <p>Dossier aperti sulle notizie in corso per questa compagnia. Aggiornati quando cambiano i fatti pubblici, non come comunicati ufficiali. L&#x27;archivio completo resta in Notizie.</p>
    </div>
    <div class="story-list">
{cards}
    </div>
  </div>
</section>
"""


HOME_FEATURE_IMAGES = {
    "spacex": "documenti%20per%20sito/assets_fondazione/falcon-heavy-2018/lancio.jpg",
    "blue-origin": "assets/blue-origin/new-glenn-ng2.webp",
    "electron-lab": "assets/home/electron-wallops-2023.jpg",
}


def render_home():
    featured_cards = []
    pending_cards = []
    for item in MAIN_SECTIONS:
        slug = item["slug"]
        href = section_href(slug, False)
        title, copy = escape(item["title"]), escape(item["copy"])
        if item.get("active"):
            image = HOME_FEATURE_IMAGES.get(slug)
            photo = f'<img src="{image}" alt="" decoding="async">' if image else ""
            featured_cards.append(f"""      <a class="home-feature home-feature-{slug}" href="{href}" aria-labelledby="home-{slug}-title">
        <div class="home-feature-media">{photo}</div>
        <div class="home-feature-copy">
          <h3 id="home-{slug}-title">{title}</h3>
          <span class="home-feature-arrow" aria-hidden="true">→</span>
          <p>{copy}</p>
        </div>
      </a>""")
        else:
            pending_cards.append(f"""        <a class="home-pending-card" href="{href}">
          <h3>{title}</h3>
          <p>{copy}</p>
        </a>""")
    features = "\n".join(featured_cards)
    pending = "\n".join(pending_cards)
    pending_section = f"""    <section class="home-pending" aria-labelledby="home-pending-title">
      <h2 id="home-pending-title">In costruzione</h2>
      <div class="home-pending-grid">
{pending}
      </div>
    </section>""" if pending else ""
    body = f"""
<section class="hero home-hero">
  <div class="hero-inner">
    <p class="eyebrow">Osservatorio</p>
    <h1>Rivoluzione Spaziale</h1>
    <p class="subtitle">I nuovi signori dello spazio. Una mappa editoriale per seguire chi sta ridisegnando accesso all'orbita, cadenza industriale e competizione tra compagnie di lancio.</p>
  </div>
</section>
<section class="home-directory" id="sezioni-principali" aria-labelledby="sezioni-principali-title">
  <div class="inner">
    <h2 id="sezioni-principali-title">Sezioni principali</h2>
    <div class="home-feature-grid">
{features}
    </div>
{pending_section}
    <details class="home-credits">
      <summary>Crediti fotografici</summary>
      <ul>
        <li>Falcon Heavy · <a href="https://commons.wikimedia.org/wiki/File:Falcon_Heavy_Demo_Mission_(40126461851).jpg">SpaceX, CC0 1.0</a></li>
        <li>New Glenn NG-2 · <a href="https://commons.wikimedia.org/wiki/File:Blue_Origin_New_Glenn_Rocket_Successful_Launch_(9387521).jpg">Samuel Becker, U.S. Space Force</a></li>
        <li>Electron a Wallops · <a href="https://www.nasa.gov/centers-and-facilities/wallops/new-nasa-safety-system-enables-rocket-lab-launch-from-wallops/">NASA/Danielle Johnson</a></li>
      </ul>
    </details>
  </div>
</section>
"""
    styles = '<link rel="stylesheet" href="css/home.css?v=20261121-sezioni">'
    return shell("Home", "home", False, body, extra_head=styles)


def render_notizie():
    items = sorted(SITE_NEWS, key=lambda x: x.get("date") or "", reverse=True)
    cards = "\n".join(news_card_html(item, from_section=True) for item in items) if items else (
        '<div class="panel"><p class="muted">Nessuna notizia in archivio al momento.</p></div>'
    )
    body = f"""
{page_hero(
    "Notizie",
    "Archivio",
    "Notizie e dossier del sito, ordinati per data. Qui restano le storie che non vivono piu in evidenza sulle pagine delle compagnie, senza sparire dal contesto editoriale.",
)}
<section>
  <div class="inner">
    <div class="section-head">
      <h2>Archivio</h2>
      <p>Ogni scheda porta la data della notizia. I pezzi non sono comunicati ufficiali: sono letture basate su fonti pubbliche, aggiornate quando cambiano i fatti.</p>
    </div>
    <div class="news-list">
{cards}
    </div>
  </div>
</section>
"""
    return shell("Notizie", "notizie", True, body)


def parse_launch_iso(iso):
    if not iso:
        return None
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None


def format_local_it(iso, exact=True):
    """Ora Italia (CET/CEST) per un T-0 ISO UTC."""
    if not exact:
        return ""
    dt = parse_launch_iso(iso)
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local = dt.astimezone(ROME_TZ)
    tz_label = local.tzname() or ("CEST" if local.dst() else "CET")
    return f"{local.day} {MONTHS_IT[local.month]} {local.year}, {local:%H:%M} {tz_label}"


def launch_filter_tags(item):
    """Tag per filtri agenda: timing, payload, razzo, sito."""
    categories = {str(c).lower() for c in (item.get("cat") or [])}
    name = str(item.get("name") or "").lower()
    rocket = str(item.get("rocket") or "").lower()
    site = str(item.get("site") or "").lower()
    payload = str(item.get("payload") or "").lower()
    blob = f"{name} {rocket} {payload}"

    tags = set()
    if "net" in categories:
        tags.add("net")
    else:
        tags.add("exact")

    if "starlink" in blob or "starlink" in categories:
        tags.add("starlink")
    else:
        tags.add("non-starlink")

    if "starship" in rocket or "starship" in name or "starship" in categories:
        tags.add("starship")
    elif "heavy" in rocket:
        tags.add("heavy")
    else:
        tags.add("falcon9")

    # Attenzione: non usare "slc-4" nudo (matcherebbe anche SLC-40 Florida).
    if any(
        token in site
        for token in (
            "vandenberg",
            "vafb",
            "slc-4e",
            "slc 4e",
            "slc4e",
            "complex 4e",
            "complex 4-e",
        )
    ):
        tags.add("vandenberg")
    elif any(
        token in site
        for token in (
            "cape canaveral",
            "kennedy",
            "ccsfs",
            "ksc",
            "slc-40",
            "slc 40",
            "slc40",
            "lc-39",
            "lc 39",
            "lc39",
            "florida",
        )
    ):
        tags.add("florida")
    else:
        tags.add("altro-sito")

    return sorted(tags)


def launch_slug(item):
    raw = str(item.get("id") or item.get("name") or "lancio")
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    return slug or "lancio"


def render_launch_cards(launches, compact=False, tools=True, *, preview=False):
    cards = []
    for item in launches:
        tags = launch_filter_tags(item)
        is_net = "net" in tags
        iso = str(item.get("iso") or "")
        local_label = format_local_it(iso, exact=not is_net)
        date_block = escape(str(item.get("dateLabel") or "Data da confermare"))
        if local_label:
            date_block = (
                f'{escape(str(item.get("dateLabel") or "Data da confermare"))}'
                f'<span class="date-local">{escape(local_label)} · Italia</span>'
            )
        meta_rows = "".join(
            f"<div><b>{escape(label)}</b><span>{escape(str(value))}</span></div>"
            for label, value in [
                ("Finestra", item.get("window") or item.get("dateLabel") or "Da confermare"),
                ("Orbita", item.get("orbit") or "Da confermare"),
                ("Recupero", item.get("landing") or "Da confermare"),
            ]
        )
        sources = "".join(
            f'<a href="{escape(str(src.get("url") or "#"))}" target="_blank" rel="noopener">{escape(str(src.get("label") or "Fonte"))}</a>'
            for src in item.get("sources", [])
        )
        if tools and not is_net and iso:
            sources += (
                f'<button type="button" class="ics-btn" data-ics="1" '
                f'title="Scarica evento calendario (.ics)">Calendario</button>'
            )
        countdown = (
            f"""<div class="countdown pending">
    <div class="timebox"><strong>NET</strong><span>{escape(str(item.get('dateLabel') or 'finestra indicativa'))}</span></div>
  </div>"""
            if is_net
            else """<div class="countdown">
    <div class="timebox"><strong class="d">0</strong><span>giorni</span></div>
    <div class="timebox"><strong class="h">00</strong><span>ore</span></div>
    <div class="timebox"><strong class="m">00</strong><span>min</span></div>
    <div class="timebox"><strong class="s">00</strong><span>sec</span></div>
  </div>"""
        )
        tags_attr = escape(" ".join(tags))
        slug = escape(launch_slug(item))
        if preview:
            dt = parse_launch_iso(iso)
            dt = (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(ROME_TZ)
            # Il summary richiede testo ed elementi in linea.
            countdown = countdown.replace("<div", "<span").replace("</div>", "</span>")
            name = escape(str(item.get("name") or "Missione"))
            cards.append(f"""<article class="launch" data-iso="{escape(iso)}" data-tags="{tags_attr}" data-slug="{slug}" data-name="{escape(str(item.get('name') or 'Missione'))}" data-site="{escape(str(item.get('site') or ''))}" data-rocket="{escape(str(item.get('rocket') or ''))}" data-net="{'1' if is_net else '0'}" id="missione-{slug}">
  <details class="sx-launch-details">
    <summary>
      <time datetime="{escape(iso)}" data-local="{escape(local_label)}"><b>{dt.day:02}</b> {MONTHS_IT[dt.month][:3]}</time>
      <span class="sx-mission-title"><b>{name}</b><span>{escape(str(item.get('rocket') or ''))}</span></span>
      <span class="sx-local-time"><b>{dt:%H:%M} {dt.tzname()}</b><span>{escape(sx_site(item))}</span></span>
      {countdown}
      <span class="sx-expand" aria-hidden="true"></span>
    </summary>
    <div class="sx-mission-body">
      <h3>{name}</h3>
      <p>{escape(local_label)} · {escape(str(item.get('dateLabel') or ''))}</p>
      <p>{escape(str(item.get('site') or ''))}</p>
      <p>{escape(str(item.get('payload') or ''))}</p>
      <div class="launch-meta">{meta_rows}</div>
      <div class="launch-summary">
        <p>{escape(str(item.get('summary') or ''))}</p>
        <p class="muted">{escape(str(item.get('news') or item.get('status') or ''))}</p>
      </div>
      <div class="source-links">{sources}</div>
    </div>
  </details>
</article>""")
            continue
        cards.append(
            f"""<article class="launch" data-iso="{escape(iso)}" data-tags="{tags_attr}" data-slug="{slug}" data-name="{escape(str(item.get('name') or 'Missione'))}" data-site="{escape(str(item.get('site') or ''))}" data-rocket="{escape(str(item.get('rocket') or ''))}" data-net="{'1' if is_net else '0'}">
  <div class="launch-top">
    <span class="pill {'net' if is_net else ''}">{'NET' if is_net else 'T-0'}</span>
    <span class="date">{date_block}</span>
  </div>
  <h3>{escape(str(item.get('name') or 'Missione'))}</h3>
  <p><strong>{escape(str(item.get('rocket') or ''))}</strong></p>
  <p>{escape(str(item.get('site') or ''))}</p>
  <p>{escape(str(item.get('payload') or ''))}</p>
  <div class="launch-meta">{meta_rows}</div>
  <div class="launch-summary">
    <p>{escape(str(item.get('summary') or ''))}</p>
    <p class="muted">{escape(str(item.get('news') or item.get('status') or ''))}</p>
  </div>
  <div class="source-links">{sources}</div>
  {countdown}
</article>"""
        )
    class_name = "launch-grid compact" if compact else "launch-grid"
    return f'<div class="{class_name}">' + "\n".join(cards) + "</div>"


def countdown_script():
    return r"""<script>
function pad(n){return String(n).padStart(2,'0')}
function countdown(iso){
  const diff = new Date(iso).getTime() - Date.now();
  if (!Number.isFinite(diff) || diff <= 0) return ['0','00','00','00'];
  const total = Math.floor(diff / 1000);
  return [Math.floor(total / 86400), pad(Math.floor(total % 86400 / 3600)), pad(Math.floor(total % 3600 / 60)), pad(total % 60)];
}
function tick(){
  document.querySelectorAll('.launch[data-iso]').forEach(card => {
    if (!card.querySelector('.d')) return;
    const parts = countdown(card.dataset.iso);
    card.querySelector('.d').textContent = parts[0];
    card.querySelector('.h').textContent = parts[1];
    card.querySelector('.m').textContent = parts[2];
    card.querySelector('.s').textContent = parts[3];
  });
}
function icsEscape(text){
  return String(text || '').replace(/\\/g,'\\\\').replace(/\n/g,'\\n').replace(/,/g,'\\,').replace(/;/g,'\\;');
}
function toIcsUtc(iso){
  const d = new Date(iso);
  if (!Number.isFinite(d.getTime())) return null;
  return d.toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
}
function downloadCardIcs(card){
  if (!card || card.dataset.net === '1') return;
  const iso = card.dataset.iso;
  const start = toIcsUtc(iso);
  if (!start) return;
  const end = new Date(new Date(iso).getTime() + 60*60*1000).toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
  const name = card.dataset.name || (card.querySelector('h3') && card.querySelector('h3').textContent) || 'Lancio SpaceX';
  const site = card.dataset.site || '';
  const rocket = card.dataset.rocket || '';
  const slug = card.dataset.slug || 'lancio';
  const stamp = new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
  const desc = [rocket, site, 'Fonte: Rivoluzione Spaziale / The Space Devs'].filter(Boolean).join('\\n');
  const body = [
    'BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Rivoluzione Spaziale//Agenda Lanci//IT','CALSCALE:GREGORIAN','METHOD:PUBLISH',
    'BEGIN:VEVENT',
    'UID:' + slug + '-' + start + '@rivoluzione-spaziale',
    'DTSTAMP:' + stamp,'DTSTART:' + start,'DTEND:' + end,
    'SUMMARY:' + icsEscape('SpaceX: ' + name),
    'LOCATION:' + icsEscape(site),
    'DESCRIPTION:' + icsEscape(desc),
    'END:VEVENT','END:VCALENDAR'
  ].join('\r\n');
  const blob = new Blob([body], {type:'text/calendar;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = 'spacex-' + slug + '.ics';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
document.querySelectorAll('button.ics-btn').forEach(btn => {
  btn.addEventListener('click', (ev) => {
    ev.preventDefault();
    downloadCardIcs(btn.closest('article.launch'));
  });
});
tick();
setInterval(tick, 1000);
</script>"""


def agenda_script():
    """Countdown + filtri multi-dimensione + export .ics per l'agenda SpaceX."""
    return r"""<script>
function pad(n){return String(n).padStart(2,'0')}
function countdown(iso){
  const diff = new Date(iso).getTime() - Date.now();
  if (!Number.isFinite(diff) || diff <= 0) return ['0','00','00','00'];
  const total = Math.floor(diff / 1000);
  return [Math.floor(total / 86400), pad(Math.floor(total % 86400 / 3600)), pad(Math.floor(total % 3600 / 60)), pad(total % 60)];
}
function tick(){
  document.querySelectorAll('.launch[data-iso]').forEach(card => {
    if (card.hidden || !card.querySelector('.d')) return;
    const parts = countdown(card.dataset.iso);
    card.querySelector('.d').textContent = parts[0];
    card.querySelector('.h').textContent = parts[1];
    card.querySelector('.m').textContent = parts[2];
    card.querySelector('.s').textContent = parts[3];
  });
}
function icsEscape(text){
  return String(text || '').replace(/\\/g,'\\\\').replace(/\n/g,'\\n').replace(/,/g,'\\,').replace(/;/g,'\\;');
}
function toIcsUtc(iso){
  const d = new Date(iso);
  if (!Number.isFinite(d.getTime())) return null;
  return d.toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
}
function cardToEvent(card){
  const iso = card.dataset.iso;
  const start = toIcsUtc(iso);
  if (!start) return null;
  const endDate = new Date(new Date(iso).getTime() + 60*60*1000);
  const end = endDate.toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
  const name = card.dataset.name || (card.querySelector('h3') && card.querySelector('h3').textContent) || 'Lancio SpaceX';
  const site = card.dataset.site || '';
  const rocket = card.dataset.rocket || '';
  const slug = card.dataset.slug || 'lancio';
  const stamp = new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
  const desc = [rocket, site, 'Fonte: Rivoluzione Spaziale / The Space Devs'].filter(Boolean).join('\\n');
  return [
    'BEGIN:VEVENT',
    'UID:' + slug + '-' + start + '@rivoluzione-spaziale',
    'DTSTAMP:' + stamp,
    'DTSTART:' + start,
    'DTEND:' + end,
    'SUMMARY:' + icsEscape('SpaceX: ' + name),
    'LOCATION:' + icsEscape(site),
    'DESCRIPTION:' + icsEscape(desc),
    'END:VEVENT'
  ].join('\r\n');
}
function downloadIcs(events, filename){
  if (!events.length) return;
  const body = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Rivoluzione Spaziale//Agenda Lanci//IT',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    events.join('\r\n'),
    'END:VCALENDAR'
  ].join('\r\n');
  const blob = new Blob([body], {type:'text/calendar;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename || 'lanci-spacex.ics';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
function activeFilter(group){
  const btn = document.querySelector('.agenda-filter[data-group="'+group+'"].active');
  return btn ? btn.dataset.filter : 'all';
}
function applyAgendaFilters(){
  const timing = activeFilter('timing');
  const payload = activeFilter('payload');
  const rocket = activeFilter('rocket');
  const site = activeFilter('site');
  let visible = 0;
  document.querySelectorAll('article.launch').forEach(card => {
    const tags = (card.dataset.tags || '').split(/\s+/).filter(Boolean);
    let show = true;
    if (timing !== 'all' && !tags.includes(timing)) show = false;
    if (payload !== 'all' && !tags.includes(payload)) show = false;
    if (rocket !== 'all' && !tags.includes(rocket)) show = false;
    if (site !== 'all' && !tags.includes(site)) show = false;
    card.hidden = !show;
    if (show) visible += 1;
  });
  document.querySelectorAll('section.agenda-results').forEach(sec => {
    const cards = sec.querySelectorAll('article.launch');
    if (!cards.length) return;
    const any = Array.prototype.some.call(cards, c => !c.hidden);
    sec.hidden = !any;
  });
  const empty = document.getElementById('agenda-empty');
  if (empty) empty.hidden = visible > 0;
  const count = document.getElementById('agenda-filter-count');
  if (count) count.textContent = visible === 1 ? '1 missione visibile' : visible + ' missioni visibili';
  const exportBtn = document.getElementById('agenda-export-ics');
  if (exportBtn){
    const exactVisible = document.querySelectorAll('article.launch[data-net="0"]:not([hidden])').length;
    exportBtn.disabled = exactVisible === 0;
    exportBtn.textContent = exactVisible
      ? 'Calendario .ics (' + exactVisible + ' T-0)'
      : 'Calendario .ics';
  }
}
function bindAgendaUi(){
  document.querySelectorAll('.agenda-filter').forEach(btn => {
    btn.addEventListener('click', () => {
      const group = btn.dataset.group;
      document.querySelectorAll('.agenda-filter[data-group="'+group+'"]').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      applyAgendaFilters();
    });
  });
  document.querySelectorAll('button.ics-btn').forEach(btn => {
    btn.addEventListener('click', (ev) => {
      ev.preventDefault();
      const card = btn.closest('article.launch');
      if (!card || card.dataset.net === '1') return;
      const event = cardToEvent(card);
      if (!event) return;
      const slug = card.dataset.slug || 'lancio';
      downloadIcs([event], 'spacex-' + slug + '.ics');
    });
  });
  const exportBtn = document.getElementById('agenda-export-ics');
  if (exportBtn){
    exportBtn.addEventListener('click', () => {
      const events = [];
      document.querySelectorAll('article.launch[data-net="0"]:not([hidden])').forEach(card => {
        const event = cardToEvent(card);
        if (event) events.push(event);
      });
      downloadIcs(events, 'spacex-lanci-imminenti.ics');
    });
  }
  const resetBtn = document.getElementById('agenda-reset-filters');
  if (resetBtn){
    resetBtn.addEventListener('click', () => {
      document.querySelectorAll('.agenda-filter-group').forEach(group => {
        group.querySelectorAll('.agenda-filter').forEach(b => b.classList.remove('active'));
        const all = group.querySelector('.agenda-filter[data-filter="all"]');
        if (all) all.classList.add('active');
      });
      applyAgendaFilters();
    });
  }
  applyAgendaFilters();
}
tick();
setInterval(tick, 1000);
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bindAgendaUi);
else bindAgendaUi();
</script>"""


def render_falcon_dashboard(falcon):
    f = falcon["metrics"]
    latest = falcon.get("latest") or {}
    latest_meta = "".join(
        f"<div><b>{escape(label)}</b><span>{escape(str(value or 'n.d.'))}</span></div>"
        for label, value in [
            ("Pad", latest.get("pad")),
            ("Orbita", latest.get("orbita")),
            ("Recupero", latest.get("landing")),
            ("Booster", f"{latest.get('booster') or 'n.d.'}, volo {latest.get('voli') or 'n.d.'}"),
        ]
    )
    latest_block = f"""
<article class="next-launch history-latest">
  <div>
    <p class="badge">Ultimo lancio registrato</p>
    <h3>{escape(str(latest.get('cliente') or 'n.d.'))}</h3>
    <p>{escape(display_date(latest.get('data')))} · lancio SpaceX #{escape(str(latest.get('nr') or 'n.d.'))}</p>
  </div>
  <div>
    <p><strong>{escape(str(latest.get('lanciatore') or 'n.d.'))}</strong></p>
    <p>Esito: {escape(str(latest.get('stato') or 'n.d.'))}</p>
    <div class="launch-meta history-meta">{latest_meta}</div>
  </div>
</article>
"""
    metric_html = "".join(
        [
            metric(f"{f['lanci']:,}".replace(",", "."), "lanci principali"),
            metric(f"{f['successi']:,}".replace(",", "."), "successi"),
            metric(percent(f["tasso"]), "tasso successo"),
            metric(f["boosterMax"], "max voli booster"),
            metric(f["falconHeavy"], "Falcon Heavy"),
            metric(f["padAttivi"], "pad attivi"),
            metric(f["recuperiRiusciti"], "recuperi booster"),
            metric(f["boosterRiutilizzati"], "booster riutilizzati"),
        ]
    )
    max_launches = max(row["lanci"] or 0 for row in falcon["annual"]) or 1
    bars = "\n".join(
        f"""<div class="bar-row"><span>{row['anno']}</span><div class="bar"><i style="width:{max(2, (row['lanci'] or 0) / max_launches * 100)}%"></i></div><strong>{row['lanci']}</strong></div>"""
        for row in falcon["annual"]
    )
    launcher_rows = "\n".join(
        f"<tr><td>{escape(str(row['lanciatore']))}</td><td>{row['lanci']}</td><td>{percent(row['tasso'])}</td></tr>"
        for row in falcon["launchers"]
    )
    pad_rows = "\n".join(
        f"<tr><td>{escape(str(row['pad']))}</td><td>{row['lanci']}</td><td>{percent(row['quota'])}</td></tr>"
        for row in falcon["pads"]
    )
    landing_rows = "\n".join(
        f"<tr><td>{escape(str(row['codice']))}</td><td>{row['record']}</td><td>{row['recuperi']}</td></tr>"
        for row in falcon["landing"]
    )
    return f"""
{latest_block}
<div style="margin-top:18px">
<div class="metrics">{metric_html}</div>
</div>
<div class="dash-grid" style="margin-top:18px">
  <div class="panel"><h3>Lanci per anno</h3><div class="bars">{bars}</div></div>
  <div class="panel"><h3>Lanciatori SpaceX</h3><table><thead><tr><th>Lanciatore</th><th>Lanci</th><th>Successo</th></tr></thead><tbody>{launcher_rows}</tbody></table></div>
</div>
<div class="cols" style="margin-top:18px">
  <div class="panel"><h3>Pad e aree</h3><table><thead><tr><th>Pad</th><th>Lanci</th><th>Quota</th></tr></thead><tbody>{pad_rows}</tbody></table></div>
  <div class="panel"><h3>Recupero booster</h3><table><thead><tr><th>Landing</th><th>Record</th><th>Recuperi</th></tr></thead><tbody>{landing_rows}</tbody></table></div>
</div>
"""


def render_starship(starship):
    s = starship["metrics"]
    metric_html = "".join(
        [
            metric(s["eventi"], "eventi timeline"),
            metric(s["voli"], "voli integrati"),
            metric(s["catch"], "catch booster"),
            metric(s["reflight"], "reflight Super Heavy"),
        ]
    )
    flight_rows = "\n".join(
        f"<tr><td>{escape(str(row['flight']))}</td><td>{escape(str(row['data']))}</td><td>{escape(str(row['milestone']))}</td><td>{escape(str(row['esito']))}</td></tr>"
        for row in starship["flights"]
    )
    themes = "\n".join(
        f"""<div class="theme"><h3>{escape(str(row['tema']))}</h3><p>{escape(str(row['sintesi']))}</p><p class="muted">{escape(str(row['impatto']))}</p></div>"""
        for row in starship["themes"]
    )
    return f"""
<div class="metrics">{metric_html}</div>
<div class="dash-grid" style="margin-top:18px">
  <div class="panel"><h3>Voli integrati</h3><table><thead><tr><th>Flight</th><th>Data</th><th>Milestone</th><th>Esito</th></tr></thead><tbody>{flight_rows}</tbody></table></div>
  <div class="panel"><h3>Temi tecnici</h3><div class="theme-list">{themes}</div></div>
</div>
"""


def render_pad_card(pad):
    timeline = "\n".join(
        f"""<div class="pad-mini-event"><strong>{escape(str(event['date']))}</strong><span>{escape(str(event['text']))}</span></div>"""
        for event in pad["timeline"]
    )
    current = "\n".join(f"<li>{escape(str(line))}</li>" for line in pad["current"])
    return f"""
<article class="pad-card" id="{escape(pad['id'])}">
  <figure>
    <img src="{escape(pad['imageHref'])}" alt="Infografica {escape(pad['title'])}" loading="lazy">
  </figure>
  <div>
    <p class="badge">{escape(pad['region'])}</p>
    <h3>{escape(pad['title'])}</h3>
    <p>{escape(pad['subtitle'])}</p>
    <dl>
      <dt>Localita</dt><dd>{escape(pad['location'])}</dd>
      <dt>Nome</dt><dd>{escape(pad['full'])}</dd>
    </dl>
    <div class="actions" style="margin-top:14px">
      <button class="button secondary pad-open" type="button" data-pad="{escape(pad['id'])}">Apri sulla mappa</button>
    </div>
    <div class="pad-mini-timeline">{timeline}</div>
    <ul class="pad-current-list">{current}</ul>
  </div>
</article>
"""


def render_pad_page(data):
    pads = data["pads"]
    cards = "\n".join(render_pad_card(pad) for pad in pads)
    source_rows = "\n".join(f"<li>{escape(pad['title'])}: {escape(pad['source_note'])}</li>" for pad in pads)
    leaflet_head = '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">'
    leaflet_script = f"""<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const launchPads = {json_for_html(pads)};
let padMap;
let padMarkers = {{}};
let activeRegion = 'Tutti';

function padPopup(pad) {{
  const timeline = pad.timeline.slice(0, 4).map((event) => `<li><strong>${{event.date}}</strong>: ${{event.text}}</li>`).join('');
  const current = pad.current.slice(0, 4).map((line) => `<li>${{line}}</li>`).join('');
  return `
    <div class="pad-popup">
      <img src="${{pad.imageHref}}" alt="Infografica ${{pad.title}}">
      <div class="pad-popup-body">
        <span class="badge">${{pad.region}}</span>
        <h3>${{pad.title}}</h3>
        <p><strong>${{pad.full}}</strong><br>${{pad.location}}</p>
        <p>${{pad.subtitle}}</p>
        <ul>${{timeline}}</ul>
        <ul>${{current}}</ul>
      </div>
    </div>`;
}}

function padIcon(pad) {{
  const labels = {{
    'SLC-37B': '37B',
    'SLC-40': '40',
    'LC-39A': '39A',
    'SLC-4E': '4E',
    'SLC-6': '6',
    'BOCA CHICA PAD 1': 'P1',
    'BOCA CHICA PAD 2': 'P2'
  }};
  return L.divIcon({{
    className: 'pad-marker',
    html: `<div class="pad-marker-dot">${{labels[pad.title] || pad.title}}</div>`,
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    popupAnchor: [0, -18]
  }});
}}

function renderPadSideList() {{
  const list = document.getElementById('pad-side-list');
  if (!list) return;
  list.innerHTML = '';
  launchPads
    .filter((pad) => activeRegion === 'Tutti' || pad.region === activeRegion)
    .forEach((pad) => {{
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'pad-side-item';
      button.dataset.pad = pad.id;
      button.innerHTML = `<strong>${{pad.title}}</strong><span>${{pad.location}}</span>`;
      button.addEventListener('click', () => openPad(pad.id));
      list.appendChild(button);
    }});
}}

function setPadActive(id) {{
  document.querySelectorAll('.pad-side-item').forEach((item) => item.classList.toggle('active', item.dataset.pad === id));
}}

function openPad(id) {{
  const pad = launchPads.find((item) => item.id === id);
  const marker = padMarkers[id];
  if (!pad || !marker) return;
  setPadActive(id);
  padMap.flyTo([pad.lat, pad.lng], pad.region === 'Florida' ? 9 : 10, {{duration: 0.9}});
  window.setTimeout(() => marker.openPopup(), 650);
}}

function filterPads(region) {{
  activeRegion = region;
  document.querySelectorAll('.pad-filter').forEach((button) => button.classList.toggle('active', button.dataset.region === region));
  launchPads.forEach((pad) => {{
    const marker = padMarkers[pad.id];
    if (!marker) return;
    const visible = region === 'Tutti' || pad.region === region;
    if (visible && !padMap.hasLayer(marker)) marker.addTo(padMap);
    if (!visible && padMap.hasLayer(marker)) marker.remove();
  }});
  renderPadSideList();
}}

function initPadMap() {{
  const mapEl = document.getElementById('pad-map');
  if (!mapEl || typeof L === 'undefined') return;
  padMap = L.map('pad-map', {{ zoomControl: true, minZoom: 3, maxZoom: 18 }}).setView([31.6, -96.4], 4);
  const osm = L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
    attribution: '&copy; OpenStreetMap contributors'
  }}).addTo(padMap);
  const satellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
    attribution: 'Tiles &copy; Esri'
  }});
  L.control.layers({{'OpenStreetMap': osm, 'Satellite': satellite}}, null, {{position: 'topright', collapsed: true}}).addTo(padMap);
  launchPads.forEach((pad) => {{
    const marker = L.marker([pad.lat, pad.lng], {{icon: padIcon(pad), title: pad.title}})
      .bindPopup(padPopup(pad), {{maxWidth: 390, minWidth: 290, className: 'custom-popup'}});
    marker.on('click', () => setPadActive(pad.id));
    marker.addTo(padMap);
    padMarkers[pad.id] = marker;
  }});
  document.querySelectorAll('.pad-filter').forEach((button) => {{
    button.addEventListener('click', () => filterPads(button.dataset.region));
  }});
  document.querySelectorAll('.pad-open').forEach((button) => {{
    button.addEventListener('click', () => {{
      document.getElementById('mappa-pad').scrollIntoView({{behavior: 'smooth', block: 'start'}});
      openPad(button.dataset.pad);
    }});
  }});
  renderPadSideList();
}}

window.addEventListener('load', initPadMap);
</script>"""
    body = f"""
{page_hero("Pad di lancio", "Infrastruttura SpaceX", "Mappa dei complessi di lancio SpaceX e schede operative ricavate dalle infografiche locali: storia del sito, fase attuale e ruolo dentro la cadenza futura.")}
<section id="mappa-pad">
  <div class="inner">
    <div class="section-head">
      <h2>Mappa operativa</h2>
      <p>Clicca un marker o una voce dell'elenco per aprire la scheda del pad sulla mappa. Sotto trovi anche l'archivio completo con le infografiche.</p>
    </div>
    <div class="pad-map-wrap">
      <aside class="pad-map-side">
        <div>
          <p class="badge">Pad SpaceX</p>
          <h3>Complessi attivi, in conversione o pianificati</h3>
          <p>Florida, California e Texas sono i tre poli che reggono Falcon, Dragon e Starship.</p>
        </div>
        <div class="pad-filter-row" aria-label="Filtri mappa pad">
          <button class="pad-filter active" type="button" data-region="Tutti">Tutti</button>
          <button class="pad-filter" type="button" data-region="Florida">Florida</button>
          <button class="pad-filter" type="button" data-region="California">California</button>
          <button class="pad-filter" type="button" data-region="Texas">Texas</button>
        </div>
        <div id="pad-side-list" class="pad-side-list"></div>
      </aside>
      <div id="pad-map" aria-label="Mappa dei pad di lancio SpaceX"></div>
    </div>
  </div>
</section>
<section>
  <div class="inner">
    <div class="section-head">
      <h2>Elenco pad</h2>
      <p>Le schede riprendono i contenuti delle infografiche nella cartella locale, in forma leggibile e navigabile.</p>
    </div>
    <div class="pad-list">{cards}</div>
  </div>
</section>
<section>
  <div class="inner">
    <div class="section-head">
      <h2>Fonti</h2>
      <p>Le schede si basano sulle fonti operative raccolte per le infografiche dei pad.</p>
    </div>
    <div class="source-panel">
      <p>Crediti immagini e fonti dettagliate sono conservati nel file locale <a href="../pad_di_lancio/fonti_pad_di_lancio.md">fonti_pad_di_lancio.md</a>.</p>
      <ul>{source_rows}</ul>
    </div>
  </div>
</section>
"""
    return shell("Pad di lancio", "pad-di-lancio", True, body, leaflet_script, leaflet_head)


def render_locations_page(data):
    locations = data["locations"]
    source_rows = "\n".join(f"<li>{escape(item['name'])}: {escape(item['source_note'])}</li>" for item in locations)
    leaflet_head = '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">'
    leaflet_script = (
        '<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>\n'
        "<script>\n"
        "const spacexLocations = "
        + json_for_html(locations)
        + r""";
let locationMap;
let locationMarkers = {};
let locationPolygon;
let activeLocationFilter = 'Tutti';

function htmlEscape(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  }[char]));
}

function locationPopup(item) {
  const detailItems = (item.details || []).map((line) => `<li>${htmlEscape(line)}</li>`).join('');
  const classes = item.proposed ? 'location-popup proposed' : 'location-popup';
  return `
    <div class="${classes}">
      <div class="location-popup-head">
        <span class="badge">${htmlEscape(item.status)}</span>
        <h3>${htmlEscape(item.name)}</h3>
        <p>${htmlEscape(item.short)}</p>
      </div>
      <div class="location-popup-body">
        <div class="location-popup-box">
          <b>Ruolo</b>
          <p>${htmlEscape(item.role)}</p>
        </div>
        <div class="location-popup-box">
          <b>Indirizzo / area</b>
          <p>${htmlEscape(item.address)}</p>
        </div>
        <div class="location-popup-box">
          <b>Sintesi</b>
          <p>${htmlEscape(item.summary)}</p>
        </div>
        <div class="location-popup-box">
          <b>Dettagli</b>
          <ul>${detailItems}</ul>
        </div>
        <div class="location-popup-box">
          <b>Coordinate</b>
          <p>${htmlEscape(item.coords)}</p>
        </div>
      </div>
    </div>`;
}

function locationIcon(item) {
  const label = item.proposed ? 'LA' : item.construction ? 'C' : 'SX';
  const cls = item.proposed ? 'location-dot proposed' : 'location-dot';
  return L.divIcon({
    className: 'pad-marker',
    html: `<div class="${cls}">${label}</div>`,
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    popupAnchor: [0, -19]
  });
}

function locationMatchesFilter(item, region) {
  return region === 'Tutti' || item.region === region || (region === 'Annunciata' && item.proposed) || (region === 'In costruzione' && item.construction);
}

function renderLocationSideList() {
  const list = document.getElementById('location-side-list');
  if (!list) return;
  list.innerHTML = '';
  spacexLocations
    .filter((item) => locationMatchesFilter(item, activeLocationFilter))
    .forEach((item) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `location-list-item ${item.proposed ? 'proposed' : ''}`;
      button.dataset.location = item.id;
      button.innerHTML = `<strong>${htmlEscape(item.name)}</strong><span>${htmlEscape(item.status)}</span><span>${htmlEscape(item.role)} · ${htmlEscape(item.short)}</span>`;
      button.addEventListener('click', () => openLocation(item.id));
      list.appendChild(button);
    });
  if (locationMap) locationMap.invalidateSize({ pan: false });
}

function setLocationActive(id) {
  document.querySelectorAll('.location-list-item').forEach((item) => {
    item.classList.toggle('active', item.dataset.location === id);
  });
}

function openLocation(id) {
  const item = spacexLocations.find((candidate) => candidate.id === id);
  const marker = locationMarkers[id];
  if (!item || !marker) return;
  setLocationActive(id);
  const zoom = item.proposed ? 9 : 10;
  locationMap.stop();
  locationMap.invalidateSize({ pan: false });
  locationMap.setView([item.lat, item.lng], zoom, { animate: false });
  marker.openPopup();
}

function filterLocations(region) {
  activeLocationFilter = region;
  document.querySelectorAll('.pad-filter').forEach((button) => button.classList.toggle('active', button.dataset.region === region));
  spacexLocations.forEach((item) => {
    const marker = locationMarkers[item.id];
    if (!marker) return;
    const visible = locationMatchesFilter(item, region);
    if (visible && !locationMap.hasLayer(marker)) marker.addTo(locationMap);
    if (!visible && locationMap.hasLayer(marker)) marker.remove();
  });
  if (locationPolygon) {
    const showPolygon = region === 'Tutti' || region === 'Louisiana' || region === 'Annunciata';
    if (showPolygon && !locationMap.hasLayer(locationPolygon)) locationPolygon.addTo(locationMap);
    if (!showPolygon && locationMap.hasLayer(locationPolygon)) locationPolygon.remove();
  }
  renderLocationSideList();
}

function initLocationMap() {
  const mapEl = document.getElementById('location-map');
  if (!mapEl || typeof L === 'undefined') return;
  locationMap = L.map('location-map', { zoomControl: true, minZoom: 3, maxZoom: 18 }).setView([38.1, -98.4], 4);
  const osm = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '&copy; OpenStreetMap contributors'
  }).addTo(locationMap);
  const satellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    attribution: 'Tiles &copy; Esri'
  });
  L.control.layers({ 'OpenStreetMap': osm, 'Satellite': satellite }, null, { position: 'topright', collapsed: true }).addTo(locationMap);

  spacexLocations.forEach((item) => {
    const marker = L.marker([item.lat, item.lng], { icon: locationIcon(item), title: item.name })
      .bindPopup(locationPopup(item), { maxWidth: 440, minWidth: 280, maxHeight: Math.min(380, Math.round(window.innerHeight * 0.42)), autoPanPadding: [16, 16], className: 'custom-popup' });
    marker.on('click', () => setLocationActive(item.id));
    marker.addTo(locationMap);
    locationMarkers[item.id] = marker;

    if (item.polygon) {
      locationPolygon = L.polygon(item.polygon, {
        color: '#f2b84b',
        weight: 2,
        dashArray: '7, 5',
        fillColor: '#f2b84b',
        fillOpacity: 0.12,
        opacity: 0.9
      }).bindPopup(locationPopup(item), { maxWidth: 440, minWidth: 300, className: 'custom-popup' });
      locationPolygon.addTo(locationMap);
    }
  });

  document.querySelectorAll('.pad-filter').forEach((button) => {
    button.addEventListener('click', () => filterLocations(button.dataset.region));
  });
  renderLocationSideList();
}

window.addEventListener('load', initLocationMap);
</script>"""
    )
    body = f"""
{page_hero("Localita SpaceX", "Siti operativi e cantieri", "Sedi, produzione, test e lanci: i nuovi pad Starship in Florida e la riconversione Falcon di SLC-6 sono distinti dalle strutture già operative e dai siti soltanto annunciati.")}
<section id="cantieri-spacex">
  <div class="inner">
    <div class="section-head"><h2>Nuovi pad e lavori in corso</h2><p>Stato verificato il 9 ottobre 2026. Un cantiere, una decisione ambientale e un'autorizzazione al lancio sono passaggi diversi.</p></div>
    <div class="split">
      <article class="panel"><p class="badge">Starship · In costruzione</p><h3>LC-39A · Kennedy Space Center</h3><p>Nuova piattaforma Starship / Super Heavy all'interno del complesso 39A, con torre e impianti dedicati. Non va confusa con l'infrastruttura Falcon già operativa.</p><p>SpaceX indica il completamento del pad entro fine 2026. È un obiettivo di costruzione, non una data confermata per il primo lancio. EIS e decisione ambientale FAA sono disponibili; la licenza operativa resta un requisito distinto.</p></article>
      <article class="panel"><p class="badge">Starship · In costruzione nel progetto SLC-37</p><h3>SLC-37 · prima piattaforma</h3><p>Una delle due nuove piattaforme orbitali previste nella riconversione dell'ex complesso Delta IV. I lavori del complesso sono avviati; non è un pad operativo.</p><p>La documentazione consultata non permette di assegnare a questa singola piattaforma una percentuale di completamento o una data certa di debutto.</p></article>
      <article class="panel"><p class="badge">Starship · In costruzione nel progetto SLC-37</p><h3>SLC-37 · seconda piattaforma</h3><p>La seconda piattaforma appartiene allo stesso progetto, che prevede infrastrutture di lancio, recupero e supporto. Non viene conteggiata fra i pad operativi.</p><p>Il progetto prevede due piattaforme; lo stato dei lavori è confermato per il complesso nel suo insieme, non con avanzamenti separati per ciascun pad.</p></article>
      <article class="panel"><p class="badge">Falcon · In riconversione, lavori in corso</p><h3>SLC-6 · Vandenberg</h3><p>Conversione per Falcon 9 e Falcon Heavy. La Space Force documenta la demolizione delle vecchie strutture il 16 giugno 2026: i lavori non sono soltanto annunciati.</p><p>Il progetto comprende due nuove piazzole di atterraggio. Il quadro ambientale considera fino a 100 lanci Falcon all'anno fra SLC-4 e SLC-6, inclusi fino a 5 Falcon Heavy da SLC-6. Non sono 100 lanci per ciascun pad.</p></article>
    </div>
    <div class="source-panel"><p><strong>Tre nuove piattaforme Starship in Florida:</strong> una a LC-39A e due a SLC-37. Le due di SLC-37 sono qui identificate senza attribuire automaticamente i nomi storici 37A/37B alle nuove strutture. La mappa usa un solo punto rappresentativo del complesso, non coordinate inventate per le singole torri.</p><p>A Vandenberg SLC-4E resta il sito Falcon 9 esistente e SLC-4W l'area di atterraggio. La riconversione verificata di SLC-6 riguarda Falcon, non Starship. Starbase Louisiana resta invece un sito annunciato e non è incluso in questi cantieri.</p></div>
  </div>
</section>
<section id="mappa-localita-spacex">
  <div class="inner">
    <div class="section-head">
      <h2>Mappa localita</h2>
      <p>Clicca un punto o una voce dell'elenco per leggere i dettagli. Il filtro «In costruzione» raccoglie LC-39A, SLC-37 e SLC-6; i punti con la lettera C segnalano lavori in corso. Starbase Louisiana resta distinta come sito annunciato.</p>
    </div>
    <div class="pad-map-wrap">
      <aside class="pad-map-side">
        <div>
          <p class="badge">SpaceX USA</p>
          <h3>Sedi, test, produzione e lancio</h3>
          <p>Il dataset finale contiene solo punti specificamente SpaceX.</p>
        </div>
        <div class="pad-filter-row" aria-label="Filtri mappa localita SpaceX">
          <button class="pad-filter active" type="button" data-region="Tutti">Tutti</button>
          <button class="pad-filter" type="button" data-region="California">California</button>
          <button class="pad-filter" type="button" data-region="Texas">Texas</button>
          <button class="pad-filter" type="button" data-region="Florida">Florida</button>
          <button class="pad-filter" type="button" data-region="In costruzione">In costruzione</button>
          <button class="pad-filter" type="button" data-region="Annunciata">Annunciata</button>
        </div>
        <div id="location-side-list" class="pad-side-list"></div>
      </aside>
      <div id="location-map" aria-label="Mappa delle localita SpaceX negli Stati Uniti"></div>
    </div>
  </div>
</section>
<section>
  <div class="inner">
    <div class="section-head">
      <h2>Fonti pubbliche e note sui dati</h2>
      <p>Aggiornamento cantieri: 9 ottobre 2026. Le coordinate rappresentano i complessi, non certificano la posizione di ogni nuova piattaforma. Le altre località conservano le note della mappa originaria.</p>
    </div>
    <div class="source-panel">
      <p>La mappa originaria è integrata con la verifica dei cantieri Florida e California. <a href="../00_documentazione/ricerca_pad_spacex_20261009.md">Ricerca dettagliata e limiti della verifica</a>.</p>
      <ul>
        <li><a href="https://www.faa.gov/space/stakeholder_engagement/spacex_starship_ksc">FAA · Starship a LC-39A: EIS, decisione ambientale e requisiti di licenza</a>.</li>
        <li><a href="https://content.spacex.com/cms-assets/FINAL_Documents%20and%20Updates/SpaceX%20-%20EU%20Prospectus%20%28Approved%20by%20Bafin%29%20-%20June%205%2C%202026.pdf#page=122">SpaceX · prospetto del 5 giugno 2026, pagina stampata 109: pad Florida e obiettivi di costruzione</a>.</li>
        <li><a href="https://www.faa.gov/space/stakeholder_engagement/spacex_starship_ccsfs">FAA · SLC-37: lavori avviati e analisi supplementare del settembre 2026</a>.</li>
        <li><a href="https://spaceforcestarshipeis.com/">DAF / Space Force · progetto SLC-37, Final EIS e Record of Decision</a>.</li>
        <li><a href="https://www.vandenberg.spaceforce.mil/News/Article-Display/Article/4519296/vandenberg-space-force-base-modernizes-historic-space-launch-complex-6-for-next/">Space Launch Delta 30 · demolizione e modernizzazione di SLC-6, 16 giugno 2026</a>.</li>
        <li><a href="https://www.faa.gov/space/stakeholder_engagement/SpaceX_Falcon_Program">FAA · programma Falcon a Vandenberg, SLC-4 e SLC-6</a>.</li>
        <li><a href="https://www.vsfbfalconlauncheis.com/Portals/falconprogrameis/PublicDocuments/FEIS%20Documents/VSFBFalcon100LaunchFinalEIS20251014.pdf">DAF · Final EIS Falcon, ottobre 2025: fino a 100 lanci complessivi e 5 Falcon Heavy</a>.</li>
        <li><a href="https://www.faa.gov/files/space/environmental/nepa_docs/VSFB-Falcon-Launch-EIS-ROD-Oct2025.pdf">FAA · Record of Decision Falcon, ottobre 2025: due nuove landing zone a SLC-6</a>.</li>
      </ul>
      <ul>{source_rows}</ul>
    </div>
  </div>
</section>
"""
    return shell("Localita SpaceX", "spacex", True, body, leaflet_script, leaflet_head)


def page_hero(title, eyebrow, copy, construction=False):
    badge = '<p class="badge">Pagina in costruzione</p>' if construction else ""
    return f"""
<section class="page-hero">
  <div class="inner">
    <p class="eyebrow">{escape(eyebrow)}</p>
    <h1>{escape(title)}</h1>
    <p class="subtitle">{escape(copy)}</p>
{badge}
  </div>
</section>
"""


# Stile della sola sezione SpaceX, rigenerato insieme alla pagina.
SPACEX_RESTYLE_CSS = r"""/* Solo la pagina SpaceX. La sorgente è in genera_sito_rivoluzione.py. */
@font-face{font-family:"Instrument Sans";src:url("instrument-sans-latin.woff2") format("woff2");font-weight:400 700;font-display:swap}
.sx-page{
  --sx-blue:#71caff;--sx-bg:#070d16;--sx-surface:#0d1826;--sx-rule:#243445;--sx-muted:#b2c2d4;
  --sx-gap:clamp(18px,5.7vw,100px);--sx-max:1240px;--sx-header:72px;
  overflow-x:clip;background:var(--sx-bg);font:400 1rem/1.5 "Instrument Sans","Segoe UI",sans-serif;color:#f6f9ff;
}
.sx-page [hidden]{display:none!important}
.sx-page :is(a,button,summary,input):focus-visible{outline:3px solid #ffc775;outline-offset:4px}
.sx-page :is(button,input){font:inherit;color:inherit}
.sx-page :is(button,summary){cursor:pointer}
.sx-page button{border:0;background:none;padding:0}
.sx-page summary{list-style:none}
.sx-page summary::-webkit-details-marker{display:none}
.sx-page :is(section,p,h2,h3,figure){padding:0;margin:0;border:0;text-transform:none}
.sx-page :is(section,article,main){scroll-margin-top:calc(var(--sx-header) + 18px)}
.sx-page .sx-wrap{width:min(calc(100% - var(--sx-gap) * 2),var(--sx-max));margin-inline:auto}
.sx-icon{display:inline-block;flex:none;width:1.25em;height:1.25em}
.sx-skip{position:fixed;top:-10rem;left:1rem;background:#0d1826;padding:12px;z-index:60}
.sx-skip:focus{top:1rem}
.sx-header{background:rgba(6,13,23,.96);padding:0;border-color:rgba(166,203,239,.14)}
.sx-header .sx-wrap,.sx-header .brand,.sx-header .nav,.sx-search summary{display:flex;align-items:center}
.sx-header .sx-wrap{min-height:var(--sx-header);justify-content:space-between;gap:24px;position:relative}
.sx-header .brand{gap:10px;font-size:.92rem;font-weight:700;letter-spacing:.1em;line-height:1.16}
.sx-header .brand svg{width:44px}
.sx-header .brand span{color:white}
.sx-header .brand b{color:var(--sx-blue);font-weight:inherit}
.sx-header .nav{gap:clamp(16px,1.9vw,32px);font-size:.95rem;letter-spacing:0;font-weight:550;text-transform:none;flex-wrap:nowrap}
.sx-header .nav a,.sx-search summary{display:flex;align-items:center;min-height:var(--sx-header);color:#cfdaea;opacity:1;position:relative}
.sx-header .nav .active,.sx-header .nav a:hover,.sx-search summary:hover,.sx-search[open] summary{color:var(--sx-blue)}
.sx-header .nav .active:after{content:"";position:absolute;inset:auto 0 0;height:3px;background:var(--sx-blue)}
.sx-search summary{gap:9px;font-size:.95rem;font-weight:550;justify-content:center;min-width:44px}
.sx-search summary:before{content:"";height:24px;width:1px;background:var(--sx-rule);margin-right:15px}
.sx-search .sx-icon{width:21px;height:21px}
.sx-search-body{position:absolute;background:var(--sx-surface);border:1px solid #35495e;border-radius:12px;box-shadow:0 20px 70px #0009;top:calc(100% + 10px);right:0;width:min(100%,410px);padding:22px;z-index:31}
.sx-search form{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px 8px}
.sx-search label{grid-column:1/-1;font-weight:600}
.sx-search input{border:1px solid #476178;background:var(--sx-bg);border-radius:6px;min-width:0;padding:10px}
.sx-search-body a{display:inline-block;color:var(--sx-blue);margin-top:16px}
.sx-header .sx-menu:not([hidden]){display:none}
.sx-page .button{display:inline-flex;align-items:center;justify-content:center;gap:10px;padding:12px 21px;min-height:48px;font-size:.96rem;line-height:1.3;font-weight:650;letter-spacing:0;text-transform:none;color:#03111e;background:var(--sx-blue);border:1px solid transparent;border-radius:7px;transition:background .2s,border-color .2s}
.sx-page .button:hover{background:#ace3ff}
.sx-page .button.secondary,.sx-gallery button{background:#07112077;border:1px solid #ffffff63;color:white;backdrop-filter:blur(8px)}
.sx-page .secondary:hover,.sx-gallery button:hover{background:#27405a99;border-color:#fff}
.sx-page .sx-hero{position:relative;overflow:clip;isolation:isolate;background:#060d17}
.sx-hero-media,.sx-slide,.sx-slide:after{position:absolute;inset:0;pointer-events:none}
.sx-slide img{position:absolute;right:0;top:0;width:66%;height:100%;object-fit:cover;object-position:50% 40%;mask-image:linear-gradient(90deg,transparent 0%,black 28%)}
.sx-slide:nth-child(2) img{object-position:center 4%}
.sx-slide:nth-child(4) img{object-position:center 22%}
.sx-slide:after{content:"";background:linear-gradient(90deg,#060d17 4%,rgba(6,13,23,.9) 22%,rgba(6,13,23,.48) 42%,transparent 65%),linear-gradient(0deg,#070d16 0%,rgba(7,13,22,.55) 10%,transparent 28%,transparent 74%,rgba(5,12,25,.22))}
.sx-slide figcaption{position:absolute;right:max(calc((100vw - var(--sx-max))/2),var(--sx-gap));bottom:66px;display:flex;align-items:center;gap:12px;padding-right:116px;font-size:.875rem;line-height:1.2;font-weight:550;text-shadow:0 1px 5px #000;z-index:1}
.sx-slide figcaption a{pointer-events:auto;font-weight:450;color:#dce7f1;border-left:1px solid #ffffff66;padding-left:12px}
.sx-slide figcaption a:hover,.sx-search-body a:hover,.sx-heading a:hover,.sx-footer a:hover{text-decoration:underline;text-underline-offset:4px}
.sx-hero-inner{position:relative;display:flex;align-items:center;min-height:clamp(465px,38vw,600px);padding:55px 0 106px;pointer-events:none}
.sx-hero-copy,.sx-gallery{pointer-events:auto}
.sx-hero-copy{width:min(490px,45%)}
.sx-hero-copy .eyebrow,.sx-next-label{display:flex;align-items:center;gap:12px;font-size:.78rem;line-height:1.5;color:var(--sx-blue);letter-spacing:.16em;font-weight:700;text-transform:uppercase}
.sx-hero-copy .eyebrow:before{content:"";width:38px;height:2px;background:currentColor}
.sx-hero h1{font-size:clamp(5rem,9vw,8.5rem);line-height:1.03;font-weight:650;color:white;letter-spacing:-.035em;text-transform:none;margin:11px 0 20px -.05em}
.sx-hero .subtitle{font-size:clamp(1.15rem,1.52vw,1.38rem);font-weight:425;line-height:1.52;color:#dde7f3;text-wrap:pretty;letter-spacing:-.012em}
.sx-hero-actions{display:flex;gap:14px;margin-top:30px}
.sx-gallery{display:flex;gap:10px;position:absolute;bottom:52px;right:0;z-index:2}
.sx-gallery button{width:44px;height:44px;border-radius:50%;display:grid;place-items:center}
.sx-page .sx-dash{position:relative;z-index:2;margin-top:-22px}
.sx-next,.sx-next-empty{background:linear-gradient(108deg,#12273b,#0d1826 48%,#101e2f);border:1px solid #334b61;border-radius:14px;padding:24px clamp(22px,2.4vw,36px);display:flex;align-items:center;justify-content:space-between;gap:20px;transition:border-color .2s}
.sx-next:hover,.sx-next-empty:hover{border-color:var(--sx-blue)}
.sx-mission{display:grid;min-width:0;gap:5px}
.sx-next-label{letter-spacing:.12em;font-size:.76rem;gap:9px}
.sx-next-label:before{content:"";border-radius:50%;height:7px;width:7px;background:var(--sx-blue);box-shadow:0 0 0 4px #72caff18}
.sx-next-name{font-size:clamp(1.5rem,2.05vw,2rem);line-height:1.12;letter-spacing:-.025em;font-weight:650;overflow-wrap:anywhere}
.sx-vehicle,.sx-where{color:#c3d2e0;font-size:.975rem}
.sx-where{display:grid;gap:10px;max-width:320px;overflow-wrap:anywhere;flex-shrink:0}
.sx-where>span,.sx-where time{display:flex;gap:11px;align-items:center}
.sx-where time{color:white;font-weight:600}
.sx-where .sx-icon{color:var(--sx-blue);width:18px}
.sx-next-clock,.sx-page .flight-window-digits{display:grid;grid-template-columns:repeat(4,1fr);gap:0;flex-shrink:0;text-align:center}
.sx-next-clock{padding-left:clamp(12px,2vw,28px);border-left:1px solid #ffffff30}
.sx-next-clock>span{display:grid;position:relative;min-width:clamp(64px,5.6vw,86px)}
.sx-next-clock b,.sx-page .flight-window-digits b{font:600 clamp(2rem,3.2vw,3rem)/1.08 "Instrument Sans","Segoe UI",sans-serif;font-variant-numeric:tabular-nums;letter-spacing:.005em;color:#f8fbff}
.sx-next-clock i,.sx-page .flight-window-digits span{color:var(--sx-muted);font:500 .8rem/1.3 "Instrument Sans","Segoe UI",sans-serif;text-transform:none;letter-spacing:.02em;margin-top:5px}
.sx-next-clock>span+span:before{content:":";position:absolute;left:0;top:0;transform:translateX(-50%);color:var(--sx-blue);font-size:clamp(1.75rem,2.7vw,2.5rem);line-height:1.1}
.sx-next-cta,.sx-heading a{color:var(--sx-blue);font-size:.96rem;font-weight:600;display:inline-flex;gap:8px;align-items:center}
.sx-next-cta{flex:none;padding:11px 14px;border:1px solid #6fcaff69;border-radius:7px}
.sx-next-cta .sx-icon{width:16px}
.sx-next:hover .sx-next-cta{background:#71caff14}
.sx-kpis{display:grid;grid-template-columns:repeat(4,1fr);padding:30px 0;border-bottom:1px solid var(--sx-rule)}
.sx-kpi,.sx-chart{display:flex;align-items:center;justify-content:center;gap:21px}
.sx-kpis>a+a{border-left:1px solid var(--sx-rule)}
.sx-kpi .sx-icon{width:36px;height:36px;stroke-width:1.35;color:var(--sx-blue)}
.sx-kpi b{display:block;font-size:clamp(2rem,2.7vw,2.6rem);line-height:1.12;letter-spacing:-.018em;font-weight:600}
.sx-kpi span span,.sx-chart>span:last-child,.sx-page .sx-note{font-size:.92rem;color:var(--sx-muted);margin-top:5px;display:block}
.sx-kpis a:hover :is(b,span span),.sx-chart:hover span:last-child{color:var(--sx-blue)}
.sx-chart{flex-direction:column;gap:0}
.sx-bars{height:42px;width:min(180px,78%);display:flex;align-items:flex-end;gap:0;border-bottom:1px solid #405369}
.sx-bars i{display:flex;align-items:end;flex:1;height:100%;padding-inline:1px}
.sx-bars i:after{content:"";width:100%;height:var(--volume);background:var(--sx-blue);border-radius:1px 1px 0 0}
.sx-bars i:last-child:after{background:#ffbf63}
.sx-bars i:hover{background:#5fc1fd26}
.sx-bars i:hover:after{background:white}
.sx-chart-key{line-height:1.55;text-align:center;min-height:1.55em}
.sx-chart small{font-size:.85rem;margin-left:6px;color:#c9d6e5}

/* Prima pagina: cronaca e programma di volo. */
.sx-focus{display:grid;grid-template-columns:minmax(0,1.42fr) minmax(0,1fr);gap:clamp(28px,4.35vw,64px);padding-top:48px}
.sx-focus .sx-status:only-child{grid-column:1/-1}
.sx-heading,.sx-heading h2{display:flex;align-items:center;gap:14px}
.sx-heading{justify-content:space-between;margin-bottom:24px;flex-wrap:wrap}
.sx-heading h2{letter-spacing:-.036em;font-size:clamp(1.7rem,2.4vw,2.2rem);line-height:1.15;font-weight:650}
.sx-heading a{min-height:40px}
.sx-flash{color:#ff8266;display:grid;place-items:center}
.sx-flash .sx-icon{width:30px}
.sx-page .story-list{gap:36px}
.sx-page .story-card.breaking-card{padding:0;display:block;background:none!important;border:none;box-shadow:none;transform:none}
.sx-page .breaking-card img{height:clamp(195px,18vw,265px);object-position:center 35%;border:0;min-height:0;border-radius:12px}
.sx-page .breaking-card small{margin:19px 0 10px;font-size:.875rem;letter-spacing:.015em;text-transform:none;font-weight:550;color:#ffab92!important}
.sx-page .breaking-card h3{line-height:1.21;letter-spacing:-.022em;font-size:clamp(1.52rem,2vw,1.97rem);font-weight:650;text-wrap:pretty}
.sx-page .breaking-card p{color:#bac9d8;line-height:1.6;font-size:1.03rem;margin-top:12px}
.sx-page .breaking-card .button{color:var(--sx-blue);background:none;border:none;padding:0;min-height:34px;margin-top:9px}
.sx-page .breaking-card:hover h3{color:var(--sx-blue)}
.sx-status{min-width:0}
.sx-page .flight-window{margin:0;padding:clamp(20px,2.2vw,32px);border:1px solid #33475b;background:linear-gradient(115deg,#112439,#0d1826 82%);border-radius:12px}
.sx-page .flight-window-heading{flex-wrap:wrap;gap:10px}
.sx-page .flight-window-heading h4{font-size:1.68rem;letter-spacing:-.02em;color:white;text-transform:none;font-weight:650;line-height:1.2}
.sx-page .flight-window-badge{background:#ffbf6312;color:#ffcd83;border-color:#ffc0615c;font-size:.8rem;letter-spacing:.01em;font-weight:550;padding:4px 9px;border-radius:6px}
.sx-page .flight-window-state{margin:14px 0 0;color:#d4dfeb;font-size:1rem}
.sx-page .flight-window-digits{gap:9px;margin:22px 0}
.sx-page .flight-window-digits>div{border:1px solid #34495d;border-radius:8px;background:#0713219c;padding:12px 0}
.sx-page .flight-window-digits b{font-size:clamp(1.8rem,2.5vw,2.4rem);color:#ffd69b}
.sx-page .flight-window-date{font-weight:600;font-size:1.1rem}
.sx-page .flight-window-zones{font-size:.92rem;color:var(--sx-muted);margin-top:5px}
.sx-page .flight-window-note,.sx-page .flight-window-links{font-size:.985rem;line-height:1.63;margin-top:16px;overflow-wrap:anywhere}
.sx-notices{margin-top:20px;border-top:1px solid #32485f}
.sx-notices summary{color:var(--sx-blue);display:flex;justify-content:space-between;align-items:center;font-weight:600;padding:14px 0 0;min-height:46px}
.sx-notices summary:after,.sx-expand:before{content:"+";font:400 1.6rem/1 "Segoe UI",sans-serif}
.sx-notices[open] summary:after,[open] .sx-expand:before{content:"−"}
.sx-report{display:flex;align-items:center;gap:20px;margin-top:24px}
.sx-report img{width:26%;height:auto;aspect-ratio:1.2;object-fit:cover;border-radius:9px}
.sx-report b{display:block;font-size:1.12rem;line-height:1.32}
.sx-report span span{display:block;line-height:1.5;color:var(--sx-muted);margin-top:6px}
.sx-report:hover b{color:var(--sx-blue)}
.sx-page .sx-launches,.sx-page .sx-machine{padding-top:48px;margin-top:48px;border-top:1px solid var(--sx-rule)}
.sx-page .launch-grid.compact{display:block}
.sx-page .launch{gap:0;min-height:auto;padding:0;border:0;border-radius:0;background:none;border-top:1px solid var(--sx-rule)}
.sx-page .launch:last-child{border-bottom:1px solid var(--sx-rule)}
.sx-launch-details summary{display:grid;grid-template-columns:.4fr 1.38fr 1.3fr 1.15fr 40px;gap:24px;align-items:center;padding:24px 12px}
.sx-launch-details summary:hover,.sx-launch-details[open] summary{background:#10233685}
.sx-launch-details time{display:grid;text-align:center;text-transform:uppercase;letter-spacing:.12em;font-size:.82rem;color:var(--sx-blue);font-weight:650;line-height:1.3}
.sx-launch-details time b{font-size:1.7rem;letter-spacing:-.025em}
.sx-mission-title,.sx-local-time{display:grid;gap:3px;overflow-wrap:anywhere}
.sx-mission-title b{font-weight:650;font-size:1.22rem}
.sx-local-time b{font-size:1.1rem;font-weight:600}
.sx-mission-title span,.sx-local-time span{font-size:.94rem;color:var(--sx-muted)}
.sx-expand{width:38px;height:38px;border-radius:50%;border:1px solid #405469;color:var(--sx-blue);display:grid;place-items:center}
.sx-launch-details .countdown{padding:0;margin:0;gap:0;display:grid;grid-template-columns:repeat(4,1fr);text-align:center}
.sx-launch-details .timebox{background:none;border:0;padding:0}
.sx-launch-details .timebox strong{font:600 1.4rem/1.1 "Instrument Sans","Segoe UI",sans-serif;font-variant-numeric:tabular-nums;color:#e3eff8}
.sx-launch-details .timebox span{font-size:.8rem;text-transform:none;font-weight:450;letter-spacing:0;color:var(--sx-muted)}
.sx-page [data-elapsed] .countdown{display:block;font-size:.93rem;color:#ffc97c}
.sx-mission-body{display:grid;gap:10px;background:#0d1826;padding:clamp(18px,3vw,34px);overflow-wrap:anywhere}
.sx-mission-body .launch-meta{margin:10px 0}
.sx-mission-body .launch-meta b{font-size:.78rem}
.sx-mission-body .launch-meta span,.sx-page .sx-mission-body p{font-size:1rem}
.sx-mission-body .source-links{margin-top:10px;gap:10px}
.sx-mission-body .source-links :is(a,.ics-btn){padding:10px 14px;color:var(--sx-blue);border-radius:6px;text-transform:none;letter-spacing:0;font:600 .94rem/1.4 "Instrument Sans","Segoe UI",sans-serif}
.sx-mission-body .source-links :is(a,.ics-btn):hover{background:#18334a}
.sx-doors{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}
.sx-door-media{position:relative;overflow:hidden;border-radius:12px;isolation:isolate;aspect-ratio:1.9}
.sx-door-media img{width:100%;height:100%;object-fit:cover;position:absolute;inset:0;z-index:-1}
.sx-door-media h3{display:flex;align-items:end;position:absolute;inset:0;font-size:clamp(1.25rem,1.8vw,1.58rem);letter-spacing:-.02em;font-weight:650;background:linear-gradient(transparent 25%,#030a13e6);padding:22px}
.sx-links{margin-top:8px}
.sx-links a{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:13px 4px;border-bottom:1px solid var(--sx-rule);font-weight:550}
.sx-links a:hover,.sx-links .sx-icon{color:var(--sx-blue)}
.sx-links .sx-icon{width:16px}
.sx-page .sx-note{font-size:.875rem;margin:18px 0 0}
.sx-footer{margin-top:64px;background:#050910;border-top:1px solid var(--sx-rule)}
.sx-footer .sx-wrap{display:flex;gap:24px;padding:30px 0;align-items:center;flex-wrap:wrap;font-size:.95rem;color:var(--sx-muted)}
.sx-footer a:first-child{margin-right:auto;font-size:.84rem;text-transform:uppercase;letter-spacing:.12em;font-weight:700;color:white}

@media(min-width:1650px){
  .sx-slide img{width:calc(50% + 264px);object-position:50% 34%}
}
@media(min-width:2020px){
  .sx-slide img{width:1340px;right:calc(50% - 1020px);mask-image:linear-gradient(90deg,transparent,black 30% 74%,transparent)}
}
@media(max-width:1220px){
  .sx-page{--sx-gap:4vw}
  .sx-header .nav{gap:15px;font-size:.88rem}
  .sx-header .brand{font-size:.84rem;letter-spacing:.08em}
  .sx-header .brand svg{width:38px}
  .sx-next-cta{padding:10px;font-size:.9rem}
  .sx-kpi{gap:14px}
}
@media(max-width:1080px){
  .sx-page{--sx-header:64px}
  .sx-header .sx-wrap{flex-wrap:wrap;gap:0 12px}
  .sx-header .brand{margin-right:auto;min-height:var(--sx-header)}
  .sx-header .sx-menu:not([hidden]){display:grid;place-items:center;order:3;min-height:44px;width:44px;font-size:1.2rem}
  .sx-header .sx-menu[hidden]+nav{order:4;flex-basis:100%;flex-wrap:wrap;justify-content:start;padding:4px 0 12px;gap:2px 18px}
  .sx-header .sx-menu[aria-expanded="false"]:not([hidden])+nav{display:none}
  .sx-header .sx-menu[aria-expanded="true"]+nav{position:absolute;background:var(--sx-surface);border:1px solid #35495e;border-radius:12px;box-shadow:0 20px 70px #0009;top:calc(100% + 10px);right:0;width:min(100%,410px);padding:16px;display:grid;grid-template-columns:repeat(2,1fr);gap:0 12px;font-size:1rem}
  .sx-header .nav a{min-height:44px;padding:4px}
  .sx-header .nav .active:after,.sx-search summary:before{display:none}
  .sx-page .sx-hero-actions .button{padding-inline:14px;font-size:.92rem}
  .sx-next-cta{font-size:0;border:0;gap:0;padding:0}
  .sx-next-cta .sx-icon{width:20px;height:20px}
  .sx-next{gap:16px}
  .sx-where{font-size:.9rem;max-width:262px}
  .sx-kpi .sx-icon{width:29px;height:29px}
  .sx-focus{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr)}
  .sx-launch-details summary{gap:14px;padding-inline:0}
  .sx-doors{gap:14px}
  .sx-door-media h3{padding:16px}
}
@media(max-width:900px){
  .sx-hero-copy{width:49%}
  .sx-hero-copy .subtitle{font-size:1.1rem}
  .sx-slide img{width:71%;object-position:34% 50%}
  .sx-slide:after{background:linear-gradient(90deg,#060d17 10%,#060d17b3 42%,transparent 69%),linear-gradient(0deg,#070d16,transparent 35%)}
  .sx-hero-actions{gap:10px}
  .sx-page .sx-hero-actions .button{padding-inline:11px;font-size:.89rem;gap:7px}
  .sx-next{display:grid;grid-template-columns:1fr 1fr auto;gap:10px 24px}
  .sx-mission,.sx-where{grid-column:1}
  .sx-next-clock{grid-column:2;grid-row:1/3}
  .sx-next-cta{grid-column:3;grid-row:1/3}
  .sx-where{gap:4px}
  .sx-vehicle{font-size:.9rem}
  .sx-kpi{gap:10px}
  .sx-kpi .sx-icon{width:24px}
  .sx-kpi span span,.sx-chart>span:last-child,.sx-chart small{font-size:.825rem}
  .sx-focus{grid-template-columns:1fr}
  .sx-page .breaking-card img{height:clamp(195px,40vw,320px)}
  .sx-page .flight-window-digits{max-width:440px}
  .sx-report img{max-width:120px}
  .sx-launch-details summary{gap:12px;grid-template-columns:54px 1.3fr 1.25fr 1.2fr 38px}
  .sx-door-media{aspect-ratio:1.4}
  .sx-links a{font-size:.93rem}
}
@media(max-width:740px){
  .sx-page{--sx-gap:clamp(16px,5vw,32px);--sx-header:60px}
  .sx-search summary span{display:none}
  .sx-header .sx-wrap{gap:0}
  .sx-header .brand{gap:7px;font-size:.78rem}
  .sx-header .brand svg{width:34px}
  .sx-search-body{padding:16px}
  .sx-page .sx-hero-inner{min-height:0;padding:clamp(116px,32vw,182px) 0 104px}
  .sx-slide img{width:114%;height:clamp(230px,66vw,322px);left:16%;object-position:center 35%;mask-image:linear-gradient(90deg,transparent,#000 42%),linear-gradient(0deg,transparent,#000 16%);mask-composite:intersect}
  .sx-slide:nth-child(4) img{left:27%;width:77%;height:clamp(140px,43vw,245px);object-position:center 25%}
  .sx-slide:after{background:linear-gradient(90deg,#050c18bc,transparent 70%),linear-gradient(0deg,#070d16 35%,transparent 60%)}
  .sx-hero-copy{width:100%}
  .sx-hero-copy .eyebrow{font-size:.72rem;letter-spacing:.11em}
  .sx-hero-copy .eyebrow:before{width:24px}
  .sx-hero h1{font-size:clamp(3.6rem,14vw,5.5rem);margin-block:8px 18px}
  .sx-hero-copy .subtitle{font-size:1.05rem;max-width:435px;text-shadow:0 1px 5px #000}
  .sx-hero-actions{margin-top:22px}
  .sx-hero-actions .button{flex:auto;min-height:46px}
  .sx-gallery{bottom:42px}
  .sx-slide figcaption{bottom:43px;left:var(--sx-gap);right:auto;display:grid;gap:3px;font-size:.83rem;padding-right:104px}
  .sx-slide figcaption a{border:none;padding:0;font-size:.8rem}
  .sx-page .sx-dash{margin-top:-17px}
  .sx-focus .sx-status{grid-row:1}
  .sx-next{padding:21px;grid-template-columns:minmax(0,1fr) auto;gap:14px}
  .sx-next-clock{grid-column:1/-1;grid-row:3;padding:16px 0 0;border:0;border-top:1px solid #ffffff30}
  .sx-next-clock>span{min-width:0}
  .sx-next-cta{grid-column:2;grid-row:1}
  .sx-where{grid-column:1/-1;gap:7px;max-width:none}
  .sx-kpis{grid-template-columns:repeat(2,minmax(0,1fr));row-gap:24px;padding:26px 0}
  .sx-kpis>a:nth-child(3){border:0}
  .sx-kpi{justify-content:flex-start;padding-inline:5%}
  .sx-kpis>a:nth-child(2){justify-content:center}
  .sx-kpi b{font-size:1.9rem}
  .sx-chart-key{font-size:.77rem!important}
  .sx-chart small{display:none}
  .sx-bars{height:34px}
  .sx-focus{padding-top:32px;gap:42px}
  .sx-heading{gap:6px 12px;margin-bottom:16px}
  .sx-heading h2{font-size:1.55rem;gap:8px}
  .sx-heading a{font-size:.875rem;gap:6px}
  .sx-page .sx-launches,.sx-page .sx-machine{padding-top:28px;margin-top:30px}
  .sx-launch-details summary{grid-template-columns:48px minmax(0,1fr) 36px;gap:7px 12px;padding:18px 0}
  .sx-launch-details time{grid-row:1/3;align-self:start}
  .sx-local-time,.sx-mission-title,.sx-launch-details .countdown{grid-column:2}
  .sx-local-time b{font-size:1rem}
  .sx-expand{grid-column:3;grid-row:1}
  .sx-launch-details .countdown{grid-column:2/-1;margin-top:9px;max-width:275px;grid-template-columns:repeat(4,1fr);text-align:left}
  .sx-mission-body .launch-meta,.sx-doors{grid-template-columns:1fr}
  .sx-doors{gap:30px}
  .sx-door-media{aspect-ratio:2}
  .sx-door-media h3{font-size:1.42rem}
  .sx-links a{font-size:1rem}
  .sx-footer .sx-wrap{gap:16px}
  .sx-footer a:first-child{width:100%}
}
@media(max-width:372px){
  .sx-hero-actions .button .sx-icon{display:none}
}
@media(max-width:390px){
  .sx-header .brand{font-size:.72rem;letter-spacing:.055em}
  .sx-kpi .sx-icon{display:none}
  .sx-page .flight-window{padding:16px}
  .sx-slide figcaption{font-size:.78rem}
  .sx-search form .button{padding-inline:10px}
}
@media(prefers-reduced-motion:reduce){
  html:has(.sx-page){scroll-behavior:auto}
  .sx-page *{transition:none!important}
}
"""


def render_spacex_restyle_css():
    return SPACEX_RESTYLE_CSS


SPACEX_RESTYLE_VERSION = "20261213-orbita-2"

# Fotografie già accreditate nei dossier. Nessuna rotazione automatica.
SPACEX_PHOTOS = (
    ("assets_starship_f14_musk/f14m-flight14-ascesa.jpg", 1200, 647,
     "Starship · Flight 14", "Starship in volo tra le nuvole di vapore sopra Starbase, Texas",
     "https://x.com/SpaceX/status/2105352066424017118"),
    ("assets_ussf432_starshield/ussf432-decollo-tramonto.jpg", 2000, 1334,
     "Falcon 9 · USSF-432", "Il Falcon 9 decolla al tramonto dalla base di Vandenberg",
     "https://x.com/SpaceX/status/2118953789357281607"),
    ("assets_starship_flight15_orbita/f15-raptor-torre.jpg", 2000, 1333,
     "Super Heavy · Flight 15", "I Raptor di Booster 22 accesi accanto alla torre del Pad 2 di Starbase",
     "https://x.com/SpaceX/status/2121437515819159871"),
    ("assets_fondazione/falcon-heavy-2018/doppio-atterraggio.jpg", 1024, 683,
     "Falcon Heavy · Doppio rientro", "I due booster laterali di Falcon Heavy in discesa su LZ-1 e LZ-2",
     "https://commons.wikimedia.org/wiki/File:Falcon_Heavy_Side_Boosters_landing_on_LZ1_and_LZ2_-_2018_(25254688767).jpg"),
)

SPACEX_DOORS = [
    {
        "title": "Missioni e notizie",
        "image": "../documenti%20per%20sito/assets_starship_flight15_orbita/f15-liftoff.jpg",
        "alt": "Decollo di Starship Flight 15 dal Pad 2 di Starbase, 13 novembre 2026",
        "credit": "SpaceX",
        "links": [
            ("Agenda dei lanci", "lanci-imminenti.html"),
            ("Sviluppo di Starship", "starship.html"),
            ("Archivio delle notizie", "notizie.html"),
            ("Vedere un lancio da SLC-40", "guida-lancio-slc40.html"),
        ],
    },
    {
        "title": "Lanci e infrastrutture",
        "image": "../documenti%20per%20sito/assets_sda_t1tla/sda-t1tlc-lancio-slc4e.jpg",
        "alt": "Un Falcon 9 decolla da SLC-4E, Vandenberg",
        "credit": "U.S. Space Force",
        "links": [
            ("Storico dei lanci", "storico-lanci.html"),
            ("Registro delle missioni", "../archivio/spacex/index.html"),
            ("Pad di lancio", "pad-di-lancio.html"),
            ("Mappa dei siti SpaceX", "localita-spacex.html"),
        ],
    },
    {
        "title": "Storia e monografie",
        "image": "assets/lancio13/starship-flight13-pad.jpg",
        "alt": "Starship Flight 13 sulla rampa di Starbase al tramonto",
        "credit": "SpaceX, CC BY 2.0",
        "links": [
            ("La storia di SpaceX", "storia-spacex.html"),
            ("Programmi e monografie", "monografie-spacex.html"),
            ("Analisi originali e metodo", "../analisi/spacex/index.html"),
            ("Atlante tecnico", "../atlante/spacex/index.html"),
        ],
    },
]

# I pittogrammi sono decorativi: il testo del controllo ne descrive l'azione.
SX_PATHS = {
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15 15l6 6",
    "menu": "M3 5h18M3 12h18M3 19h18",
    "calendar": "M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM7 3v4m10-4v4M3 10h18M8 14h.2m3.8 0h.2m3.8 0h.2M8 17.5h.2m3.8 0h.2",
    "grid": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    "pin": "M19.5 10c0 5-7.5 12-7.5 12S4.5 15 4.5 10a7.5 7.5 0 1 1 15 0ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
    "clock": "M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM12 6v6l4 2.5",
    "back": "M14.5 5 7.5 12l7 7",
    "next": "M9.5 5l7 7-7 7",
    "rocket": "M7 13C9 7 14 2 22 2c0 8-5 13-11 15l-4-4ZM10 8l-5 .5-3 4 5 .5m9 1-.5 5-4 3-.5-5m6.8-9a1.8 1.8 0 1 1-3.6 0 1.8 1.8 0 1 1 3.6 0ZM5 16q-2 .5-3 6 5.5-1 6-3",
    "success": "M21.6 10a9.7 9.7 0 1 1-4.9-6.5M7.5 11.6l4 4L21 5",
    "landing": "M10 2h4v11h-4zM10 9l-4 8 4-4m4-4 4 8-4-4m-2 2v3M3 21h18",
    "book": "M12 6Q7 3 2 4v15q5-1 10 2 5-3 10-2V4q-5-1-10 2v15",
    "news": "M2 12h5l3-9 4 18 3-9h5",
    "orbit": "M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0ZM4 13c-8 9 2 6 10 1S25 3 18 6",
}


def sx_icon(key):
    return (f'<svg class="sx-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            f'<path d="{SX_PATHS[key]}"/></svg>')


def sx_header():
    links = nav_html("spacex", True).replace('class="active"', 'class="active" aria-current="page"')
    return f"""<a class="sx-skip" href="#reader-content">Vai al contenuto</a>
<header class="topbar sx-header" data-sx-navigation>
  <div class="sx-wrap">
    <a class="brand" href="../index.html">
      <svg viewBox="0 0 48 42" fill="none" aria-hidden="true">
        <circle cx="23" cy="21" r="15" stroke="currentColor" stroke-width="2.4"/>
        <path d="M8 22C-9 42 13 34 27 24S52 1 36 8" stroke="#07101c" stroke-width="6"/>
        <path d="M8 22C-9 42 13 34 27 24S52 1 36 8" stroke="var(--sx-blue)" stroke-width="2.6" stroke-linecap="round"/>
        <circle cx="35" cy="17.5" r="3.3" fill="var(--sx-blue)"/>
      </svg>
      <span>Rivoluzione <b>Spaziale</b></span>
    </a>
    <button class="sx-menu" type="button" aria-expanded="false" aria-controls="sx-nav" aria-label="Menu principale" hidden>{sx_icon('menu')}</button>
    <nav class="nav" id="sx-nav" aria-label="Navigazione principale">
{links}
    </nav>
    <details class="sx-search">
      <summary aria-label="Cerca in SpaceX">{sx_icon('search')}<span>Cerca</span></summary>
      <div class="sx-search-body">
        <form class="reader-quick" action="cerca-spacex.html" method="get" role="search" aria-label="Cerca in SpaceX">
          <label for="sx-q">Cerca fra missioni, capitoli e dossier</label>
          <input id="sx-q" type="search" name="q" placeholder="Raptor, CRS-7, SX-0714…" maxlength="180">
          <button type="submit" class="button">Cerca</button>
        </form>
        <a href="cerca-spacex.html">Ricerca con filtri</a>
      </div>
    </details>
  </div>
</header>"""


def sx_cover():
    slides = []
    for i, (file, width, height, caption, alt, source) in enumerate(SPACEX_PHOTOS):
        hidden = " hidden" if i else ""
        load = 'loading="lazy" decoding="async"' if i else 'fetchpriority="high"'
        slides.append(f"""<figure class="sx-slide"{hidden}>
      <img src="../documenti%20per%20sito/{escape(file)}" alt="{escape(alt)}" width="{width}" height="{height}" {load}>
      <figcaption>{escape(caption)} <a href="{escape(source)}">Foto: SpaceX</a></figcaption>
    </figure>""")
    return f"""<section class="sx-hero" aria-label="SpaceX in immagini">
  <div class="sx-hero-media" aria-live="polite" aria-atomic="true">{''.join(slides)}</div>
  <div class="sx-wrap sx-hero-inner">
    <div class="sx-hero-copy">
      <p class="eyebrow">Dal 2002 a oggi</p>
      <h1>SpaceX</h1>
      <p class="subtitle">Dal primo Falcon 1 a Starship, la storia e le missioni che hanno cambiato il modo di andare in orbita.</p>
      <nav class="sx-hero-actions" aria-label="Accessi rapidi SpaceX">
        <a class="button" href="#prossimi-lanci">{sx_icon('calendar')}Prossimi lanci</a>
        <a class="button secondary" href="#esplora-spacex">{sx_icon('grid')}Esplora la sezione</a>
      </nav>
    </div>
    <div class="sx-gallery" hidden>
      <button type="button" aria-label="Foto precedente" data-step="-1">{sx_icon('back')}</button>
      <button type="button" aria-label="Foto successiva" data-step="1">{sx_icon('next')}</button>
    </div>
  </div>
</section>"""


def sx_door(door):
    links = "".join(f'<a href="{escape(href)}">{escape(label)}{sx_icon("next")}</a>'
                    for label, href in door["links"])
    return f"""<article class="sx-door">
  <div class="sx-door-media"><img src="{door['image']}" alt="{escape(door['alt'])}" loading="lazy" width="640" height="400">
    <h3>{escape(door['title'])}</h3>
  </div>
  <nav class="sx-links" aria-label="{escape(door['title'])}">{links}</nav>
</article>"""


def sx_site(item):
    site = str(item.get("site") or "")
    pad = re.search(r'(?:Space Launch Complex|Launch Complex|SLC|LC)[ -]*(\d+[A-Z]?)\b', site, re.I)
    if pad:
        key = pad[1].upper()
        short = {"4E": "Vandenberg · SLC-4E", "40": "Cape Canaveral · SLC-40",
                 "39A": "Kennedy Space Center · LC-39A", "6": "Vandenberg · SLC-6"}
        if key in short:
            return short[key]
    return site or "Sito da confermare"


def sx_next_launch(item):
    iso = str(item["iso"])
    units = "".join(
        f'<span><b data-u="{key}">--</b><i>{label}</i></span>'
        for key, label in [("d", "giorni"), ("h", "ore"), ("m", "minuti"), ("s", "secondi")]
    )
    return f"""<a class="sx-next" href="#missione-{escape(launch_slug(item))}" data-iso="{escape(iso)}">
    <span class="sx-mission">
      <span class="sx-next-label">Prossimo lancio</span>
      <b class="sx-next-name">{escape(str(item.get('name') or 'Missione'))}</b>
      <span class="sx-vehicle">{escape(str(item.get('rocket') or ''))}</span>
    </span>
    <span class="sx-where">
      <time datetime="{escape(iso)}">{sx_icon("calendar")}<span>{escape(format_local_it(iso))}</span></time>
      <span>{sx_icon("pin")}<span class="sx-pad">{escape(sx_site(item))}</span></span>
    </span>
    <span class="sx-next-clock" role="timer" aria-label="Tempo al T-0 previsto" aria-live="off">{units}</span>
    <span class="sx-next-cta">Dettagli missione{sx_icon("next")}</span>
  </a>"""


def sx_statistics(falcon):
    metrics = falcon["metrics"]
    percentage = percent(metrics["tasso"])
    values = [
        ("rocket", metrics["lanci"], "Lanci principali", "storico-lanci.html"),
        ("success", percentage, "Tasso di successo", "../archivio/spacex/metodo.html"),
        ("landing", metrics["recuperiRiusciti"], "Recuperi di booster", "../archivio/spacex/index.html"),
    ]
    kpis = "".join(
        f'<a class="sx-kpi" href="{href}">{sx_icon(icon)}<span>'
        f'<b class="sx-count" data-value="{escape(str(value).rstrip("%"))}">{escape(str(value).replace(".", ","))}</b>'
        f'<span>{label}</span></span></a>' for icon, value, label, href in values
    )
    # Una barra per anno civile, anche per gli anni senza lanci (2011).
    annual = {int(row["anno"]): row["lanci"] for row in falcon["annual"] if row["anno"]}
    chart = ""
    if annual:
        first, last = min(annual), max(annual)
        peak = max(1, max(annual.values()))
        bars = "".join(
            f'<i style="--volume:{annual.get(year, 0) / peak * 100:.2f}%" data-year="{year}" data-count="{annual.get(year, 0)}"></i>'
            for year in range(first, last + 1)
        )
        chart = f"""<a class="sx-chart" data-until="{display_date(metrics['ultimo'])}" href="storico-lanci.html" aria-label="Storico dei lanci per anno, dal {first} al {last}. Dati al {display_date(metrics['ultimo'])}">
          <span class="sx-bars" aria-hidden="true">{bars}</span>
          <span class="sx-chart-key">Lanci per anno <small>{first}–{last}</small></span></a>"""
    return f"""<div class="sx-kpis">{kpis}{chart}</div>"""


def sx_starship(data):
    card = flight16_countdown(data, compact=True)
    brief = f'<div class="sx-flight-brief">{card}</div>' if card else ""
    if flight15_pending(data):
        brief = flight15_window_countdown(data)
    card17 = flight17_countdown(data, compact=True)
    if card17:
        brief += f'<div class="sx-flight-brief">{card17}</div>'
    if flight16_completed(data):
        report = """<a class="sx-report" href="starship.html#flight-16">
          <img alt="Starship di Flight 16 verso il pad di Starbase, prima del lancio. Foto: SpaceX" src="../documenti%20per%20sito/assets_starship_flight16_doppia_cattura/f16-pad2-stacking.jpg" loading="lazy" width="104" height="82">
          <span><b>Flight 16: il primo recupero completo</b>
          <span>Booster e Ship catturati dalla torre. 24 Starlink V3 in orbita.</span></span></a>"""
    elif flight15_completed(data):
        report = """<a class="sx-report" href="starship.html#flight-15">
          <img alt="Ship 42 accanto alla torre di Starbase. Foto: SpaceX" src="../documenti%20per%20sito/assets_starship_flight15_catch_ship/f15-ship-catch-torre.jpg" loading="lazy" width="104" height="82">
          <span><b>Flight 15: la prima cattura della Ship</b>
          <span>26 Starlink V3 in orbita. Il booster non è stato recuperato.</span></span></a>"""
    else:
        report = f'<a class="sx-report" href="starship.html#voli">{starship_completed_count(data)} voli integrati nel dossier di sviluppo</a>'
    return f"""<section class="sx-status" id="stato-starship" aria-labelledby="sx-starship-title">
  <div class="sx-heading"><h2 id="sx-starship-title">Starship</h2><a href="starship.html">Dossier dei voli</a></div>
  {brief}
  {report}
</section>"""


def sx_page_script():
    return r"""<script>
(() => {
  const menu = document.querySelector('.sx-menu');
  const search = document.querySelector('.sx-search');
  const nav = document.getElementById('sx-nav');
  menu.hidden = false;
  function showMenu(open) {
    menu.setAttribute('aria-expanded', String(open));
    if (open) search.open = false;
  }
  menu.addEventListener('click', () => showMenu(menu.getAttribute('aria-expanded') !== 'true'));
  search.addEventListener('toggle', () => {
    if (search.open) {
      showMenu(false);
      search.querySelector('input').focus();
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    if (search.open) {
      search.open = false;
      search.querySelector('summary').focus();
    } else if (menu.getAttribute('aria-expanded') === 'true') {
      showMenu(false);
      menu.focus();
    }
  });
  function closeOutside(event) {
    if (!search.contains(event.target)) search.open = false;
    if (!nav.contains(event.target) && !menu.contains(event.target)) showMenu(false);
  }
  document.addEventListener('click', closeOutside);
  document.addEventListener('focusin', closeOutside);

  const slides = [...document.querySelectorAll('.sx-slide')];
  const controls = document.querySelector('.sx-gallery');
  let photo = 0;
  controls.hidden = slides.length < 2;
  controls.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    slides[photo].hidden = true;
    photo = (photo + Number(button.dataset.step) + slides.length) % slides.length;
    slides[photo].hidden = false;
  });

  const chart = document.querySelector('.sx-chart');
  if (chart) {
    const bars = [...chart.querySelectorAll('i')];
    const key = chart.querySelector('.sx-chart-key');
    const original = [...key.childNodes];
    function showYear(bar) {
      const {year, count} = bar.dataset;
      const until = bar === bars.at(-1) ? ' al ' + chart.dataset.until.slice(0, 5) : '';
      key.textContent = year + ': ' + count + (count === '1' ? ' lancio' : ' lanci') + until;
    }
    const reset = () => key.replaceChildren(...original);
    chart.addEventListener('pointerover', ({target}) => {
      if (target.matches('[data-year]')) showYear(target);
    });
    chart.addEventListener('focus', () => showYear(bars.at(-1)));
    chart.addEventListener('blur', reset);
    chart.addEventListener('pointerleave', reset);
  }

  const launches = [...document.querySelectorAll('.sx-launches .launch[data-iso]')];
  const next = document.querySelector('.sx-next');
  const fallback = document.querySelector('.sx-next-empty');
  const cells = next && [...next.querySelectorAll('[data-u]')];
  function openMission() {
    const card = launches.find(item => '#' + item.id === location.hash);
    if (!card) return;
    card.querySelector('details').open = true;
    card.querySelector('summary').focus({preventScroll: true});
    card.scrollIntoView({block:'start'});
  }
  window.addEventListener('hashchange', openMission);
  next?.addEventListener('click', () => {
    if (location.hash === next.hash) openMission();
  });
  openMission();

  function tickNext() {
    const now = Date.now();
    const card = launches.find(item => Date.parse(item.dataset.iso) > now);
    for (const row of launches) {
      const elapsed = Date.parse(row.dataset.iso) <= now;
      if (elapsed && !row.hasAttribute('data-elapsed')) {
        row.dataset.elapsed = '';
        row.querySelector('.countdown').textContent = 'Orario previsto trascorso';
      }
    }
    if (!card) {
      next.hidden = true;
      if (fallback.hidden) {
        fallback.textContent = 'Orari previsti trascorsi. Consulta gli aggiornamenti in agenda.';
        fallback.hidden = false;
      }
      return;
    }
    next.hidden = false;
    fallback.hidden = true;
    if (next.dataset.iso !== card.dataset.iso) {
      next.dataset.iso = card.dataset.iso;
      next.href = '#' + card.id;
      next.querySelector('.sx-next-name').textContent = card.dataset.name;
      next.querySelector('.sx-vehicle').textContent = card.dataset.rocket;
      next.querySelector('.sx-pad').textContent = card.querySelector('.sx-local-time span').textContent;
      const time = next.querySelector('time');
      time.dateTime = card.dataset.iso;
      time.querySelector('span').textContent = card.querySelector('time').dataset.local;
    }
    const parts = countdown(card.dataset.iso);
    cells.forEach((cell, index) => {
      const text = pad(parts[index]);
      if (cell.textContent !== text) cell.textContent = text;
    });
  }
  if (next) {
    tickNext();
    setInterval(tickNext, 1000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) tickNext(); });
    window.addEventListener('pageshow', tickNext);
  }
})();
</script>"""


def render_spacex(data):
    # La sintesi usa le stesse missioni dell'agenda e non promuove i NET a T-0.
    launches = [item for item in data["upcoming"]
                if "net" not in launch_filter_tags(item) and parse_launch_iso(str(item.get("iso") or ""))][:3]
    preview = render_launch_cards(launches, compact=True, preview=True) if launches else ""
    next_launch = sx_next_launch(launches[0]) if launches else ""
    empty = ('<a class="sx-next-empty" href="lanci-imminenti.html" hidden></a>' if launches else
             '<a class="sx-next-empty" href="lanci-imminenti.html">Nessun T-0 puntuale disponibile. Consulta l’agenda dei lanci.</a>')
    news = render_company_breaking("spacex")
    doors = "\n".join(sx_door(door) for door in SPACEX_DOORS)
    credits = ' · '.join(f'{door["title"]}: {door["credit"]}' for door in SPACEX_DOORS)
    countdown_assets = COUNTDOWN_ASSETS if (flight15_pending(data) or flight16_pending(data) or flight17_pending(data)) else ""
    assets = f"""<meta name="theme-color" content="#070e18">
<meta name="description" content="Prossimi lanci di SpaceX in ora italiana, countdown, notizie, voli di Starship, statistiche e monografie.">
<link rel="preload" href="../css/instrument-sans-latin.woff2" as="font" type="font/woff2" crossorigin>
{countdown_assets}
<link rel="stylesheet" href="../css/spacex-restyle.css?v={SPACEX_RESTYLE_VERSION}">
<noscript><style>.sx-next-clock,.sx-page .countdown,.sx-page .flight-window-digits,.sx-page .ics-btn{{display:none!important}}</style></noscript>"""
    return f"""{head_html("SpaceX", f"../css/style.css?v={CSS_VERSION}", assets)}
<body class="sx-page" id="inizio">
{sx_header()}
<main class="spacex-page" id="reader-content" tabindex="-1">
{sx_cover()}
<section class="sx-dash sx-wrap" id="cruscotto-spacex" aria-label="Cruscotto rapido">
  {next_launch}
  {empty}
  {sx_statistics(data['falcon'])}
</section>
<div class="sx-focus sx-wrap">
  {news}
  {sx_starship(data)}
</div>
<section class="sx-launches sx-wrap" id="prossimi-lanci" aria-labelledby="sx-list-title">
  <div class="sx-heading"><h2 id="sx-list-title">Prossimi lanci</h2><a href="lanci-imminenti.html">{sx_icon('calendar')}Agenda completa</a></div>
  {preview or '<p>Gli orari dei prossimi lanci sono da confermare.</p>'}
  <p class="sx-note">Orari italiani. Apri una missione per la finestra in UTC, le fonti e il calendario.</p>
</section>
<section class="sx-machine sx-wrap" id="esplora-spacex" aria-labelledby="sx-explore-title">
  <div class="sx-heading"><h2 id="sx-explore-title">Esplora SpaceX</h2><a href="percorsi-spacex.html">{sx_icon('book')}Da dove cominciare</a></div>
  <div class="sx-doors">
{doors}
  </div>
  <p class="sx-note">Foto · {escape(credits)}</p>
</section>
</main>
<footer class="sx-footer">
  <div class="sx-wrap"><a href="../index.html">Rivoluzione Spaziale</a><a href="cerca-spacex.html">Cerca in SpaceX</a><a href="#inizio">Torna in alto</a></div>
</footer>
{countdown_script()}{sx_page_script()}
</body>
</html>
"""


def render_electron_dashboard(electron):
    metrics = electron["metrics"]
    latest = electron.get("latest") or {}
    max_launches = max((row["lanci"] for row in electron["annual"]), default=1)
    annual_rows = "\n".join(
        f'<div class="bar-row"><span>{row["anno"]}</span><div class="bar"><i style="width:{max(2, row["lanci"] / max_launches * 100)}%"></i></div><strong>{row["lanci"]}</strong></div>'
        for row in electron["annual"]
    )
    pad_rows = "\n".join(
        f'<tr><td>{escape(str(row["pad"]))}</td><td>{row["lanci"]}</td><td>{percent(row["quota"])}</td></tr>'
        for row in electron["pads"]
    )
    orbit_rows = "\n".join(
        f'<tr><td>{escape(str(row["orbita"]))}</td><td>{row["lanci"]}</td><td>{percent(row["quota"])}</td></tr>'
        for row in electron["orbits"][:8]
    )
    latest_block = (
        f"""<article class="next-launch history-latest">
  <div><p class="badge">Ultimo lancio registrato</p><h3>{escape(str(latest.get('missione') or 'Electron'))}</h3>
  <p>{display_date(latest.get('data'))} · volo Electron #{escape(str(latest.get('nr') or ''))}</p></div>
  <div><p><strong>Electron</strong></p><p>Esito: {escape(str(latest.get('stato') or 'n.d.'))}</p>
  <div class="launch-meta history-meta"><div><b>Pad</b><span>{escape(str(latest.get('pad') or 'n.d.'))}</span></div><div><b>Orbita</b><span>{escape(str(latest.get('orbita') or 'n.d.'))}</span></div><div><b>Ora UTC</b><span>{escape(str(latest.get('ora UTC') or 'n.d.'))}</span></div></div></div>
</article>"""
        if latest
        else ""
    )
    metric_block = "".join(
        [
            metric(metrics["lanci"], "lanci Electron"),
            metric(metrics["successi"], "successi"),
            metric(metrics["fallimenti"], "fallimenti"),
            metric(percent(metrics["tasso"]), "tasso successo"),
            metric(display_date(metrics["primo"]), "primo lancio"),
            metric(display_date(metrics["ultimo"]), "ultimo lancio"),
            metric(metrics["annoCorrente"], f"lanci nel {datetime.now().year}"),
            metric(metrics["pad"], "pad utilizzati"),
        ]
    )
    return f"""
{latest_block}
<div style="margin-top:18px"><div class="metrics">{metric_block}</div></div>
<div class="dash-grid" style="margin-top:18px">
  <div class="panel"><h3>Lanci per anno</h3><div class="bars">{annual_rows}</div></div>
  <div class="panel"><h3>Orbite principali</h3><table><thead><tr><th>Orbita</th><th>Lanci</th><th>Quota</th></tr></thead><tbody>{orbit_rows}</tbody></table></div>
</div>
<div class="panel" style="margin-top:18px"><h3>Pad di lancio</h3><table><thead><tr><th>Pad</th><th>Lanci</th><th>Quota</th></tr></thead><tbody>{pad_rows}</tbody></table></div>
"""


ELECTRON_THEME = '<link rel="stylesheet" href="../css/electron-lab.css?v=20261121">'


def render_electron_lab(data):
    electron = data["electron"]
    metrics = electron["metrics"]
    latest = electron.get("latest") or {}
    latest_note = ""
    if latest:
        when = display_date(latest.get("data"))
        if latest.get("ora UTC"):
            when += f" · {latest['ora UTC']} UTC"
            try:
                instant = datetime.fromisoformat(f"{str(latest['data'])[:10]}T{latest['ora UTC']}:00+00:00")
                when += f" ({instant.astimezone(ROME_TZ):%H:%M} italiane)"
            except (ValueError, TypeError):
                pass
        latest_note = (f'<p class="muted">Ultimo lancio: <strong>{escape(str(latest.get("missione") or "Electron"))}</strong>'
                       f' · volo #{escape(str(latest.get("nr") or ""))}.<br>{escape(when)} · '
                       f'esito: {escape(str(latest.get("stato") or "da confermare"))}. '
                       '<a href="statistiche-electron.html">Dettagli della missione</a>.</p>')
    preview = data["electronUpcoming"][:3]
    preview_block = (
        render_launch_cards(preview, compact=True)
        if preview
        else '<div class="panel"><p class="muted">Nessun lancio Electron futuro disponibile al momento.</p></div>'
    )
    top_metrics = "".join(
        [
            metric(metrics["lanci"], "lanci Electron"),
            metric(metrics["successi"], "successi"),
            metric(percent(metrics["tasso"]), "success rate storico"),
            metric(metrics["annoCorrente"], f"lanci nel {datetime.now().year}"),
        ]
    )
    body = f"""
{page_hero("Electron Lab", "Sezione attiva", "Il laboratorio dedicato a Electron, il lanciatore leggero di Rocket Lab: prossime missioni e statistiche dell'intero programma.")}
<section>
  <div class="inner split">
    <article class="panel">
      <h2>Programma Electron</h2>
      <p>Una sezione operativa per seguire la cadenza di Rocket Lab: agenda dei voli futuri, storico completo, successi, fallimenti, pad e profili orbitali.</p>
      {latest_note}
      <div class="actions spacex-actions">
        <a class="button" href="lanci-imminenti-electron.html">Prossimi lanci</a>
        <a class="button secondary" href="statistiche-electron.html">Statistiche</a>
      </div>
    </article>
    <aside class="panel"><h3>Cruscotto rapido</h3><div class="metrics">{top_metrics}</div></aside>
  </div>
</section>
<section>
  <div class="inner">
    <div class="section-head"><h2>Prossimi lanci</h2><p>Le prossime missioni Electron, con gli orari di decollo annunciati e le finestre indicative.</p></div>
    {preview_block}
    <div class="actions"><a class="button" href="lanci-imminenti-electron.html">Apri agenda Electron</a><a class="button secondary" href="statistiche-electron.html">Apri statistiche</a></div>
  </div>
</section>
"""
    return shell("Electron Lab", "electron-lab", True, body, countdown_script(), extra_head=ELECTRON_THEME)


def render_electron_launches_page(data):
    launches = data["electronUpcoming"]
    exact = [item for item in launches if "net" not in (item.get("cat") or [])]
    net = [item for item in launches if "net" in (item.get("cat") or [])]
    body = f"""
{page_hero("Prossimi lanci Electron", "Agenda Electron Lab", "Le prossime missioni Electron, con gli orari e le finestre riportati dalle fonti indicate in ogni scheda.")}
<section>
  <div class="inner">
    <div class="agenda-strip">
      <div class="agenda-note"><b>{len(exact)}</b><span>missioni con T-0 puntuale</span></div>
      <div class="agenda-note"><b>{len(net)}</b><span>finestre NET o non stabili</span></div>
      <div class="agenda-note"><b>{len(launches)}</b><span>missioni Electron in agenda</span></div>
    </div>
  </div>
</section>
{f'<section><div class="inner"><div class="section-head"><h2>T-0 annunciati</h2><p>Missioni con data e orario puntuali indicati dalla fonte.</p></div>{render_launch_cards(exact)}</div></section>' if exact else ''}
{f'<section><div class="inner"><div class="section-head"><h2>Finestre NET</h2><p>Missioni ancora soggette a variazioni di data o orario.</p></div>{render_launch_cards(net, compact=True)}</div></section>' if net else ''}
"""
    return shell("Prossimi lanci Electron", "electron-lab", True, body, countdown_script(), extra_head=ELECTRON_THEME)


def render_electron_statistics_page(data):
    body = f"""
{page_hero("Statistiche Electron", "Dashboard Electron Lab", "Riepilogo completo del programma Electron: cadenza annuale, successi, fallimenti, pad e orbite.")}
<section><div class="inner">{render_electron_dashboard(data['electron'])}</div></section>
"""
    return shell("Statistiche Electron", "electron-lab", True, body, extra_head=ELECTRON_THEME)


def render_rocket_lab_redirect():
    return """<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="0; url=electron-lab.html"><link rel="canonical" href="electron-lab.html"><title>Electron Lab | Rivoluzione Spaziale</title></head><body><p>La sezione Rocket Lab è ora <a href="electron-lab.html">Electron Lab</a>.</p></body></html>"""


def render_spacex_history_page(data):
    body = f"""
{page_hero("Storia SpaceX", "Sottosezione SpaceX", "Percorso storico completo in sedici capitoli: dalla fondazione al Falcon 9 Block 5. Dopo, monografie approfondite e in divenire sui singoli programmi.")}
<section>
  <div class="inner">
    <div class="section-head">
      <h2>Parti disponibili</h2>
      <p>La storia generale si conclude con Block 5 e l'inizio del predominio industriale. Il racconto proseguirà per monografie aggiornabili, a partire da Crew Dragon e Boca Chica/Starship, ciascuna con la propria storia.</p>
      <div class="actions"><a class="button" href="../monografie/crew-dragon/index.html">Crew Dragon: il libro in dodici capitoli</a><a class="button secondary" href="monografie-spacex.html">Programmi e monografie</a></div>
    </div>
    <div class="story-list">
      <a class="story-card" href="../documenti%20per%20sito/fondazione_spacex_fino_primo_falcon1.html">
        <img src="../documenti%20per%20sito/assets_fondazione/falcon1_flight4_launch.jpg" alt="Falcon 1 durante un lancio da Omelek Island" loading="lazy">
        <div>
          <small>Prima parte</small>
          <h3>Dalla fondazione fino al primo lancio</h3>
          <p>Dall'idea Mars Oasis alla nascita di SpaceX, dal nucleo tecnico iniziale al Falcon 1 e al primo volo da Omelek Island del 24 marzo 2006.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon1_dal_primo_fallimento_al_quarto_lancio.html">
        <img src="../documenti%20per%20sito/assets_fondazione/falcon1_flight4_launch.jpg" alt="Falcon 1 in volo durante il quarto lancio" loading="lazy">
        <div>
          <small>Seconda parte</small>
          <h3>Dal primo fallimento al quarto lancio</h3>
          <p>Dal Flight 1 perso su Omelek al successo orbitale del 28 settembre 2008: corrosione, slosh, spinta residua, crisi finanziaria e metodo di correzione SpaceX.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon1_successo_orbitale_contratto_crs.html">
        <img src="../documenti%20per%20sito/assets_fondazione/falcon1-flight4/falcon1-flight4-lift-off.jpg" alt="Falcon 1 Flight 4 al decollo da Omelek Island" loading="lazy">
        <div>
          <small>Terza parte</small>
          <h3>Dal primo successo orbitale al contratto CRS</h3>
          <p>Il quarto Falcon 1 diede a SpaceX l'orbita; il contratto NASA del dicembre 2008 diede all'azienda una traiettoria industriale. RazakSAT chiuse la storia del piccolo lanciatore.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon9_salto_scala_cots1.html">
        <img src="../documenti%20per%20sito/assets_fondazione/falcon9-2010/dragon-cots1-recovery.jpg" alt="Dragon C101 recuperata dopo COTS-1" loading="lazy">
        <div>
          <small>Quarta parte</small>
          <h3>Dal salto di scala al primo Falcon 9 e a COTS-1</h3>
          <p>Dopo RazakSAT SpaceX concentra tutto su Falcon 9 e Dragon: collaudi a McGregor e SLC-40, debutto orbitale del 4 giugno 2010 e rientro di Dragon l'8 dicembre, con la lettura coeva dei forum NASASpaceflight.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/dragon_c2plus_attracco_iss.html">
        <img src="../documenti%20per%20sito/assets_fondazione/cots2-2012/dragon-grappled.jpg" alt="Canadarm2 afferra Dragon C2+ durante la cattura del 25 maggio 2012" loading="lazy">
        <div>
          <small>Quinta parte</small>
          <h3>Dalla Dragon in mare all'attracco alla ISS</h3>
          <p>Dopo COTS-1 NASA unisce le demo 2 e 3 in C2+: abort di rampa, lancio notturno del 22 maggio 2012, grapple Canadarm2 e berthing su Harmony il 25 maggio, poi splashdown e certificazione CRS.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/prime_missioni_crs1_crs2.html">
        <img src="../documenti%20per%20sito/assets_fondazione/crs-2012-2013/crs2-dragon-iss.jpg" alt="Dragon CRS-2 presso la ISS il 3 marzo 2013, fotografia NASA" loading="lazy">
        <div>
          <small>Sesta parte</small>
          <h3>Dalla dimostrazione al servizio: le prime missioni CRS</h3>
          <p>CRS-1 e CRS-2, ottobre 2012–marzo 2013: il guasto al motore del Falcon 9, la perdita del prototipo Orbcomm, il recupero della propulsione di Dragon e il ritorno del carico scientifico.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon9_v11_mercato_riuso_2013.html">
        <img src="../documenti%20per%20sito/assets_fondazione/falcon9-2013/cassiope-lancio.jpg" alt="Falcon 9 v1.1 al decollo con CASSIOPE da Vandenberg il 29 settembre 2013, fotografia U.S. Air Force" loading="lazy">
        <div>
          <small>Settima parte</small>
          <h3>Il nuovo Falcon 9, il mercato commerciale e i primi tentativi di ritorno</h3>
          <p>Il 2013 tra Merlin 1D e Octaweb, Grasshopper, CASSIOPE e SES-8: una nuova configurazione, il trasferimento geostazionario e un programma di recupero ancora sperimentale.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon9_rientro_servizio_2014.html">
        <img src="../documenti%20per%20sito/assets_fondazione/falcon9-2014/crs3-pad-gambe.jpg" alt="Falcon 9 con Dragon CRS-3 e le gambe ripiegate sulla rampa il 17 aprile 2014, fotografia SpaceX CC0" loading="lazy">
        <div>
          <small>Ottava parte</small>
          <h3>2014: imparare a rientrare, diventare un servizio</h3>
          <p>CRS-3 e le gambe del Falcon 9, il dimostratore F9R, sei lanci tra ISS e clienti satellitari, la rampa 39A e la selezione Commercial Crew. Il recupero resta un programma sperimentale.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/crs7_crisi_indagine_ripresa_2015.html">
        <img src="../documenti%20per%20sito/assets_fondazione/crs7-2015/crs7-decollo.jpg" alt="Il decollo di CRS-7 il 28 giugno 2015, fotografia NASA/Charles Babir" loading="lazy">
        <div>
          <small>Nona parte</small>
          <h3>CRS-7: la perdita, l'indagine e la difficile ripresa</h3>
          <p>Il fallimento del giugno 2015, il carico perduto, le dichiarazioni SpaceX e NASA, le cause e le modifiche, le critiche della stampa e i costi. Un capitolo dedicato, fino alla preparazione del ritorno al volo.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/primo_atterraggio_falcon9_2015.html">
        <img src="../documenti%20per%20sito/assets_fondazione/primo-atterraggio-2015/orbcomm-atterraggio.jpg" alt="Il primo stadio di ORBCOMM-2 scende sulla piazzola terrestre LZ-1, fotografia SpaceX" loading="lazy">
        <div>
          <small>Decima parte</small>
          <h3>Il Falcon è atterrato</h3>
          <p>ORBCOMM-2, 21 dicembre 2015: il ritorno al volo dopo CRS-7, undici satelliti consegnati e il primo atterraggio a terra. La gioia della squadra, il significato del recupero e ciò che resta da dimostrare.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon9_ripresa_recuperi_2016.html">
        <img src="../documenti%20per%20sito/assets_fondazione/ripresa-2016/crs8-piattaforma.jpg" alt="Il primo stadio di CRS-8 scende sulla piattaforma oceanica, fotografia SpaceX" loading="lazy">
        <div>
          <small>Undicesima parte</small>
          <h3>Dragon riparte, il Falcon impara ad atterrare in mare</h3>
          <p>Gennaio–agosto 2016: otto missioni riuscite, il ritorno di Dragon, il primo recupero oceanico e i successi successivi. I tentativi falliti restano prove sperimentali, distinte dall'esito del lancio.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/amos6_disastro_indagine_ripartenza_2016.html">
        <img src="../documenti%20per%20sito/assets_fondazione/amos6-2016/amos6-fumo-soccorsi.jpg" alt="Il fumo sopra SLC-40 dopo la distruzione di AMOS-6, fotografia dei soccorsi" loading="lazy">
        <div>
          <small>Dodicesima parte</small>
          <h3>AMOS-6: il disastro sulla rampa</h3>
          <p>Settembre 2016–febbraio 2017: la perdita del satellite e del Falcon, l'indagine sui COPV, le critiche e le modifiche. Il ritorno con Iridium e la ripartenza dalla rampa 39A.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/marte_iac_2016_sogno_its.html">
        <img src="../documenti%20per%20sito/assets_fondazione/iac-marte-2016/its-progetto.jpg" alt="Rendering ufficiale SpaceX del progetto ITS presentato allo IAC del 2016" loading="lazy">
        <div>
          <small>Tredicesima parte</small>
          <h3>Marte, una ragione per andare avanti</h3>
          <p>Guadalajara, 27 settembre 2016: nel mese di AMOS-6, SpaceX presenta il sogno marziano. L'aspirazione, il progetto preliminare ITS e una strada destinata a cambiare.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon9_2017_riutilizzo_accelerazione.html">
        <img src="../documenti%20per%20sito/assets_fondazione/riuso-2017/ses10-lancio.jpg" alt="Il lancio di SES-10 con un primo stadio Falcon 9 già volato, 30 marzo 2017" loading="lazy">
        <div>
          <small>Quattordicesima parte</small>
          <h3>2017: SpaceX decolla davvero</h3>
          <p>Non soltanto la ripresa dopo AMOS-6: SES-10, il riutilizzo dei primi stadi e di Dragon, diciotto lanci e un ritmo nuovo. Il secondo volo comincia a diventare un servizio.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon_heavy_2018_debutto_potenza.html">
        <img src="../documenti%20per%20sito/assets_fondazione/falcon-heavy-2018/lancio.jpg" alt="Falcon Heavy decolla dalla rampa 39A il 6 febbraio 2018" loading="lazy">
        <div>
          <small>Quindicesima parte</small>
          <h3>Falcon Heavy: SpaceX diventa una potenza</h3>
          <p>Il lanciatore operativo più potente al debutto del 2018, il doppio atterraggio e Starman. SpaceX aggiunge al riuso il trasporto pesante e cambia peso nel settore.</p>
          <span class="button secondary">Apri approfondimento</span>
        </div>
      </a>
      <a class="story-card" href="../documenti%20per%20sito/falcon9_block5_2018_inizio_dominio.html">
        <img src="../documenti%20per%20sito/assets_fondazione/block5-2018/decollo.jpg" alt="Debutto del Falcon 9 Block 5 con Bangabandhu-1, 11 maggio 2018" loading="lazy">
        <div>
          <small>Sedicesima e ultima parte</small>
          <h3>Falcon 9 Block 5: l'inizio del dominio di SpaceX</h3>
          <p>Dal primo stadio recuperato alla flotta riutilizzabile. Il capitolo conclusivo della storia generale apre alle monografie in divenire su Crew Dragon e Boca Chica/Starship.</p>
          <span class="button secondary">Apri il capitolo conclusivo</span>
        </div>
      </a>
    </div>
  </div>
</section>
"""
    return shell("Storia SpaceX", "spacex", True, body)


def agenda_toolbar_html():
    def group(label, group_id, options):
        buttons = []
        for value, text in options:
            active = " active" if value == "all" else ""
            buttons.append(
                f'<button type="button" class="agenda-filter{active}" data-group="{group_id}" data-filter="{value}">{escape(text)}</button>'
            )
        return (
            f'<div class="agenda-filter-group" role="group" aria-label="{escape(label)}">'
            f'<span class="agenda-filter-label">{escape(label)}</span>'
            f'{"".join(buttons)}</div>'
        )

    groups = "".join(
        [
            group(
                "Orario",
                "timing",
                [("all", "Tutti"), ("exact", "T-0"), ("net", "NET")],
            ),
            group(
                "Payload",
                "payload",
                [("all", "Tutti"), ("starlink", "Starlink"), ("non-starlink", "Altri")],
            ),
            group(
                "Razzo",
                "rocket",
                [
                    ("all", "Tutti"),
                    ("falcon9", "Falcon 9"),
                    ("heavy", "Heavy"),
                    ("starship", "Starship"),
                ],
            ),
            group(
                "Sito",
                "site",
                [
                    ("all", "Tutti"),
                    ("florida", "Florida"),
                    ("vandenberg", "Vandenberg"),
                    ("altro-sito", "Altri siti"),
                ],
            ),
        ]
    )
    return f"""
    <div class="agenda-toolbar" id="agenda-toolbar">
      <div class="agenda-toolbar-head">
        <div>
          <p class="badge">Strumenti agenda</p>
          <p class="agenda-toolbar-copy">Filtra le missioni e scarica i T-0 in calendario (.ics). Gli orari mostrano UTC e ora Italia (CET/CEST).</p>
        </div>
        <div class="agenda-toolbar-actions">
          <span class="agenda-filter-count" id="agenda-filter-count">—</span>
          <button type="button" class="button secondary" id="agenda-reset-filters">Azzera filtri</button>
          <button type="button" class="button" id="agenda-export-ics">Calendario .ics</button>
        </div>
      </div>
      <div class="agenda-filter-rows">{groups}</div>
      <p class="agenda-empty muted" id="agenda-empty" hidden>Nessuna missione corrisponde ai filtri selezionati.</p>
    </div>"""


def render_launches_page(data):
    launches = data["upcoming"]
    exact = [item for item in launches if "net" not in launch_filter_tags(item)]
    net = [item for item in launches if "net" in launch_filter_tags(item)]
    next_item = exact[0] if exact else (launches[0] if launches else None)
    if next_item:
        next_local = format_local_it(
            next_item.get("iso"),
            exact="net" not in launch_filter_tags(next_item),
        )
        next_local_html = (
            f'<p class="next-launch-local">{escape(next_local)} · ora Italia</p>'
            if next_local
            else ""
        )
        next_block = f"""
    <article class="next-launch">
      <div>
        <p class="badge">Prossimo in agenda</p>
        <h3>{escape(str(next_item.get('name') or 'Missione'))}</h3>
        <p>{escape(str(next_item.get('dateLabel') or 'Data da confermare'))}</p>
        {next_local_html}
      </div>
      <div>
        <p><strong>{escape(str(next_item.get('rocket') or ''))}</strong></p>
        <p>{escape(str(next_item.get('site') or ''))}</p>
        <p>{escape(str(next_item.get('payload') or ''))}</p>
      </div>
    </article>"""
        next_label = str(next_item.get("dateLabel") or "Da confermare")
        if next_local:
            next_label = f"{next_label} · {next_local}"
    else:
        next_block = ""
        next_label = "Da confermare"
    exact_section = (
        f"""
<section class="agenda-results" data-agenda-section="exact">
  <div class="inner">
    <div class="section-head">
      <h2>T-0 confermati</h2>
      <p>Missioni con orario puntuale gia indicato dalle fonti operative. Sono le card da ricontrollare piu spesso, perche finestre e meteo possono cambiare in poche ore. Su ogni card: ora Italia e bottone Calendario.</p>
    </div>
    {render_launch_cards(exact)}
  </div>
</section>"""
        if exact
        else ""
    )
    net_section = (
        f"""
<section class="agenda-results" data-agenda-section="net">
  <div class="inner">
    <div class="section-head">
      <h2>Finestre NET</h2>
      <p>Voli senza T-0 stabile: restano utili per orientarsi, ma non vanno letti come appuntamenti puntuali. Non esportabili in calendario finche non c'e un orario fermo.</p>
    </div>
    {render_launch_cards(net, compact=True)}
  </div>
</section>"""
        if net
        else ""
    )
    body = f"""
{page_hero("Lanci imminenti", "Agenda SpaceX", "Agenda operativa: T-0 e NET, ora Italia accanto all'UTC, filtri rapidi e export calendario .ics.")}
<section>
  <div class="inner">
    <div class="section-head">
      <h2>Quadro rapido</h2>
      <p>Dati aggiornati: {escape(str(data.get('generatedAt') or ''))}. Fonte: The Space Devs / Launch Library 2.</p>
    </div>
    <div class="agenda-strip">
      <div class="agenda-note"><b>{len(exact)}</b><span>lanci con T-0 puntuale ancora in agenda</span></div>
      <div class="agenda-note"><b>{len(net)}</b><span>finestre NET o missioni senza data stabile</span></div>
      <div class="agenda-note"><b>{escape(next_label)}</b><span>prossimo appuntamento (UTC + Italia se T-0)</span></div>
    </div>
    {next_block}
    {flight16_countdown(data)}
    {flight17_countdown(data)}
    {agenda_toolbar_html()}
  </div>
</section>
{exact_section}
{net_section}
"""
    version = escape(str(data.get("launchesVersion") or "non-disponibile"))
    return shell(
        "Lanci imminenti",
        "lanci-imminenti",
        True,
        body,
        agenda_script(),
        f'<meta name="space-data-version" content="{version}">'
        + (COUNTDOWN_ASSETS if (flight16_pending(data) or flight17_pending(data)) else ""),
    )


def render_history_page(data):
    # Il nuovo archivio è la fonte del riepilogo: non sostituirlo con la
    # vecchia dashboard. main() lo aggiorna poi mediante la pipeline dedicata.
    current = SECTIONS_DIR / "storico-lanci.html"
    if (ROOT / "archivio/spacex/dati.json").exists() and current.exists():
        return current.read_text(encoding="utf-8")
    body = f"""
{page_hero("Storico lanci", "Dashboard SpaceX", "Riepilogo dei lanci operativi SpaceX: cadenza, successi, pad, lanciatori e recupero booster.")}
<section>
  <div class="inner">{render_falcon_dashboard(data['falcon'])}</div>
</section>
"""
    return shell("Storico lanci", "storico-lanci", True, body)


def render_starship_page(data):
    return render_starship_development_page(data)


def render_starship_development_page(data):
    starship = data["starship"]
    flight14_done = any(item.get('volo_programma') == 14 for item in data['starshipOperational'])
    flight14_note = ("Flight 14 (B21 + S41, Pad 2) è stato lanciato il 28 settembre 2026 ed è il primo volo orbitale operativo di Starship: 26 Starlink V3 rilasciati in orbita, Booster 21 ammarato nel Golfo del Messico, Ship 41 rientrata dopo 2 orbite e ammarata al largo delle Hawaii. Il dettaglio è nella sezione Flight 14 e nella tabella dei voli con payload orbitale in fondo alla pagina."
                     if flight14_done else "Flight 14 (S41+B21) ha chiuso gli static fire a terra; il volo e previsto NET 28 settembre.")
    operational_rows = "\n".join(
        f"<tr><td>{escape(display_date(item.get('data')))}</td><td>{('Flight ' + escape(str(item.get('volo_programma'))) + ' · ') if item.get('volo_programma') else ''}{escape(str(item.get('cliente') or 'n.d.'))}</td>"
        f"<td>{escape(str(item.get('dove') or 'n.d.'))}</td><td>{escape(str(item.get('booster') or 'n.d.'))}</td>"
        f"<td>{escape(str(item.get('ship') or 'n.d.'))}</td><td>{escape(str(item.get('orbita') or 'n.d.'))}</td>"
        f"<td>{escape(str(item.get('esito_orbita') or 'da confermare'))}</td>"
        f"<td>{escape(str(item.get('esito_payload') or 'da confermare'))}"
        f"{(' (' + escape(str(item.get('numero_payload'))) + ')') if item.get('numero_payload') is not None else ''}</td>"
        f"<td>{escape(str(item.get('stato') or 'n.d.'))}</td></tr>"
        for item in data['starshipOperational']
    )
    def _recovery_line(rec):
        parts = [f"<strong>{escape(str(rec.get('ruolo') or 'Veicolo'))} {escape(str(rec.get('veicolo') or ''))}</strong>: "
                 f"{escape(str(rec.get('modalita_effettiva') or 'n.d.'))}"
                 f"{(' · ' + escape(str(rec.get('sito_effettivo')))) if rec.get('sito_effettivo') else ''}, "
                 f"esito del rientro {escape(str(rec.get('esito_rientro') or 'da confermare'))}, "
                 f"recupero fisico: {escape(str(rec.get('recupero_fisico') or 'n.d.'))}."]
        if rec.get('note'):
            parts.append(escape(str(rec.get('note'))))
        return '<li>' + ' '.join(parts) + '</li>'
    operational_notes = "\n".join(
        f"""<div class="panel" style="margin-top:14px"><h3>{('Flight ' + escape(str(item.get('volo_programma'))) + ' · ') if item.get('volo_programma') else ''}{escape(str(item.get('cliente') or 'Volo Starship'))} · {escape(display_date(item.get('data')))}</h3>
<p>{escape(str(item.get('note_missione') or ''))}</p>
<ul>{''.join(_recovery_line(rec) for rec in item.get('recuperi', []))}</ul>
<p class="muted">Veicolo: {escape(str(item.get('lanciatore') or 'n.d.'))}{(' (' + escape(str(item.get('versione_veicolo'))) + ')') if item.get('versione_veicolo') else ''} · dati dal registro lanci_spacex.xlsx ({escape(str(item.get('id_lancio') or ''))}).</p></div>"""
        for item in data['starshipOperational'] if item.get('note_missione') or item.get('recuperi')
    )
    flight14_section = """<section id="flight-14">
  <div class="inner">
    <div class="section-head"><h2>Flight 14 al 4 ottobre 2026</h2><p>Volo del 28 settembre 2026: primo volo orbitale operativo di Starship, 26 Starlink V3 rilasciati in orbita. <a href="lancio14.html" style="color:#dff4ff;text-decoration:underline;text-underline-offset:3px;font-weight:800">Piano pre-volo archiviato →</a></p></div>
    <article class="panel">
      <h3>Terzo volo V3: payload consegnato in orbita, rientro abbreviato della Ship</h3>
      <p>Flight 14 ha impiegato <strong>Booster 21</strong> e <strong>Ship 41</strong> (Starship-Super Heavy V3, Block 3) da Starbase Pad 2. Il lancio è del <strong>28 settembre 2026</strong> (12:48:59 UTC secondo Launch Library 2; il registro lanci riporta la data). Missione <strong>Starlink Group 31-01</strong>: la Ship ha rilasciato <strong>26 Starlink V3</strong> in orbita. Un motore del booster si è spento in ascesa e un motore della Ship durante il volo; entrambi gli spegnimenti sono stati compensati. Esito: <strong>successo</strong>, cioè payload messo regolarmente in orbita. Booster 21 è ammarato correttamente nel Golfo del Messico, senza catch né recupero fisico. Ship 41 è rientrata in via prudenziale dopo 2 orbite ed è ammarata al largo delle Hawaii, senza recupero fisico.</p>
      <div class="starship-status-grid">
        <div class="starship-status"><b>28 settembre · lancio</b><span>Decollo da Pad 2; B21 + S41 nella configurazione V3.</span></div>
        <div class="starship-status"><b>26 Starlink V3</b><span>Rilasciati in orbita: primo carico operativo consegnato da Starship.</span></div>
        <div class="starship-status"><b>Booster 21</b><span>Un motore spento in ascesa, compensato; ammaraggio corretto nel Golfo del Messico.</span></div>
        <div class="starship-status"><b>Ship 41</b><span>Un motore spento durante il volo, compensato; rientro dopo 2 orbite e ammaraggio alle Hawaii.</span></div>
        <div class="starship-status pending"><b>Profilo annunciato</b><span>Il piano del 15 settembre prevedeva circa sei orbite e un ammaraggio a ovest del Cile; la Ship ha seguito un profilo più breve.</span></div>
      </div>
    </article>
    <div class="cols" style="margin-top:18px">
      <article class="panel"><h3>Cosa ha chiuso Flight 14</h3><p>Rispetto a Flight 13, la Ship non si è limitata a una traiettoria suborbitale: ha consegnato i satelliti in orbita e ha completato deorbit e ammaraggio. Il booster è ammarato nel Golfo come previsto dal piano, senza cattura alla torre.</p></article>
      <article class="panel"><h3>Cosa restava aperto al 4 ottobre</h3><p>Al taglio di ottobre restavano gli spegnimenti dei motori, la permanenza orbitale prolungata e il recupero fisico di booster e Ship. Flight 15, il 13-14 novembre, ha chiuso la costa lunga e la prima cattura della Ship. Flight 16, il 21-22 dicembre, ha aggiunto il catch del Super Heavy V3. Il rifornimento orbitale resta aperto.</p></article>
    </div>
  </div>
</section>
"""
    if not flight14_done:
        flight14_section = ""
    operational_section = f"""<section><div class="inner"><div class="section-head"><h2>Voli Starship con payload orbitale</h2></div>
<div class="panel"><table><thead><tr><th>Data</th><th>Missione</th><th>Pad</th><th>Super Heavy</th><th>Ship</th><th>Orbita</th><th>Inserzione</th><th>Payload</th><th>Esito</th></tr></thead>
<tbody>{operational_rows or '<tr><td colspan="9">Nessun volo registrato finora.</td></tr>'}</tbody></table></div>
{operational_notes}</div></section>"""
    flight_cards = "\n".join(
        f"""<article class="starship-flight">
  <div class="starship-flight-head">
    <div><small class="eyebrow">{escape(str(item.get('data') or 'Data non indicata'))}</small><h3>{escape(str(item.get('flight') or 'Volo'))}</h3></div>
    <span class="pill">{escape(str(item.get('esito') or 'n.d.'))}</span>
  </div>
  <p><strong>{escape(str(item.get('milestone') or 'Milestone non indicata'))}</strong></p>
  <div class="starship-flight-meta">
    <div><b>Veicolo</b><span>{escape(str(item.get('veicolo') or 'n.d.'))}</span></div>
    <div><b>Block</b><span>{escape(str(item.get('block') or 'n.d.'))}</span></div>
    <div><b>Booster</b><span>{escape(str(item.get('booster') or 'n.d.'))}</span></div>
  </div>
  <p><strong>Ship:</strong> {escape(str(item.get('ship') or 'n.d.'))}</p>
  <p><strong>Lezione:</strong> {escape(str(item.get('lezione') or 'n.d.'))}</p>
</article>"""
        for item in starship["flights"]
    )
    theme_cards = "\n".join(
        f"""<article class="starship-phase">
  <span class="phase-date">Tema tecnico</span>
  <h3>{escape(str(item.get('tema') or 'Tema'))}</h3>
  <p>{escape(str(item.get('sintesi') or ''))}</p>
  <p><strong>Perche conta:</strong> {escape(str(item.get('impatto') or ''))}</p>
</article>"""
        for item in starship["themes"]
    )
    timeline_events = "\n".join(
        f"""<article class="starship-event">
  <small>{escape(str(item.get('data') or item.get('anno') or 'Data n.d.'))} · {escape(str(item.get('categoria') or 'Sviluppo'))}</small>
  <h3>{escape(str(item.get('evento') or 'Evento'))}</h3>
  <p><strong>{escape(str(item.get('fase') or 'Programma Starship'))}</strong>{' · ' + escape(str(item.get('veicolo'))) if item.get('veicolo') else ''}</p>
  <p>{escape(str(item.get('dettagli') or ''))}</p>
  <p class="event-impact"><strong>Impatto:</strong> {escape(str(item.get('impatto') or 'Non indicato nel workbook.'))}</p>
  <p class="muted">Fonte nel workbook: {escape(str(item.get('fonte') or 'non indicata'))}</p>
</article>"""
        for item in starship["timeline"]
    )
    metrics = "".join(
        [
            metric(starship["metrics"]["eventi"], "eventi nella cronologia completa"),
            metric(starship_completed_count(data), "voli integrati completati"),
            metric(starship["metrics"]["catch"], "catture Super Heavy riuscite"),
            metric(starship["metrics"]["reflight"], "reflight Super Heavy"),
        ]
    )
    body = f"""
<div class="starship-dossier">
<section class="starship-dossier-hero">
  <div class="hero-inner">
    <p class="eyebrow">Dossier SpaceX</p>
    <h1>Sviluppo Starship</h1>
    <p class="subtitle">Dal concetto interplanetario ai voli integrati V3: evoluzione del veicolo, prove, fallimenti, recupero, motori Raptor, infrastrutture e obiettivi ancora aperti.</p>
    <span class="update-stamp">Aggiornato al 22 dicembre 2026 · Flight 16</span>
  </div>
</section>

<section id="quadro-generale">
  <div class="inner">
    <div class="starship-lead-grid">
      <article>
        <p class="starship-lead">Starship non e un singolo razzo arrivato improvvisamente sulla rampa. E il risultato di oltre un decennio di cambi di scala, materiali, motori, metodo produttivo e infrastrutture. Il programma nasce come architettura per Marte, passa attraverso MCT, ITS e BFR, abbandona fibra di carbonio e ali tradizionali, adotta acciaio inossidabile, rientro controllato sulle flaps e una famiglia di motori Raptor a metano. Ogni prototipo ha trasformato un problema teorico in un test fisico, spesso distruttivo ma immediatamente riutilizzato nel progetto successivo.</p>
        <p>Questa pagina deriva dal workbook locale <strong>sviluppo_starship.xlsx</strong>. La data di taglio è il <strong>22 dicembre 2026</strong>. Flight 16 (21-22 dicembre, Booster 23 e Ship 43) è il sedicesimo volo integrato e il primo con il recupero di entrambi gli stadi: la torre di Pad 2 ha catturato il booster e, il giorno dopo, la Ship. In orbita sono rimasti 24 Starlink V3. Flight 15 (13-14 novembre, Booster 22 e Ship 42) è il quindicesimo volo integrato e il secondo volo orbitale operativo: 26 Starlink V3 in orbita e, il 14 novembre, la prima cattura di una Ship alla torre dopo il rientro dall'orbita. Il booster non è stato catturato. Flight 14 (28 settembre) resta il primo volo orbitale. {flight14_note}</p>
      </article>
      <aside class="panel">
        <h3>Indice del dossier</h3>
        <nav class="starship-index" aria-label="Indice Sviluppo Starship">
          <a href="#fasi">Le grandi fasi</a>
          <a href="#flight-16">Esito Flight 16</a>
          <a href="#flight-15">Esito Flight 15</a>
          <a href="#flight-14">Esito Flight 14</a>
          <a href="#flight-13">Esito Flight 13</a>
          <a href="lancio13.html">Scheda dedicata Flight 13</a>
          <a href="#voli">Tutti i voli integrati</a>
          <a href="#temi">Nodi tecnici</a>
          <a href="#cronologia">Cronologia completa</a>
          <a href="#fonti">Fonti e immagini</a>
        </nav>
      </aside>
    </div>
    <div class="metrics" style="margin-top:24px">{metrics}</div>
  </div>
</section>

<section>
  <div class="inner">
    <div class="section-head"><h2>Un sistema, non solo un razzo</h2><p>Starship comprende Ship, Super Heavy, Raptor, torri di cattura, fabbriche, serbatoi, pad, software e un modello operativo che punta al riuso rapido.</p></div>
    <div class="starship-photo-grid">
      <figure class="starship-photo">
        <img src="assets/sviluppo-starship/starship-ift5-ignition.jpg" alt="Accensione di Starship durante il quinto volo integrato" loading="lazy">
        <figcaption>Accensione durante IFT-5, 13 ottobre 2024. Foto di Steve Jurvetson, <a href="https://commons.wikimedia.org/wiki/File:SpaceX_Starship_ignition_during_IFT-5.jpg" target="_blank" rel="noopener">Wikimedia Commons</a>, licenza CC BY 2.0.</figcaption>
      </figure>
      <figure class="starship-photo">
        <img src="assets/sviluppo-starship/super-heavy-ift5-approach.jpg" alt="Super Heavy in avvicinamento alla torre di cattura durante IFT-5" loading="lazy">
        <figcaption>Super Heavy rientra verso i bracci della torre durante IFT-5. Foto di Steve Jurvetson, <a href="https://commons.wikimedia.org/wiki/File:SpaceX_Starship_booster_landing_approach_IFT-5.jpg" target="_blank" rel="noopener">Wikimedia Commons</a>, licenza CC BY 2.0.</figcaption>
      </figure>
    </div>
  </div>
</section>

<section id="fasi">
  <div class="inner">
    <div class="section-head"><h2>Le grandi fasi dello sviluppo</h2><p>La continuita del programma si capisce seguendo le decisioni che hanno cambiato architettura e metodo industriale.</p></div>
    <div class="starship-phase-grid">
      <article class="starship-phase"><span class="phase-date">2005-2015</span><h3>Da Marte al motore</h3><p>Le prime idee Mars Colonial Transporter definiscono la missione prima del veicolo: trasportare grandi masse oltre l'orbita bassa. Il punto decisivo diventa Raptor, motore methalox a ciclo full-flow staged combustion, scelto per prestazioni, produzione di propellente su Marte e possibilita di riuso profondo.</p></article>
      <article class="starship-phase"><span class="phase-date">2016-2018</span><h3>ITS, BFR e la potatura del progetto</h3><p>L'Interplanetary Transport System del 2016 propone un veicolo da 12 metri. Il BFR del 2017-2018 riduce il diametro a 9 metri e concentra equipaggio, cargo e missioni lunari in una stessa architettura. Nel 2018 arrivano il nome Starship e la svolta dall'enorme struttura in composito all'acciaio inossidabile.</p></article>
      <article class="starship-phase"><span class="phase-date">2019-2021</span><h3>Starhopper e la scuola dei prototipi</h3><p>Starhopper dimostra il controllo con Raptor. Mk1 e la serie SN trasformano Boca Chica in un laboratorio a cielo aperto. I voli a 10-12,5 km introducono salita, spegnimento motori, belly-flop e flip finale. SN8-SN11 falliscono in modi diversi; SN15, nel maggio 2021, completa atterraggio e sopravvivenza del veicolo.</p></article>
      <article class="starship-phase"><span class="phase-date">2022-2023</span><h3>Dalla Ship al sistema completo</h3><p>Il lavoro si sposta sull'integrazione con Super Heavy, sui 33 motori, sul pad e sull'hot staging. Booster 7 e Ship 24 portano a IFT-1: il volo del 20 aprile 2023 distrugge il piano originale del pad e rende indispensabili deluge, flame deflector, affidabilita multi-engine e AFTS piu rapido. IFT-2 riesce invece a separare gli stadi con hot staging.</p></article>
      <article class="starship-phase"><span class="phase-date">2024</span><h3>Dal sopravvivere al recuperare</h3><p>IFT-3 porta operazioni in-space e rientro profondo; IFT-4 completa per la prima volta splashdown controllato di entrambi gli stadi. IFT-5 realizza la prima cattura di Super Heavy con i bracci della torre. IFT-6 conferma funzioni in-space, incluso il primo relight Raptor, ma rinuncia alla cattura e chiude con splashdown.</p></article>
      <article class="starship-phase"><span class="phase-date">2025</span><h3>Block 2: crisi, reflight e recupero</h3><p>Flight 7 e Flight 8 mostrano una maturita booster superiore a quella della Ship: catture riuscite, ma perdita delle upper stage. Flight 9 porta il primo reflight di Super Heavy senza chiudere bene il profilo. Flight 10 e Flight 11 recuperano il programma con deployment, relight e rientri controllati.</p></article>
      <article class="starship-phase"><span class="phase-date">2026</span><h3>V3, Raptor 3 e Pad 2</h3><p>La terza generazione integra serbatoi piu grandi, avionica alleggerita, Raptor 3 e infrastruttura di rifornimento piu matura. Flight 12 debutta con Booster 19 e Ship 39 da Pad 2: deployment e rientro della Ship funzionano, ma boostback e relight restano incompleti. Flight 13 (24 luglio) chiude boostback e relight, dispiega i primi 20 Starlink V3 e ottiene lo splashdown ship piu morbido di sempre, con scafo integro; il Super Heavy chiude ancora con hard splashdown. Flight 14 (28 settembre) è il primo volo orbitale operativo: 26 Starlink V3 rilasciati in orbita. Flight 15 (13-14 novembre) tiene Ship 42 in orbita per circa 22 ore e mezza, rilascia altri 26 Starlink V3 e la cattura alla torre di Pad 2; Booster 22 viene dirottato nel Golfo e distrutto. Flight 16 (21-22 dicembre) chiude il ciclo: Booster 23 e Ship 43 tornano entrambi alla torre, dopo il rilascio di 24 Starlink V3.</p></article>
      <article class="starship-phase"><span class="phase-date">Obiettivo industriale</span><h3>Riuso completo e alta cadenza</h3><p>Il vero salto non e un singolo volo spettacolare. E il ciclo lancio, recupero, ispezione, rifornimento e rilancio di entrambi gli stadi. Per questo torri, Starfactory, Mega Bay, Pad 2, Florida e produzione Raptor sono parte integrante della stessa architettura.</p></article>
    </div>
  </div>
</section>

{flight16_result(data)}
{flight15_preview(data)}
{flight14_section}
<section id="flight-13">
  <div class="inner">
    <div class="section-head"><h2>Flight 13 al 30 agosto 2026</h2><p>Volo completato il 24 luglio: softest splashdown della Ship, hard landing del Super Heavy. Post-volo: S40 ispezionata a Christmas Island e caricata su semi-sommergibile verso Starbase (viaggio di mesi). <a href="lancio13.html" style="color:#dff4ff;text-decoration:underline;text-underline-offset:3px;font-weight:800">Apri la scheda dedicata Flight 13 →</a></p></div>
    <article class="panel">
      <h3>Secondo volo V3: successo ship-side, recovery S40 sul semi-sommergibile</h3>
      <p>Flight 13 ha impiegato <strong>Booster 20</strong> e <strong>Ship 40</strong> da Pad 2, con decollo alle <strong>22:51 UTC del 24 luglio 2026</strong> (25 luglio 00:51 CEST). Dopo l'abort a T-0 del 16 luglio e lo scrub meteo del 23, il profilo suborbitale e andato in porto con esito integrato <strong>successo/parziale</strong>: 20 Starlink V3 dispiegati, relight Raptor in spazio, Ship integra dopo soft splashdown; booster con landing burn incompleto e hard splashdown nel Golfo. Al <strong>18 agosto</strong> SpaceX guida lo scafo da 52&nbsp;m al largo di <strong>Christmas Island</strong>. Il <strong>27 agosto</strong> chiude il recovery oceanico: ispezione TPS, campioni di heat shield, carico su nave semi-sommergibile. Viaggio di mesi verso Starbase. Non e riuso.</p>
      <div class="starship-status-grid">
        <div class="starship-status"><b>16 luglio · abort T-0</b><span>Alcuni Raptor non si avviano; sostituzione di almeno due motori su B20.</span></div>
        <div class="starship-status"><b>23 luglio · scrub meteo</b><span>Rinvio per visibilita e condizioni non adatte all'imagery heatshield.</span></div>
        <div class="starship-status"><b>24 luglio 22:51 UTC</b><span>Liftoff da Pad 2: 33/33 al decollo, hot-staging e boostback corretti.</span></div>
        <div class="starship-status"><b>Deploy 20/20 V3</b><span>Primi Starlink V3 funzionali; sei satelliti con telecamere sullo scudo termico.</span></div>
        <div class="starship-status"><b>Softest splashdown Ship</b><span>Ship 40 integra, galleggiante e in telemetria nell'oceano Indiano; Dan Huot: softest splashdown.</span></div>
        <div class="starship-status"><b>18 agosto · Christmas Island</b><span>S40 al largo dell'isola dopo 24 giorni di traino (scheda Flight 13).</span></div>
        <div class="starship-status"><b>27 agosto · semi-sommergibile</b><span>Ispezione TPS fatta; S40 caricata su nave verso Starbase, viaggio di mesi.</span></div>
        <div class="starship-status pending"><b>Hard splashdown B20</b><span>Landing burn incompleto (circa 5/13 motori): Super Heavy colpisce il Golfo a velocita elevata.</span></div>
      </div>
    </article>
    <div class="cols" style="margin-top:18px">
      <article class="panel"><h3>Cosa ha chiuso Flight 13</h3><p>Rispetto a Flight 12, il booster ha eseguito flip e boostback con orientamento corretto dopo hot-staging. La Ship ha completato deployment di payload reale, relight in-space e un rientro che ha lasciato il veicolo integro in acqua. Il galleggiamento ha aperto il primo recovery fisico: il 27 agosto S40 e sul semi-sommergibile verso Texas, dopo ispezione a Christmas Island.</p></article>
      <article class="panel"><h3>Cosa resta da dimostrare</h3><p>Al 30 agosto il landing burn multi-engine del Super Heavy V3 non era ancora un soft splashdown affidabile. Prima di catch, orbita e refill restavano aperti affidabilita recovery booster, primo profilo orbitale (affrontato poi con Flight 14), rifornimento criogenico e cadenza verso Starlink V3 operativo e HLS Artemis.</p></article>
    </div>
  </div>
</section>

<section id="voli">
  <div class="inner">
    <div class="section-head"><h2>I sedici voli integrati</h2><p>Ogni scheda riporta veicolo, risultato e la lezione trasferita al volo successivo. Flight 16 è incluso dopo la cattura di Ship 43, il 22 dicembre 2026.</p></div>
    <div class="starship-flight-grid">{flight_cards}</div>
  </div>
</section>

<section id="temi">
  <div class="inner">
    <div class="section-head"><h2>I nodi tecnici ancora aperti</h2><p>La cronologia diventa utile quando chiarisce quali problemi limitano davvero il passaggio da prototipo a sistema operativo.</p></div>
    <div class="starship-phase-grid">{theme_cards}</div>
  </div>
</section>

<section id="cronologia">
  <div class="inner">
    <div class="section-head"><h2>Cronologia completa</h2><p>Tutti i {escape(str(starship['metrics']['eventi']))} eventi presenti nel workbook, dalle origini concettuali al recovery S40, alla cattura di Ship 42 e al primo recupero completo di Flight 16 (taglio 22/12/2026).</p></div>
    <details class="starship-archive">
      <summary>Apri la cronologia integrale del workbook</summary>
      <div class="starship-timeline">{timeline_events}</div>
    </details>
  </div>
</section>

<section id="fonti">
  <div class="inner split">
    <article class="panel">
      <h2>Fonti e metodo</h2>
      <p>La struttura narrativa e i dati storici derivano da <strong>01_workbook/sviluppo_starship.xlsx</strong>. Le voci piu recenti sono state controllate con le pagine missione SpaceX di Flight 15 e Flight 16, Launch Library 2, la diretta di Space.com, le voci Wikipedia dei due voli (Flight 16 controllata il 22 dicembre 2026) e il registro lanci_spacex.xlsx. Le previsioni restano indicate come target o NET; i voli entrano in tabella solo dopo il liftoff.</p>
      <ul class="source-list">
        <li><a href="https://www.spacex.com/launches/starship-flight-16" target="_blank" rel="noopener">SpaceX, pagina missione Flight 16</a></li>
        <li><a href="https://ll.thespacedevs.com/2.3.0/launches/82873f6f-dc68-46bd-a3cb-456a3871ed27/" target="_blank" rel="noopener">Launch Library 2, Starlink Group 31-3 (Starship Flight 16)</a></li>
        <li><a href="https://www.space.com/news/live/spacex-starship-flight-16-live-updates-december-22-2026-starship-launch-double-landing-attempt" target="_blank" rel="noopener">Space.com, diretta Flight 16</a></li>
        <li><a href="https://en.wikipedia.org/wiki/Starship_flight_16" target="_blank" rel="noopener">Wikipedia, Starship flight 16</a></li>
        <li><a href="https://www.spacex.com/launches/starship-flight-15" target="_blank" rel="noopener">SpaceX, pagina missione Flight 15</a></li>
        <li><a href="https://en.wikipedia.org/wiki/Starship_flight_15" target="_blank" rel="noopener">Wikipedia, Starship flight 15</a></li>
        <li><a href="https://www.spacex.com/launches/starship-flight-14" target="_blank" rel="noopener">SpaceX, pagina missione Flight 14</a></li>
        <li><a href="https://ll.thespacedevs.com/2.3.0/launches/7d1afb26-6f9c-429b-9ccf-29012fd1e519/" target="_blank" rel="noopener">Launch Library 2, Starlink Group 31-1 (Starship Flight 14)</a></li>
        <li><a href="https://www.youtube.com/watch?v=9gDxG-pm1Zo" target="_blank" rel="noopener">NASASpaceflight, diretta Flight 14</a></li>
        <li><a href="lancio14.html">Piano pre-volo Flight 14 (archivio)</a> · <a href="../documenti%20per%20sito/spacex_starship_flight14_resoconto.html">Resoconto redazionale del volo</a></li>
        <li><a href="https://x.com/SpaceX/status/2092988521376059899" target="_blank" rel="noopener">SpaceX, ispezione S40 a Christmas Island (27/08/2026)</a></li>
        <li><a href="https://x.com/SpaceX/status/2092988782622519728" target="_blank" rel="noopener">SpaceX, S40 su semi-sommergibile verso Starbase (27/08/2026)</a></li>
        <li><a href="https://x.com/SpaceX/status/2089685256085344560" target="_blank" rel="noopener">SpaceX, S40 al largo di Christmas Island (18/08/2026)</a></li>
        <li><a href="https://www.nasaspaceflight.com/2026/08/ship-40-christmas-island-plans-return-starbase/" target="_blank" rel="noopener">NASASpaceflight, Ship 40 arrives at Christmas Island</a></li>
        <li><a href="https://www.spacex.com/launches/starship-flight-13" target="_blank" rel="noopener">SpaceX, pagina missione Flight 13</a></li>
        <li><a href="https://www.space.com/space-exploration/launches-spacecraft/spacexs-starship-megarocket-makes-the-softest-splashdown-ever-after-launching-next-gen-starlink-satellites-in-flight-13-test-video" target="_blank" rel="noopener">Space.com, softest splashdown Flight 13</a></li>
        <li><a href="https://spaceflightnow.com/2026/07/25/super-heavy-starship-rocket-chalks-up-mostly-successful-test-flight/" target="_blank" rel="noopener">Spaceflight Now, mostly successful test flight</a></li>
        <li><a href="https://www.youtube.com/watch?v=lC3RDO7tdLc" target="_blank" rel="noopener">NASASpaceflight, diretta Flight 13</a></li>
        <li><a href="lancio13.html">Scheda locale dedicata Flight 13</a></li>
      </ul>
    </article>
    <aside class="panel">
      <h3>Crediti immagini</h3>
      <p>Le due fotografie sono di Steve Jurvetson e sono distribuite con licenza <a href="https://creativecommons.org/licenses/by/2.0/" target="_blank" rel="noopener"><strong>Creative Commons Attribution 2.0</strong></a>. I file sono conservati localmente nel sito per evitare dipendenze esterne; attribuzione e collegamento alla scheda Wikimedia sono riportati sotto ogni immagine.</p>
      <div class="actions"><a class="button secondary" href="spacex.html">Torna a SpaceX</a><a class="button" href="lancio13.html">Scheda Flight 13</a></div>
    </aside>
  </div>
</section>
</div>
{operational_section}
"""
    return shell("Sviluppo Starship", "spacex", True, body, css_version="20260725-flight13")


def render_blue_origin():
    from genera_portale_blue_origin import blue_origin_styles, render_portal
    from genera_storia_blue_origin import HISTORY_INDEX

    body = render_portal(
        ROOT / "archivio/blue-origin/dati.json",
        "../archivio/blue-origin/elenco.html",
        "../assets/blue-origin/new-glenn-ng2.webp",
        history_url=HISTORY_INDEX,
    )
    return shell(
        "Blue Origin", "blue-origin", True, body,
        extra_head=blue_origin_styles("../css/", "blue-origin"),
    )


def render_blue_origin_history_pages():
    from genera_portale_blue_origin import blue_origin_styles
    from genera_storia_blue_origin import (
        HISTORY_DIRECTORY, HISTORY_INDEX, HISTORY_PARTS, HISTORY_TITLE,
        chapter_source, render_history_chapter, render_history_index,
    )

    styles = ("blue-origin", "storia-blue-origin")
    pages = [(SECTIONS_DIR / HISTORY_INDEX, shell(
        HISTORY_TITLE, "blue-origin", True, render_history_index(),
        extra_head=blue_origin_styles("../css/", *styles, "lettura-blue-origin"),
    ))]
    chapter_styles = blue_origin_styles("../../css/", *styles)
    chapters = [chapter for _, part in HISTORY_PARTS for chapter in part]
    for index, chapter in enumerate(chapters):
        slug, _, title, _ = chapter
        previous = chapters[index - 1] if index > 0 else None
        following = chapters[index + 1] if index + 1 < len(chapters) else None
        source = chapter_source(slug)
        article = source.read_text(encoding="utf-8").strip() if source.is_file() else ""
        head = blue_origin_styles("../../css/", *styles, "lettura-blue-origin") if article else chapter_styles
        body = render_history_chapter(chapter, index + 1, previous, following, article)
        pages.append((SECTIONS_DIR / HISTORY_DIRECTORY / f"{slug}.html", shell(
            f"{title} · {HISTORY_TITLE}", "blue-origin", True, body,
            extra_head=head, path_prefix="../",
        )))
    return pages


def render_new_shepard_page():
    from genera_portale_blue_origin import NS_DESCRIPTION, blue_origin_styles, render_new_shepard

    body = render_new_shepard(
        ROOT / "archivio/blue-origin/dati.json",
        "blue-origin.html",
        "../archivio/blue-origin/elenco.html",
        "../assets/blue-origin",
    )
    extra_head = (
        '<meta name="description" content="' + escape(NS_DESCRIPTION) + '">\n'
        + blue_origin_styles("../css/", "blue-origin", "new-shepard")
    )
    return shell("New Shepard", "blue-origin", True, body, extra_head=extra_head)


def render_new_glenn_page():
    from genera_portale_blue_origin import NG_DESCRIPTION, blue_origin_styles, render_new_glenn

    body = render_new_glenn(
        ROOT / "archivio/blue-origin/dati.json",
        "blue-origin.html",
        "../archivio/blue-origin/elenco.html",
        "../assets/blue-origin",
    )
    extra_head = (
        '<meta name="description" content="' + escape(NG_DESCRIPTION) + '">\n'
        + blue_origin_styles("../css/", "blue-origin", "new-shepard", "new-glenn")
    )
    return shell("New Glenn", "blue-origin", True, body, extra_head=extra_head)


def render_blue_moon_page():
    from genera_portale_blue_origin import BM_DESCRIPTION, blue_origin_styles, render_blue_moon

    body = render_blue_moon("blue-origin.html", "../assets/blue-origin")
    extra_head = (
        '<meta name="description" content="' + escape(BM_DESCRIPTION) + '">\n'
        + blue_origin_styles("../css/", "blue-origin", "new-shepard", "blue-moon")
    )
    return shell("Blue Moon", "blue-origin", True, body, extra_head=extra_head)


def render_lc36_dossier_page():
    from genera_portale_blue_origin import LC36_DESCRIPTION, LC36_TITLE, blue_origin_styles, render_lc36_dossier

    body = render_lc36_dossier("blue-origin.html", "../assets/blue-origin")
    extra_head = (
        '<meta name="description" content="' + escape(LC36_DESCRIPTION) + '">\n'
        + blue_origin_styles("../css/", "blue-origin", "new-shepard", "incidente-lc36")
    )
    return shell(LC36_TITLE, "blue-origin", True, body, extra_head=extra_head)


def render_placeholder(item):
    body = f"""
{page_hero(item['title'], item['status'], item['copy'], construction=True)}
<section>
  <div class="inner split">
    <article class="panel construction">
      <h2>In costruzione</h2>
      <p>Questa pagina e gia separata nella struttura del sito, ma il contenuto editoriale verra sviluppato in una fase successiva. Per ora resta come porta autonoma, con navigazione coerente e percorsi gia pronti per GitHub Pages.</p>
    </article>
    <aside class="panel">
      <h3>Prossimo sviluppo</h3>
      <p class="muted">Qui entreranno contesto, cronologia, dati, fonti e collegamenti alle pagine correlate.</p>
    </aside>
  </div>
</section>
"""
    return shell(item["title"], item["slug"], True, body)


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def render():
    launch_metadata = launch_manifest_metadata()
    data = {
        "upcoming": extract_upcoming_launches(),
        "falcon": falcon_data(),
        "electron": electron_data(),
        "electronUpcoming": electron_upcoming_data(),
        "starship": starship_data(),
        "starshipOperational": operational_starship_data(),
        "pads": pad_launch_data(),
        "locations": spacex_locations_data(),
        "generatedAt": launch_metadata["updatedAt"],
        "launchesVersion": launch_metadata["version"],
    }
    outputs = [
        (CSS_DIR / "style.css", render_css()),
        (CSS_DIR / "spacex-restyle.css", render_spacex_restyle_css()),
        (ROOT / "index.html", render_home()),
        (SECTIONS_DIR / "notizie.html", render_notizie()),
        (SECTIONS_DIR / "spacex.html", render_spacex(data)),
        (SECTIONS_DIR / "blue-origin.html", render_blue_origin()),
        (SECTIONS_DIR / "new-shepard.html", render_new_shepard_page()),
        (SECTIONS_DIR / "new-glenn.html", render_new_glenn_page()),
        (SECTIONS_DIR / "blue-moon.html", render_blue_moon_page()),
        (SECTIONS_DIR / "new-glenn-incidente-lc36.html", render_lc36_dossier_page()),
        (SECTIONS_DIR / "electron-lab.html", render_electron_lab(data)),
        (SECTIONS_DIR / "lanci-imminenti-electron.html", render_electron_launches_page(data)),
        (SECTIONS_DIR / "statistiche-electron.html", render_electron_statistics_page(data)),
        (SECTIONS_DIR / "rocket-lab.html", render_rocket_lab_redirect()),
        (SECTIONS_DIR / "storia-spacex.html", render_spacex_history_page(data)),
        (SECTIONS_DIR / "lanci-imminenti.html", render_launches_page(data)),
        (SECTIONS_DIR / "storico-lanci.html", render_history_page(data)),
        (SECTIONS_DIR / "starship.html", render_starship_page(data)),
        (SECTIONS_DIR / "pad-di-lancio.html", render_pad_page(data)),
        (SECTIONS_DIR / "localita-spacex.html", render_locations_page(data)),
    ]
    outputs.extend(render_blue_origin_history_pages())
    changed = []
    for path, content in outputs:
        if write(path, content):
            changed.append(path)
    for item in PLACEHOLDER_SECTIONS:
        if not item.get("active"):
            path = SECTIONS_DIR / f"{item['slug']}.html"
            if write(path, render_placeholder(item)):
                changed.append(path)
            outputs.append((path, None))
    return data, [path for path, _ in outputs], changed


def main():
    data, outputs, changed = render()
    archive_updater = ROOT / "03_script/aggiorna_archivio_spacex.py"
    if (ROOT / "archivio/spacex/index.html").exists() and archive_updater.exists():
        # Importazione in sola lettura dei workbook, senza alterare Excel.
        from aggiorna_archivio_spacex import update_archive
        update_archive()
    from navigazione_spacex import update as update_reader_navigation
    update_reader_navigation(ROOT)
    falcon = data["falcon"]
    metrics = falcon["metrics"]
    latest = falcon.get("latest") or {}
    print("Aggiornamento sito da Excel completato.")
    print(
        "Storico SpaceX: "
        f"{metrics.get('lanci')} lanci principali, "
        f"{metrics.get('successi')} successi, "
        f"{metrics.get('recuperiRiusciti')} recuperi booster."
    )
    if latest:
        print(
            "Ultimo lancio registrato: "
            f"{latest.get('cliente')} - {latest.get('data')} - lancio SpaceX #{latest.get('nr')}."
        )
    if changed:
        print("File modificati:")
        for path in changed:
            print(f"- {path.relative_to(ROOT)}")
    else:
        print("Nessun file modificato: i contenuti generati sono gia aggiornati.")


if __name__ == "__main__":
    main()
