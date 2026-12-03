"""
Générateur de données synthétiques du projet Client 360.

Il simule une enseigne de beauté fictive (site marchand, 60 magasins,
programme de fidélité) et produit, pour chaque jour, un fichier CSV par source :

    web_orders      commandes passées sur le site (et leurs retours)
    store_tickets   tickets de caisse des magasins (et leurs retours)
    crm_customers   nouveaux membres et mises à jour du programme de fidélité
    web_sessions    visites sur le site

Le point clé : une même personne réelle apparaît dans ces sources sous
plusieurs identifiants (compte web, carte de fidélité, fiche CRM). Le travail
du projet est de les rapprocher. Pour pouvoir mesurer la qualité de ce
rapprochement, le générateur écrit aussi une « vérité terrain » dans
truth/ : le lien réel entre chaque identifiant et la personne. Ce dossier ne
doit jamais être chargé dans BigQuery, il sert uniquement à l'évaluation.

Les 4 défauts imposés par le cahier des charges sont injectés volontairement,
chacun réglable par un paramètre (voir --help) :

    1. même client avec deux e-mails, ou e-mail en majuscules / avec espaces
    2. client qui change de téléphone et d'adresse en cours de période
    3. retours qui arrivent plusieurs jours après la vente
    4. demandes d'effacement (RGPD)

Utilisation :
    python data_generator/generate.py
    python data_generator/generate.py --days 30 --n-persons 500 --seed 7
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import shutil
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from faker import Faker

# --------------------------------------------------------------------------
# Colonnes de chaque fichier source (l'ordre des colonnes dans le CSV)
# --------------------------------------------------------------------------

COLUMNS = {
    "web_orders": [
        "order_id", "transaction_type", "original_order_id", "web_account_id",
        "email", "phone", "first_name", "last_name", "shipping_postal_code",
        "order_ts", "items_count", "amount_eur",
    ],
    "store_tickets": [
        "ticket_id", "transaction_type", "original_ticket_id", "store_id",
        "loyalty_card_id", "ticket_ts", "items_count", "amount_eur",
        "payment_method",
    ],
    "crm_customers": [
        "crm_customer_id", "loyalty_card_id", "first_name", "last_name",
        "email", "phone", "birth_date", "address", "postal_code", "city",
        "marketing_consent", "created_at", "updated_at", "erasure_requested_at",
    ],
    "web_sessions": [
        "session_id", "anonymous_id", "web_account_id", "session_start",
        "device", "pages_viewed", "order_id",
    ],
}

EMAIL_DOMAINS = ["gmail.com", "yahoo.fr", "hotmail.fr", "orange.fr", "free.fr", "outlook.fr"]


# --------------------------------------------------------------------------
# Modèle : une personne réelle et ses identifiants dans chaque système
# --------------------------------------------------------------------------

@dataclass
class Person:
    person_id: str
    first_name: str
    last_name: str
    email: str
    phone: str                      # format international +336...
    birth_date: date
    address: str
    postal_code: str
    city: str
    profile: str                    # "web", "store" ou "omni"
    orders_per_month: float
    marketing_consent: bool
    web_account_id: str | None = None
    second_email: str | None = None             # défaut 1 : deuxième e-mail
    second_web_account_id: str | None = None    # ... avec un deuxième compte web
    loyalty_card_id: str | None = None
    crm_customer_id: str | None = None
    crm_created_at: datetime | None = None
    contact_change_day: date | None = None      # défaut 2 : changement de coordonnées
    new_phone: str | None = None
    new_address: tuple[str, str, str] | None = None
    erasure_day: date | None = None             # défaut 4 : demande d'effacement
    defects: list[str] = field(default_factory=list)

    def phone_on(self, day: date) -> str:
        """Téléphone valable à une date donnée (avant ou après le changement)."""
        if self.contact_change_day and day >= self.contact_change_day:
            return self.new_phone
        return self.phone

    def address_on(self, day: date) -> tuple[str, str, str]:
        if self.contact_change_day and day >= self.contact_change_day:
            return self.new_address
        return (self.address, self.postal_code, self.city)


# --------------------------------------------------------------------------
# Petites fonctions utilitaires
# --------------------------------------------------------------------------

def poisson(rng: random.Random, lam: float) -> int:
    """Tirage d'une loi de Poisson (nombre d'achats sur la période)."""
    if lam <= 0:
        return 0
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def strip_accents(text: str) -> str:
    table = str.maketrans("àâäéèêëîïôöùûüçÀÂÄÉÈÊËÎÏÔÖÙÛÜÇ", "aaaeeeeiioouuucAAAEEEEIIOOUUUC")
    return text.translate(table)


def make_email(rng: random.Random, first: str, last: str) -> str:
    first = strip_accents(first).lower().replace(" ", "").replace("'", "")
    last = strip_accents(last).lower().replace(" ", "").replace("'", "")
    pattern = rng.choice(["{f}.{l}", "{f}{l}", "{f0}{l}", "{f}.{l}{n}"])
    local = pattern.format(f=first, l=last, f0=first[0], n=rng.randint(1, 99))
    return f"{local}@{rng.choice(EMAIL_DOMAINS)}"


def make_mobile(rng: random.Random) -> str:
    return "+33" + rng.choice("67") + "".join(str(rng.randint(0, 9)) for _ in range(8))


def phone_as_crm(phone: str) -> str:
    """Le CRM stocke le téléphone au format français « 06 12 34 56 78 »."""
    national = "0" + phone[3:]
    return " ".join(national[i:i + 2] for i in range(0, 10, 2))


def messy_email(rng: random.Random, email: str) -> str:
    """Défaut 1 : e-mail saisi avec des majuscules et/ou des espaces."""
    local, domain = email.split("@")
    variant = rng.choice(["upper_first", "upper_all", "spaces", "both"])
    if variant in ("upper_first", "both"):
        local = ".".join(part.capitalize() for part in local.split("."))
        domain = domain.capitalize()
    if variant == "upper_all":
        local, domain = local.upper(), domain.upper()
    result = f"{local}@{domain}"
    if variant in ("spaces", "both"):
        result = " " + result + " "
    return result


def random_time(rng: random.Random, day: date, start_hour: int, end_hour: int) -> datetime:
    seconds = rng.randint(start_hour * 3600, end_hour * 3600 - 1)
    return datetime.combine(day, datetime.min.time()) + timedelta(seconds=seconds)


# --------------------------------------------------------------------------
# Le générateur
# --------------------------------------------------------------------------

class Generator:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.rng = random.Random(args.seed)
        self.fake = Faker("fr_FR")
        self.fake.seed_instance(args.seed)
        self.start = args.start_date
        self.days = [self.start + timedelta(days=i) for i in range(args.days)]
        self.end = self.days[-1]
        # rows[source][day] = liste de lignes à écrire dans le fichier de ce jour
        self.rows: dict[str, dict[date, list[dict]]] = defaultdict(lambda: defaultdict(list))
        self.truth: list[dict] = []        # identifiant source -> personne réelle
        self.defects_log: list[dict] = []  # liste des défauts injectés
        self.counter = defaultdict(int)
        self.stores = [f"S{i:02d}" for i in range(1, 61)]
        self.cookies: dict[tuple[str, str], str] = {}

    def next_id(self, prefix: str, width: int = 7) -> str:
        self.counter[prefix] += 1
        return f"{prefix}{self.counter[prefix]:0{width}d}"

    def log_defect(self, defect: str, person: Person | None, day: date | None, detail: str) -> None:
        self.defects_log.append({
            "defect": defect,
            "person_id": person.person_id if person else "",
            "date": day.isoformat() if day else "",
            "detail": detail,
        })

    # -- 1. Création des personnes ------------------------------------------

    def create_persons(self) -> list[Person]:
        rng, fake, a = self.rng, self.fake, self.args
        persons = []
        for i in range(1, a.n_persons + 1):
            first, last = fake.first_name(), fake.last_name()
            # Répartition des profils : 35 % web seul, 35 % magasin seul, 30 % omnicanal
            profile = rng.choices(["web", "store", "omni"], weights=[35, 35, 30])[0]
            p = Person(
                person_id=f"P{i:06d}",
                first_name=first,
                last_name=last,
                email=make_email(rng, first, last),
                phone=make_mobile(rng),
                birth_date=fake.date_of_birth(minimum_age=18, maximum_age=80),
                address=fake.street_address(),
                postal_code=fake.postcode(),
                city=fake.city(),
                profile=profile,
                orders_per_month=rng.gammavariate(1.5, 0.6),
                marketing_consent=rng.random() < 0.65,
            )
            if profile in ("web", "omni"):
                p.web_account_id = self.next_id("W", 6)
                self.truth.append({"source": "web_orders", "source_key": p.web_account_id, "person_id": p.person_id})
            # Programme de fidélité : 75 % des clients magasin, 10 % des clients web seuls
            member_rate = 0.75 if profile in ("store", "omni") else 0.10
            if rng.random() < member_rate:
                p.loyalty_card_id = "FID" + "".join(str(rng.randint(0, 9)) for _ in range(10))
                p.crm_customer_id = self.next_id("C", 6)
                # 85 % des membres existaient avant le début de la période
                if rng.random() < 0.85:
                    p.crm_created_at = random_time(rng, self.start - timedelta(days=rng.randint(1, 900)), 8, 21)
                else:
                    p.crm_created_at = random_time(rng, rng.choice(self.days), 9, 20)
                self.truth.append({"source": "store_tickets", "source_key": p.loyalty_card_id, "person_id": p.person_id})
                self.truth.append({"source": "crm_customers", "source_key": p.crm_customer_id, "person_id": p.person_id})
            persons.append(p)
        return persons

    # -- 2. Injection des défauts liés aux personnes -------------------------

    def inject_person_defects(self, persons: list[Person]) -> None:
        rng, fake, a = self.rng, self.fake, self.args

        web_persons = [p for p in persons if p.web_account_id]
        # Défaut 1b : un deuxième e-mail, donc un deuxième compte web
        for p in rng.sample(web_persons, int(len(web_persons) * a.second_email_rate)):
            p.second_email = make_email(rng, p.first_name, p.last_name)
            p.second_web_account_id = self.next_id("W", 6)
            p.defects.append("second_email")
            self.truth.append({"source": "web_orders", "source_key": p.second_web_account_id, "person_id": p.person_id})
            self.log_defect("second_email", p, None, f"{p.email} et {p.second_email}")

        # Défaut 2 : changement de téléphone et d'adresse en cours de période
        for p in rng.sample(persons, int(len(persons) * a.contact_change_rate)):
            p.contact_change_day = rng.choice(self.days[10:-10])
            p.new_phone = make_mobile(rng)
            p.new_address = (fake.street_address(), fake.postcode(), fake.city())
            p.defects.append("contact_change")
            self.log_defect("contact_change", p, p.contact_change_day, f"{p.phone} -> {p.new_phone}")

        # Défaut 4 : demandes d'effacement (uniquement des membres du CRM)
        members = [p for p in persons if p.crm_customer_id and p.crm_created_at.date() < self.start]
        for p in rng.sample(members, min(a.erasure_count, len(members))):
            p.erasure_day = rng.choice(self.days[len(self.days) // 2:])
            p.defects.append("erasure_request")
            self.log_defect("erasure_request", p, p.erasure_day, p.crm_customer_id)

    # -- 3. Fichier CRM ------------------------------------------------------

    def crm_row(self, p: Person, day: date, updated_at: datetime, erasure_at: datetime | None = None) -> dict:
        address, postal_code, city = p.address_on(day)
        return {
            "crm_customer_id": p.crm_customer_id,
            "loyalty_card_id": p.loyalty_card_id,
            "first_name": p.first_name,
            "last_name": p.last_name,
            "email": p.email,
            "phone": phone_as_crm(p.phone_on(day)),
            "birth_date": p.birth_date.isoformat(),
            "address": address,
            "postal_code": postal_code,
            "city": city,
            "marketing_consent": str(p.marketing_consent).lower(),
            "created_at": p.crm_created_at.isoformat(sep=" "),
            "updated_at": updated_at.isoformat(sep=" "),
            "erasure_requested_at": erasure_at.isoformat(sep=" ") if erasure_at else "",
        }

    def generate_crm(self, persons: list[Person]) -> None:
        for p in persons:
            if not p.crm_customer_id:
                continue
            # Création : les membres existants arrivent tous dans le premier fichier
            first_day = max(p.crm_created_at.date(), self.start)
            self.rows["crm_customers"][first_day].append(self.crm_row(p, first_day, p.crm_created_at))
            # Mise à jour : nouveau téléphone et nouvelle adresse
            if p.contact_change_day and p.contact_change_day > first_day:
                ts = random_time(self.rng, p.contact_change_day, 9, 20)
                self.rows["crm_customers"][p.contact_change_day].append(self.crm_row(p, p.contact_change_day, ts))
            # Demande d'effacement : une ligne de mise à jour avec la date de la demande
            if p.erasure_day:
                ts = random_time(self.rng, p.erasure_day, 9, 20)
                self.rows["crm_customers"][p.erasure_day].append(self.crm_row(p, p.erasure_day, ts, erasure_at=ts))

    # -- 4. Achats en ligne et en magasin ------------------------------------

    def generate_purchases(self, persons: list[Person]) -> None:
        rng, a = self.rng, self.args
        months = len(self.days) / 30
        for p in persons:
            n_orders = poisson(rng, p.orders_per_month * months)
            for _ in range(n_orders):
                day = rng.choice(self.days)
                if p.erasure_day and day >= p.erasure_day:
                    continue  # après l'effacement, la personne n'achète plus
                if p.profile == "omni":
                    channel = rng.choice(["web", "store"])
                else:
                    channel = p.profile
                # Les clients omnicanaux ont un panier un peu plus élevé (question métier 2)
                spend = 1.2 if p.profile == "omni" else 1.0
                amount = round(rng.lognormvariate(3.6, 0.6) * spend, 2)
                items = max(1, int(amount // rng.uniform(12, 25)))
                if channel == "web":
                    self.add_web_order(p, day, amount, items)
                else:
                    self.add_store_ticket(p, day, amount, items)

        # Clients magasin anonymes (sans aucune carte) : bruit réaliste
        for _ in range(int(a.n_persons * 0.4 * months)):
            day = rng.choice(self.days)
            amount = round(rng.lognormvariate(3.3, 0.6), 2)
            self.add_store_ticket(None, day, amount, max(1, int(amount // 15)))

    def add_web_order(self, p: Person, day: date, amount: float, items: int) -> None:
        rng, a = self.rng, self.args
        account, email = p.web_account_id, p.email
        if p.second_web_account_id and rng.random() < 0.4:
            account, email = p.second_web_account_id, p.second_email
        if rng.random() < a.email_variant_rate:
            messy = messy_email(rng, email)
            self.log_defect("email_variant", p, day, repr(messy))
            email = messy
        order_id = self.next_id("WO-")
        ts = random_time(rng, day, 0, 24)
        _, postal_code, _ = p.address_on(day)
        row = {
            "order_id": order_id, "transaction_type": "SALE", "original_order_id": "",
            "web_account_id": account, "email": email, "phone": p.phone_on(day),
            "first_name": p.first_name, "last_name": p.last_name,
            "shipping_postal_code": postal_code, "order_ts": ts.isoformat(sep=" "),
            "items_count": items, "amount_eur": f"{amount:.2f}",
        }
        self.rows["web_orders"][day].append(row)
        self.add_sessions(p, account, ts, order_id)
        self.maybe_return("web_orders", row, day, amount, items, p)

    def add_store_ticket(self, p: Person | None, day: date, amount: float, items: int) -> None:
        rng = self.rng
        card = None
        if p and p.loyalty_card_id and p.crm_created_at.date() <= day and rng.random() < 0.85:
            card = p.loyalty_card_id  # le client présente sa carte 85 % du temps
        store = rng.choice(self.stores)
        row = {
            "ticket_id": self.next_id(f"T-{store}-", 6), "transaction_type": "SALE",
            "original_ticket_id": "", "store_id": store, "loyalty_card_id": card or "",
            "ticket_ts": random_time(rng, day, 9, 20).isoformat(sep=" "),
            "items_count": items, "amount_eur": f"{amount:.2f}",
            "payment_method": rng.choices(["card", "cash", "mobile"], weights=[70, 15, 15])[0],
        }
        self.rows["store_tickets"][day].append(row)
        if p:
            self.maybe_return("store_tickets", row, day, amount, items, p)

    # -- 5. Défaut 3 : retours qui arrivent plusieurs jours après -------------

    def maybe_return(self, source: str, sale: dict, day: date, amount: float, items: int,
                     p: Person | None = None) -> None:
        rng, a = self.rng, self.args
        if rng.random() >= a.return_rate:
            return
        return_day = day + timedelta(days=rng.randint(1, a.max_return_delay))
        if return_day > self.end:
            return  # le retour arrivera après la période simulée
        returned_items = rng.randint(1, items)
        refund = round(amount * returned_items / items, 2)
        ret = dict(sale)
        ret["transaction_type"] = "RETURN"
        ret["items_count"] = returned_items
        ret["amount_eur"] = f"{-refund:.2f}"
        if source == "web_orders":
            ret["order_id"] = self.next_id("WR-")
            ret["original_order_id"] = sale["order_id"]
            ret["order_ts"] = random_time(rng, return_day, 0, 24).isoformat(sep=" ")
        else:
            ret["ticket_id"] = self.next_id(f"R-{sale['store_id']}-", 6)
            ret["original_ticket_id"] = sale["ticket_id"]
            ret["ticket_ts"] = random_time(rng, return_day, 9, 20).isoformat(sep=" ")
        self.rows[source][return_day].append(ret)
        self.log_defect("late_return", p, return_day,
                        f"{source} : retour de {(return_day - day).days} jours")

    # -- 6. Navigation sur le site --------------------------------------------

    def add_sessions(self, p: Person, account: str, order_ts: datetime, order_id: str) -> None:
        rng = self.rng
        # Un même navigateur (cookie) par personne et par compte
        key = (p.person_id, account)
        if key not in self.cookies:
            self.cookies[key] = f"anon-{rng.randint(0, 10**10 - 1):010d}"
        anonymous_id = self.cookies[key]
        # 0 à 2 visites sans achat dans les jours précédents, puis la visite d'achat
        for _ in range(rng.randint(0, 2)):
            ts = order_ts - timedelta(days=rng.randint(1, 5), minutes=rng.randint(0, 600))
            if ts.date() >= self.start:
                self.add_session(ts, anonymous_id, account if rng.random() < 0.5 else "", "")
        self.add_session(order_ts - timedelta(minutes=rng.randint(3, 40)), anonymous_id, account, order_id)

    def add_session(self, ts: datetime, anonymous_id: str, account: str, order_id: str) -> None:
        rng = self.rng
        self.rows["web_sessions"][ts.date()].append({
            "session_id": self.next_id("SES-", 8), "anonymous_id": anonymous_id,
            "web_account_id": account, "session_start": ts.isoformat(sep=" "),
            "device": rng.choices(["mobile", "desktop", "tablet"], weights=[60, 32, 8])[0],
            "pages_viewed": rng.randint(2, 25) if order_id else rng.randint(1, 12),
            "order_id": order_id,
        })

    def generate_anonymous_sessions(self) -> None:
        rng = self.rng
        for day in self.days:
            for _ in range(rng.randint(self.args.n_persons // 20, self.args.n_persons // 10)):
                anonymous_id = f"anon-{rng.randint(0, 10**10 - 1):010d}"
                self.add_session(random_time(rng, day, 0, 24), anonymous_id, "", "")

    # -- 7. Écriture des fichiers ---------------------------------------------

    def write(self) -> None:
        out, a = Path(self.args.output), self.args
        if out.exists():
            shutil.rmtree(out)
        n_files = 0
        for source, columns in COLUMNS.items():
            for day in self.days:
                rows = sorted(self.rows[source][day], key=lambda r: list(r.values())[0])
                # Défaut supplémentaire : quelques lignes envoyées en double
                duplicated = []
                for row in rows:
                    duplicated.append(row)
                    if source != "crm_customers" and self.rng.random() < a.duplicate_rate:
                        duplicated.append(row)
                        self.log_defect("duplicate_row", None, day, f"{source} : {list(row.values())[0]}")
                folder = out / source / f"date={day.isoformat()}"
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"{source}_{day.strftime('%Y%m%d')}.csv"
                with path.open("w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=columns)
                    writer.writeheader()
                    writer.writerows(duplicated)
                n_files += 1

        truth = out.parent / "truth"
        if truth.exists():
            shutil.rmtree(truth)
        truth.mkdir(parents=True)
        self.write_csv(truth / "person_map.csv", ["source", "source_key", "person_id"], self.truth)
        self.write_csv(truth / "defects_log.csv", ["defect", "person_id", "date", "detail"], self.defects_log)
        print(f"{n_files} fichiers écrits dans {out}")
        print(f"Vérité terrain et journal des défauts écrits dans {truth}")

    @staticmethod
    def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def summary(self, persons: list[Person]) -> None:
        print("\nRésumé")
        print(f"  personnes réelles      : {len(persons)}")
        for source in COLUMNS:
            total = sum(len(r) for r in self.rows[source].values())
            print(f"  lignes {source:<16}: {total}")
        counts = defaultdict(int)
        for d in self.defects_log:
            counts[d["defect"]] += 1
        print("Défauts injectés")
        for defect, n in sorted(counts.items()):
            print(f"  {defect:<22}: {n}")

    def run(self) -> None:
        persons = self.create_persons()
        self.inject_person_defects(persons)
        self.generate_crm(persons)
        self.generate_purchases(persons)
        self.generate_anonymous_sessions()
        self.write()
        self.summary(persons)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Génère les données synthétiques du projet Client 360.")
    parser.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 6, 1),
                        help="premier jour simulé (défaut : 2026-06-01)")
    parser.add_argument("--days", type=int, default=183,
                        help="nombre de jours simulés (défaut : 183, soit 6 mois, pour pouvoir mesurer le réachat à 90 jours)")
    parser.add_argument("--n-persons", type=int, default=3000, help="nombre de personnes réelles (défaut : 3000)")
    parser.add_argument("--seed", type=int, default=42, help="graine aléatoire : même graine = mêmes données")
    parser.add_argument("--output", default="data/output", help="dossier de sortie des fichiers sources")
    # Réglage des défauts
    parser.add_argument("--email-variant-rate", type=float, default=0.15,
                        help="défaut 1 : part des commandes web avec un e-mail mal saisi (défaut : 0.15)")
    parser.add_argument("--second-email-rate", type=float, default=0.05,
                        help="défaut 1 : part des clients web avec un deuxième e-mail et compte (défaut : 0.05)")
    parser.add_argument("--contact-change-rate", type=float, default=0.05,
                        help="défaut 2 : part des clients qui changent de téléphone et d'adresse (défaut : 0.05)")
    parser.add_argument("--return-rate", type=float, default=0.08,
                        help="défaut 3 : part des achats suivis d'un retour (défaut : 0.08)")
    parser.add_argument("--max-return-delay", type=int, default=21,
                        help="défaut 3 : délai maximal d'arrivée d'un retour, en jours (défaut : 21)")
    parser.add_argument("--erasure-count", type=int, default=5,
                        help="défaut 4 : nombre de demandes d'effacement (défaut : 5)")
    parser.add_argument("--duplicate-rate", type=float, default=0.005,
                        help="part des lignes envoyées en double dans un fichier (défaut : 0.005)")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.days < 30:
        raise SystemExit("--days doit valoir au moins 30 jours")
    Generator(args).run()
