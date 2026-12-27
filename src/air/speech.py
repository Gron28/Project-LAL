"""The fixed sentences of LAL Air, in the language the owner writes in. English and Spanish; anything else gets English."""
from __future__ import annotations

import re

from .basics import plain, quoted

ES = set("el la los las un una unos unas de del al que y o en con por para como cual cuando donde quien es son esta estan hay mi tu su se lo le "
         "abre abri abrir cierra busca haz hace pon dime muestra muestrame escribe crea explica quiero necesito puedes podes hola gracias si no "
         "ayuda ayudame hora dia hoy manana ahora minutos segundos recordame avisame poneme decime gracias archivo carpeta pantalla ventana boton "
         "pagina todo todos esto eso este ese cuanto cuantos cuanta cuantas cuales porque sobre desde hasta sin mas "
         "tengo tenes tienes tiene tenemos me te nos les pero muy ya asi tambien soy sos eres somos fue era algo nada alguien nunca siempre otro "
         "otra "
         "mejor peor tarde noche semana mes ano dame decime contame pasame mandame buscame sacame".split())
EN = set("the a an of to in on at with by for and or is are was what which when where who how why this that these those my your it its do does did "
         "can "
         "could please open close search find make show tell write create explain want need hello thanks file folder screen window button page all "
         "from "
         "about into without more much many".split())
# What is only said in one of the two languages; “me”, “no”, “a” and names tell nothing.
SPANISH = ES - {"me", "no", "son"} | set(
    "callate deja importa menos entre estoy estas quieres podrias puede chau chao adios bueno buenas buenos dias ayer horas fecha dos tres cuatro "
    "cinco seis siete ocho nueve diez veinte "
    "treinta cien mil mitad doble raiz dividido abris abrime abreme abras cerra cerrar cierres busco buscar hacer haceme hacelo hazme pone poner "
    "ponme ponelo ponle "
    "ponele ponte dale deci cuentame contesta contestale mostra mostrar mostrame escribi escribir escribime guarda guardar guardame guardalo borra "
    "borrar borrame "
    "elimina copia copiar pega pegar corta cortar sube subi subir subile baja bajar bajale sacale saca sacar apaga apagar prende prender enciende "
    "activa desactiva "
    "lee leer leeme resumi resumime traduce traduci calcula dibuja dibujame crear cambia cambiar anda andate ve vuelve volve volver ir entra inicia "
    "ejecuta maximiza "
    "minimiza imprime imprimi imprimir envia enviar manda mandale elegi elige selecciona marca toca deshacer deshace olvidalo dejalo basta detente "
    "segui sigue seguir "
    "continua explicame limpia mueve espera ordena programame trabajo bien importa aburro duele archivos carpetas ventanas pestana pestanas musica "
    "cancion sonido "
    "volumen silencio brillo modo claro oscuro siguiente anterior correo mensaje foto fotos carta clima lluvia llover noticias precio dolar "
    "presiona presionar pulsa "
    "pulsar apreta aprieta apretar tocar arrastra arrastrar silencia silenciar deshaz pinta pintar pintame pintalo rellena rellenalo agrega "
    "agregale agranda agrandar "
    "achica achicar suma sumale resta restale rojo roja azul verde amarillo amarilla negro negra blanco blanca circulo cuadrado triangulo "
    "rectangulo corazon estrella "
    "flecha listo despacio escuchas che genial barbaro leelo leela llama reproduci".split())
ENGLISH = EN - {"a"} | set(
    "unmute uninstall spell plus were be am his her our their i you he she we they dont will would should have has had there any some hi hey bye "
    "thank sorry good night morning files windows tab "
    "less up down off out over back next last first left right other again then than if but just only too very not never always mind forget help "
    "remind call let give "
    "get send take turn put set save delete remove copy print type press hit click tap push drag scroll select pick choose switch start stop run "
    "play pause skip quit "
    "exit leave go move bring wake read say ask look see check change add use keep buy pay book order undo redo sound volume loud louder quieter "
    "bright brighter "
    "darker dark light mute time date day today tomorrow tonight yesterday week month year minute minutes hour hours second seconds weather news "
    "price one two "
    "three four five six seven eight nine ten twelve twenty hundred half times launch party draw drawing bear near dear ear star "
    "car solar polar popular similar yes yep nope sure nice cool great bigger smaller larger cancel continue paste maximize minimize email don "
    "translate google wait goodbye".split())
# After these comes anything: “poné Let It Be”, “play La vida es un carnaval”. They say which language is spoken.
TAKES = set("play open write type search google translate find call email say pone poneme abri abre abrime escribi escribe busca buscame traduci "
            "traduce "
            "reproduci llama mandale deci".split())
# “spotify”, “weather”; “programame”, “traducilo”, “ventas”: how words look that are in neither list.
LOOKS_EN = re.compile(r"w|k|th|sh|gh|ph|ee|oo|(?:ing|ed|ly|ness|[bcdfgjmpqtvxy])$")
LOOKS_ES = re.compile(r"(?:cion|dad|mente|[ai]ndo|iendo|ador|adora|[ai]d[oa]|it[oa]|ill[oa]|[aei]me|[aei]l[oa]|er[oa]|os[oa]?|as|ar|ir)$")


def language(text, before=""):
    """"es" or "en". What gives no sign (“100/4”, “Spotify”) is in the language of the request `before`."""
    signs = 3 * bool(re.search(r"[¿¡]", text))
    for i, word in enumerate(re.findall(r"[^\W\d_]+", text.lower())):
        bare = plain(word)
        if not i and bare in TAKES:
            signs += 5 if bare in SPANISH else -5
        elif re.search(r"[áíóúñ]", word):
            signs += 2
        elif bare in SPANISH or word in ENGLISH:            # “mové” has an accent, so it is no English “move”
            # The command tells more than the name after it: “escribe hello”, “open La Nacion”.
            signs += ((bare in SPANISH) - (word in ENGLISH)) * (1 if i or len(bare) < 4 else 2)
        elif re.search(r"...[aei]r?l[oa]s?$", bare):        # “borralo”, “cerrarlos”
            signs += 1
        elif len(bare) > 3:
            signs += ("é" in word) + bool(LOOKS_ES.search(bare)) / 2 - bool(LOOKS_EN.search(bare)) / 2
    # A sign as weak as the look of one word (“clear”, “Spotify”) decides nothing against the request before.
    return language(before) if before and abs(signs) < 1 else "es" if signs > 0 else "en"


ROLES = {"button": "botón", "check box": "casilla", "radio button": "opción", "choice": "lista", "field": "campo", "text area": "cuadro de texto",
         "password": "campo de contraseña", "number": "campo numérico", "slider": "deslizador", "tab": "pestaña", "menu": "menú",
         "menu item": "opción de menú",
         "list item": "elemento", "tree item": "elemento", "cell": "celda", "link": "enlace", "text": "texto", "image": "imagen", "group": "grupo",
         "document": "documento", "terminal": "terminal", "canvas": "área de dibujo"}

SENTENCES = {
    # What was done
    # Music
    "music, same": ("I asked the player for another one, but it stays at {what}.", "Le pedí otra al reproductor, pero sigue en {what}."),
    # Drawing in a program
    "closed": ("Closed “{title}”.", "Cerré “{title}”."),
    # Why it was not done
    "not possible": ("The computer did not do it: {why}", "La computadora no lo hizo: {why}"),
    "declined": ("Not done: I need your yes for that.", "No lo hice: para eso necesito tu permiso."),
    # What the owner is asked
    "may press": ("May I press {what} in “{title}”?", "¿Puedo presionar {what} en “{title}”?"),
    "may send to": ("Send “{said}” to “{to}”?", "¿Le mando “{said}” a “{to}”?"),
    "may send": ("I cannot see who gets it. Send “{said}” in “{title}”?", "No veo quién lo recibe. ¿Mando “{said}” en “{title}”?"),
    "may type": ("May I type this into “{title}”?", "¿Puedo escribir esto en “{title}”?"),
    "may key": ("May I press {keys} in “{title}”?", "¿Puedo presionar {keys} en “{title}”?"),
    "may save over": ("Save this over the file “{title}”? You did not ask me to save it.", "¿Guardo esto encima del archivo “{title}”? No me pediste guardarlo."),
    "may replace text": ("This would replace all of the text in “{title}”. May I?", "Esto reemplazaría todo el texto de “{title}”. ¿Puedo hacerlo?"),
    "may switch on": ("May I switch {what} on in “{title}”?", "¿Puedo activar {what} en “{title}”?"),
    "may switch off": ("May I switch {what} off in “{title}”?", "¿Puedo desactivar {what} en “{title}”?"),
    "may drag": ("May I drag {what} to {onto} in “{title}”?", "¿Puedo arrastrar {what} hasta {onto} en “{title}”?"),
    "may draw": ("May I draw this in “{title}”?", "¿Puedo dibujar esto en “{title}”?"),
    "may run": ("{what} is a program, a script or a command, not a document. May I run it?",
                "{what} es un programa, un script o un comando, no un documento. ¿Puedo ejecutarlo?"),
    "may reach": ("{what} is on another computer, and that one learns who you are. May I use it?",
                  "{what} está en otra computadora, y esa puede ver tu nombre de usuario. ¿Puedo usarlo?"),
    "may visit": ("Your request does not name {what}. May I open this address there?", "Tu pedido no nombra {what}. ¿Puedo abrir esta dirección?"),
    "may look up": ("This holds something that is not in your request, and it would go to {what}. May I send it?",
                    "Esto contiene algo que no está en tu pedido, y se enviaría a {what}. ¿Puedo enviarlo?"),
    # What is left to the owner
    "password": ("Please type the password yourself, then say “go on”.", "La contraseña es cosa tuya; yo no la escribo. Para continuar después: "
                                                                         "“sigue”."),
    "system asks": ("“{title}” is a question from the system. Please answer it yourself.", "“{title}” es una pregunta del sistema. La respuesta es "
                                                                                           "cosa tuya."),
    "recording": ("That would end or pause your recording, so I leave it alone.", "Eso terminaría o pausaría tu grabación, así que no lo toco."),
    "human check": ("This page wants to know whether a person is there. That part is yours.", "Esta página quiere saber si hay una persona. Esa "
                                                                                              "parte es tuya."),
    # Showing and explaining
    # Results
    "done": ("Done.", "Listo."),
    "stopped": ("Stopped.", "Detenido."),
    # Instant answers
    "time there, same": ("In {place} it is {time}, the same as here.", "En {place} son las {time}, igual que acá."),
    "already": (", already {day}", ", ya es {day}"), "still": (", still {day}", ", todavía es {day}"),
    "timer rings": ("Reminder: {what}", "Recordatorio: {what}"),
    "volume": ("The volume is at {now} % now; it was at {before} %.", "El volumen está ahora en {now} %; estaba en {before} %."),
    "brightness": ("The screen's brightness is at {now} % now; it was at {before} %.", "El brillo de la pantalla está ahora en {now} %; estaba en "
                                                                                       "{before} %."),
    "volume, same": ("The volume is at {now} % already.", "El volumen ya está en {now} %."),
    "brightness, same": ("The screen's brightness is at {now} % already.", "El brillo de la pantalla ya está en {now} %."),
    "mute, on": ("The sound is off now.", "El sonido ahora está apagado."),
    "mute, off": ("The sound is on now, at {percent} %.", "El sonido ahora está encendido, en {percent} %."),
    "dark mode, on": ("Dark mode is on now.", "El modo oscuro ahora está activado."),
    "dark mode, off": ("Dark mode is off now; everything is light.", "El modo oscuro ahora está desactivado; todo es claro."),
    "switch stays": ("I tried to change this ({name}), but the computer still says {now}.", "Intenté cambiarlo ({name}), pero la computadora sigue "
                                                                                            "diciendo {now}."),
    "no switch": ("This computer does not let me change it ({name}).", "Esta computadora no me deja cambiarlo ({name})."),
    "power, off": ("Shut the computer down now? Programs with unsaved work will ask you first.", "¿Apago la computadora ahora? Los programas con "
                                                                                                 "trabajo sin guardar te van a preguntar antes."),
    "power, restart": ("Restart the computer now? Programs with unsaved work will ask you first.", "¿Reinicio la computadora ahora? Los programas "
                                                                                                   "con trabajo sin guardar te van a preguntar "
                                                                                                   "antes."),
    "power, log out": ("Log out of this computer now? All programs will be closed.", "¿Cierro tu sesión en esta computadora ahora? Se van a cerrar "
                                                                                     "todos los programas."),
    "power, done": ("I told the computer to do it.", "La computadora ya recibió la orden."),
    "locked": ("The screen is locked.", "La pantalla está bloqueada."),
    "forgotten": ("Forgotten: {what}.", "Olvidado: {what}."),
    "cleared": ("The drawings are gone.", "Borré los dibujos."),
    "nothing runs": ("Nothing is running now.", "Ahora no hay nada en marcha."),
    "flaw": ("Something in LAL Air itself went wrong ({error}). The details are in the journal of this session.",
             "Algo falló dentro de LAL Air ({error}). Los detalles están en el diario de esta sesión."),
    "working": ("LAL Air is working – Esc twice stops it", "LAL Air está trabajando – Esc dos veces lo detiene"),
    "escape again": ("Esc again to stop", "Esc otra vez para detener"),
    "stop hint": ("Esc Esc stops", "Esc Esc detiene"),
    "leave again": ("Ctrl+C again to leave", "Ctrl+C otra vez para salir"),
    "stopping": ("Stopping …", "Deteniendo …"),
    "afterwards": ("I will do that next.", "Lo hago a continuación."),
    "noted": ("I will take that into account.", "Lo tengo en cuenta."),
    "thinking": ("Thinking …", "Pensando …"),
    "loading": ("Loading the model; the first answer takes longer …", "Cargando el modelo; la primera respuesta tarda más …"),
    "hello": ("Say what you want in your own words. /help shows examples.", "Se puede pedir con palabras normales. /help muestra ejemplos."),
    "hello, project": ("This folder holds a program, {name}. Ask me about it, or tell me what to change.", "En esta carpeta hay un programa, "
                                                                                                           "{name}. Puedo explicarlo o cambiarlo."),
    "hello, plain": ("A screen reader is running, so everything is shown line by line. For the usual view: air --no-plain",
                     "Hay un lector de pantalla en marcha, por eso todo aparece línea por línea. Para la vista habitual: air --no-plain"),
    "keys": ("**Keys:** ↑ ↓ earlier inputs, Ctrl+R searches them · Ctrl+J a new line · Ctrl+C empties the line, twice leaves",
             "**Teclas:** ↑ ↓ lo escrito antes, Ctrl+R lo busca · Ctrl+J una línea nueva · Ctrl+C vacía la línea, dos veces sale"),
    "/stop": ("stop what is running", "detener lo que está en marcha"),
    "/quit": ("leave", "salir"),
    "bar runs": ("Press **{keys}** in any program and write there what you want. Ctrl+C here ends the request bar.",
                 "**{keys}** abre la barra de pedidos en cualquier programa. Ctrl+C aquí la cierra del todo."),
    "bar hint": ("Ask or tell LAL Air something", "Preguntá o pedí algo a LAL Air"),
    "bar is there": ("The request bar is running already. Press {keys}.", "La barra de pedidos ya está en marcha. Se abre con {keys}."),
    "keys taken": ("Another program uses {keys} already. Start air and choose other keys, for example: /shortcut ctrl+alt+a",
                   "Otro programa ya usa {keys}. Dentro de air se eligen otras teclas, por ejemplo: /shortcut ctrl+alt+a"),
    "keys unfit": ("{keys} cannot open the request bar. Start air and choose other keys, for example: /shortcut ctrl+alt+a",
                   "{keys} no puede abrir la barra de pedidos. Dentro de air se eligen otras teclas, por ejemplo: /shortcut ctrl+alt+a"),
    "no keys": ("No keys are chosen for the request bar. Start air and choose some, for example: /shortcut ctrl+shift+space",
                "No hay teclas elegidas para la barra de pedidos. Se eligen dentro de air, por ejemplo: /shortcut ctrl+shift+space"),
    "no bar": ("There is no request bar on this system yet. Type your requests in the terminal: air",
               "En este sistema todavía no hay barra de pedidos. Los pedidos se escriben en la terminal: air"),
    # What is said in a call. LAL Air never says “yes”, “no” or “stop” aloud in a question: its own voice comes back through the microphone.
    "call slow": ("This takes unusually long. Say “stop” if you do not want to wait.",
                  "Esto tarda más de lo normal. Decí “pará” si no querés esperar."),
    "call hung": ("“{what}” did not get any further, so I gave it up. I am ready for the next thing.",
                  "“{what}” no avanzaba más, así que lo dejé. Ya podés pedirme otra cosa."),
    "call broke": ("Something in me broke, and I have started that part again. Please say the last thing once more.",
                   "Algo en mí falló, y volví a arrancar esa parte. Decime lo último otra vez, por favor."),
    "call failed": ("That did not work, and the window says why.", "No salió, y en la ventana dice por qué."),
    "call nameless": ("without a name", "sin nombre"), "call something": ("something without a name", "algo sin nombre"),
    "call rest": ("The rest is in the window.", "El resto está en la ventana."),
    "call others": ("The other {count} are in the window.", "Los otros {count} están en la ventana."),
    "call name it": ("That needs a little more. Say what I may do, or press the button.", "Para eso hace falta algo más. Decime qué puedo hacer, o "
                                                                                          "tocá el botón."),
    # The call itself, as its owner wants it (ease.py). None of these may hold a word that would end something: the microphone hears it.
    "call or": ("{first} or {last}?", "¿{first} o {last}?"),
    "call choice": ("Number {number}, {what}.", "Número {number}, {what}."),
    "call more choices": ("There are {count} more. Ask me to read on.", "Hay {count} más. Pedime que siga leyendo."),
    "call answer": ("Agree or refuse in your own words, or have me say the question again.",
                    "Aceptá o rechazá con tus palabras, o pedime que repita la pregunta."),
    "call pick": ("Say the name of one of these, or its number.", "Decí el nombre de una de estas, o su número."),
    "call any words": ("Answer in your own words. What you say is what I take.", "Contestá con tus palabras. Uso lo que digas."),
    "call waits": ("When you pause, I wait {seconds} seconds longer now.", "Cuando hacés una pausa, ahora espero {seconds} segundos más."),
    "call waits not": ("When you pause, I wait as long as usual.", "Cuando hacés una pausa, espero lo de siempre."),
    "call slower": ("I speak slower now.", "Ahora hablo más lento."), "call faster": ("I speak faster now.", "Ahora hablo más rápido."),
    "call voice end": ("My voice cannot go further than that.", "Mi voz no da para más."),
    "call voice stays": ("I cannot change how fast this voice speaks.", "No puedo cambiar la velocidad de esta voz."),
    "call voice off": ("I only write now. Everything stands in the window.", "Ahora solo escribo. Todo queda en la ventana."),
    "call voice on": ("I read my answers aloud again.", "Vuelvo a leer mis respuestas en voz alta."),
    "call voice louder": ("I speak louder now.", "Ahora hablo más fuerte."),
    "call voice softer": ("I speak more softly now.", "Ahora hablo más bajo."),
    "call voice sample": ("This is how I sound now.", "Así sueno ahora."),
    "call voices here": ("The better voices are here. You find them in the settings under Voice.",
                         "Ya están las voces mejores. Las encontrás en los ajustes, en Voz."),
    "call voices stay": ("Nothing new was fetched. My voice stays as it is.", "No descargué nada nuevo. Mi voz queda como está."),
    "call voices failed": ("{why} My voice stays as it is.", "{why} Mi voz queda como está."),
    "call sound on": ("You hear a quiet sound now when I have heard you, while I think, and when I am done.",
                      "Ahora escuchás un sonido suave cuando te oí, mientras pienso y cuando termino."),
    "call sound off": ("I make no sounds any more.", "Ya no hago sonidos."),
    "call dozes": ("Say “LAL Air” to talk to me. The microphone is open.", "Decí “LAL Air” para hablarme. El micrófono está abierto."),
    "call dozing": ("I am quiet now, and wait until you say my name.", "Me quedo en silencio hasta que digas mi nombre."),
    "call others talk": ("I also hear others here, so I answer a little later. Say “LAL Air” first, and I answer at once.",
                         "También escucho a otros acá, así que respondo un poco más tarde. Decí “LAL Air” primero y respondo enseguida."),
    "call headset on": ("From the next press I listen through your headset, so you can go to another room. What plays pauses while you talk.",
                        "Desde la próxima vez que aprietes te escucho por los auriculares, así podés ir a otra habitación. Lo que suena se pausa "
                        "mientras hablás."),
    "call headset off": ("From the next press I listen through the computer again, so stay near it.",
                         "Desde la próxima vez que aprietes te escucho de nuevo por la computadora, así que quedate cerca."),
    "call awake": ("I am here.", "Acá estoy."),
    "call opens ask": ("Shall I open by myself after you log in? The microphone is open then, the window shows it, and I only wait for my name.",
                       "¿Me abro solo cuando inicies sesión? El micrófono queda abierto, la ventana lo muestra, y yo solo espero mi nombre."),
    "call opens": ("From the next time you log in I am there. At the end of a call I go on waiting for my name.",
                   "Desde la próxima vez que inicies sesión voy a estar ahí. Al final de una llamada sigo esperando mi nombre."),
    "call opens not": ("All right. I listen only in a call that you begin.", "Bueno. Solo escucho en una llamada que empieces vos."),
    "call opens no more": ("I do not open by myself any more.", "Ya no me abro solo."),
    "call opens first": ("For that I have to go on listening. Ask me to start with the computer, and I explain it.",
                         "Para eso tengo que seguir escuchando. Pedime que me abra cuando prendas la computadora, y te lo explico."),
    "call shut ask": ("Then I cannot hear my name either, and only the keyboard or the mouse opens the microphone again. Shall I close it?",
                      "Entonces tampoco oigo mi nombre, y el micrófono solo se vuelve a abrir con el teclado o el mouse. ¿Lo cierro?"),
    "call hang up": ("Shall I hang up?", "¿Cuelgo?"),
    "card one": ("This waits for your OK: {title}", "Esto espera tu OK: {title}"),
    "card another": ("Another one waits for your OK: {title}", "Hay algo más que espera tu OK: {title}"),
    "card many": ("{count} cards wait for your OK. This is the first one: {title}", "{count} tarjetas esperan tu OK. La primera es: {title}"),
    "card next": ("Next one: {title}", "La siguiente: {title}"),
    "card approved": ("Approved.", "Aprobado."),
    "card sent back": ("Sent back.", "Devuelto."),
    "card why": ("What should change?", "¿Qué tendría que cambiar?"),
    "card needs why": ("I need a reason, so that it can be changed.", "Necesito un motivo, para que se pueda cambiar."),
    "card undone": ("Taken back. It still waits for you.", "Deshecho. Sigue esperándote."),
    "card gone": ("“{title}” was answered somewhere else already.", "“{title}” ya se respondió en otro lado."),
    "card failed": ("I could not write your answer down, so “{title}” still waits.", "No pude anotar tu respuesta, así que “{title}” sigue esperando."),
    "call finish": ("I am not finished yet. Shall I finish it?", "Todavía no terminé. ¿Lo termino?"),
    "call finish it": ("Finish it", "Terminar"), "call drop it": ("Leave it", "Dejarlo"),
    "call still there": ("Are you still there? Otherwise I hang up in a minute.", "¿Seguís ahí? Si no, cuelgo en un minuto."),
    "call was quiet": ("I hung up because nobody spoke for ten minutes.", "Colgué porque nadie habló durante diez minutos."),
    "call deaf": ("I cannot hear yet, because the speech recogniser is missing. The button below asks for it again.",
                  "Todavía no puedo escuchar, porque falta el reconocedor de voz. El botón de abajo lo pide de nuevo."),
    "call muted": ("The microphone is off. The button in the window switches it on again.", "El micrófono está apagado. Se enciende con el botón de "
                                                                                            "la ventana."),
    # How the answers are read aloud, first in the same menu.
    "voice group": ("Voice", "Voz"),
    "voice speaks": ("Read answers aloud", "Leer las respuestas en voz alta"),
    "voice loud": ("Volume", "Volumen"), "voice pace": ("Speed", "Velocidad"),
    "voice airy": ("Airier", "Más aire"),
    "voice which": ("Voice", "Voz"), "voice usual": ("Usual", "La de siempre"),
    "voice stop": ("{coming} – stop it", "{coming} – detener"),
    "voice more": ("Get better voices ({size} MB)…", "Descargar voces mejores ({size} MB)…"),
    "auto group": ("Permissions", "Permisos"),
    "auto": ("Auto: work without asking me", "Auto: trabajar sin preguntarme"),
    "auto yes": ("Auto is on. I only ask before I pay, send, publish, sign, delete or replace something, close what you had open, install, "
                 "or shut down.",
                 "Auto está activado. Solo pregunto antes de pagar, enviar, publicar, firmar, borrar o reemplazar algo, cerrar lo que tenías "
                 "abierto, instalar o apagar."),
    "auto no": ("Auto is off. I ask before every step that matters.", "Auto está desactivado. Pregunto antes de cada paso importante."),
    "models here": ("On this computer", "En esta computadora"),
    "models there": ("On {computer}", "En {computer}"),
    "models online": ("Claude: online, uses your Claude plan and sees pictures of your screen",
                      "Claude: en internet, usa tu plan de Claude y ve imágenes de tu pantalla"),
    "models online used": ("Claude: online, sees your screen. Your plan: {hours} % of 5 hours, {week} % of the week used",
                           "Claude: en internet, ve tu pantalla. Tu plan: {hours} % de 5 horas, {week} % de la semana usado"),
    "models ready online": ("Now I think with {name}. Pictures of your screen go to Anthropic while I work.",
                            "Ahora pienso con {name}. Mientras trabajo, imágenes de tu pantalla van a Anthropic."),
    "claude missing": ("Claude Code is not installed on this computer, and Claude thinks for me through it. Get it from claude.com/claude-code, open a "
                       "terminal, write claude, and sign in with your Claude plan.",
                       "Claude Code no está instalado en esta computadora, y Claude piensa por mí a través de él. Bajalo de claude.com/claude-code, "
                       "abrí una terminal, escribí claude e iniciá la sesión con tu plan de Claude."),
    "models no claude": ("Not installed: claude.com/claude-code", "No está instalado: claude.com/claude-code"),
    "models no ollama": ("None. They need Ollama: ollama.com/download", "Ninguno. Necesitan Ollama: ollama.com/download"),
    "claude silent": ("Claude Code does not answer.", "Claude Code no contesta."),
    "claude signed out": ("Claude Code is not signed in with a Claude plan. Open a terminal, write claude, and sign in.",
                          "Claude Code no tiene iniciada la sesión con un plan de Claude. Abrí una terminal, escribí claude e iniciá la sesión."),
    "claude refused": ("Claude did not answer: {problem} With the gear you can choose another model.",
                       "Claude no contestó: {problem} Con el engranaje podés elegir otro modelo."),
    "models asked": ("I am still looking. Open this again in a moment.", "Todavía estoy buscando. Abrí esto de nuevo en un momento."),
    "models away": ("It does not answer. Is it on?", "No contesta. ¿Está prendida?"),
    "models blind": ("{name} (cannot see the screen)", "{name} (no ve la pantalla)"),
    "models wait": ("Getting {name} ready. This can take a minute or two.", "Preparando {name}. Puede tardar uno o dos minutos."),
    "models ready": ("Now I think with {name}.", "Ahora pienso con {name}."),
    "models failed": ("{name} did not start, so I stay with {old}.", "{name} no arrancó, así que sigo con {old}."),
    "models failed why": ("{why} I stay with {old}.", "{why} Sigo con {old}."),
    # What can be wrong with a model of the owner's own (localmodel.py, core/local.py)
    "starting": ("Starting Ollama, the program that runs the model …", "Inicio Ollama, el programa que hace funcionar el modelo …"),
    "no server": ("The language model does not answer at {server}. Start the program Ollama, which runs it: ollama.com/download",
                  "El modelo de lenguaje no responde en {server}. Abrí el programa Ollama, que lo hace funcionar: ollama.com/download"),
    "strange server": ("The server at {server} is neither Ollama nor compatible with OpenAI.",
                       "El servidor en {server} no es Ollama ni es compatible con OpenAI."),
    "no model at all": ("No model is installed yet. Get one with: ollama pull qwen3.5:4b",
                        "Todavía no hay ningún modelo instalado. Conseguí uno con: ollama pull qwen3.5:4b"),
    "model missing": ("The model {name} is not installed. Get it with: ollama pull {name}\nInstalled now: {others}.",
                      "El modelo {name} no está instalado. Conseguilo con: ollama pull {name}\nInstalados ahora: {others}."),
    "model elsewhere": ("The model {name} runs on somebody else's computer, and everything it is asked would go there. Choose one that runs here.",
                        "El modelo {name} funciona en la computadora de otros, y todo lo que se le pregunta iría allá. Elegí uno que funcione acá."),
    "model blind": ("The model {name} cannot see pictures, and I need one that sees your screen.",
                    "El modelo {name} no puede ver imágenes, y necesito uno que vea tu pantalla."),
    "cannot run": ("The model cannot work now: {problem}\nClose other programs and ask again, or choose a smaller model.",
                   "El modelo no puede funcionar ahora: {problem}\nCerrá otros programas y preguntá de nuevo, o elegí un modelo más chico."),
    "not ready": ("The model server is still starting, or it is busy: {problem}\nAsk again in a moment.",
                  "El servidor del modelo todavía está arrancando, o está ocupado: {problem}\nPreguntá de nuevo en un momento."),
    "does not fit": ("The question does not fit in the model: {problem}", "La pregunta no entra en el modelo: {problem}"),
    "server refused": ("The model server refused: {problem}", "El servidor del modelo lo rechazó: {problem}"),
    "too slow": ("The model did not answer in time. Close other programs and ask again. If that does not help, choose a smaller model.",
                 "El modelo no respondió a tiempo. Cerrá otros programas y preguntá de nuevo. Si no ayuda, elegí un modelo más chico."),
    "broke off": ("The model broke off in the middle of its answer. Please ask again.",
                  "El modelo se cortó en medio de la respuesta. Preguntá de nuevo."),
    "talk room": ("{name} has room for {room} tokens here, and to work on your screen it needs {needed}. Choose another model with the gear.",
                  "{name} tiene acá lugar para {room} tokens, y para trabajar en tu pantalla necesita {needed}. Elegí otro modelo con el engranaje."),
    "talk local": ("The model on your computer did not answer: {problem}", "El modelo de tu computadora no contestó: {problem}"),
    "talk not ready": ("{problem}", "{problem}"),
    "call language": ("I speak English now.", "Ahora hablo en español."),
    "button copy": ("Copy", "Copiar"),
    "button copied": ("Copied", "Copiado"),
    "button close": ("Close", "Cerrar"),
    "button open": ("Open {name}", "Abrir {name}"),
    "button folder": ("Show in folder", "Mostrar en la carpeta"),
    "drawing stays": ("The drawing stays until you press Enter.", "El dibujo queda hasta que presiones Enter."),
    "drawing stays, seconds": ("The drawing stays for {seconds} seconds.", "El dibujo queda {seconds} segundos."),
    "timer stays": ("I stay here until it rings. Ctrl+C ends me, and the reminder with me.", "Me quedo aquí hasta que suene. Ctrl+C me cierra, y "
                                                                                             "así se pierde el recordatorio."),
    "next": ("Next: {what}", "Después: {what}"),
    "no answer": ("No answer came to me. Please ask again, perhaps in other words.", "No me salió ninguna respuesta. Quizás funcione con otras "
                                                                                     "palabras."),
    "no command": ("There is no /{name}. Perhaps: {near}", "No existe /{name}. Quizás: {near}"),
    "left over": ("Last time I was interrupted while working on {what}. The last thing I finished: {last} Say “go on” to continue.",
                  "La última vez algo me interrumpió mientras trabajaba en {what}. Lo último que terminé: {last} Para continuar: “sigue”."),
    "paused": ("Paused. Say “go on” to continue.", "En pausa. Para continuar: “sigue”."),
    "really act": ("Shall I do this on the computer?", "¿Hago esto en la computadora?"),
    "may read web": ("May I look this up on the web: “{words}”?", "¿Puedo buscar esto en la web: “{words}”?"),
    "may read web at all": ("May I read public web pages for this?", "¿Puedo leer páginas web públicas para esto?"),
    "may read web, detail": ("Only what I look for leaves your computer, no files and no pictures. A yes counts until I am closed, a no for this question only.",
                             "Solo sale de tu computadora lo que busco, ningún archivo y ninguna imagen. Un sí vale hasta que me cierres, un "
                             "no solo para esta pregunta."),
    "go on": ("I have tried {rounds} times and am not finished. Shall I go on?", "Llevo {rounds} intentos y todavía falta. ¿Sigo?"),
    "copied": ("Copied.", "Copiado."),
    "forget past?": ("Shall I delete the journals, the list of your earlier requests, the map of your files, the pages I read and the ways I "
                     "learned? "
                     "After that I can no longer take back earlier changes to your files.",
                     "¿Borro los diarios, la lista de tus pedidos anteriores, el mapa de tus archivos, las páginas que leí y los caminos que "
                     "aprendí? "
                     "Después ya no puedo deshacer cambios anteriores en tus archivos."),
    "past forgotten": ("I deleted the journals, the list of your earlier requests, the map of your files, the pages I read, the ways I learned, and "
                       "what I "
                       "needed to take back earlier changes. What you always want stays; see it with /remember",
                       "Borré los diarios, la lista de tus pedidos anteriores, el mapa de tus archivos, las páginas que leí, los caminos que "
                       "aprendí y lo que "
                       "necesitaba para deshacer cambios anteriores. Lo que siempre querés queda; miralo con /remember"),
    "nothing to copy": ("There is nothing to copy yet.", "Todavía no hay nada para copiar."),
    "nothing to undo": ("There is nothing of mine to take back. In a program, say: undo", "No hay nada mío que deshacer. Dentro de un programa sí "
                                                                                          "se puede: deshacer"),
    "new talk": ("A new conversation. What was said before is forgotten.", "Una conversación nueva. Lo que se dijo antes quedó olvidado."),
    "always wanted": ("What you always want:\n{what}", "Lo que siempre tengo en cuenta:\n{what}"),
    "nothing wanted": ("Nothing is remembered. Example: /remember Answer briefly", "No hay nada guardado. Ejemplo: /remember Prefiero respuestas "
                                                                                   "cortas"),
    "no such wish": ("No instruction contains these words. See them with /remember", "Ninguna indicación contiene esas palabras. /remember las "
                                                                                     "muestra todas."),
    "no folder": ("There is no folder {name}", "No existe la carpeta {name}"),
    "working in": ("Working in {name}", "Trabajo en {name}"),
    "working in project": ("Working in {name} (a software project)", "Trabajo en {name} (un proyecto de software)"),
    "no clipboard": ("This computer offers no clipboard here.", "Esta computadora no ofrece un portapapeles aquí."),
    # The bare core (core/): what the model does on the screen, in a line each, and what can go wrong with the model itself.
    "core press": ("click “{what}”", "hacer clic en “{what}”"),
    "core press there": ("click", "hacer clic"),
    "core type": ("type “{what}”", "escribir “{what}”"),
    "core key": ("press {what}", "presionar {what}"),
    "core scroll": ("scroll", "desplazar"),
    "core drag": ("drag", "arrastrar"),
    "core open": ("open {what}", "abrir {what}"),
    "core close": ("close “{what}”", "cerrar “{what}”"),
    "claude used up": ("Your Claude plan is used up for now. With the gear you can choose another model.",
                       "Tu plan de Claude está agotado por ahora. Con el engranaje podés elegir otro modelo."),
    "claude used up until": ("Your Claude plan is used up for now. It is there again at {when}. With the gear you can choose another model.",
                             "Tu plan de Claude está agotado por ahora. Vuelve a estar disponible: {when}. Con el engranaje podés elegir otro modelo."),
    "claude no model": ("Your Claude plan does not offer this model. With the gear you can choose another one.",
                        "Tu plan de Claude no ofrece este modelo. Con el engranaje podés elegir otro."),
    "claude too long": ("This talk has become too long for Claude. I start afresh with a summary of it.",
                        "Esta charla quedó demasiado larga para Claude. Empiezo de nuevo con un resumen."),
    "claude too old": ("This version of Claude Code is too old for me. Open a terminal and write: claude update",
                       "Esta versión de Claude Code es demasiado vieja para mí. Abrí una terminal y escribí: claude update"),
    "claude offline": ("Claude cannot be reached. Is the internet working?", "No llego a Claude. ¿Funciona internet?"),
    "claude busy": ("Claude has too much to do just now. Please say it again in a minute.",
                    "Claude tiene demasiado trabajo en este momento. Decímelo de nuevo en un minuto."),
    "claude retry": ("Claude does not answer yet. I am trying again …", "Claude todavía no contesta. Pruebo de nuevo …"),
    "claude slow": ("No answer from Claude yet. I keep trying.", "Claude todavía no contesta. Sigo intentando."),
    "claude compacting": ("This has become a long talk. I put it in order, that takes about half a minute.",
                          "Esta charla ya es larga. La ordeno, tarda más o menos medio minuto."),
    "claude denied": ("A rule of Claude Code on this computer keeps it from using my tools. Whoever manages it here can change that.",
                      "Una regla de Claude Code en esta computadora no le deja usar mis herramientas. La puede cambiar quien lo administra."),
    "claude again": ("Claude Code stopped in the middle, so I started it again and go on.",
                     "Claude Code se cortó en el medio, así que lo arranqué de nuevo y sigo."),
    "claude gave up": ("Claude Code stopped several times, so I left it there. Please say it again, or choose another model with the gear.",
                       "Claude Code se cortó varias veces, así que lo dejé ahí. Decímelo de nuevo, o elegí otro modelo con el engranaje."),
    "claude second way": ("Claude Code did not take my tools, so I work with it in another way now. It is a little slower.",
                          "Claude Code no tomó mis herramientas, así que ahora trabajo con él de otra manera. Es un poco más lenta."),
    "talk again": ("The model broke off, so I asked it again.", "El modelo se cortó, así que le pregunté de nuevo."),
    "talk nothing": ("The model gave no answer at all. Please say it again.", "El modelo no contestó nada. Decímelo de nuevo, por favor."),
    "talk lost": ("The model did not manage to use my tools, so I stopped. Perhaps a shorter request works, or another model.",
                  "El modelo no logró usar mis herramientas, así que paré. Quizás funcione un pedido más corto, u otro modelo."),
    "talk busy": ("The work before this has not ended yet. Please say it again in a moment.",
                  "El trabajo anterior todavía no terminó. Decímelo de nuevo en un momento."),
    "talk broke": ("Something broke in my own program. The log says what. Please say it again.",
                   "Algo se rompió en mi propio programa. El registro dice qué. Decímelo de nuevo, por favor."),
    "check signed in": ("Claude Code is installed and signed in.", "Claude Code está instalado y con la sesión iniciada."),
    "check tools": ("Claude Code asked for my {count} tools after {seconds} seconds. It can use this computer.",
                    "Claude Code pidió mis {count} herramientas después de {seconds} segundos. Puede usar esta computadora."),
    "check later": ("Claude Code runs, but it has not asked for my tools yet. Some versions do that only at the first question. If it does not do it "
                    "then, I go on in another way and tell you.",
                    "Claude Code funciona, pero todavía no pidió mis herramientas. Algunas versiones lo hacen recién con la primera pregunta. Si "
                    "entonces no lo hace, sigo de otra manera y te aviso."),
    "check ended": ("Claude Code ended at once: {problem}", "Claude Code se cerró enseguida: {problem}"),
    "check second": ("Claude Code cannot be given my tools here. I can still work with it, in a slower way.",
                     "Acá no puedo darle mis herramientas a Claude Code. Igual puedo trabajar con él, de una manera más lenta."),
    # What the abilities of the core say while they work, and what they ask (core/abilities.py).
    "core looks for": ("Looking for files", "Busco archivos"), "core reads": ("Reading {what}", "Leo {what}"),
    "core writes": ("Writing {what}", "Escribo {what}"), "core makes": ("Making {what}", "Armo {what}"),
    "quick group": ("How Claude thinks", "Cómo piensa Claude"),
    "quick": ("Think less, answer sooner", "Pensar menos, contestar antes"),
    "quick yes": ("Claude thinks less before each step now and should be quicker. It may make more mistakes.",
                  "Claude piensa menos antes de cada paso y debería ser más rápido. Puede equivocarse más."),
    "quick no": ("Claude thinks as much as before.", "Claude piensa tanto como antes."),
    "core tries": ("Trying {what}", "Pruebo {what}"), "core looks up": ("Searching the web for {what}", "Busco en la web {what}"),
    "may fetch": ("{name} is not on this computer yet ({size}). May I download it?", "{name} todavía no está en esta computadora ({size}). ¿La bajo?"),
    "may read secret": ("May I read {name}? Its name says that it may hold something secret.",
                        "¿Puedo leer {name}? Por el nombre, puede tener algo secreto."),
    "may write inside": ("May I write {name} into a folder where programs keep their own things?",
                         "¿Puedo escribir {name} en una carpeta donde los programas guardan lo suyo?"),
    "core past": ("what I wrote down about our earlier calls", "lo que anoté de nuestras llamadas anteriores"),
    "may try": ("May I try {name} in a closed box, without your files and without the internet?",
                "¿Puedo probar {name} en una caja cerrada, sin tus archivos y sin internet?"),
    "may sleep": ("Shall I put the computer to sleep?", "¿Pongo a dormir la computadora?"),
    # What the brake of the core asks (core/brake.py): one sentence that can be spoken, with the name of the thing in it. {what} brings its own marks.
    "brake this place": ("this place", "este lugar"), "brake pasted": ("(what is in the clipboard)", "(lo que hay en el portapapeles)"),
    "brake send": ("Press {what} in “{title}”? That sends something.", "¿Presiono {what} en “{title}”? Eso envía algo."),
    "brake pay": ("Press {what} in “{title}”? That pays or can cost money.", "¿Presiono {what} en “{title}”? Eso paga algo o puede costar dinero."),
    "brake pays": ("Pay {amount} with {what} in “{title}”?", "¿Pago {amount} con {what} en “{title}”?"),
    "brake delete": ("Press {what} in “{title}”? That deletes something.", "¿Presiono {what} en “{title}”? Eso borra algo."),
    "brake delete for good": ("Press {what} in “{title}”? That deletes something for good.",
                              "¿Presiono {what} en “{title}”? Eso borra algo para siempre."),
    "brake deletes": ("Delete {what} in “{title}”?", "¿Borro {what} en “{title}”?"),
    "brake deletes for good": ("Delete {what} in “{title}” for good?", "¿Borro {what} en “{title}” para siempre?"),
    "brake and more": ("and {count} more", "y {count} más"),
    "brake publish": ("Publish with {what} in “{title}”? Then others can see it.", "¿Publico con {what} en “{title}”? Después otros lo pueden ver."),
    "brake install": ("Press {what} in “{title}”? That installs something or lowers a protection.",
                      "¿Presiono {what} en “{title}”? Eso instala algo o baja una protección."),
    "brake answers": ("“{title}” says: “{said}” Shall I press {what}?", "“{title}” dice: “{said}” ¿Presiono {what}?"),
    "brake sheet": ("Shall I press there in “{title}”? It may send what I typed.", "¿Presiono ahí en “{title}”? Puede enviar lo que escribí."),
    "brake power": ("May I press {what}? That can lock, restart or shut down the computer.",
                    "¿Puedo presionar {what}? Eso puede bloquear, reiniciar o apagar la computadora."),
    "brake close": ("May I close “{title}”? You had it open.", "¿Puedo cerrar “{title}”? Ya lo tenías abierto."),
    "brake unsaved": ("“{title}” has changes that were not saved. May I throw them away?",
                      "“{title}” tiene cambios que no se guardaron. ¿Los descarto?"),
    "brake closes": ("May I press {what}? That closes something that you may have open.",
                     "¿Puedo presionar {what}? Eso cierra algo que quizás tenías abierto."),
    "brake runs": ("May I run “{line}” in “{title}”?", "¿Puedo ejecutar “{line}” en “{title}”?"),
    "brake destroys": ("May I run “{line}”? That can delete or change something for good.",
                       "¿Puedo ejecutar “{line}”? Eso puede borrar o cambiar algo para siempre."),
    "brake publishes": ("May I run “{line}”? That sends something out of this computer.",
                        "¿Puedo ejecutar “{line}”? Eso envía algo fuera de esta computadora."),
    "brake own": ("May I run “{line}”? That touches my own settings.", "¿Puedo ejecutar “{line}”? Eso toca mi propia configuración."),
    "brake pastes": ("May I paste into “{title}”? I cannot read what is in the clipboard.",
                     "¿Puedo pegar en “{title}”? No puedo leer lo que hay en el portapapeles."),
    "brake unread": ("May I run the line in “{title}”? I cannot read what it says.",
                     "¿Puedo ejecutar la línea en “{title}”? No puedo leer qué dice."),
    "brake unread file": ("May I run {what}? I cannot read what it does.", "¿Puedo ejecutar {what}? No puedo leer qué hace."),
    "brake script": ("May I run {what}? One of its lines is {line}.", "¿Puedo ejecutar {what}? Una de sus líneas es {line}."),
    "brake may send": ("May I send {what}?", "¿Puedo enviar {what}?"), "brake may publish": ("May I publish {what}?", "¿Puedo publicar {what}?"),
    "brake may delete": ("May I delete {what}?", "¿Puedo borrar {what}?"), "brake may over": ("May I replace {what}?", "¿Puedo reemplazar {what}?"),
    "brake may pay": ("May I pay for {what}?", "¿Puedo pagar {what}?"), "brake may install": ("May I install {what}?", "¿Puedo instalar {what}?"),
    "brake may close": ("May I close {what}?", "¿Puedo cerrar {what}?"), "brake may do": ("May I do this: {what}?", "¿Puedo hacer esto: {what}?"),
    # How such a question is answered by voice; it is said at its end (core/answers.py). Each of these is a yes to that question.
    "say yes send": ("Say “yes, send it”.", "Decí “sí, mandalo”."), "say yes publish": ("Say “yes, publish it”.", "Decí “sí, publicalo”."),
    "say yes pay": ("Say “yes, pay it”.", "Decí “sí, pagalo”."), "say yes delete": ("Say “yes, delete it”.", "Decí “sí, borralo”."),
    "say yes over": ("Say “yes, replace it”.", "Decí “sí, reemplazalo”."), "say yes install": ("Say “yes, install it”.", "Decí “sí, instalalo”."),
    "say yes run": ("Say “yes, run it”.", "Decí “sí, ejecutalo”."), "say yes paste": ("Say “yes, paste it”.", "Decí “sí, pegalo”."),
    "say yes close": ("Say “yes, close it”.", "Decí “sí, cerralo”."), "say yes drop": ("Say “yes, throw them away”.", "Decí “sí, descartalos”."),
    "say yes press": ("Say “yes, press it”.", "Decí “sí, presionalo”."),
    "say yes allow": ("Say “yes, I allow it”.", "Decí “sí, lo permito”."),
    "core undone": ("As it was before: {files}.", "Quedó como estaba antes: {files}."),
}
# The words in the window of a call. desktop/link.py hands them to the screen helper, which has none of its own.
CALL = {"ready": ("Talk to LAL Air", "Hablá con LAL Air"),
        "can": ("It answers, looks things up and works in your programs while you talk.", "Contesta, averigua y trabaja en tus programas mientras "
                                                                                          "hablás."),
        "language": ("Speak English or Spanish. Your voice stays on this computer.",
                     "Hablá en español o en inglés. Tu voz no sale de esta computadora."),
        "keys": ("{keys} works from any program.", "{keys} funciona desde cualquier programa."),
        "start": ("Start call", "Llamar"), "retry": ("Try again", "Probar de nuevo"), "again": ("Call again", "Llamar de nuevo"),
        "loading": ("Getting ready", "Preparando"), "listening": ("Listening", "Te escucho"), "thinking": ("Thinking", "Pensando"),
        "hearing": ("I hear you", "Te oigo"), "nearly": ("Nearly done", "Casi listo"), "finished": ("Done", "Listo"),
        "failed": ("That did not work", "No salió"), "asks": ("I need an answer", "Necesito una respuesta"),
        "paused": ("Paused", "En pausa"),
        "still": ("still listening", "te sigo escuchando"), "off": ("microphone off", "micrófono apagado"),
        "step": ("Step {at} of {of}", "Paso {at} de {of}"), "part": ("{at} of {of}", "{at} de {of}"),
        "earlier": ("{count} steps before", "{count} pasos antes"),
        "later": ("{count} more", "{count} más"), "then": ("After that: {what}", "Después: {what}"),
        "working": ("Working", "Trabajando"), "speaking": ("Speaking", "Hablando"), "muted": ("Muted", "Micrófono apagado"),
        "trouble": ("Something is wrong", "Algo no funciona"), "ended": ("Call ended", "Llamada terminada"),
        "deaf": ("LAL Air cannot hear you.", "LAL Air no te oye."),
        "example": ("You can say:\n“What is on my screen?”\n“Open the calculator.”\n“Write a letter to my landlord.”\n“Remind me in ten minutes.”\n"
                    "“Stop.”",
                    "Podés decir:\n“¿Qué hay en mi pantalla?”\n“Abrí la calculadora.”\n“Escribí una carta para mi casero.”\n“Avisame en diez minutos.”\n"
                    "“Pará.”"),
        "unused": ("Not for me: {what}", "No era para mí: {what}"), "mine": ("It was for you", "Era para vos"),
        "long": ("Still thinking", "Sigo pensando"), "larger": ("Larger letters", "Letras más grandes"),
        "smaller": ("Smaller letters", "Letras más chicas"), "history": ("History", "Historial"),
        "lasted": ("It lasted {time}.", "Duró {time}."), "done": ("What was done", "Lo que se hizo"), "talk": ("Conversation", "Conversación"),
        "open": ("The microphone is open", "El micrófono está abierto"), "shut": ("The microphone is closed", "El micrófono está cerrado"),
        "mute": ("Mute", "Silenciar"), "unmute": ("Unmute", "Activar"), "write": ("Write", "Escribir"), "stop": ("Stop", "Parar"),
        "hang up": ("Hang up", "Colgar"), "end call": ("End call", "Cortar la llamada"),
        "write here": ("Write here, Enter sends it", "Escribí aquí y mandalo con Enter"), "say it": ("You can also say it.", "También podés "
                                                                                                                             "decirlo."),
        "small": ("Make small", "Achicar"), "large": ("Make large", "Agrandar"), "close": ("Close", "Cerrar"), "changing": ("One moment", "Un momento"),
        "instead": ("Write instead", "Escribir sin hablar"),
        "models": ("Settings", "Ajustes"),
        # The window of a card that waits for a yes
        "card head": ("Waiting for your OK", "Espera tu OK"), "card answered": ("Answered", "Respondido"),
        "card earlier": ("Card before", "Tarjeta anterior"), "card later": ("Next card", "Tarjeta siguiente"),
        "card mockup": ("mockup, nothing is built yet", "boceto, todavía no hay nada hecho"), "card result": ("result", "resultado"),
        "card before": ("Before", "Antes"), "card after": ("After", "Después"), "card larger": ("Make larger", "Agrandar"),
        "card both": ("Back to both", "Volver a las dos"), "card page": ("Open full page", "Abrir la página completa"),
        "card unseen": ("This picture cannot be shown.", "Esta imagen no se puede mostrar."),
        "card changes": ("What changes", "Qué cambia"), "card checked": ("Checked", "Comprobado"), "card unchecked": ("Not checked", "Sin comprobar"),
        "card advice": ("Recommended: {what}", "Recomendado: {what}"),
        "card hint": ("Say “approve”, or\n“send it back, because…”", "Decí “aprobado”, o\n“devolvelo, porque…”"),
        "card no": ("Send back", "Devolver"), "card yes": ("Approve", "Aprobar"), "card cancel": ("Cancel", "Cancelar"),
        "card write": ("Say what should change, or click here to type", "Decí qué tendría que cambiar, o hacé clic y escribilo"),
        "card type": ("Click here and type what should change", "Hacé clic y escribí qué tendría que cambiar"),
        "card approved": ("Approved", "Aprobado"), "card sent back": ("Sent back", "Devuelto"), "card undo": ("Undo", "Deshacer"),
        "card one": ("1 waits for your OK", "1 espera tu OK"), "card more": ("{count} wait for your OK", "{count} esperan tu OK"),
        "log": ("Show what was heard and done", "Mostrar lo que se oyó y se hizo")}


# “1 days”, “a las 1:05”
SINGLE = re.compile(r"(?<![\w.,:])1 (day|hour|minute|second|time|call|thread|día|hora|minuto|segundo|hilo|consulta|intento)s\b")
ONE_O_CLOCK = re.compile(r"\b(?:([Ss])on )?las (0?1:\d\d)\b")
# “Casilla “Modo oscuro” ahora está activada”: these parts of a window are feminine.
FEMININE = re.compile(r"\b((?:casilla|opción|lista|pestaña|celda|imagen|área)\b[^“”\n]* “[^”\n]*” (?:ahora está|ya no está|ya estaba|quedó) \w+)o\b",
                      re.I)


def agreed(text):
    return FEMININE.sub(r"\1a", text)


class Speech:
    def __init__(self, text="", lang="", before=""):
        self.lang = lang or language(text, before)
        self.column = 1 if self.lang == "es" else 0

    def __call__(self, sentence, **parts):
        text = SENTENCES[sentence][self.column]
        # The title of a page stands between quotation marks. It cannot end them and go on as if LAL Air were speaking.
        parts = {name: quoted(part, 120)[1:-1] if isinstance(part, str) and f"“{{{name}}}”" in text else part for name, part in parts.items()}
        said = SINGLE.sub(r"1 \1", text.format(**parts))
        return agreed(ONE_O_CLOCK.sub(lambda found: f"{ {'S': 'Es ', 's': 'es '}.get(found[1], '')}la {found[2]}", said)) if self.column else said
