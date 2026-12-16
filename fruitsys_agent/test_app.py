import io
from types import SimpleNamespace
from transcription import Cells, Transcript, interpret
import json
import unittest
from unittest.mock import patch
from PIL import Image
import app
from ledger import Line, Sheet, reconcile, calculate


def beer(value='12', name='Beer'):
    return Line(name=name, unit='L', written=value, formula='20 + 1 - 10', note='')


def photo():
    data = io.BytesIO()
    Image.new('RGB', (40, 30)).save(data, 'PNG')
    data.seek(0)
    return data, 'test.png'


class Tests(unittest.TestCase):
    def test_math(self):
        self.assertEqual(calculate('(1.5 + 2.5) * 3 / 2'), 6)
        for bad in ['1/0', '2**12', 'x', '1//2']:
            self.assertIsNone(calculate(bad))
        r = reconcile([beer()], [beer('10','Lager')], {'beer':'lager'})[0]
        self.assertEqual((r['error'], r['delta'], r['pct']), (1, 2, 20))

    def test_edge_cases(self):
        self.assertIsNone(reconcile([beer()], [beer('0')], {})[0]['pct'])
        rows = reconcile([beer(), beer()], [beer()], {})
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["delta"] == 0 for r in rows))
        self.assertEqual(len(reconcile([beer()], [beer(name="Wine")], {})), 1)

    def test_requests(self):
        client = app.app.test_client()
        self.assertEqual(client.get('/').status_code, 200)
        with client.session_transaction() as session:
            token = session['token']
        day = '2026-12-10'
        def post(selected=day):
            return client.post('/', data=dict(token=token, day=selected, first=photo(), second=photo()))
        config = json.loads((app.ROOT / 'config.json').read_text())
        config['report']['enabled'] = True
        config['units'].update(Beer=['L','L'], Unlisted=['L','L'])
        with patch.dict('os.environ', OPENAI_API_KEY='fake'), patch.object(app, 'OpenAI') as ai, \
                patch.object(app, 'fetch_report', return_value=([beer('10')], [], '')) as fetch, \
                patch.object(app.Path, 'read_text', return_value=json.dumps(config)):
            parse = ai.return_value.__enter__.return_value.responses.parse
            def page(name):
                row = Cells(name=name, opening='20', delivery='1', total=None,
                            closing='10', written='12', price=None, amount=None)
                return Transcript(day=day, rows=[row], subtotal=None)
            pages = [page('Beer'), page('Unlisted')]
            parse.side_effect = lambda **kwargs: SimpleNamespace(output_parsed=pages[(parse.call_count-1)%2])
            response = post('')
            self.assertEqual(fetch.call_args.args[1].isoformat(), day)
            self.assertIn(b'20%', response.data)
            self.assertIn(b'<th>FruitSys</th>', response.data)
            self.assertIn(b'<b>10 L</b></td>', response.data)
            self.assertNotIn(b'<th>Calculated', response.data)
            self.assertNotIn(b'<th>Check', response.data)
            self.assertIn('<div>Hibás fogyás</div>'.encode(), response.data)
            self.assertIn('0 L</b><div>Nem található'.encode(), response.data)
            self.assertLess(response.data.index(b'<b>Beer'), response.data.index(b'<b>Unlisted'))
            self.assertEqual(parse.call_count, 2)
            for call in parse.call_args_list:
                self.assertEqual(len(call.kwargs['input'][0]['content']), 1)
                self.assertIs(call.kwargs['text_format'], Transcript)
                self.assertEqual(call.kwargs['model'], config['model'])
                self.assertEqual(call.kwargs['input'][0]['content'][0]['detail'], config['image_detail'])
            for page_data in pages:
                page_data.rows[0].written = '0'
            response = post()
            self.assertIn(b'<b>Beer', response.data)
            self.assertNotIn(b'<b>Unlisted', response.data)
            fetch.return_value = ([beer('0')], [], '')
            response = post()
            self.assertIn('Minden tételnél nulla a fogyás'.encode(), response.data)
            self.assertNotIn(b'<b>Beer', response.data)
            pages[0].rows[0].written = '1'
            self.assertIn(b'<b>Beer', post().data)
            fetch.side_effect = ValueError()
            response = post()
            self.assertIn(b'A FruitSys nem', response.data)
            self.assertIn(b'<b>Unlisted', response.data)
            pages[1].day = '2026-12-11'
            self.assertIn(b'elmaradt', post().data)
            pages[1].rows.clear()
            with patch.object(app, 'interpret') as process:
                self.assertEqual(post().status_code, 502)
                process.assert_not_called()
            self.assertEqual(fetch.call_count, 5)

    def test_wine(self):
        wine = Line(name='Rosé', unit='wine_stock', written='2.35',
                    formula='3.45b - 1.10b', note='')
        self.assertIsNone(app.normalize(wine, {}).written)
        converted = app.normalize(wine, {'*': '0.75'})
        site = app.normalize(Line(name='Rosé', unit='dl', written='18.5',
                                  formula=None, note=''), {})
        r = reconcile([converted], [site], {})[0]
        self.assertEqual(converted.written, '1.85')
        self.assertEqual((r['error'], r['delta']), (0, 0))

    def test_december_spirits_page(self):
        from ledger import page_checks
        data = """
Jack 2.17+1-2.98 0.19 425 8075
Jameson 3.71-3.68 0.03 450 1350
JimBeam 2.14-1.92 0.22 350 7700
Bacardi 2.83-2.77 0.06 300 1800
Finlandia 6.21+1-5.96 1.25 300 37500
Beefeater 2.07-2.05 0.02 350 700
Bombay 1.75+1-1.98 0.77 425 32725
Palinka 3.06-3.02 0.04 475 1900
Premium 7.32-6.82 0.50 550 27500
Baileys 2.12-2.00 0.12 375 4500
Becherovka 1.87-1.47 0.40 350 14000
Jager 8.33-7.38 0.95 325 30875
Unicum 3.36+1-2.94 1.42 325 46150
Szilva 3.56-3.34 0.22 325 7150
Narancs 3.12-3.09 0.03 350 1050
Diplomatico 1.94-1.55 0.39 450 17550
Tubi 2.56-1.94 0.62 600 37200
Gyombersor 51-47 4 900 3600
Ropi 24-21 3 600 1800
Mogyi 25-21 4 800 3200
Stella 26-15 11 1000 11000"""
        lines = []
        for record in data.strip().splitlines():
            name, formula, written, price, amount = record.split()
            spirit = '.' in written
            lines.append(Line(name=name, formula=formula, written=written, price=price,
                              amount=amount, page=1, unit='L' if spirit else 'db',
                              price_unit='cl' if spirit else 'db', note=''))
        sheet = Sheet(day='12-11', lines=lines, page_totals=['297325'])
        self.assertEqual(next(page_checks(sheet))['delta'], 0)
        self.assertFalse(any(row['review'] for row in reconcile(lines, None, {})))
        lines[0].amount = '8070'
        self.assertEqual(next(page_checks(sheet))['delta'], 5)
        self.assertTrue(reconcile(lines, None, {})[0]['review'])

    def test_second_photo(self):
        from ledger import page_checks, normalize
        data = """
Leffe 59.10-55.2 3.9 3750 14625 L
IPA 35-27.6 7.4 2800 20720 L
Stella 106.60-81.3 25.3 2500 63250 L
Peroni 82.30+60-125.7 16.6 2900 48140 L
Borsodi 59-50 9 950 8550
Meggy 52-46 6 1500 9000
Staropramen 77-68 9 1200 10800
Pilsner 39+60-87 12 1300 15600
Staro 61-57 4 1200 4800
HB 61-58 3 1600 4800
Becks 53-50 3 1200 3600
Dreher 58+40-96 2 1000 2000
Gyumis 95+24-112 7 850 5950
House 27-26.4 0.6 550 3300 dl
Irsai 27.35b-23.50b 3.6 750 21375 dl 5625
Sauvignon 10.40b-10.25b 0.15 950 1425 dl 7125
Juice 32.20-29.5 2.7 250 6750 dl
Soft 898-838 60 850 51000
Coffee 214-7-195 12 650 7800
Lemonade - 40 1200 48000
Hugo - 2 850 1700
Mojito - 4 800 3200
Water 254-238 16 600 9600
Soda 60-46 14 650 9100
Tea 43-38 5 600 3000
Prosecco 7.10b-6.60b 0.25 950 2375 dl 7125"""
        lines = []
        for record in data.strip().splitlines():
            name, formula, written, price, amount, *units = record.split()
            lines.append(Line(name=name, formula=None if formula == '-' else formula,
                              written=written, price=price, amount=amount, page=2,
                              unit='wine_stock' if len(units)==2 else 'L' if units else 'db',
                              price_unit=units[0] if units else 'db', note='',
                              bottle_price=units[1] if len(units)==2 else None))
        photos = [normalize(x, {'*':'0.75'}) for x in lines]
        sources = dict(zip(map(id, photos), lines))
        rows = reconcile(photos, None, {}, sources)
        self.assertFalse(any(r['review'] for r in rows))
        self.assertEqual(sum(r['status']=='Value only' for r in rows), 3)
        self.assertEqual(sum(r['expected'] for r in rows), 380460)
        checks = list(page_checks(Sheet(day='12-11', lines=lines, page_totals=[None,None])))
        self.assertEqual(checks[1]['subtotal'], 380460)
        self.assertIsNone(checks[1]['delta'])
        lines[14].bottle_price = '5000'
        self.assertTrue(reconcile(photos, None, {}, sources)[14]['review'])

    def test_after_midnight(self):
        day = app.date(2026, 12, 31)
        pages = [(1, [(3, '2027-01-01 23:50:00', 'fogyas'),
                      (2, '2027-01-01 00:15:00', 'fogyas')]),
                 (2, [(1, '2026-12-31 00:10:00', 'fogyas')])]
        self.assertEqual(app.find_transaction(pages, day, 4), (1, 2))
        self.assertEqual(app.find_transaction(pages, app.date(2027, 1, 1), 4), (1, 3))
        self.assertEqual(app.find_transaction(pages, day, 0), (2, 1))
        for time in ('00:00:00', '03:59:59'):
            self.assertEqual(app.trading_day('2027-01-01 ' + time, 4), day)
        self.assertEqual(app.trading_day('2026-12-31 04:00:00', 4), day)
        pages[1][1].insert(0, (4, '2026-12-31 23:59:59', 'fogyas'))
        with self.assertRaisesRegex(app.ReportError, 'több'):
            app.find_transaction(pages, day, 4)

    def test_paper_order_and_missing_drink(self):
        items = [beer('11', 'Beer'), beer('3', 'Other'), beer('11', 'Beer')]
        rows = reconcile(items, [beer('11'), beer('2', 'Extra')], {})
        self.assertEqual([r['line'].name for r in rows], ['Beer', 'Other', 'Beer'])
        self.assertEqual([r['online'] for r in rows], [11, 0, 11])
        self.assertEqual(rows[1]['delta'], 3)
        self.assertTrue(rows[1]['missing'])
        self.assertIsNone(rows[1]['pct'])
        self.assertIsNone(reconcile(items, None, {})[1]['online'])
        self.assertIsNone(reconcile(items, [beer(), beer()], {})[0]['online'])

    def test_transcribed_stock(self):
        item = Line(name='Kávé', unit='db', opening='214', delivery='-7', total='206',
                    closing='195', written='12', formula=None, price='650',
                    price_unit='db', amount='7800', note='')
        row = reconcile([app.normalize(item, {})], [], {})[0]
        self.assertEqual((row['actual'], row['expected']), (11, 7800))
        self.assertEqual(set(row['flags']), {'total','written','delta'})
        self.assertIn('Hibás összesítés', row['status'])
        item.written = '11'
        item.amount = '7150'
        row = reconcile([app.normalize(item, {})], None, {})[0]
        self.assertEqual(set(row['flags']), {'total'})
        item.total = None
        row = reconcile([app.normalize(item, {})], None, {})[0]
        self.assertEqual(set(row['flags']), {'written'})
        item.amount = '7800'
        item.total = '207'
        item.written = '11'
        row = reconcile([app.normalize(item, {})], None, {})[0]
        self.assertIn('Hibás fogyás', row['status'])
        self.assertIn('Hibás érték', row['status'])
        wine = Line(name='Irsai', unit='wine_stock', opening='27.35', closing='23.5',
                    written='3.6', formula=None, price='750', price_unit='dl',
                    bottle_price='5625', amount='21375', note='')
        normal = app.normalize(wine, {'*':'0.75'})
        row = reconcile([normal], None, {}, {id(normal):wine})[0]
        self.assertEqual(str(row['actual']), '2.85')
        self.assertFalse(row['review'])

    def test_upload_orders(self):
        for reversed_order in (False, True):
            pages = [(['Martini', 'Jameson', 'Forralt bor'], '315475'),
                     (['HORDÓS IPA', 'Kávé'], '494820')]
            if reversed_order:
                pages.reverse()
            lines = [beer(name=name).model_copy(update={'page':i})
                     for i, (names, _) in enumerate(pages, 1) for name in names]
            sheet = Sheet(day='12-12', lines=lines, page_totals=[v for _, v in pages])
            labels, totals = app.order_sheets(sheet)
            self.assertEqual([x.name for x in sheet.lines],
                             ['Martini','Jameson','Forralt bor','HORDÓS IPA','Kávé'])
            self.assertEqual([x['written'] for x in totals], [315475,494820])
            self.assertEqual(labels[totals[0]['page']], 'Röviditalok')
            self.assertEqual(sheet.lines[0].page, 2 if reversed_order else 1)

    def test_december_names(self):
        aliases = json.loads((app.ROOT / 'config.json').read_text())['aliases']
        for name, target in [('CAPTAIN MORG', 'Captain Morgan gold'), ('HORDOS IPA','Borsodi IPA'),
                             ('DÚZSI ROSE','Dúzsi rosé cuvée'), ('GERE','Gere portugieser'),
                             ('Chardonnay','György Villa chardonnay'), ('Üveges üdítő','Coca Cola termékek')]:
            self.assertEqual(reconcile([beer(name=name)], [beer(name=target)], aliases)[0]['online'],12)
        self.assertTrue(reconcile([beer(name='FEHÉR NYÚL IPA')], [beer(name='Borsodi IPA')], aliases)[0]['missing'])

    def test_raw_transcription(self):
        def row(*values):
            return Cells(**dict(zip(Cells.model_fields, values)))
        spirits = Transcript(day='12.12.', subtotal='315.475-', rows=[
            row('FEHÉR NYÚL IPA','2',None,None,'1','1','2100','2100'),
            row('FEHÉR NYÚL PILS','1',None,None,'1','-','1850','-'),
            row('MENTES STELLA','15','24','39','38','1','1000','1000-')])
        wine = Transcript(day='12.12.', subtotal='494.820-', rows=[
            row('SZT IST. IRSAI','14,60','18','32,60','27,20','5,40','750,5625','31.125-')])
        config = json.loads((app.ROOT / 'config.json').read_text())
        sheet = interpret([spirits, wine], config['units'])
        self.assertEqual(sheet.day, '12-12')
        self.assertEqual(sheet.page_totals, ['315475','494820'])
        self.assertEqual([x.opening for x in sheet.lines], ['2','1','15','14.60'])
        self.assertEqual([x.delivery for x in sheet.lines], [None,None,'24','18'])
        self.assertEqual(spirits.rows[1].written, '-')
        self.assertEqual(sheet.lines[1].written, '0')
        self.assertEqual(sheet.lines[-1].bottle_price, '5625')
        self.assertEqual(sheet.lines[-1].unit, 'wine_stock')

    def test_date_on_either_page(self):
        def sheet_day(*dates):
            return interpret([Transcript(day=d, rows=[], subtotal=None) for d in dates], {}).day
        for other in (None, '?', '13.40.', '12. 9.'):
            self.assertEqual(sheet_day(other, '12.09.'), '12-09')
            self.assertEqual(sheet_day('12.09.', other), '12-09')
        self.assertEqual(sheet_day('2026. 12. 9.', '12.09.'), '2026-12-09')
        self.assertEqual(sheet_day('12.09.', '12.10.'), 'conflict')
        self.assertIsNone(sheet_day(None, '?'))

    def test_whole_percent(self):
        from decimal import Decimal
        for value, expected in [('12.49','12%'), ('12.5','13%'), ('-12.5','-13%'), ('-0.1','0%')]:
            self.assertEqual(app.whole_percent(Decimal(value)), expected)
        self.assertEqual(app.whole_percent(None), '—')

    def test_ginger_bottles(self):
        config = json.loads((app.ROOT / 'config.json').read_text())
        photo = beer('7', 'GYÖMBÉRSÖR')
        photo.unit = config['units']['Gyömbérsör'][0]
        report = beer('8', 'Gyömbér shot')
        report.unit = 'üveg'
        row = reconcile([app.normalize(photo, {})], [app.normalize(report, {})], config['aliases'])[0]
        self.assertEqual((row['online'], row['delta']), (8, -1))

    def test_sales_categories(self):
        from product_sales import category_counts
        config = json.loads((app.ROOT / 'config.json').read_text())
        categories = config['report']['sales_categories']
        sales = category_counts([
            ('Italok - Limonádék', '', '16'), ('', 'Bodzás limonádé', '6'),
            ('', 'Mangós limonádé', '4'), ('Alkoholok - Hugo', '', '14'),
            ('', 'Hugo spritz', '14'), ('Alkoholok - Mojito', '', '9'),
            ('', 'Mojito', '9')], categories)
        def item(name, qty):
            return Line(name=name, unit='db', written=str(qty), formula=None, note='')
        photos = [item('LIMONÁDÉ',16), item('Kávé',9), item('HUGO',14), item('MOJITO',9)]
        transactions = [item('Kávé',13), item('Hugo',99)]
        def expected(tx, product):
            return [r['online'] for r in app.compare_reports(photos, tx, product, config, {})]
        self.assertEqual(expected(transactions, sales), [16,13,14,9])
        self.assertEqual(expected(transactions, None), [None,13,None,None])
        self.assertEqual(expected(None, sales), [16,None,14,9])
        self.assertEqual(expected(transactions, []), [0,13,0,0])
        with self.assertRaises(ValueError):
            category_counts([], categories)

    def test_hungarian_interface(self):
        from decimal import Decimal
        client = app.app.test_client()
        html = client.get('/').get_data(as_text=True)
        for removed in ('PULTELSZÁMOLÁS', '<h1>Napi elszámolás', 'A lap tetején lévő dátum', 'FruitSys-összehasonlítás bekapcsolva'):
            self.assertNotIn(removed, html)
        self.assertIn('Fotózd le vagy töltsd fel mindkét oldalt tetszőleges sorrendben.', html)
        for label in ('lang="hu"', 'Fotózás', 'Feltöltés',
                      'Elszámolás ellenőrzése', 'Beolvassuk a két fotót'):
            self.assertIn(label, html)
        self.assertIn('A munkamenet lejárt', client.post('/').get_data(as_text=True))
        self.assertIn('Az oldal nem található', client.get('/missing').get_data(as_text=True))
        self.assertEqual(app.fmt(Decimal('12345.6')), '12\u00a0345,6')

    def test_significance_rules(self):
        rules = json.loads((app.ROOT / 'significance.json').read_text())

        def hidden(a, b, unit, settings=rules):
            line = beer().model_copy(update={'unit': 'db' if unit == 'db' else 'L',
                                             'price_unit': unit})
            return app.is_insignificant(dict(line=line, written=calculate(a), online=calculate(b)), settings)

        for unit, limit, over in [('db', '1', '1.01'), ('cl', '0.03', '0.031'), ('dl', '0.1', '0.101')]:
            with self.subTest(unit=unit):
                self.assertTrue(hidden(limit, '0', unit))
                self.assertTrue(hidden('0', limit, unit))
                self.assertFalse(hidden(over, '0', unit))
        for a, b in [('13', '20'), ('20', '13')]:
            self.assertFalse(hidden(a, b, 'db'))
            self.assertTrue(hidden(a, b, 'db', dict(rules, ratio_percent=64)))
        self.assertTrue(hidden('9', '10', 'L'))
        self.assertFalse(hidden('0', '0.03', 'L'))
        self.assertFalse(hidden('0', '1', 'db', dict(rules, tolerances={})))
        self.assertFalse(hidden('1', None, 'db'))

    def test_significance_switch(self):
        client = app.app.test_client()
        self.assertEqual(client.get('/').status_code, 200)
        self.assertEqual(client.get('/reszletes').status_code, 404)
        with client.session_transaction() as session:
            token = session['token']
        names = ['Above','Below','AlmostUp','AlmostDown','Equal','Missing']
        lines = [beer(q, n) for n,q in zip(names,['16','6.5','15','6.501','10','1'])]
        sheet = Sheet(day='2026-12-12', lines=lines)
        with patch.dict('os.environ', OPENAI_API_KEY='fake'), patch.object(app,'extract',return_value=[]), \
                patch.object(app,'interpret',return_value=sheet), \
                patch.object(app,'fetch_report',return_value=([beer('10',n) for n in names[:-1]], [], '')):
            def post(path):
                return client.post(path,data=dict(token=token,first=photo(),second=photo())).get_data(as_text=True)
            html = post('/')
            self.assertIn('role="switch" aria-checked="true"', html)
            self.assertIn('Csak jelentős eltérések', html)
            self.assertNotIn('/reszletes', html)
            for name in names:
                self.assertIn(f'<b>{name}</b>', html)
                attrs = html.split(f'<b>{name}</b>')[0].rsplit('<tr data-item', 1)[1]
                self.assertEqual('data-small' in attrs, name in ('AlmostUp','AlmostDown','Equal'))

    def test_total_display(self):
        from ledger import page_checks
        from flask import render_template
        lines = [beer().model_copy(update={'page':i, 'amount':'500'}) for i in (1,2)]
        def render(first, second):
            sheet = Sheet(day='12-12', lines=lines, page_totals=[first,second])
            with app.app.test_request_context():
                return render_template('ledger.html', rows=[], totals=list(page_checks(sheet)),
                                       day='2026. 12. 12.', labels={})
        good = render('599','401')
        self.assertIn('✓', good)
        self.assertIn('Helyes végösszegek', good)
        self.assertNotIn('500 Ft', good)
        bad = render('600','400')
        self.assertEqual(bad.count('✕'), 2)
        self.assertIn('Felírt végösszeg: 600 Ft', bad)
        self.assertIn('Számított végösszeg: 500 Ft', bad)
        self.assertNotIn('Helyes végösszegek', bad)
        self.assertIn('nem ellenőrizhető', render(None,'500'))

    def test_bottled_wine_dash(self):
        for text in ('-,15', '−0,15', '-0.15', '0,15'):
            wine = Cells(name='Chardonnay', opening='4,65', delivery=None, total=None,
                         closing='4,50', written=text, price='900,6750', amount='1350')
            house = wine.model_copy(update=dict(name='House', price='550', delivery='-,30', written='-,15'))
            sheet = interpret([Transcript(day=None, rows=[wine, house], subtotal=None)],
                              {'House': ['L', 'dl']})
            source, other = sheet.lines
            self.assertEqual(source.written, '0.15')
            self.assertEqual((other.delivery, other.written), ('-0.30', '-0.15'))
            line = app.normalize(source, {'*': '0.75'})
            row = reconcile([line], None, {}, {id(line): source})[0]
            self.assertEqual(row['expected'], 1350)
            self.assertFalse(row['review'])

    def test_deployment_hosts(self):
        client = app.app.test_client()
        for host in ('stand.zoldangyalvendeglo.hu', 'localhost', '127.0.0.1'):
            self.assertEqual(client.get('/', base_url=f'https://{host}').status_code, 200)
        self.assertEqual(client.get('/', base_url='https://untrusted.example').status_code, 400)

    def test_browser_failure_logging(self):
        exc = Exception("BrowserType.launch: Executable doesn't exist at /private/path\npassword=demo")
        with patch.object(app, '_fetch_report', side_effect=exc), self.assertLogs(app.app.logger) as logs:
            with self.assertRaises(app.ReportError):
                app.fetch_report({}, app.date.today())
        message = logs.output[0]
        self.assertIn('BrowserType.launch', message)
        self.assertIn('Chromium executable missing', message)
        self.assertNotIn('private', message)
        self.assertNotIn('demo', message)
