import json
import unittest
from copy import copy
from unittest.mock import patch

import criteria
import main
import sources

PROFILE = json.loads((main.ROOT / 'profile.json').read_text(encoding='utf-8'))


def job(title='Practicante de sistemas', location='Colombia', description='Python SQL', remote=False, **kwargs):
    return main.Job(title, 'Empresa '+location, 'https://example.com/'+location.replace(' ', '-'),
                    description, location, '', '', 'Prueba', remote, **kwargs)


class PanoramaTests(unittest.TestCase):
    def test_requested_modality_order_beats_pay_and_skills(self):
        jobs = [job(location='Bogotá, presencial'), job(location='Medellín, híbrido'),
                job(location='Colombia, remoto')]
        jobs[0].salary = 'COP 5.000.000'
        selected = main.select(jobs, PROFILE, {})
        self.assertEqual([r['mode'] for _, r in selected], ['remote', 'hybrid', 'onsite'])
        text, _ = main.render(selected, [], 'DEMO')
        self.assertLess(text.index('1. REMOTAS'), text.index('2. HÍBRIDAS'))
        self.assertLess(text.index('2. HÍBRIDAS'), text.index('3. PRESENCIALES'))

    def test_onsite_limited_to_bogota_or_boyaca(self):
        for location in ['Bogotá, presencial', 'Duitama, Boyacá, presencial', 'Tunja, presencial', 'Sogamoso, presencial']:
            self.assertIsNotNone(main.evaluate(job(location=location), PROFILE), location)
        for location in ['Medellín, presencial', 'Cali, presencial', 'Colombia, presencial', 'Chía, Cundinamarca, presencial']:
            self.assertIsNone(main.evaluate(job(location=location), PROFILE), location)

    def test_hybrid_kept_with_relocation_note(self):
        result = main.evaluate(job(location='Medellín, híbrido'), PROFILE)
        self.assertEqual(result['mode'], 'hybrid')
        self.assertTrue(any('traslado' in note for note in result['notes']))

    def test_unknown_mode_is_not_invented_remote_or_onsite(self):
        result = main.evaluate(job(location='Bogotá'), PROFILE)
        self.assertEqual(result['mode'], 'unknown')
        selected = main.select([job(location='Bogotá')], PROFILE, {})
        text, _ = main.render(selected, [], 'DEMO')
        self.assertIn('4. MODALIDAD POR CONFIRMAR', text)

    def test_broad_areas_and_non_intern_titles_are_accepted(self):
        for title in ['Analista de datos junior', 'Técnico de soporte TI', 'Aprendiz de redes',
                      'Practicante de ciberseguridad', 'QA Tester junior', 'Analista funcional',
                      'Asistente de infraestructura', 'Ingeniero de sistemas', 'Administrador de bases de datos']:
            self.assertIsNotNone(main.evaluate(job(title=title, location='Bogotá, presencial'), PROFILE), title)
        self.assertIsNone(main.evaluate(job(title='Practicante de sistemas integrados de gestión', remote=True), PROFILE))

    def test_two_years_requirement_is_flagged_instead_of_excluded(self):
        result = main.evaluate(job(title='Analista de datos', location='Colombia, remoto', description='SQL. Mínimo 2 años de experiencia.'), PROFILE)
        self.assertIsNotNone(result)
        self.assertTrue(any('2 años' in note for note in result['notes']))
        self.assertTrue(any('homologarlo' in note for note in result['notes']))

    def test_no_eight_offer_cap_and_previously_sent_labeled(self):
        jobs = []
        for i in range(15):
            j = job(location='Colombia, remoto')
            j.company, j.url = f'Empresa {i}', f'https://example.com/{i}'
            jobs.append(j)
        seen = {key: '2026-12-01' for key in jobs[0].keys}
        selected = main.select(jobs, PROFILE, seen)
        self.assertEqual(len(selected), 15)
        text, _ = main.render(selected, [], 'DEMO')
        self.assertIn('14 nuevas y 1 ya enviadas', text)

    def test_same_company_and_title_in_distinct_cities_are_preserved(self):
        a, b = job(location='Bogotá, presencial'), job(location='Tunja, presencial')
        a.company = b.company = 'Empresa común'
        self.assertEqual(len(main.select([a, b], PROFILE, {})), 2)

    def test_schema_keeps_city_and_region_as_well_as_country(self):
        data = {'title': 'Practicante de redes', 'description': 'Modalidad presencial.',
                'jobLocation': {'address': {'addressLocality': 'Duitama', 'addressRegion': 'Boyacá', 'addressCountry': 'CO'}}}
        j = sources.schema_job(data, 'https://example.com/job', 'Prueba', main.Job, main.plain)
        self.assertIn('Duitama', j.location)
        self.assertIn('Boyacá', j.location)
        self.assertEqual(main.evaluate(j, PROFILE)['mode'], 'onsite')

    def test_indexed_city_and_hybrid_are_preserved(self):
        config = PROFILE['search_portals'][0]
        response = {'organic_results': [{'title': 'Analista de soporte TI junior',
                    'snippet': 'Modalidad híbrida en Bogotá, Colombia.', 'link': 'https://co.linkedin.com/jobs/view/123'}]}
        result = sources.portal_search(config, 'fake', lambda _: response, main.Job, main.plain)
        self.assertIn('Bogotá', result.jobs[0].location)
        self.assertEqual(main.evaluate(result.jobs[0], PROFILE)['mode'], 'hybrid')

    def test_mixed_work_is_hybrid_even_if_remote_flag_true(self):
        self.assertEqual(criteria.modality('Analista TI', 'Modalidad presencial y remoto', 'Colombia', True), 'hybrid')
        self.assertEqual(criteria.modality('Analista TI', 'Trabajo en equipo. Modalidad: presencial.', 'Bogotá'), 'onsite')
        self.assertEqual(criteria.modality('Analista TI', 'Una entrevista presencial durante el proceso.', 'Bogotá'), 'unknown')


if __name__ == '__main__':
    unittest.main()
