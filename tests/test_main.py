import json
import os
from pathlib import Path
import smtplib
import tempfile
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import main

PROFILE = json.loads((main.ROOT / 'profile.json').read_text(encoding='utf-8'))


def job(**changes):
    values = dict(title='Practicante backend Java', company='Ejemplo', url='https://example.com/1',
                  description='Java Spring Boot Docker', location='Colombia', salary='', published='',
                  source='Prueba', remote=True)
    values.update(changes)
    return main.Job(**values)


class MatchingTests(unittest.TestCase):
    def test_daily_search_budget_and_query_rotation(self):
        day = date(2026, 12, 1)
        queries = main.daily_google_queries(PROFILE, day)
        arch = json.loads((main.ROOT / 'arquitectura.json').read_text(encoding='utf-8'))
        portals, searches = set(), set()
        for n in range(31):
            current = day + timedelta(days=n)
            active = main.daily_portals(PROFILE, current)
            queries = main.daily_google_queries(PROFILE, current)
            self.assertLessEqual(len(active) + len(queries) + len(arch['queries']), 7)
            portals.update(p['name'] for p in active)
            searches.update(queries)
        self.assertEqual(searches, set(PROFILE['queries']))
        self.assertEqual(portals, {p['name'] for p in PROFILE['search_portals']})

    def test_reject_unpaid_and_senior(self):
        for change in ({'description': 'Práctica sin remuneración'}, {'description': 'Unpaid internship'},
                       {'title': 'Senior Java developer'}, {'title': 'Practicante de marketing'}):
            self.assertIsNone(main.evaluate(job(**change), PROFILE))

    def test_foreign_only_jobs_are_not_colombia(self):
        for change in ({'location': 'United States'}, {'location': 'Germany, Remote'},
                       {'description': 'Must reside in the US'}):
            self.assertIsNone(main.evaluate(job(**change), PROFILE))

    def test_unknown_location_and_salary_are_not_presented_as_confirmed(self):
        result = main.evaluate(job(location='Remote'), PROFILE)
        self.assertFalse(result['paid'])
        self.assertTrue(any('Colombia' in s for s in result['notes']))

    def test_old_ads_rejected(self):
        self.assertIsNone(main.evaluate(job(published='2020-01-01'), PROFILE))
        self.assertIsNone(main.evaluate(job(published='hace 4 meses'), PROFILE))
        self.assertIsNotNone(main.evaluate(job(published='hace 2 meses'), PROFILE))

    def test_duplicate_tracking_parameters_and_cross_source(self):
        a = job(url='https://example.com/1?utm_source=feed')
        b = job(url='https://other.com/vacancy')
        self.assertEqual(len(main.select([a, b], PROFILE, {})), 1)
        seen = {key: 'today' for key in a.keys}
        self.assertEqual(main.select([b], dict(PROFILE, include_seen=False), seen), [])
        panorama = main.select([b], PROFILE, seen)
        self.assertTrue(panorama[0][1]['already_sent'])

    def test_notified_only_does_not_drop_overflow(self):
        small = dict(PROFILE, max_results=1, include_seen=False)
        jobs = [job(company='A', url='https://example.com/a'), job(company='B', url='https://example.com/b')]
        first = main.select(jobs, small, {})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'seen.json'
            main.save_state(path, {}, first)
            seen = json.loads(path.read_text())
            self.assertEqual(len(main.select(jobs, small, seen)), 1)

    def test_email_failure_does_not_advance_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'profile.json').write_text(json.dumps(PROFILE))
            (root / 'data').mkdir()
            (root / 'data/seen.json').write_text('{}')
            with patch.object(main, 'ROOT', root), patch.object(main, 'remotive', return_value=[job()]), \
                 patch.object(main, 'additional_providers', return_value=[]), \
                 patch.object(main, 'send_email', side_effect=smtplib.SMTPException('failed')), \
                 patch.dict(os.environ, {'SERPAPI_KEY': ''}), patch('sys.argv', ['main.py', '--send']):
                with self.assertRaises(smtplib.SMTPException):
                    main.main()
            self.assertEqual(json.loads((root / 'data/seen.json').read_text()), {})

    def test_all_sources_failed_does_not_send_empty_success(self):
        with patch.object(main, 'remotive', side_effect=OSError('offline')), \
             patch.object(main, 'additional_providers', return_value=[]), \
             patch.object(main, 'send_email') as send, patch.dict(os.environ, {'SERPAPI_KEY': ''}), \
             patch('sys.argv', ['main.py', '--send']):
            with self.assertRaises(ValueError):
                main.main()
            send.assert_not_called()

    def test_two_recipients_and_default_ssl_port(self):
        env = {'SMTP_HOST': 'smtp.example.com', 'SMTP_USER': 'sender@example.com', 'SMTP_PASSWORD': 'secret',
               'MAIL_TO': 'one@example.com,two@example.com', 'SMTP_PORT': ''}
        with patch.dict(os.environ, env), patch.object(main.smtplib, 'SMTP_SSL') as smtp:
            smtp.return_value.__enter__.return_value.send_message.return_value = {}
            main.send_email('Subject\nBody', '<p>Body</p>')
            self.assertEqual(smtp.call_args.args[1], 465)
            self.assertEqual(smtp.return_value.__enter__.return_value.send_message.call_args.kwargs['to_addrs'],
                             ['one@example.com', 'two@example.com'])

    def test_html_is_escaped(self):
        j = job(title='Practicante backend <script>alert(1)</script>')
        _, html = main.render([(j, main.evaluate(j, PROFILE))], [], 'DEMO')
        self.assertNotIn('<script>', html)


if __name__ == '__main__':
    unittest.main()
