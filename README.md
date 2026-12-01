# Buscador personal de pasantías

Sistema independiente de Codex: Python consulta fuentes de empleo, filtra prácticas remotas compatibles con Colombia, evita repetir ofertas ya enviadas y entrega un resumen por correo. GitHub Actions ejecuta el programa en la nube cada día a las 08:00 de Colombia; el inicio puede retrasarse por disponibilidad de GitHub.

Desplegado en GitHub Actions. El remitente, destinatario y credenciales de envío se configuran con secretos del repositorio. No requiere OpenAI ni suscripciones de IA. El correo informa cuáles fuentes se consultaron realmente, los fallos y las conexiones pendientes.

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
5. En Actions abre **Resumen diario de pasantías** y usa **Run workflow** para comprobar la ejecución completa y que el correo llegue a ambos destinatarios (revisa spam).
6. Una vez comprobado, el horario funciona sin tener encendido tu computador ni Codex. El workflow debe estar en la rama predeterminada. Si hay fallos, abre el registro en Actions y configura los avisos de fallos de GitHub.

| Secreto | Valor |
| --- | --- |
| `SMTP_HOST` | Servidor SMTP del remitente; por ejemplo `smtp.gmail.com` |
| `SMTP_PORT` | `465` para TLS directo o `587` para STARTTLS |
| `SMTP_USER` | Cuenta remitente |
| `SMTP_PASSWORD` | Credencial de envío del proveedor, por ejemplo contraseña de aplicación de Gmail |
| `MAIL_FROM` | Dirección remitente autorizada; si se omite, usa `SMTP_USER` |
| `MAIL_TO` | Destinatario del resumen; admite varias direcciones separadas por coma |
| `SERPAPI_KEY` | Activa búsquedas por portal en LinkedIn, Computrabajo, Magneto, El Empleo e Indeed, además de Google Jobs |

No subas tu CV ni contraseñas al repositorio. Introduce destinatarios y credenciales directamente en los secretos de GitHub. `local-settings.json`, si existe en una copia local, no se carga automáticamente y está ignorado por Git.

Para Gmail: activa verificación en dos pasos y, si tu cuenta lo admite, genera una contraseña de aplicación para este servicio. No uses la contraseña normal de Gmail. La cuenta remitente puede ser una de las cuentas receptoras; confirma cuál quieres usar antes de configurarla.

## Fuentes y alcance

- **Remotive**: API pública sin clave. Se consulta una vez por ejecución, conservando su nombre y enlace de origen. Su API publica con retraso y puede tener muy pocas prácticas para Colombia.
- **Magneto**: dos listados públicos y hasta ocho detalles de prácticas relevantes, leídos mediante datos estructurados JobPosting. Solo páginas canónicas sin parámetros. No cubre todas las ofertas del portal.
- **El Empleo**: dos listados de prácticas remotas y hasta ocho detalles relevantes con datos estructurados JobPosting. No cubre todo el portal.
- **Get on Board**: API pública, primera página para “practicante”; respeta las restricciones de país y modalidad publicadas.
- **LinkedIn, Computrabajo e Indeed**: descubrimiento a través del índice de Google usando SerpApi. No inicia sesión ni extrae directamente esas plataformas. Solo admite enlaces de anuncios individuales en los dominios esperados, excluye páginas de búsqueda y señala que el fragmento indexado no verifica el contenido completo ni su vigencia. No se infiere modalidad remota ni país a partir de las palabras de la consulta.
- **Magneto y El Empleo vía Google**: búsqueda adicional que complementa los listados públicos.
- **Google Jobs vía SerpApi**: dos búsquedas diarias con resultados estructurados, rotando entre las tres consultas configuradas.

Para activar la cobertura indexada, crea una cuenta en SerpApi y guarda su clave como `SERPAPI_KEY` en Settings > Secrets and variables > Actions. No compartas la clave en el chat ni en archivos del repositorio. Consulta cuota y precio antes de habilitarla: la configuración actual hace **siete solicitudes por ejecución** (cinco portales y dos Google Jobs), aproximadamente 210–217 al mes con una ejecución diaria; las ejecuciones manuales también consumen cuota. Con un plan de 250 búsquedas mensuales quedan al menos 33 para pruebas en meses de 31 días, si no se usa la misma clave en otros servicios. No se contrata ningún plan automáticamente. Sin clave, el correo indica que esa búsqueda está pendiente; LinkedIn, Computrabajo e Indeed no se presentan como consultados.

`profile.json` permite modificar listados, límite de detalles, dominios y consultas. Los índices pueden omitir vacantes o conservar anuncios cerrados. Las consultas públicas detectan respuestas sin enlaces o detalles reconocibles y las reportan como fallos de cobertura. Se descartan anuncios estructurados con `validThrough` vencido.

Los filtros de `profile.json` están orientados a prácticas de desarrollo, backend y full stack para un estudiante con materias finalizadas. No incluye vacantes junior generales. Se excluyen cargos senior, ofertas explícitamente sin pago y ubicaciones remotas restringidas a otros países. Cuando la ubicación solo dice “Remote”, se advierte que la elegibilidad desde Colombia está pendiente. El anuncio puede contener restricciones adicionales que los filtros no identifiquen.

Las ofertas con pago no publicado se separan del grupo que menciona remuneración. No se inventan salarios, monedas ni fechas. No se automatiza la postulación. La fecha máxima de 45 días se aplica cuando el proveedor facilita una fecha interpretable; las fechas desconocidas se muestran como tales. La disponibilidad y el cierre se deben confirmar en el anuncio original: este programa no recorre cada formulario de postulación ni verifica por sí solo la vigencia del puesto.

Si una fuente falla, el resumen advierte la cobertura incompleta. Si todas fallan, la ejecución falla y no envía un correo que afirme que no hay ofertas. SMTP confirma aceptación del mensaje, no llegada a la bandeja de entrada. Si un destinatario es rechazado o falla el commit del historial después de enviar, puede haber entrega parcial o duplicados al reintentar. El programa conserva las ofertas que exceden el límite diario para futuras entregas.

GitHub Actions está sujeto a los límites y condiciones de tu cuenta. Un repositorio privado evita exponer el perfil y el historial. No se promete que todos los proveedores ni la ejecución en la nube sean gratuitos de forma permanente.

## Documentación de proveedores

- Remotive: https://github.com/remotive-com/remote-jobs-api
- Google Jobs / SerpApi: https://serpapi.com/google-jobs-api
- Búsqueda web por portal / SerpApi: https://serpapi.com/organic-results
- Magneto, páginas canónicas: https://www.magneto365.com/llms.txt
- Horarios de GitHub Actions: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
- Secretos de GitHub Actions: https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets
- Contraseñas de aplicación de Google: https://support.google.com/accounts/answer/185833
