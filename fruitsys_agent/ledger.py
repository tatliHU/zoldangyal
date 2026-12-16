import ast
import re
import unicodedata
from decimal import Decimal, DecimalException
from pydantic import BaseModel


class Line(BaseModel):
    name: str
    unit: str
    written: str | None
    formula: str | None
    note: str
    opening: str | None = None
    delivery: str | None = None
    total: str | None = None
    closing: str | None = None
    page: int | None = None
    price: str | None = None
    bottle_price: str | None = None
    price_unit: str | None = None
    amount: str | None = None


class Sheet(BaseModel):
    day: str | None
    lines: list[Line]
    page_totals: list[str | None] | None = None


def number(value):
    if value is None or not re.fullmatch(r'[+-]?\d{1,15}(?:\.\d{1,10})?', value.strip()):
        return None
    return Decimal(value.strip())


def calculate(formula):
    if not formula or not re.fullmatch(r'[0-9. +*/()-]{1,160}', formula):
        return None

    def visit(node):
        if isinstance(node, ast.Constant):
            return number(ast.get_source_segment(formula, node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -visit(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
        raise ValueError

    try:
        formula = formula.strip()
        return visit(ast.parse(formula, mode='eval').body)
    except (SyntaxError, ValueError, TypeError, DecimalException):
        return None


def product_key(name):
    text = unicodedata.normalize('NFD', name.casefold())
    return ''.join(ch for ch in text if ch.isalnum() or ch == '%')


def order_sheets(sheet):
    """Keep row order and source photo IDs, displaying spirits first when identified."""
    spirits = {'martini', 'jackdaniels', 'jameson', 'jimbeam', 'finlandia', 'unicum'}
    beer = {'hordosleffe', 'hordosipa', 'hordosstella', 'hordosperoni', 'borsodi', 'pilsner'}
    names = {i: {product_key(line.name) for line in sheet.lines if line.page == i}
             for i in (1, 2)}
    labels = {}
    for page, products in names.items():
        if products & spirits and not products & beer:
            labels[page] = 'Röviditalok'
        elif products & beer and not products & spirits:
            labels[page] = 'Sörök, borok és üdítők'
    order = [2, 1] if labels.get(2) == 'Röviditalok' and labels.get(1) == 'Sörök, borok és üdítők' else [1, 2]
    rank = {page: index for index, page in enumerate(order)}
    sheet.lines.sort(key=lambda line: rank.get(line.page, 2))
    totals = sorted(page_checks(sheet), key=lambda t: rank.get(t['page'], 2))
    return labels, totals


def reconcile(lines, report, aliases, originals=None):
    mapping = {product_key(k): product_key(v) for k, v in aliases.items()}
    def key(item):
        name = product_key(item.name)
        return mapping.get(name, name), item.unit.strip().casefold()

    site = {}
    for item in report or []:
        site.setdefault(key(item), []).append(item)
    result = []
    for photo in lines:
        name, unit = key(photo)
        matches = site.get((name, unit), [])
        web = matches[0] if len(matches) == 1 else None
        missing = report is not None and not any(k[0] == name for k in site)
        source = (originals or {}).get(id(photo), photo)
        written = number(photo.written)
        actual = calculate(photo.formula)
        online = number(web.written) if web else Decimal(0) if missing else None
        def diff(x, y):
            return x-y if None not in (x, y) else None
        error, delta = diff(written, actual), diff(written, online)
        issues = []
        flags = {}

        def flag(field, message):
            issues.append(message)
            flags[field] = message

        amount = number(photo.amount) if photo else None
        expected = None
        if photo and (photo.amount is not None or photo.price is not None):
            price = number(photo.price)
            basis = (photo.price_unit or '').lower()
            factor = VOLUME.get(basis) if photo.unit == 'L' else None
            if photo.unit == basis == 'db':
                factor = Decimal(1)
            if source.unit == 'wine_stock' and written is not None:
                raw = number(source.written)
                bottle = number(source.bottle_price)
                if raw is not None and factor and price is not None:
                    if not int(raw) or bottle is not None:
                        expected = int(raw) * (bottle or 0) + (raw % 1) * price / factor
            elif factor and price is not None and written is not None:
                expected = written * price / factor
            if expected is None or amount is None:
                flag('amount', 'Ellenőrizd az értéket')
            elif amount != expected:
                flag('amount', 'Hibás érték')
        if photo.total is not None:
            opening = number(photo.opening)
            delivery = number(photo.delivery or '0')
            total = number(photo.total)
            if None in (opening, delivery, total):
                flag('total', 'Ellenőrizd az összesítést')
            elif opening + delivery != total:
                flag('total', 'Hibás összesítés')
        if error is None:
            if not photo.formula and written is not None and expected == amount and amount is not None:
                issues.append('Value only' if written else 'No sales')
            else:
                flag('written', 'Ellenőrizd a lapot')
        elif error:
            flag('written', 'Hibás fogyás')
        if report is not None:
            if len(matches) > 1:
                flag('online', 'Több találat a FruitSysben')
            elif not matches and not missing:
                flag('online', 'Ellenőrizd a FruitSys mértékegységét')
            elif web and online is None:
                flag('online', 'Ellenőrizd a FruitSys adatát')
            elif delta:
                flag('delta', 'Eltérés')
        result.append(dict(original=source, flags=flags, amount=amount, expected=expected, line=photo, missing=missing, photo=photo, web=web, written=written, actual=actual, error=error,
                           online=online, delta=delta,
                           pct=100*delta/online if online and delta is not None else None,
                           status=', '.join(issues) or ('Match' if web else 'Math OK'),
                           review=bool([i for i in issues if i not in ('Value only', 'No sales')] or photo.note)))
    return result


VOLUME = {'l': Decimal(1), 'dl': Decimal('.1'), 'cl': Decimal('.01'), 'ml': Decimal('.001')}


def is_insignificant(row, rules):
    if row['written'] is None or row['online'] is None:
        return False
    smaller, larger = sorted((row['written'], row['online']))
    if smaller * 100 > larger * rules['ratio_percent']:
        return True

    # Quantities are normalized to litres or pieces, but tolerances use pricing units.
    line = row['line']
    unit = (line.price_unit or line.unit).casefold()
    tolerance = rules['tolerances'].get(unit, 0)
    return larger - smaller <= tolerance * VOLUME.get(unit, 1)


def normalize(line, sizes):
    unit = line.unit.strip().casefold()
    size = number(str(sizes.get(line.name, sizes.get('*', ''))))
    mixed = unit == 'wine_stock'
    if mixed:
        unit = 'l'
    factor = VOLUME.get(unit, Decimal(1))

    def convert(raw):
        if not size or size <= 0 or number(raw) is None:
            raise ValueError
        bottles = Decimal(raw)
        return (int(bottles) * size + bottles % 1) / factor

    written, formula, note = line.written, line.formula, line.note
    try:
        if mixed and written is not None:
            written = format(convert(written), 'f')
        if formula and 'b' in formula:
            formula = re.sub(r'(\d+(?:\.\d+)?)b', lambda m: format(convert(m[1]), 'f'), formula)
    except ValueError:
        note += f' Ellenőrizd a palackméretet ({line.name}).'
        if mixed:
            written = None
        formula = None
    if unit in VOLUME:
        if number(written) is not None:
            written = format(number(written) * factor, 'f')
        if formula and factor != 1:
            formula = f'({formula}) * {factor}'
        unit = 'L'
    elif unit in ('pcs', 'count', 'piece', 'db', 'üveg', 'csésze', 'adag', 'darab', '1,3l (szóda)'):
        unit = 'db'
    stock = {}
    for field in ('opening', 'delivery', 'total', 'closing'):
        raw = getattr(line, field)
        if raw is not None and number(raw) is not None:
            try:
                raw = format((convert(raw) if mixed else number(raw)) * factor, 'f')
            except ValueError:
                raw = '?'
        stock[field] = raw
    if any(v is not None for v in stock.values()):
        formula = None
        # Check consumption against the written subtotal independently of its accuracy.
        subtotal = stock['total']
        if subtotal is None:
            opening = number(stock['opening'])
            delivery = number(stock['delivery'] or '0')
            if opening is not None and delivery is not None:
                subtotal = format(opening + delivery, 'f')
        if number(subtotal) is not None and number(stock['closing']) is not None:
            formula = f"{subtotal} - ({stock['closing']})"
    return line.model_copy(update=dict(unit=unit, written=written, formula=formula,
                                       note=note.strip(), **stock))


def page_checks(sheet):
    for page, total in enumerate(sheet.page_totals or [], 1):
        amounts = [number(row.amount) for row in sheet.lines if row.page == page]
        subtotal = sum(amounts) if amounts and None not in amounts else None
        written = number(total)
        delta = written - subtotal if None not in (written, subtotal) else None
        yield dict(page=page, written=written, subtotal=subtotal, delta=delta,
                   correct=delta is not None and abs(delta) < 100)
