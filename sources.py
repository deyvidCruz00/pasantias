"""Fuentes públicas y descubrimiento de anuncios indexados por portal."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import re
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen


@dataclass
class SourceResult:
    jobs: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def request(url, as_json=False):
    req = Request(url, headers={'User-Agent': 'PersonalInternshipFinder/1.0',
                                'Accept': 'application/json' if as_json else 'text/html'})
    with urlopen(req, timeout=20) as response:
        data = response.read(4_000_000).decode('utf-8', errors='replace')
    return json.loads(data) if as_json else data


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value).lower()) if not unicodedata.combining(c))


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.schemas, self.parts = [], [], []
        self.script = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == 'a' and attr.get('href'):
            self.links.append(attr['href'])
        if tag == 'script':
            self.script = attr.get('type') == 'application/ld+json'
            self.parts = []

    def handle_data(self, data):
        if self.script:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.script:
            try:
                self.schemas.append(json.loads(''.join(self.parts)))
            except ValueError:
                pass
            self.script = False


def postings(node):
    if isinstance(node, list):
        for item in node:
            yield from postings(item)
    elif isinstance(node, dict):
        typ = node.get('@type', [])
        if typ == 'JobPosting' or isinstance(typ, list) and 'JobPosting' in typ:
            yield node
        else:
            for key in ('@graph', 'itemListElement', 'item'):
                if key in node:
                    yield from postings(node[key])


def names(value):
    if isinstance(value, list):
        return [n for item in value for n in names(item)]
    if isinstance(value, dict):
        return [n for key in ('name', 'address', 'addressLocality', 'addressRegion', 'addressCountry') for n in names(value.get(key))]
    country = {'CO': 'Colombia', 'US': 'United States', 'CL': 'Chile', 'MX': 'México'}
    return [country.get(str(value), str(value))] if value else []


def schema_job(data, url, source, make_job, plain):
    title = data.get('title') or ''
    description = plain(data.get('description') or '')
    if not title or not description:
        return None
    deadline = data.get('validThrough')
    if deadline:
        try:
            dt = datetime.fromisoformat(deadline.replace('Z', '+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt < datetime.now(timezone.utc):
                return None
        except ValueError:
            pass
    remote = 'TELECOMMUTE' in data.get('jobLocationType', '')
    countries = names(data.get('jobLocation')) + names(data.get('applicantLocationRequirements'))
    location = ', '.join(dict.fromkeys(countries))
    if not location and remote:
        location = 'Remote'
    salary = ''
    base = data.get('baseSalary')
    if isinstance(base, dict):
        amount = base.get('value')
        if isinstance(amount, dict):
            low, high = amount.get('minValue'), amount.get('maxValue')
            number = amount.get('value') or (f'{low}–{high}' if low is not None and high is not None else low or high)
            if number is not None:
                salary = ' '.join(str(s) for s in [base.get('currency', ''), number, amount.get('unitText', '')] if s != '')
        elif amount is not None:
            salary = f"{base.get('currency', '')} {amount}".strip()
    organization = data.get('hiringOrganization') or {}
    company = organization.get('name', '') if isinstance(organization, dict) else str(organization)
    return make_job(title, company or 'Empresa no publicada', url, description, location, salary,
                    data.get('datePosted', ''), source, remote,
                    'INTERN' in str(data.get('employmentType', '')).upper())


def interesting(url):
    from criteria import areas_for
    text = normalized(url)
    return bool(areas_for(text.replace('-', ' '), ''))


def public_board(config, make_job, plain, *, match_link=interesting):
    result = SourceResult()
    links, successful_lists = [], 0
    domain = config['domain']
    for url in config['listings']:
        try:
            page = Page()
            page.feed(request(url))
            candidates = [urljoin(url, link) for link in page.links]
            # Una respuesta de bloqueo o un rediseño no equivale a cero ofertas.
            if not any(urlsplit(link).hostname == domain and config['detail_path'] in urlsplit(link).path for link in candidates):
                result.warnings.append('Un listado no contenía enlaces de ofertas reconocibles.')
                continue
            successful_lists += 1
            links.extend(link for link in candidates if urlsplit(link).hostname == domain
                         and config['detail_path'] in urlsplit(link).path and match_link(link))
        except (HTTPError, URLError, OSError, ValueError):
            result.warnings.append('Un listado no estuvo disponible.')
    if not successful_lists:
        raise ValueError('Ningún listado disponible')
    details, failed = 0, 0
    links = sorted(dict.fromkeys(links), key=lambda u: not any(w in normalized(u) for w in ('practic', 'pasante', 'aprendiz', 'junior', 'trainee')))
    for url in links[:config.get('max_details', 8)]:
        try:
            page = Page()
            page.feed(request(url))
            records = list(postings(page.schemas))
            if not records:
                failed += 1
                continue
            details += 1
            for data in records:
                job = schema_job(data, url, config['name'], make_job, plain)
                if job:
                    result.jobs.append(job)
        except (HTTPError, URLError, OSError, ValueError, TypeError):
            failed += 1
    if failed:
        result.warnings.append(f'{failed} detalles no pudieron leerse o no tenían datos estructurados.')
    if links and not details:
        raise ValueError('No se pudo leer ningún detalle descubierto')
    result.warnings.append(f'Cobertura limitada a {successful_lists} listados y {details} detalles públicos; no cubre todo el portal.')
    return result


def getonbrd(make_job, plain):
    from criteria import infer_location
    query = 'practicante' if datetime.now(timezone.utc).day % 2 else 'junior'
    response = request('https://www.getonbrd.com/api/v0/search/jobs?' + urlencode(
        {'query': query, 'per_page': 30, 'page': 1}), as_json=True)
    if not isinstance(response.get('data'), list):
        raise ValueError('Respuesta no reconocida')
    result = SourceResult()
    companies = {str(x['id']): x.get('attributes', {}).get('name', '') for x in response.get('included', []) if x.get('type') == 'company'}
    for row in response['data']:
        a = row.get('attributes', {})
        url = row.get('links', {}).get('public_url', '')
        if urlsplit(url).hostname not in ('www.getonbrd.com', 'getonbrd.com'):
            continue
        remote = bool(a.get('remote')) and a.get('remote_modality') not in ('hybrid', 'no_remote')
        description = plain(' '.join(a.get(key) or '' for key in ('description', 'functions', 'desirable', 'benefits')))
        location = ', '.join(dict.fromkeys((a.get('countries') or []) + ([infer_location(description)] if infer_location(description) else [])))
        if a.get('remote_modality') == 'hybrid':
            location += ', híbrido'
        elif a.get('remote_modality') == 'no_remote':
            location += ', presencial'
        if not location:
            location = a.get('remote_zone') or 'Remote'
        company_id = a.get('company', {}).get('data', {}).get('id')
        timestamp = a.get('published_at')
        date = datetime.fromtimestamp(timestamp, timezone.utc).isoformat() if isinstance(timestamp, (int, float)) else ''
        # No asumir moneda o periodicidad cuando la respuesta no las especifica.
        salary = ''
        if a.get('currency') and a.get('min_salary'):
            salary = f"{a['currency']} {a['min_salary']}–{a.get('max_salary') or a['min_salary']} (periodicidad por confirmar)"
        result.jobs.append(make_job(a.get('title', ''), companies.get(str(company_id)) or 'Empresa en el anuncio', url,
                                  description,
                                  location, salary, date, 'Get on Board', remote))
    result.warnings.append(f'Una página para {query}; alterna practicante/junior por día y no cubre todo Get on Board.')
    return result


def portal_search(config, key, fetch, make_job, plain):
    from criteria import infer_location
    response = fetch('https://serpapi.com/search.json?' + urlencode({
        'engine': 'google', 'q': config['query'], 'gl': 'co', 'hl': 'es', 'api_key': key}))
    if response.get('error'):
        if (response.get('search_metadata', {}).get('status') == 'Success'
                and response['error'] == "Google hasn't returned any results for this query."):
            return SourceResult(warnings=['Sin coincidencias indexadas para esta consulta; no implica ausencia de ofertas en todo el portal.'])
        raise ValueError('Búsqueda no disponible')
    if 'organic_results' not in response and not response.get('search_information', {}).get('organic_results_state'):
        raise ValueError('Respuesta sin estado de búsqueda')
    result = SourceResult()
    for row in response.get('organic_results', []):
        url = row.get('link', '')
        host = urlsplit(url).hostname or ''
        if host not in config['hosts'] or not any(re.search(pattern, urlsplit(url).path) for pattern in config['detail_patterns']):
            continue
        snippet = plain(row.get('snippet', ''))
        title = plain(row.get('title', ''))
        text = normalized(title + ' ' + snippet)
        # No inferir la modalidad ni el país a partir de la consulta realizada.
        remote = bool(re.search(r'\b(remoto|remote|teletrabajo|desde casa)\b', text)) and not bool(re.search(r'\b(no remoto|not remote)\b', text))
        location = infer_location(title + ' ' + snippet)
        company = 'Empresa por confirmar'
        result.jobs.append(make_job(title, company, url, snippet, location, '', row.get('date', ''),
                                    config['name'] + ' (índice de Google vía SerpApi)', remote))
    result.warnings.append('Resultados indexados, sin verificar el anuncio completo; pueden omitir ofertas o conservar anuncios cerrados.')
    return result
