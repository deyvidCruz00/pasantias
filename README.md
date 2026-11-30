# Buscador personal de pasantías

Sistema independiente de Codex: Python consulta fuentes de empleo, filtra prácticas remotas compatibles con Colombia, evita repetir ofertas ya enviadas y entrega un resumen por correo. GitHub Actions ejecuta el programa en la nube cada día a las 08:00 de Colombia; el inicio puede retrasarse por disponibilidad de GitHub.

Estado: código listo para configurar y probar en tu cuenta. No está desplegado ni tiene credenciales de correo. No requiere OpenAI ni suscripciones de IA.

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
| `MAIL_TO` | Los dos destinatarios separados por coma, sin espacios obligatorios |
| `SERPAPI_KEY` | Opcional; clave propia de SerpApi para buscar también en Google Jobs |

Los destinatarios solicitados se conservan en `local-settings.json` (ignorado por Git), para copiarlos a `MAIL_TO`; no es un archivo que el programa cargue automáticamente. No subas ese archivo, tu CV ni contraseñas al repositorio. Introduce credenciales directamente en los secretos de GitHub.

Para Gmail: activa verificación en dos pasos y, si tu cuenta lo admite, genera una contraseña de aplicación para este servicio. No uses la contraseña normal de Gmail. La cuenta remitente puede ser una de las cuentas receptoras; confirma cuál quieres usar antes de configurarla.

## Fuentes y alcance

- **Remotive**: API pública sin clave. Se consulta una vez por ejecución, conservando su nombre y enlace de origen. Su API publica con retraso y puede tener muy pocas prácticas para Colombia.
- **Google Jobs vía SerpApi**: opcional, amplía la cobertura con tres búsquedas por ejecución. Requiere cuenta y clave. Consulta cuota y precio antes de habilitarlo; no se contrata ningún plan automáticamente. Google Jobs agrega ofertas de distintos portales: no equivale a una integración directa con cada uno.

Los filtros de `profile.json` están orientados a prácticas de desarrollo, backend y full stack para un estudiante con materias finalizadas. No incluye vacantes junior generales. Se excluyen cargos senior, ofertas explícitamente sin pago y ubicaciones remotas restringidas a otros países. Cuando la ubicación solo dice “Remote”, se advierte que la elegibilidad desde Colombia está pendiente. El anuncio puede contener restricciones adicionales que los filtros no identifiquen.

Las ofertas con pago no publicado se separan del grupo que menciona remuneración. No se inventan salarios, monedas ni fechas. No se automatiza la postulación. La fecha máxima de 45 días se aplica cuando el proveedor facilita una fecha interpretable; las fechas desconocidas se muestran como tales. La disponibilidad y el cierre se deben confirmar en el anuncio original: este programa no recorre cada formulario de postulación ni verifica por sí solo la vigencia del puesto.

Si una fuente falla, el resumen advierte la cobertura incompleta. Si todas fallan, la ejecución falla y no envía un correo que afirme que no hay ofertas. SMTP confirma aceptación del mensaje, no llegada a la bandeja de entrada. Si un destinatario es rechazado o falla el commit del historial después de enviar, puede haber entrega parcial o duplicados al reintentar. El programa conserva las ofertas que exceden el límite diario para futuras entregas.

GitHub Actions está sujeto a los límites y condiciones de tu cuenta. Un repositorio privado evita exponer el perfil y el historial. No se promete que todos los proveedores ni la ejecución en la nube sean gratuitos de forma permanente.

## Documentación de proveedores

- Remotive: https://github.com/remotive-com/remote-jobs-api
- Google Jobs / SerpApi: https://serpapi.com/google-jobs-api
- Horarios de GitHub Actions: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
- Secretos de GitHub Actions: https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets
- Contraseñas de aplicación de Google: https://support.google.com/accounts/answer/185833
