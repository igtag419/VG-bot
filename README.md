# Vanguardia Bot · La Vanguardia / GOAE

Bot de Discord para estadísticas de miembros, anuncios oficiales y bienvenida por mensaje privado. Usa Python + discord.py y Supabase. Está preparado para desplegarse en Railway mediante Docker.

## Incluye

- `/setup`: panel privado de configuración con selectores de canales y roles.
- `/estadisticas`: publica en el canal configurado una gráfica mensual de entradas y salidas de los últimos 12 meses.
- `/anuncio`: publica un Embed institucional, banner gráfico con el emblema adjunto, enlaces clicables y menciones de los roles configurados.
- Bienvenida por DM al detectar una entrada al servidor, con el texto solicitado y enlace al canal de soporte si está configurado.
- `/vanguardia-ayuda`: muestra los comandos.

## Limitaciones importantes

1. **Las estadísticas empiezan cuando el bot se incorpora al servidor y tiene habilitado el intent de miembros.** Discord no entrega retroactivamente el historial de entradas/salidas. Los datos anteriores a la instalación no se pueden reconstruir desde este bot.
2. La gráfica contabiliza eventos que el bot ha registrado. Si el bot estuvo apagado, no pudo observar esos eventos durante ese intervalo.
3. Los enlaces normales y los enlaces de eventos de Discord aparecen como enlaces pulsables. Si el texto contiene una URL de evento de Discord, el bot añade una reacción 📅 como indicación visual. **La reacción no confirma asistencia ni sustituye al botón de RSVP de Discord.**
4. Los DMs pueden fallar si el usuario tiene bloqueados los mensajes privados del servidor.
5. El bot necesita permisos para ver los canales, enviar mensajes, insertar enlaces, adjuntar archivos y añadir reacciones. No necesita permiso Administrador.
6. La configuración de roles de anuncio define los roles que se mencionan en cada anuncio. Los administradores nativos de Discord siempre pueden administrar el bot.

## 1. Crear la aplicación y el bot de Discord

1. Abre https://discord.com/developers/applications
2. Pulsa **New Application** y ponle `Vanguardia Bot`.
3. En **Bot**, crea el bot y copia su token. Guárdalo como secreto; no lo compartas.
4. En **Bot > Privileged Gateway Intents**, activa **SERVER MEMBERS INTENT**.
5. En **OAuth2 > URL Generator**, marca los scopes `bot` y `applications.commands`.
6. En permisos del bot marca:
   - View Channels
   - Send Messages
   - Embed Links
   - Attach Files
   - Read Message History
   - Add Reactions
7. Abre la URL generada e invita el bot al servidor GOAE.

No actives Administrator si no es necesario.

## 2. Preparar Supabase

1. Abre tu proyecto de Supabase.
2. Entra en **SQL Editor**.
3. Abre `sql/01_vanguardia_bot.sql`, copia todo y ejecútalo una sola vez.
4. En **Project Settings > API**, copia:
   - Project URL
   - `service_role` secret key (o secret equivalente del proyecto)

**Seguridad:** la `service_role` key tiene privilegios elevados. Añádela únicamente como variable secreta en Railway. No la pongas en archivos públicos, frontend, capturas ni GitHub. El archivo `.env` está excluido por `.gitignore`.

## 3. Desplegar en Railway

1. Sube el contenido de este ZIP a un repositorio privado de GitHub (recomendado) o a tu método de despliegue habitual.
2. En https://railway.app crea un proyecto y elige **Deploy from GitHub Repo**.
3. Selecciona el repositorio. Railway detectará el `Dockerfile`.
4. En **Variables**, crea estas variables:

| Variable | Valor |
|---|---|
| `DISCORD_TOKEN` | Token del bot |
| `SUPABASE_URL` | Project URL de Supabase |
| `SUPABASE_SERVICE_ROLE_KEY` | Clave service_role de Supabase |
| `DEFAULT_TIMEZONE` | `Europe/Madrid` |
| `BRAND_NAME` | `LA VANGUARDIA` |
| `BRAND_SIGNATURE` | `COMANDO VIPER · LA VANGUARDIA` |

5. Despliega y revisa los logs. Debes ver `Conectado como ...` y `Comandos slash sincronizados`.
6. Mantén una sola réplica del servicio para evitar procesos duplicados.

## 4. Configuración inicial en Discord

1. Comprueba que el bot aparece conectado.
2. Ejecuta `/setup`.
3. En **Estadísticas**, selecciona el canal para informes.
4. En **Anuncios**, selecciona el canal de comunicados y los roles que recibirán menciones.
5. En **Bienvenida**, activa los DMs, selecciona el canal de tickets/soporte y usa **Editar mensaje** si quieres cambiar el texto.
6. En **Permisos**, selecciona los roles que podrán usar el panel y publicar anuncios. Los administradores nativos de Discord siempre mantienen acceso.
7. Usa **Ver configuración** para comprobarlo todo.
8. Prueba `/estadisticas` y `/anuncio`.

## 5. Variables y personalización

- `DEFAULT_TIMEZONE`: zona horaria predeterminada. La configuración de base de datos guarda la zona horaria del servidor; por defecto se utiliza Europe/Madrid.
- `BRAND_NAME`: nombre institucional.
- `BRAND_SIGNATURE`: firma del pie de los comunicados.
- `assets/emblema_vanguardia.png`: emblema utilizado en el panel y anuncios.

El texto de bienvenida inicial es exactamente el solicitado. También puedes editarlo directamente desde `/setup` → Bienvenida → Editar mensaje.

## 6. Ejemplo de uso

- `/setup` → configura canales y roles.
- `/estadisticas` → publica el informe en el canal estadístico.
- `/anuncio titulo:"Convocatoria oficial" mensaje:"Se convoca a los miembros. Más información: https://discord.com/events/..."`

Los enlaces escritos en el mensaje quedan detectables y clicables en Discord.

## 7. Resolución de problemas

- **No aparecen los comandos:** espera un minuto, comprueba los logs y confirma que invitaste con `applications.commands`.
- **No registra entradas/salidas:** activa Server Members Intent tanto en Developer Portal como en el código (ya está habilitado); reinicia el servicio.
- **No puede mandar DMs:** el usuario puede tener bloqueados los mensajes privados.
- **No publica en un canal:** revisa View Channel, Send Messages, Embed Links y Attach Files.
- **Error de Supabase:** revisa URL, service role key, que el SQL se haya ejecutado y que Railway tenga las variables exactas.
- **Estadísticas sin meses anteriores:** es normal en una instalación nueva; el bot no tiene historial retroactivo.

## Estructura

```text
vanguardia_bot/
├── assets/
│   ├── emblema_vanguardia.png
│   └── emblema_vanguardia_512.png
├── bot/
│   ├── config.py
│   ├── database.py
│   ├── graphics.py
│   ├── main.py
│   └── views.py
├── sql/
│   └── 01_vanguardia_bot.sql
├── .env.example
├── .gitignore
├── Dockerfile
├── railway.toml
├── requirements.txt
└── run.py
```

## Eventos y cronograma

Ejecuta `sql/02_eventos.sql` una sola vez después del esquema inicial. En `/setup` > `Eventos`, configura el canal de cronograma (publicación inmediata al programar), el canal de eventos (recordatorio automático cuatro horas antes), los roles mencionados y los rangos de oficiales autorizados.

Comandos: `/evento`, `/programar-evento` y `/mis-eventos-programados`. La fecha se introduce como `AAAA-MM-DD HH:MM` en la zona `Europe/Madrid` (o la zona horaria configurada en el servidor). El servicio de Railway debe permanecer activo y ejecutarse con una sola réplica.


## Región horaria y formato de eventos

En `/setup` → `Eventos` puedes elegir la región horaria que se utilizará para interpretar la fecha y hora de `/programar-evento`. La selección se guarda en la columna `guild_settings.timezone` ya existente; no requiere una migración SQL adicional.

`/evento` publica una convocatoria sin fecha ni hora. Los eventos programados publican en el canal de cronograma dos mensajes: el cartel con el texto del organizador y un mensaje separado con marcas de tiempo de Discord (`<t:...:F>` y `<t:...:R>`), que cada miembro ve adaptadas a su zona horaria. El recordatorio del canal de eventos tampoco incluye fecha ni hora.

## Documentos paginados (anuncios y eventos)

Los anuncios y eventos muestran directamente la primera página en el canal, con controles de navegación debajo. Cada miembro puede continuar desde la segunda página en una copia efímera privada y avanzar o retroceder sin modificar la vista de otros miembros. La tipografía se mantiene fija; el texto sobrante se distribuye en páginas adicionales.
