"""Raw photo transcription and subsequent interpretation of Zöld Angyal forms."""
import re
from pydantic import BaseModel
from datetime import date
from ledger import Line, Sheet, product_key


class Cells(BaseModel):
    name: str
    opening: str | None
    delivery: str | None
    total: str | None
    closing: str | None
    written: str | None
    price: str | None
    amount: str | None


class Transcript(BaseModel):
    day: str | None
    rows: list[Cells]
    subtotal: str | None


def clean(value, money=False):
    if value is None:
        return None
    text = ''.join(value.split()).replace('−', '-').replace('–', '-').replace('—', '-')
    if not text:
        return None
    if text == '-':
        return '0'
    if money:
        text = text.rstrip('-,.').removesuffix('Ft').rstrip('-,.')
        if re.fullmatch(r'\d{1,3}([.,]\d{3})+', text):
            text = text.replace('.', '').replace(',', '')
    text = text.replace(',', '.')
    text = re.sub(r'^([+-]?)\.', r'\g<1>0.', text)
    return text if re.fullmatch(r'[+-]?\d+(?:\.\d+)?', text) else '?'


def read_date(raw):
    if not raw:
        return None
    match = re.fullmatch(r'\s*(?:(\d{4})[./-]\s*)?(\d{1,2})[./-]\s*(\d{1,2})\.?\s*', raw)
    if not match:
        return None
    year, month, day = match.groups()
    try:
        parsed = date(int(year or 2000), int(month), int(day))
    except ValueError:
        return None
    return parsed.isoformat() if year else parsed.strftime('%m-%d')


def interpret(pages, rules):
    dates = {read_date(page.day) for page in pages} - {None}
    if len(dates) == 2:
        short, full = sorted(dates, key=len)
        if len(short) == 5 and full.endswith('-' + short):
            dates.remove(short)
    day = 'conflict' if len(dates) > 1 else next(iter(dates), None)
    units = {product_key(name): pair for name, pair in rules.items()}
    lines = []
    for index, page in enumerate(pages, 1):
        for row in page.rows:
            price_text = row.price or ''
            dual = re.fullmatch(r'\s*(\d{3,4})\s*[,;/]\s*(\d{4,5})\s*', price_text)
            unit, basis = units.get(product_key(row.name), ('?', None))
            price, bottle = clean(price_text, money=True), None
            if dual:
                price, bottle = dual.groups()
                unit, basis = 'wine_stock', 'dl'
            amount = clean(row.amount, money=True)
            written = clean(row.written)
            if unit == "wine_stock" and written is not None:
                # A leading dash in bottled-wine Fogyás often stands for zero bottles.
                written = written.removeprefix("-")
            if written is None and amount == '0':
                written = '0'
            stock = {field: clean(getattr(row, field))
                     for field in ('opening', 'delivery', 'total', 'closing')}
            notes = []
            if unit == '?':
                notes.append('Ellenőrizd a mértékegységet')
            if '?' in [*stock.values(), written, price, amount]:
                notes.append('Nehezen olvasható kézírás')
            lines.append(Line(name=row.name, page=index, unit=unit, price_unit=basis,
                              price=price, bottle_price=bottle, amount=amount,
                              written=written, formula=None, note=', '.join(notes), **stock))
    return Sheet(day=day, lines=lines,
                 page_totals=[clean(page.subtotal, money=True) for page in pages])
