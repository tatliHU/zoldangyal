import re

from ledger import Line, number, product_key

MONTHS = 'január február március április május június július augusztus szeptember október november december'.split()
SHORT = 'jan febr márc ápr máj jún júl aug szept okt nov dec'.split()


def select_day(page, day):
    from playwright.sync_api import expect

    calendar = page.locator('#munkanapvalasztas')
    title = calendar.locator('#honapcim')
    year, month = title.inner_text().strip().split()
    offset = (int(year.rstrip('.')) - day.year) * 12 + MONTHS.index(month.lower()) + 1 - day.month
    if offset < 0:
        raise ValueError('Future business day')
    for _ in range(offset):
        old = title.inner_text()
        calendar.locator('td[onclick="munkanapvissza()"]').click()
        expect(title).not_to_have_text(old)
    expect(title).to_have_text(f'{day.year}. {MONTHS[day.month-1].capitalize()}')
    cell = calendar.locator('td.a[vanmunkanap="true"]:visible').filter(
        has_text=re.compile(rf'^\s*{day.day}\s*$'))
    cell.click(timeout=5000)
    selected = calendar.locator('b').filter(has_text=re.compile(
        rf'^\s*{day.year}\.\s*{SHORT[day.month-1]}\.?\s*0?{day.day}\.\s*$', re.I))
    expect(selected).to_be_visible()
    return selected


def category_counts(data, categories):
    if not any(category for category, _, _ in data):
        raise ValueError('Missing product report categories')
    counts = []
    for drink, category in categories.items():
        values = [str(qty).strip().replace(',', '.') for label, name, qty in data
                  if not name and product_key(label or '') == product_key(category)]
        if len(values) > 1 or (values and number(values[0]) is None):
            raise ValueError('Ambiguous product report quantity')
        if values:
            counts.append(Line(name=drink, written=values[0], unit='db', formula=None, note=''))
    return counts


def read_sales(page, day, categories):
    from playwright.sync_api import expect

    page.goto('https://cloud.fruitsys.hu/raktar/stat_termek.php', wait_until='networkidle')
    if page.evaluate("$('#dateswitch').data('kendoDropDownList').text()") != 'Munkanap':
        raise ValueError('Expected single business day mode')
    selected = select_day(page, day)
    page.locator('#request').click()
    page.wait_for_selector('#termekgrid tbody tr[data-uid]')
    page.wait_for_load_state('networkidle')
    expect(selected).to_be_visible()
    data = page.evaluate("""() => {
        const ds = $('#termekgrid').data('kendoGrid').dataSource;
        if (ds.total() > ds.data().length) return [];
        return ds.data().toJSON().map(x => [x.katnev, x.nev, x.darab]);
    }""")
    return category_counts(data, categories)
