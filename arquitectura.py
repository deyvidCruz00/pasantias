"""Alerta independiente de pasantías de Arquitectura."""
import argparse
from datetime import datetime, timedelta
from html import escape
import json
import os
import re
from urllib.parse import unquote, urlsplit

from main import BOGOTA, ROOT, Job, google_jobs, norm, plain, save_state, send_email
from sources import public_board

PRACTICE = re.compile(r'\b(practicantes?|practicas?|pasantes?|pasantias?|aprendiz|aprendices|interns?|internships?)\b')
FIELD = re.compile(r'\b(arquitectura|arquitect[oa]s?|arquitectonic[oa]s?|architects?|architectural|architecture|bim|revit|urbanismo)\b')
TECH = re.compile(r'\b(software architect\w*|cloud architect\w*|solutions? architect\w*|enterprise architect\w*|data architect\w*|'
                  r'arquitect\w* (?:de |en )?(?:software|datos|soluciones|nube|sistemas|ti|tecnologic\w*|empresarial)|'
                  r'aws|devops|microservicios|backend|full.stack)\b')
BOYACA = re.compile(r'\b(boyaca|tunja|duitama|sogamoso|paipa|chiquinquira|moniquira|villa de leyva|samaca|nobsa|'
                    r'tibasosa|garagoa|guateque|aquitania|soata|socha|paz de rio|sachica|raquira|tota|santa rosa de viterbo|'
                    r'villa de leiva|toca|chivata|combita|motavita|soraca|ventaquemada|sotaquira|firavitoba|iza|gameza|'
                    r'corrales|tinjaca|miraflores boyaca|otanche|muzo|chita|turmeque|ramiriqui|jenesano|sutamarchan)\b')
OTHER = r'(?:bogota|medellin|cali|barranquilla|bucaramanga|cartagena|pereira|cundinamarca|antioquia|funza|chia|soacha)'
REMOTE = r'(?:remot[oa]|remote|teletrabajo|desde casa|work from home)'
ELIGIBLE = r'\b(?:colombia|latam|latin america|america latina|latinoamerica|south america|worldwide|anywhere in the world)\b'


def match_link(url):
    slug = norm(unquote(urlsplit(url).path)).replace('-', ' ')
    return bool(PRACTICE.search(slug) and (FIELD.search(slug) or 'civil' in slug or 'obra' in slug))


def classify(job):
    """Exigir evidencia en la vacante, nunca en las palabras de búsqueda."""
    title, desc, loc = (norm(s or '') for s in (job.title, job.description, job.location))
    text = f'{title} {desc}'
    if not (job.internship or PRACTICE.search(title) or
            re.search(r'\b(?:contrato de aprendizaje|practica profesional|pasantia universitaria)\b', desc)):
        return None
    if not (FIELD.search(title) or re.search(r'\b(?:arquitectura|arquitectos?|architecture|architectural)\b', desc)):
        return None
    if TECH.search(text) or re.search(r'\b(senior|gerente|director|sistemas|software|cloud|tecnologia|informatica)\b', title):
        return None
    if re.search(r'\b(unpaid|no remunerad[ao]s?|sin (?:remuneracion|pago)|ad honorem|vacante cerrada|oferta expirada)\b', text):
        return None
    if job.published:
        try:
            if datetime.fromisoformat(job.published[:10]).date() < datetime.now(BOGOTA).date() - timedelta(days=60):
                return None
        except ValueError:
            if re.search(r'\b(?:[3-9]|\d{2,})\s*(meses|months)\b|\b\d+\s*(anos?|years?)\b', norm(job.published)):
                return None

    # Una referencia incidental a un proyecto, una avenida o a la sede principal
    # del empleador no acredita que el lugar de trabajo esté en Boyacá.
    local = BOYACA.search(loc) and not re.search(r'\b'+OTHER+r'\b|\b(?:av\.?|avenida)\s+boyaca', loc)
    if re.search(r'(?:lugar de trabajo|sede|residencia obligatoria|disponibilidad (?:de tiempo completo )?en|'
                 r'(?:debe |requisito )?residir en|presencial en|remot[oa] desde)\s*[:\-]?\s*'+OTHER+r'\b', text):
        return None
    if not local and loc.strip() in ('', 'colombia', 'co'):
        local = re.search(r'\b(?:lugar de trabajo|sede|ubicacion|ciudad)\s*[:\-]\s*'+BOYACA.pattern, desc)
    mixed = re.search(r'\b(?:presencial\w*|hibrid\w*|hybrid|on[ -]?site|mixt[ao]|no remot[oa]|not remote|'
                      r'visitas? (?:a |de |en )(?:la )?obra|asistir a (?:la )?oficina|remoto parcial)\b', f'{text} {loc}')
    explicit = (job.remote or re.search(r'\b'+REMOTE+r'\b', f'{title} {loc}') or
                re.search(r'(?:100\s*%|totalmente|fully|modalidad(?: de trabajo)?|trabajo|pasantia|practica)\s*[:\-]?\s*'+REMOTE+r'\b', desc))
    eligible = (re.search(ELIGIBLE, loc) or local or
                re.search(r'\b'+REMOTE+r'\s+(?:desde |en |from |in )?(?:toda |todo )?'+ELIGIBLE, text))
    restricted = re.search(r'\b(?:us only|usa only|united states only|must (?:reside|be based) in (?!colombia|latin america|latam)|'
                           r'(?:solo|exclusivo para|residir en) (?:mexico|argentina|chile|peru|espana)|'
                           r'(?:residencia|residir) en '+OTHER+r')\b', f'{text} {loc}')
    if restricted:
        return None
    if explicit and eligible and not mixed:
        return 'Remota'
    if local:
        return 'Boyacá'
    return None


def select(jobs, seen):
    results, keys = [], set(seen)
    for job in jobs:
        url = urlsplit(job.url)
        if url.scheme not in ('http', 'https') or not url.hostname or any(k in keys for k in job.keys):
            continue
        group = classify(job)
        if group:
            results.append((job, group))
            keys.update(job.keys)
    return sorted(results, key=lambda pair: (pair[1] != 'Remota', not pair[0].salary))


def render(results, day):
    lines = [f'Pasantías de Arquitectura · {day}', '',
             'Nuevas oportunidades para trabajar desde Colombia en remoto o con sede en Boyacá.']
    for job, group in results:
        lines.extend(['', f'{group} | {job.title} — {job.company}',
                      job.location or 'Ver ubicación en el anuncio',
                      f'Pago: {job.salary or "por confirmar"}',
                      f'{job.source} · {job.published or "Fecha no publicada"}', job.url])
    lines.extend(['', 'Consulta en el anuncio la vigencia, el aval universitario y las condiciones de la práctica.'])
    html = '<html lang="es"><body>' + '<br>'.join(
        f'<a href="{escape(line, quote=True)}">Ver vacante</a>' if line.startswith(('https://', 'http://'))
        else escape(line) for line in lines) + '</body></html>'
    return '\n'.join(lines), html


def providers(config, day):
    for board in config['boards']:
        yield board['name'], lambda b=board: public_board(b, Job, plain, match_link=match_link)
    key = os.environ.get('SERPAPI_KEY')
    if key:
        for name, variants in zip(('Remotas', 'Boyacá'), config['queries']):
            query = variants[day.toordinal() % len(variants)]
            yield 'Google Jobs / ' + name, lambda q=query: google_jobs(q, key, location='Colombia')
    else:
        print('Google Jobs no configurado.')


def run(send=False):
    day = datetime.now(BOGOTA).date()
    config = json.loads((ROOT / 'arquitectura.json').read_text(encoding='utf-8'))
    path = ROOT / 'data/arquitectura.json'
    seen = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    jobs, successes = [], 0
    for name, provider in providers(config, day):
        try:
            response = provider()
            found = getattr(response, 'jobs', response)
            jobs.extend(found)
            successes += 1
            print(f'{name} · {len(found)} anuncios revisados')
            for note in getattr(response, 'warnings', []):
                print(note)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f'{name} no disponible ({type(exc).__name__})')
    if not successes:
        raise RuntimeError('No se pudo consultar ninguna fuente de Arquitectura.')
    results = select(jobs, seen)
    print(f'Arquitectura · {len(results)} pasantías nuevas que cumplen los filtros')
    if not results:
        return
    text, html = render(results, day)
    output = ROOT / 'output/arquitectura'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'resumen.html').write_text(html, encoding='utf-8')
    if send:
        send_email(text, html, recipient_var='ARCHITECTURE_MAIL_TO')
        save_state(path, seen, results)
        print('Correo de Arquitectura aceptado por SMTP.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--send', action='store_true')
    run(parser.parse_args().send)
