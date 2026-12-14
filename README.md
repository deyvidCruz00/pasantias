# Buscador personal de pasantías

Sistema independiente de Codex: Python consulta fuentes de empleo, filtra oportunidades de Ingeniería de Sistemas, ordena remotas, híbridas y presenciales de Bogotá/Boyacá, y entrega un panorama por correo con marcas de nuevas y ya enviadas. GitHub Actions ejecuta el programa en la nube cada día a las 08:00 de Colombia; el inicio puede retrasarse por disponibilidad de GitHub.

Desplegado en GitHub Actions. El remitente, destinatario y credenciales de envío se configuran con secretos del repositorio. No requiere OpenAI ni suscripciones de IA. El correo informa cuáles fuentes se consultaron realmente, los fallos y las conexiones pendientes.

## Pasantías de Arquitectura

El flujo independiente de Arquitectura está programado a las 08:15 de Colombia. Consulta Magneto, El Empleo y dos búsquedas rotativas de Google Jobs. Prioriza el trabajo totalmente remoto con evidencia de elegibilidad desde Colombia y admite otras modalidades únicamente en Boyacá. Cuando el departamento no figura, reconoce municipios por nombre, entre ellos Tunja, Duitama y Sogamoso. Si la ubicación o las restricciones son ambiguas puede omitir resultados.

Solo avisa de pasantías nuevas y omite las expresamente no remuneradas. Si falta el pago, lo señala. El destinatario se configura exclusivamente en `ARCHITECTURE_MAIL_TO`. Una vez que SMTP acepta el mensaje, guarda las huellas de las vacantes en `data/arquitectura.json`. Una ejecución sin novedades queda registrada en Actions sin enviar correo. El comando `python arquitectura.py` consulta las fuentes en modo de vista previa, y `python arquitectura.py --send` habilita la entrega.

## Prueba local sin cuentas

Requiere Python 3.11 o posterior. Desde esta carpeta:

```powershell
python -m unittest discover -s tests -v
python main.py --demo
python main.py
```

`--demo` crea una oferta FICTICIA para inspeccionar el formato. Sin argumentos consulta fuentes reales y genera `output/resumen.html` y `output/resumen.txt`, sin enviar correo ni marcar ofertas como notificadas. `--send` realiza el envío real con las variables de entorno configuradas. No se carga `.env` automáticamente.

## Activar en GitHub

1. Crea un repositorio privado, por ejemplo `buscador-pasantias`.
2. Sube **el contenido de esta carpeta como raíz del repositorio**, incluida la carpeta oculta `.github`. `main.py`, `profile.json`, `tests`, `data` y `.github` deben quedar directamente en la raíz. Si usas el ZIP, descomprímelo antes de subirlo.
3. En Settings > Actions > General habilita permisos de lectura y escritura para los workflows, si tu cuenta los permite. El historial se guarda en `data/seen.json` mediante un commit después de que SMTP acepte el correo. La rama debe permitir ese commit del bot.
4. En Settings > Secrets and variables > Actions crea los secretos de la tabla siguiente.
5. En Actions usa **Run workflow** en el flujo de cada perfil para comprobar sus resultados.
6. Una vez comprobado, el horario funciona sin tener encendido tu computador ni Codex. El workflow debe estar en la rama predeterminada. Si hay fallos, abre el registro en Actions y configura los avisos de fallos de GitHub.

| Secreto | Valor |
| --- | --- |
| `SMTP_HOST` | Servidor SMTP del remitente; por ejemplo `smtp.gmail.com` |
| `SMTP_PORT` | `465` para TLS directo o `587` para STARTTLS |
| `SMTP_USER` | Cuenta remitente |
| `SMTP_PASSWORD` | Credencial de envío del proveedor, por ejemplo contraseña de aplicación de Gmail |
| `MAIL_FROM` | Dirección remitente autorizada; si se omite, usa `SMTP_USER` |
| `MAIL_TO` | Destinatario del resumen; admite varias direcciones separadas por coma |
| `ARCHITECTURE_MAIL_TO` | Destinatario exclusivo de Arquitectura |
| `SERPAPI_KEY` | Activa búsquedas por portal en LinkedIn, Computrabajo, Magneto, El Empleo e Indeed, además de Google Jobs |

No subas tu CV ni contraseñas al repositorio. Introduce destinatarios y credenciales directamente en los secretos de GitHub. `local-settings.json`, si existe en una copia local, no se carga automáticamente y está ignorado por Git.

Para Gmail: activa verificación en dos pasos y, si tu cuenta lo admite, genera una contraseña de aplicación para este servicio. No uses la contraseña normal de Gmail. La cuenta remitente puede ser una de las cuentas receptoras; confirma cuál quieres usar antes de configurarla.

## Fuentes y alcance

- **Remotive**: API pública sin clave. Se consulta una vez por ejecución, conservando su nombre y enlace de origen. Su API publica con retraso y puede tener muy pocas prácticas para Colombia.
- **Magneto**: tres listados públicos y hasta doce detalles relevantes, leídos mediante datos estructurados JobPosting. Solo páginas canónicas sin parámetros. No cubre todas las ofertas del portal.
- **El Empleo**: tres listados de sistemas, soporte junior y Boyacá y hasta doce detalles relevantes con datos estructurados JobPosting. No cubre todo el portal.
- **Get on Board**: API pública, primera página alternando “practicante” y “junior” por día; conserva restricciones de país y modalidad publicadas.
- **LinkedIn, Computrabajo e Indeed**: descubrimiento a través del índice de Google usando SerpApi. No inicia sesión ni extrae directamente esas plataformas. Solo admite enlaces de anuncios individuales en los dominios esperados, excluye páginas de búsqueda y señala que el fragmento indexado no verifica el contenido completo ni su vigencia. No se infiere modalidad remota ni país a partir de las palabras de la consulta.
- **Magneto y El Empleo vía Google**: búsqueda adicional que complementa los listados públicos.
- **Google Jobs vía SerpApi** hace una búsqueda diaria para Sistemas y dos para Arquitectura. Las consultas rotan diariamente.

Guarda la clave como `SERPAPI_KEY` en Settings > Secrets and variables > Actions. Entre ambos perfiles se usan hasta **siete solicitudes al día** (217 en 31 días). Sistemas consulta diariamente los índices de LinkedIn, Computrabajo e Indeed y alterna el índice de Magneto con el de El Empleo. Ambos listados públicos se mantienen a diario. Las ejecuciones manuales también consumen cuota.

`profile.json` permite modificar listados, límite de detalles, dominios y consultas. Los índices pueden omitir vacantes o conservar anuncios cerrados. Las consultas públicas detectan respuestas sin enlaces o detalles reconocibles y las reportan como fallos de cobertura. Se descartan anuncios estructurados con `validThrough` vencido.

Los filtros de `profile.json` incluyen desarrollo, QA y pruebas, datos/analítica, soporte y mesa de ayuda, infraestructura, redes, nube, seguridad informática y gestión/análisis de TI. Aceptan prácticas, puestos junior y empleos generales del área; estos últimos incluyen una advertencia para confirmar experiencia y posible homologación como práctica. Dentro de cada modalidad se priorizan prácticas y puestos de inicio profesional, coincidencias con habilidades y remuneración indicada. Se excluyen títulos senior/gerenciales y ofertas explícitamente no remuneradas, manteniendo la preferencia de remuneración del usuario.

Orden del panorama:

1. Remotas elegibles desde Colombia; si falta restricción geográfica se solicita confirmarla.
2. Híbridas en Colombia. Cuando la sede está fuera de Bogotá/Boyacá o no se conoce, se advierte sobre desplazamiento o traslado.
3. Presenciales solo cuando el anuncio identifica Bogotá o Boyacá (incluidas ciudades reconocidas como Tunja, Duitama y Sogamoso). No se asume que una ciudad desconocida pertenece a Boyacá si no se publica el departamento.
4. Modalidad sin publicar, por confirmar; no se presentan como remotas ni presenciales. Se excluyen ubicaciones explícitamente extranjeras incompatibles.

Se preservan ciudad, departamento y país de los datos estructurados. En fragmentos indexados la ubicación es una preselección que se debe confirmar. El sistema no interpreta una referencia a una entrevista presencial como prueba de que todo el puesto sea presencial.

`max_results: null` elimina el límite de ocho ofertas: se muestran todas las coincidencias de las fuentes consultadas. `include_seen: true` conserva las ya enviadas en el panorama y las marca; las nuevas también se identifican. Esto no garantiza todas las vacantes de internet: persisten los límites de resultados del buscador, listados y detalles de cada fuente. El correo informa esos límites y los fallos de cobertura. Para volver al modo de solo novedades, usa `include_seen: false`.

Las ofertas con pago no publicado se separan del grupo que menciona remuneración. No se inventan salarios, monedas ni fechas. No se automatiza la postulación. La fecha máxima de 90 días se aplica cuando el proveedor facilita una fecha interpretable; las fechas desconocidas se muestran como tales. La disponibilidad y el cierre se deben confirmar en el anuncio original: este programa no recorre cada formulario de postulación ni verifica por sí solo la vigencia del puesto.

Si una fuente falla, el resumen advierte la cobertura incompleta. Si todas fallan, la ejecución falla y no envía un correo que afirme que no hay ofertas. SMTP confirma aceptación del mensaje, no llegada a la bandeja de entrada. Si un destinatario es rechazado o falla el commit del historial después de enviar, puede haber entrega parcial o duplicados al reintentar. Si se configura un límite de resultados, las ofertas que lo excedan no se marcan como enviadas.

GitHub Actions está sujeto a los límites y condiciones de tu cuenta. Un repositorio privado evita exponer el perfil y el historial. No se promete que todos los proveedores ni la ejecución en la nube sean gratuitos de forma permanente.

## Documentación de proveedores

- Remotive: https://github.com/remotive-com/remote-jobs-api
- Google Jobs / SerpApi: https://serpapi.com/google-jobs-api
- Búsqueda web por portal / SerpApi: https://serpapi.com/organic-results
- Magneto, páginas canónicas: https://www.magneto365.com/llms.txt
- Horarios de GitHub Actions: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
- Secretos de GitHub Actions: https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets
- Contraseñas de aplicación de Google: https://support.google.com/accounts/answer/185833
