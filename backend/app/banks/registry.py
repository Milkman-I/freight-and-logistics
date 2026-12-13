from app.banks.bank_africa import BankAfricaRail
from app.banks.bank_au import BankAURail
from app.banks.bank_br_pix import BankBrPixRail
from app.banks.bank_ch import BankCHRail
from app.banks.bank_co_breb import BankCoBrebRail
from app.banks.bank_mena import BankMenaRail
from app.banks.bank_mexico import BankMexicoRail
from app.banks.bank_sepa import BankSEPARail
from app.banks.bank_swift import BankSwiftRail
from app.banks.bank_uk import BankUKRail
from app.banks.bank_us import BankUSRail
from app.banks.base import BaseBankRail, GenericBankRail

_CANONICAL_BANKS: tuple[BaseBankRail, ...] = (
    BankUSRail(),
    BankSEPARail(),
    BankUKRail(),
    BankMenaRail(),
    BankAURail(),
    BankMexicoRail(),
    BankBrPixRail(),
    BankCoBrebRail(),
    BankAfricaRail(),
    BankSwiftRail(),
    BankCHRail(),
)

_REGISTRY: dict[str, BaseBankRail] = {}
for _bank in _CANONICAL_BANKS:
    _REGISTRY[_bank.schema] = _bank
    for _alias in _bank.aliases:
        _REGISTRY[_alias] = _bank


def get_bank_rail(schema: str) -> BaseBankRail:
    """Return the bank rail module for a Due schema, or a generic fallback."""
    key = (schema or "").strip().lower()
    return _REGISTRY.get(key) or GenericBankRail(schema)


def list_bank_rails() -> list[BaseBankRail]:
    """Return all 11 canonical bank rail modules."""
    return list(_CANONICAL_BANKS)
