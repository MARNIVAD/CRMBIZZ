"""Fill the database with demo data: 3 businesses, each with 15 clients and 10 invoices.

Run from the backend directory (it writes to the database named in backend/.env):

    python -m scripts.seed_demo            # asks before replacing existing demo data
    python -m scripts.seed_demo --yes      # replaces existing demo data without asking

Tenant isolation: every client, invoice and user is written with the business_id of its own business.
Only the demo businesses (matched by DEMO_NAMES) are ever removed; real businesses are never touched.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select

from app.core.database import async_session_factory, engine
from app.models.business import Business
from app.models.client import Client, ClientSource, ClientStatus
from app.models.invoice import Invoice, InvoiceStatus, Provider
from app.models.user import User, UserRole

DEMO_NAMES = ("Барбершоп Бритва", "Кофейня Утро", "Автосервис")
# Telegram ids far above any real account, so demo owners never collide with a real one.
DEMO_OWNER_IDS = (900_000_001, 900_000_002, 900_000_003)
CLIENTS_PER_BUSINESS = 15
INVOICES_PER_BUSINESS = 10
# Statuses the model really has. The model has no "overdue" status, so none is generated (see DEMO_NOTE).
INVOICE_STATUSES = (InvoiceStatus.PAID, InvoiceStatus.PENDING, InvoiceStatus.FAILED)

FIRST_NAMES = ("Анна", "Игорь", "Мария", "Сергей", "Ольга", "Дмитрий", "Елена", "Андрей", "Наталья", "Павел")
LAST_NAMES = ("Иванова", "Петров", "Смирнова", "Кузнецов", "Попова", "Васильев", "Соколова", "Михайлов")

DEMO_NOTE = (
    "Demo data. Invoice statuses are the model's own (paid, pending, failed): the model has no 'overdue' status. "
    "Clients have no e-mail field in the model, so no e-mail is stored."
)


def _demo_client(rng: random.Random, index: int, business_index: int) -> dict[str, object]:
    """One client. The phone is unique inside its business (built from the business and client index)."""
    return {
        "first_name": rng.choice(FIRST_NAMES),
        "last_name": rng.choice(LAST_NAMES),
        # +7900 + business digit + 7-digit client index: unique within one business, valid for the API format.
        "phone": f"+7900{business_index + 1}{index + 1:07d}",
        "telegram_id": 800_000_000 + business_index * 100 + index,
        "last_visit": date.today() - timedelta(days=rng.randint(0, 120)),
        "status": rng.choice((ClientStatus.ACTIVE, ClientStatus.ACTIVE, ClientStatus.VIP, ClientStatus.CHURNED)),
    }


async def _demo_businesses(session) -> list[Business]:  # type: ignore[no-untyped-def]
    return list(await session.scalars(select(Business).where(Business.name.in_(DEMO_NAMES))))


async def _business_count(session) -> int:  # type: ignore[no-untyped-def]
    return int(await session.scalar(select(func.count()).select_from(Business)) or 0)


async def _delete_demo(session) -> None:  # type: ignore[no-untyped-def]
    """Remove only the demo businesses: their users first, then the businesses (clients and invoices cascade)."""
    demo_ids = [b.id for b in await _demo_businesses(session)]
    if not demo_ids:
        return
    await session.execute(delete(User).where(User.business_id.in_(demo_ids)))
    await session.execute(delete(Business).where(Business.id.in_(demo_ids)))


async def _seed(session, rng: random.Random) -> None:  # type: ignore[no-untyped-def]
    for business_index, name in enumerate(DEMO_NAMES):
        business = Business(id=uuid.uuid4(), owner_telegram_id=DEMO_OWNER_IDS[business_index], name=name)
        session.add(business)
        await session.flush()  # business.id must exist before the rows below reference it

        # The owner account: without it the API and the bot would not see this business as owned.
        session.add(
            User(
                telegram_id=DEMO_OWNER_IDS[business_index],
                role=UserRole.BUSINESS_OWNER,
                business_id=business.id,
                is_first_launch=False,
            )
        )

        for index in range(CLIENTS_PER_BUSINESS):
            data = _demo_client(rng, index, business_index)
            session.add(
                Client(
                    business_id=business.id,
                    source=ClientSource.MANUAL.value,
                    qr_token=uuid.uuid4().hex,
                    promo_code=f"D{business_index}{index:03d}"[:16],
                    **data,
                )
            )

        for index in range(INVOICES_PER_BUSINESS):
            status = INVOICE_STATUSES[index % len(INVOICE_STATUSES)]
            paid = status is InvoiceStatus.PAID
            session.add(
                Invoice(
                    business_id=business.id,
                    provider=Provider.BANK_TRANSFER_VIETNAM.value,
                    tariff="start",
                    period_days=30,
                    amount=Decimal(rng.randint(500, 5000)),
                    currency="RUB",
                    status=status,
                    paid_at=date.today() if paid else None,
                )
            )
        await session.flush()


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--yes", action="store_true", help="replace existing demo data without asking")
    parser.add_argument("--seed", type=int, default=42, help="random seed: the same seed gives the same data")
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)

    print(DEMO_NOTE)
    async with async_session_factory() as session:
        total = await _business_count(session)
        demo = await _demo_businesses(session)
        if total > 0:
            print(f"The database already has {total} business(es), {len(demo)} of them demo.")
            if not args.yes:
                answer = input("Replace the demo businesses and seed again? [y/N] ").strip().lower()
                if answer not in ("y", "yes", "д", "да"):
                    print("Nothing changed.")
                    await engine.dispose()
                    return 0
            await _delete_demo(session)
            await session.commit()

    async with async_session_factory() as session:
        await _seed(session, rng)
        await session.commit()

    async with async_session_factory() as session:
        for name in DEMO_NAMES:
            business = await session.scalar(select(Business).where(Business.name == name))
            if business is None:
                print(f"ERROR: {name} was not created")
                await engine.dispose()
                return 1
            clients = await session.scalar(select(func.count()).select_from(Client).where(Client.business_id == business.id))
            invoices = await session.scalar(select(func.count()).select_from(Invoice).where(Invoice.business_id == business.id))
            print(f"{name}: clients={clients} invoices={invoices}")
    await engine.dispose()
    return 0


def main() -> None:
    sys.exit(asyncio.run(_main(sys.argv[1:])))


if __name__ == "__main__":
    main()
