import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import arquitectura as arch
from main import Job


def job(city, description='', title='Practicante de Arquitectura', remote=False):
    return Job(title, 'Estudio', 'https://example.org/oferta', description, city,
               '', '', 'Portal', remote)


class ArchitectureTests(unittest.TestCase):
    def test_only_real_architecture_internships(self):
        for title in ('Arquitecto junior', 'Practicante de arquitectura de software',
                      'Cloud architect intern', 'Pasante de arquitectura de datos', 'Practicante de contabilidad'):
            self.assertIsNone(arch.classify(job('Tunja', title=title)), title)
        self.assertEqual(arch.classify(job('Duitama', title='Practicante BIM')), 'Boyacá')
        self.assertEqual(arch.classify(job('Paipa', 'Estudiante de Arquitectura', 'Pasante de obra')), 'Boyacá')

    def test_boyaca_allows_onsite_but_not_a_bogota_street(self):
        for city in ['Sogamoso', 'Tunja, Boyacá', 'Santa Rosa de Viterbo', 'Nobsa, Colombia']:
            self.assertEqual(arch.classify(job(city, 'Presencial')), 'Boyacá')
        for city in ['Bogotá', 'Medellín', 'Avenida Boyacá, Bogotá', 'Colombia', '']:
            self.assertIsNone(arch.classify(job(city, 'Proyecto en Tunja, oficina en Bogotá')), city)

    def test_explicit_remote_and_eligibility(self):
        self.assertEqual(arch.classify(job('Colombia', 'Modalidad 100% remota')), 'Remota')
        self.assertEqual(arch.classify(job('Latin America', remote=True)), 'Remota')
        self.assertIsNone(arch.classify(job('United States', remote=True)))
        self.assertIsNone(arch.classify(job('Remote')))
        self.assertIsNone(arch.classify(job('Colombia', 'Manejo de herramientas de acceso remoto')))
        for desc in ['Híbrida', 'Disponibilidad de tiempo completo en Bogotá', 'Visitas a obra',
                     'Presencial y remoto', 'No remoto', 'Sin remuneración', 'US only']:
            self.assertIsNone(arch.classify(job('Colombia', desc, remote=True)), desc)

    def test_delivery_is_isolated_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(arch, 'ROOT', Path(folder)), \
                patch.object(arch, 'providers', return_value=[('Test', lambda: [job('Tunja')]*2)]), \
                patch.object(arch, 'send_email') as send:
            (Path(folder) / 'arquitectura.json').write_text('{}')
            send.side_effect = OSError('sin conexión')
            with self.assertRaises(OSError):
                arch.run(send=True)
            self.assertFalse((Path(folder) / 'data/arquitectura.json').exists())
            send.side_effect = None
            arch.run(send=True)
            arch.run(send=True)
            self.assertEqual(send.call_count, 2)
            self.assertEqual(send.call_args.kwargs['recipient_var'], 'ARCHITECTURE_MAIL_TO')
            self.assertEqual(send.call_args.args[0].count('https://example.org/oferta'), 1)
            self.assertFalse((Path(folder) / 'data/seen.json').exists())

    def test_no_fallback_to_systems_email(self):
        with patch.dict(os.environ, {'MAIL_TO': 'systems@example.org', 'SMTP_USER': 'sender',
                                    'SMTP_HOST': 'smtp.example.org', 'SMTP_PASSWORD': 'test'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'ARCHITECTURE_MAIL_TO'):
                arch.send_email('test', 'test', recipient_var='ARCHITECTURE_MAIL_TO')
