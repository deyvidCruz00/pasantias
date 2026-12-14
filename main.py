"""Buscador personal de prácticas. Python 3.11+, sin dependencias externas."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from hashlib import sha256
from html import escape, unescape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import smtplib
import ssl
import sys
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
BOGOTA = timezone(timedelta(hours=-5))


def norm(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.lower()) if not unicodedata.combining(c))


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain(value):
    parser = PlainText()
    parser.feed(value or '')
    return re.sub(r'\s+', ' ', unescape(' '.join(parser.parts))).strip()


def fetch(url):
    req = Request(url, headers={'User-Agent': 'PersonalInternshipFinder/1.0', 'Accept': 'application/json'})
    with urlopen(req, timeout=35) as response:
        return json.load(response)


def safe_url(value):
    return value if urlsplit(value).scheme in ('http', 'https') else ''


def canonical(url):
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith('utm_') and k not in ('ref', 'source')]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip('/'), urlencode(query), ''))


@dataclass
class Job:
    title: str
    company: str
    url: str
    description: str
    location: str
    salary: str
    published: str
    source: str
    remote: bool = False
    internship: bool = False

    @property
    def keys(self):
        # Dos claves: misma URL y mismo cargo/empresa publicado en otro portal.
        keys = [sha256(canonical(self.url).encode()).hexdigest()]
        if self.company not in ('Empresa por confirmar', 'Empresa no publicada', 'Empresa en el anuncio'):
            keys.append(sha256(norm(self.company + '|' + self.title + '|' + self.location).encode()).hexdigest())
        return keys


def remotive():
    jobs = fetch('https://remotive.com/api/remote-jobs')['jobs']
    return [Job(j['title'], j['company_name'], j['url'], plain(j.get('description')),
                j.get('candidate_required_location', ''), j.get('salary', ''),
                j.get('publication_date', ''), 'Remotive', True, j.get('job_type') == 'internship') for j in jobs]


def google_jobs(query, key, *, location=None):
    params = {'engine': 'google_jobs', 'q': query, 'gl': 'co', 'hl': 'es', 'api_key': key}
    if location:
        params['location'] = location
    response = fetch('https://serpapi.com/search.json?' + urlencode(params))
    if response.get('error'):
        if (response.get('search_metadata', {}).get('status') == 'Success'
                and response['error'] == "Google hasn't returned any results for this query."):
            return []
        # No imprimir respuesta ni URL: pueden contener credenciales.
        raise ValueError('El proveedor devolvió un error; revisa clave/cuota en su panel.')
    jobs = []
    for j in response.get('jobs_results', []):
        options = j.get('apply_options') or []
        url = next((safe_url(o.get('link', '')) for o in options if safe_url(o.get('link', ''))), '')
        if not url:
            continue
        info = j.get('detected_extensions') or {}
        jobs.append(Job(j.get('title', ''), j.get('company_name', ''), url,
                        plain(j.get('description')), j.get('location', ''), info.get('salary', ''),
                        info.get('posted_at', ''), 'Google Jobs / SerpApi', bool(info.get('work_from_home')),
                        norm(info.get('schedule_type', '')) in ('internship', 'practicas', 'pasantia')))
    return jobs


def evaluate(job, profile):
    from criteria import areas_for, modality, in_region, colombia_eligible
    title, desc, loc = norm(job.title), norm(job.description), norm(job.location)
    all_text = title + ' ' + desc
    if re.search(r'\b(senior|sr\.?|lead|principal|manager|gerente)\b', title):
        return None
    areas = areas_for(job.title, job.description)
    if not areas:
        return None
    if re.search(r'\b(unpaid|non.paid|no remunerad[ao]s?|sin remuneracion|sin pago|ad honorem)\b', all_text):
        return None
    mode = modality(job.title, job.description, job.location, job.remote)
    broad = colombia_eligible(job.location)
    unknown = not loc or bool(re.fullmatch(r'(remote|remoto|work from home|teletrabajo)', loc.strip()))
    if mode == 'onsite' and not in_region(job.location):
        return None
    if mode != 'onsite' and not broad and not unknown:
        return None
    if re.search(r'\b(us.only|usa.only|united states only|must (?:reside|be based) in (?:the )?(?:us|uk)|solo (?:mexico|argentina|chile))\b', desc):
        return None
    if job.published:
        try:
            date = datetime.fromisoformat(job.published.replace('Z', '+00:00'))
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            if date < datetime.now(timezone.utc) - timedelta(days=profile['max_age_days']):
                return None
        except ValueError:
            match = re.search(r'(\d+)\s*(days?|dias?|weeks?|semanas?|months?|meses|mes)\b', norm(job.published))
            if match:
                unit = match.group(2)
                days = int(match.group(1)) * (7 if unit.startswith(('week', 'semana')) else 30 if unit.startswith(('month', 'mes')) else 1)
                if days > profile['max_age_days']:
                    return None
    skills = [s for s in profile['skills'] if re.search(r'(?<!\w)' + re.escape(norm(s)) + r'(?!\w)', all_text)]
    payment = job.salary.strip()
    if not payment and re.search(r'\b(paid internship|remunerad[ao]|apoyo de sostenimiento|auxilio de practica)\b', all_text):
        payment = 'Anuncio menciona remuneración; monto por confirmar'
    notes = ['Vigencia y condiciones pendientes de confirmar en el anuncio original.']
    if 'índice de Google' in job.source:
        notes.append('Preselección basada en título y fragmento indexado; el anuncio completo no fue consultado.')
    if mode == 'remote' and not broad:
        notes.append('Ubicación permitida sin especificar: confirmar que acepten trabajar desde Colombia.')
    if mode == 'unknown':
        notes.append('Modalidad no publicada: confirmar si es remota, híbrida o presencial. Si es presencial, solo interesa Bogotá o Boyacá.')
    if mode == 'hybrid' and not in_region(job.location):
        notes.append('Modalidad híbrida fuera de Bogotá/Boyacá o con sede sin confirmar: revisar desplazamientos o traslado.')
    if re.search(r'(?:remoto|remote)\s+(?:desde|from)\s+(?:medellin|bogota|cali|barranquilla|bucaramanga)', desc):
        notes.append('El anuncio vincula el trabajo remoto a otra ciudad: confirmar que permita trabajar desde Tunja.')
    if 'convenio' in desc or 'aval' in desc or 'contrato de aprendizaje' in desc:
        notes.append('Revisar aval universitario/convenio o contrato de aprendizaje solicitado.')
    if re.search(r'\b(trainee)\b', title):
        notes.append('Confirmar que este puesto pueda servir como práctica profesional.')
    practice = job.internship or bool(re.search(r'\b(practicante|practicas?|pasante|pasantia|aprendiz|intern|internship|trainee)\b', title))
    entry = bool(re.search(r'\b(junior|jr|entry.level|sin experiencia|auxiliar|asistente)\b', all_text))
    if not practice:
        notes.append('Empleo general: confirmar requisitos de experiencia y si la UPTC permite homologarlo como práctica.')
    experience = re.search(r'(?:minimum|at least|minimo|minima|experiencia(?: de)?|requiere(?:n)?)\s*(?:de\s*)?(\d+)\s*(?:years|anos)', desc)
    if experience:
        notes.append(f'El texto exige o menciona {experience.group(1)} años de experiencia; revisar compatibilidad con tu perfil.')
    return {'job': asdict(job), 'score': len(skills) * 2 + (20 if practice else 10 if entry else 0) + (4 if payment else 0),
            'skills': skills, 'payment': payment or 'Remuneración no publicada', 'paid': bool(payment), 'notes': notes,
            'mode': mode, 'areas': areas, 'level': 'Práctica / pasantía' if practice else 'Inicio profesional' if entry else 'Nivel por confirmar'}


def additional_providers(profile):
    from sources import public_board, getonbrd
    providers = [(c['name'], lambda c=c: public_board(c, Job, plain)) for c in profile.get('public_boards', [])]
    if profile.get('getonbrd_enabled'):
        providers.append(('Get on Board', lambda: getonbrd(Job, plain)))
    return providers


def daily_google_queries(profile, day=None):
    queries = profile.get('queries', [])
    count = max(0, min(profile.get('google_jobs_queries_per_run', 2), len(queries)))
    day = day or datetime.now(BOGOTA).date()
    return [queries[(day.toordinal() + i) % len(queries)] for i in range(count)]


def daily_portals(profile, day=None):
    # Estos dos portales también se consultan directamente todos los días.
    day = day or datetime.now(BOGOTA).date()
    skip = ('Magneto', 'El Empleo')[day.toordinal() % 2]
    return [p for p in profile.get('search_portals', []) if p['name'] != skip]


def select(jobs, profile, seen):
    matches = []
    for job in jobs:
        already_sent = any(key in seen for key in job.keys)
        if not safe_url(job.url) or already_sent and not profile.get('include_seen', False):
            continue
        result = evaluate(job, profile)
        if result:
            result['already_sent'] = already_sent
            matches.append((job, result))
    rank = {'remote': 0, 'hybrid': 1, 'onsite': 2, 'unknown': 3}
    matches.sort(key=lambda pair: (rank[pair[1]['mode']], -pair[1]['score'], pair[1]['already_sent']))
    selected, batch_keys = [], set()
    for job, result in matches:
        if any(key in batch_keys for key in job.keys):
            continue
        selected.append((job, result))
        batch_keys.update(job.keys)
        if profile.get('max_results') and len(selected) >= profile['max_results']:
            break
    return selected


def render(results, warnings, date):
    lines = [f'Oportunidades de Ingeniería de Sistemas — {date}', '',
             'Prioridad: remotas, híbridas y presenciales en Bogotá/Boyacá; al final, modalidad por confirmar.',
             'Incluye prácticas y empleos de áreas afines; remuneración no publicada se señala por oferta.',
             'Selección automática: confirma vigencia, remuneración y elegibilidad antes de postular.', '']
    new_count = sum(not r.get('already_sent', False) for _, r in results)
    lines.append(f'Panorama de las fuentes consultadas: {len(results)} coincidencias, {new_count} nuevas y {len(results) - new_count} ya enviadas.')
    if not results:
        lines.append('Hoy no se encontraron coincidencias con los filtros en las fuentes disponibles.')
    for mode, label in [('remote', '1. Remotas'), ('hybrid', '2. Híbridas'), ('onsite', '3. Presenciales — Bogotá y Boyacá'), ('unknown', '4. Modalidad por confirmar')]:
        group = [r for _, r in results if r['mode'] == mode]
        if not group:
            continue
        lines.extend(['', label.upper()])
        for result in group:
            j = result['job']
            lines.extend(['', ('[Ya enviada] ' if result.get('already_sent') else '[Nueva] ') + f"{j['title']} — {j['company']}",
                          f"Área: {', '.join(result['areas'])} | Nivel: {result['level']}",
                          f"Ubicación anunciada: {j['location'] or 'No especificada'}",
                          f"Pago: {result['payment']}",
                          'Coincidencias: ' + (', '.join(result['skills']) or 'Área y nivel de práctica'),
                          f"Publicación: {j['published'] or 'No informada'} | Fuente: {j['source']}",
                          ' '.join(result['notes']), j['url']])
    if warnings:
        lines.extend(['', 'COBERTURA DE ESTA EJECUCIÓN', *warnings])
    lines.extend(['', 'No se realizan postulaciones automáticas.'])
    text = '\n'.join(lines)
    content = '\n'.join(f'<a href="{escape(line, quote=True)}">Abrir oferta</a>'
                        if line.startswith(('https://', 'http://')) and safe_url(line) else escape(line) for line in lines)
    html = '<html lang="es"><meta charset="utf-8"><body><pre style="white-space:pre-wrap;font:16px/1.6 system-ui">' + content + '</pre></body></html>'
    return text, html


def send_email(text, html, *, recipient_var='MAIL_TO'):
    required = ['SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', recipient_var]
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise ValueError('Faltan variables: ' + ', '.join(missing))
    recipients = [s.strip() for s in os.environ[recipient_var].split(',') if s.strip()]
    msg = EmailMessage()
    msg['Subject'] = text.splitlines()[0]
    msg['From'] = os.environ.get('MAIL_FROM') or os.environ['SMTP_USER']
    msg['To'] = ', '.join(recipients)
    msg.set_content(text)
    msg.add_alternative(html, subtype='html')
    host, port = os.environ['SMTP_HOST'], int(os.environ.get('SMTP_PORT') or '465')
    context = ssl.create_default_context()
    client = smtplib.SMTP_SSL(host, port, timeout=40, context=context) if port == 465 else smtplib.SMTP(host, port, timeout=40)
    with client as smtp:
        if port != 465:
            smtp.starttls(context=context)
        smtp.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
        refused = smtp.send_message(msg, to_addrs=recipients)
        if refused:
            raise ValueError('El servidor rechazó al menos un destinatario; revisa la configuración. Puede haber entrega parcial.')


def save_state(path, seen, results):
    for job, _ in results:
        for key in job.keys:
            seen.setdefault(key, datetime.now(timezone.utc).isoformat())
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(seen, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--send', action='store_true', help='Enviar correo y actualizar historial tras entrega SMTP')
    parser.add_argument('--demo', action='store_true', help='Datos ficticios para probar sin internet ni credenciales')
    args = parser.parse_args()
    if args.demo and args.send:
        parser.error('No se permite enviar datos de demostración.')
    profile = json.loads((ROOT / 'profile.json').read_text(encoding='utf-8'))
    path = ROOT / 'data/seen.json'
    seen = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    jobs, warnings, successes = [], [], 0
    if args.demo:
        jobs = [Job('Practicante backend Java (DEMO)', 'Empresa ficticia', 'https://example.com/practica',
                    'Java Spring Boot Docker. Práctica remunerada con aval universitario.',
                    'Colombia, remoto', 'COP 1.500.000/mes (FICTICIO)', '', 'Demostración', True)]
        successes = 1
        warnings.append('DEMOSTRACIÓN: esta oferta es ficticia y no acepta postulaciones.')
    else:
        providers = [('Remotive', remotive)] + additional_providers(profile)
        key = os.environ.get('SERPAPI_KEY')
        if key:
            from sources import portal_search
            providers += [(c['name'] + ' / índice Google', lambda c=c: portal_search(c, key, fetch, Job, plain))
                          for c in daily_portals(profile)]
            providers += [(f'Google Jobs consulta {i + 1}', lambda q=q: google_jobs(q, key)) for i, q in enumerate(daily_google_queries(profile))]
        else:
            portals = ', '.join(c['name'] for c in profile.get('search_portals', []))
            warnings.append(f'Búsqueda indexada pendiente de SERPAPI_KEY: {portals or "portales adicionales"}. Google Jobs también está pendiente. No se consultaron esas fuentes mediante Google.')
        for name, provider in providers:
            try:
                response = provider()
                found = response.jobs if hasattr(response, 'jobs') else response
                jobs.extend(found)
                successes += 1
                warnings.append(f'{name}: consulta completada; {len(found)} anuncios extraídos antes de aplicar filtros e historial.')
                if hasattr(response, 'warnings'):
                    warnings.extend(f'{name}: {warning}' for warning in response.warnings)
            except (HTTPError, URLError, TimeoutError, ValueError, KeyError, OSError):
                warnings.append(f'{name}: no disponible. No se interpreta el fallo como ausencia de ofertas.')
    if not successes:
        # No enviar un falso informe de "sin ofertas".
        raise ValueError('Fallaron todas las fuentes. Revisa la ejecución en Actions. ' + ' '.join(warnings))
    results = select(jobs, profile, seen)
    text, html = render(results, warnings, datetime.now(BOGOTA).strftime('%Y-%m-%d'))
    output = ROOT / 'output'
    output.mkdir(exist_ok=True)
    (output / 'resumen.txt').write_text(text, encoding='utf-8')
    (output / 'resumen.html').write_text(html, encoding='utf-8')
    counts = {mode: sum(r['mode'] == mode for _, r in results) for mode in ('remote', 'hybrid', 'onsite', 'unknown')}
    (output / 'resumen.json').write_text(json.dumps({'counts': counts, 'offers': [r for _, r in results]}, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Distribución por modalidad: ' + json.dumps(counts))
    if args.send:
        send_email(text, html)
        save_state(path, seen, results)
        print(f'Correo aceptado por SMTP. Ofertas: {len(results)}. Historial actualizado.')
    else:
        print(f'Vista previa lista: {output / "resumen.html"}. Ofertas: {len(results)}. No se envió correo ni se cambió el historial.')
    for warning in warnings:
        print(warning)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, smtplib.SMTPException):
        # Las excepciones HTTP/SMTP pueden incluir URL con claves, respuestas o correos.
        print('ERROR: ejecución incompleta. Revisa conectividad, secretos y cuota del proveedor. No se confirma entrega.', file=sys.stderr)
        sys.exit(1)
