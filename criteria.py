"""Clasificación por área, modalidad y ubicación sin asumir datos ausentes."""
import re
import unicodedata


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value).lower()) if not unicodedata.combining(c))


REGION = r'\b(bogota|boyaca|tunja|duitama|sogamoso|paipa|chiquinquira|puerto boyaca|moniquira|villa de leyva|samaca|nobsa|tibasosa|garagoa|guateque|aquitania|soata|socha|paz de rio)\b'
KNOWN_PLACES = ['Bogotá', 'Boyacá', 'Tunja', 'Duitama', 'Sogamoso', 'Paipa', 'Chiquinquirá',
                'Puerto Boyacá', 'Moniquirá', 'Villa de Leyva', 'Samacá', 'Nobsa', 'Tibasosa',
                'Garagoa', 'Guateque', 'Aquitania', 'Soatá', 'Socha', 'Paz de Río',
                'Medellín', 'Antioquia', 'Cali', 'Barranquilla', 'Bucaramanga', 'Colombia',
                'México', 'Chile', 'Argentina', 'Perú', 'United States', 'Germany', 'Spain']

AREAS = [
    ('Desarrollo de software', r'\b(software|desarroll\w*|developer|programa(?:cion|dor\w*)|backend|back.end|frontend|full.stack|java|python|react)\b'),
    ('QA y pruebas', r'\b(qa|quality assurance|testing|tester|pruebas de software|automatizacion de pruebas)\b'),
    ('Datos y analítica', r'\b(datos|data|analitica|analytics|business intelligence|power bi|sql|inteligencia artificial|machine learning|aprendizaje automatico)\b'),
    ('Soporte y mesa de ayuda', r'\b(soporte (?:tecnico|ti|it|tecnologico)|help.?desk|service.?desk|mesa de (?:ayuda|servicio)|it support)\b'),
    ('Infraestructura, nube y redes', r'\b(infraestructura|cloud|nube|devops|redes|networks?|networking|servidores|telecomunicaciones|sre|azure|aws)\b'),
    ('Seguridad informática', r'\b(ciberseguridad|cybersecurity|seguridad (?:informatica|de la informacion)|soc|pentest\w*|infosec)\b'),
    ('Gestión y análisis de TI', r'\b(ti|it|tics?|tecnologia|informatica|sistemas|analista funcional|business analyst|erp|sap|transformacion digital)\b'),
]


def areas_for(title, description):
    title, description = normalized(title), normalized(description)
    # “Sistemas integrados de gestión” se refiere a calidad/SST, no a ingeniería de sistemas.
    if re.search(r'sistemas? integrad[oa]s? de gestion|seguridad y salud en el trabajo', title):
        return []
    if re.search(r'\b(marketing|mercadeo|contabilidad|psicologia|derecho|recursos humanos|comercial|ventas)\b', title) and not re.search(r'\b(ti|it|software|sistemas|datos|sap|erp)\b', title):
        return []
    direct = [name for name, pattern in AREAS if re.search(pattern, title)]
    if direct:
        return direct
    if re.search(r'\b(sistemas|ingenieria|engineering|analista|practicante|pasante|aprendiz|trainee|junior|auxiliar)\b', title):
        return [name for name, pattern in AREAS if re.search(pattern, description)]
    return []


def infer_location(text):
    value = normalized(text)
    return ', '.join(place for place in KNOWN_PLACES if re.search(r'\b' + re.escape(normalized(place)) + r'\b', value))


def modality(title, description, location, remote=False):
    def detect(value):
        value = normalized(value)
        if re.search(r'\b(hibrid[ao]|hybrid|modalidad mixta|presencial y remoto|remoto y presencial|remoto parcial)\b', value):
            return 'hybrid'
        if re.search(r'\b(no remoto|not remote|presencial|on.site)\b', value):
            return 'onsite'
        if re.search(r'\b(remot[oa]|teletrabajo|remote|desde casa|work from home)\b', value):
            return 'remote'
        return ''
    # Título/ubicación y cláusulas explícitas tienen prioridad sobre indicadores genéricos.
    explicit = detect(location) or detect(title)
    if explicit:
        return explicit
    text = normalized(description)
    for match in re.finditer(r'(?:modalidad|work arrangement|work mode)\s*(?:de trabajo|de|es|sera|:|-)?\s*(.{0,45})', text):
        if detect(match.group(1)):
            return detect(match.group(1))
    if re.search(r'\b(hibrid[ao]|hybrid|presencial y remoto)\b', text):
        return 'hybrid'
    if remote:
        return 'remote'
    if re.search(r'\b(trabaj\w*|puesto|rol|jornada)\s+(?:100%\s*)?(presencial|on.site)\b', text):
        return 'onsite'
    if re.search(r'\b(trabaj\w*|puesto|rol|jornada)\s+(?:100%\s*)?(remot[oa]|remote|desde casa)\b', text):
        return 'remote'
    return 'unknown'


def in_region(location):
    return bool(re.search(REGION, normalized(location)))


def colombia_eligible(location):
    value = normalized(location)
    if in_region(value):
        return True
    return bool(re.search(r'\b(colombia|worldwide|anywhere|global|latam|latin america|south america|america latina|medellin|antioquia|cali|barranquilla|bucaramanga)\b', value))
