import copy
import json
import unittest
from unittest.mock import patch

import main
import sources


class SourceTests(unittest.TestCase):
    def test_no_results_response_is_not_a_provider_failure(self):
        response = {'search_metadata': {'status': 'Success'},
                    'error': "Google hasn't returned any results for this query."}
        config = json.loads((main.ROOT / 'profile.json').read_text(encoding='utf-8'))['search_portals'][-1]
        fetch = unittest.mock.Mock(return_value=response)
        result = sources.portal_search(config, 'fake-key', fetch, main.Job, main.plain)
        self.assertEqual(result.jobs, [])
        self.assertIn('Sin coincidencias', result.warnings[0])
        with patch.object(main, 'fetch', return_value=response):
            self.assertEqual(main.google_jobs('test query', 'fake-key'), [])

    def test_real_provider_error_is_still_a_failure(self):
        response = {'error': 'Invalid API key'}
        with patch.object(main, 'fetch', return_value=response):
            with self.assertRaises(ValueError):
                main.google_jobs('test query', 'fake-key')
        with self.assertRaises(ValueError):
            sources.portal_search({'query': 'test query'}, 'fake-key', unittest.mock.Mock(return_value=response), main.Job, main.plain)

    def setUp(self):
        self.schema = {
            '@type': 'JobPosting', 'title': 'Practicante de desarrollo',
            'description': '<p>Python SQL, apoyo de sostenimiento, remoto desde Colombia.</p>',
            'hiringOrganization': {'name': 'Ejemplo'}, 'employmentType': 'INTERN',
            'jobLocationType': 'TELECOMMUTE',
            'applicantLocationRequirements': {'@type': 'Country', 'name': 'Colombia'},
            'baseSalary': {'currency': 'COP', 'value': {'minValue': 1500000, 'maxValue': 1800000, 'unitText': 'MONTH'}}
        }
        self.url = 'https://www.example.com/co/empleos/practicante-desarrollo-123'

    def test_jsonld_graph_and_fragmented_script(self):
        page = sources.Page()
        html = '<script type="application/ld+json">' + json.dumps({'@graph': [self.schema]}) + '</script>'
        page.feed(html[:70])
        page.feed(html[70:])
        self.assertEqual(list(sources.postings(page.schemas)), [self.schema])

    def test_schema_extracts_actual_remote_country_currency_and_period(self):
        job = sources.schema_job(self.schema, self.url, 'Prueba', main.Job, main.plain)
        self.assertTrue(job.remote)
        self.assertEqual(job.location, 'Colombia')
        self.assertIn('COP', job.salary)
        self.assertIn('MONTH', job.salary)
        self.assertEqual(job.company, 'Ejemplo')

    def test_expired_schema_is_not_a_current_offer(self):
        self.schema['validThrough'] = '2020-01-01'
        self.assertIsNone(sources.schema_job(self.schema, self.url, 'Prueba', main.Job, main.plain))

    def test_no_country_in_schema_does_not_imply_colombia(self):
        self.schema.pop('applicantLocationRequirements')
        job = sources.schema_job(self.schema, self.url, 'Prueba', main.Job, main.plain)
        self.assertEqual(job.location, 'Remote')
        self.assertFalse(any(n == 'Colombia' for n in sources.names('')))

    def test_public_board_skips_foreign_links_and_closed_details(self):
        config = {'name': 'Prueba', 'domain': 'www.example.com', 'detail_path': '/co/empleos/', 'listings': ['https://www.example.com/jobs']}
        listing = '<a href="' + self.url + '">Oferta</a><a href="https://evil.com/co/empleos/practicante-software-1">Otra</a>'
        detail = '<script type="application/ld+json">' + json.dumps(self.schema) + '</script>'
        with patch.object(sources, 'request', side_effect=[listing, detail]) as request:
            result = sources.public_board(config, main.Job, main.plain)
        self.assertEqual(len(result.jobs), 1)
        self.assertEqual(request.call_count, 2)

    def test_redesigned_or_blocked_listing_is_failure_not_empty_success(self):
        config = {'name': 'Prueba', 'domain': 'www.example.com', 'detail_path': '/co/empleos/', 'listings': ['https://www.example.com/jobs']}
        with patch.object(sources, 'request', return_value='<html>Access denied</html>'):
            with self.assertRaises(ValueError):
                sources.public_board(config, main.Job, main.plain)

    def test_portal_search_rejects_listings_foreign_hosts_and_keeps_detail(self):
        config = json.loads((main.ROOT / 'profile.json').read_text(encoding='utf-8'))['search_portals'][0]
        response = {'organic_results': [
            {'title': 'Practicante sistemas', 'link': 'https://co.linkedin.com/jobs/practicante-empleos', 'snippet': 'Remoto Colombia'},
            {'title': 'Practicante sistemas', 'link': 'https://co.linkedin.com.evil.com/jobs/view/1', 'snippet': 'Remoto Colombia'},
            {'title': 'Practicante sistemas', 'link': 'https://co.linkedin.com/jobs/view/abc-123', 'snippet': 'Python remoto Colombia'}]}
        fetch = unittest.mock.Mock(return_value=response)
        result = sources.portal_search(config, 'fake-key', fetch, main.Job, main.plain)
        self.assertEqual(len(result.jobs), 1)
        self.assertIn('índice de Google', result.jobs[0].source)
        self.assertTrue(result.jobs[0].remote)

    def test_search_query_does_not_make_non_remote_snippet_remote(self):
        config = json.loads((main.ROOT / 'profile.json').read_text(encoding='utf-8'))['search_portals'][0]
        fetch = unittest.mock.Mock(return_value={'organic_results': [
            {'title': 'Practicante sistemas', 'link': 'https://co.linkedin.com/jobs/view/abc-123', 'snippet': 'Java y Spring Boot'}]})
        result = sources.portal_search(config, 'fake-key', fetch, main.Job, main.plain)
        self.assertFalse(result.jobs[0].remote)

    def test_unknown_companies_do_not_deduplicate_unrelated_postings(self):
        a = main.Job('Practicante sistemas', 'Empresa por confirmar', 'https://a.com/1', '', '', '', '', 'Prueba')
        b = copy.copy(a)
        b.url = 'https://b.com/2'
        self.assertFalse(set(a.keys) & set(b.keys))

    def test_partial_source_failure_is_reported(self):
        config = {'name': 'Prueba', 'domain': 'www.example.com', 'detail_path': '/co/empleos/',
                  'listings': ['https://www.example.com/one', 'https://www.example.com/two']}
        listing = '<a href="' + self.url + '">Oferta</a>'
        detail = '<script type="application/ld+json">' + json.dumps(self.schema) + '</script>'
        with patch.object(sources, 'request', side_effect=[OSError(), listing, detail]):
            result = sources.public_board(config, main.Job, main.plain)
        self.assertEqual(len(result.jobs), 1)
        self.assertTrue(any('no estuvo disponible' in s for s in result.warnings))


if __name__ == '__main__':
    unittest.main()
