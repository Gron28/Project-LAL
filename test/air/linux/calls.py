"""A call from its beginning to its end, for the tests of its window: test_linux_call.py measures every state, and live_linux.py takes its picture.
The texts are those of live_call_window.py, so that the pictures of both systems can be laid side by side."""

LONG = ("Now make it blue and write under it in large letters that this is where the new bus stop will be from the first of March, and then save it "
        "in the folder with the plans for the neighbours and tell them",
        "Ahora pintalo de azul y escribí debajo en letras grandes que aquí va a estar la parada nueva del colectivo desde el primero de marzo, y "
        "después guardalo en la carpeta de los planos para los vecinos")
MAIL = ("Dear Ana,\n\nI will be ten minutes late today because the bus did not come. Please begin without me and keep a chair free.\n\n" * 5,
        "Querida Ana:\n\nHoy llego diez minutos tarde porque el colectivo no vino. Empiecen sin mí y guardenme una silla.\n\n" * 5)


def work(say, phase, over=0, known=True, failed=(), **more):
    """What call.py tells about a request of three steps, of which so many are over."""
    steps = [say("Open “Paint”", "Abrir “Paint”"), say("Save as “house”", "Guardar como “casa”")]
    steps.insert(1, say("Draw a red circle in the middle of the sheet", "Dibujar un círculo rojo en el medio de la hoja"))
    steps = steps if known else steps[:over + 1]
    if phase == "failed":
        steps = steps[:over]
    marks = ["failed" if i in failed else "done" if i < over else "now" if i == over else "next" for i in range(len(steps))]
    request = say("Open Paint, draw a red circle and save it as house", "Abrí Paint, dibujá un círculo rojo y guardalo como casa")
    return {"request": request, "phase": phase, "steps": steps, "marks": marks, "at": min(over + 1, 3) if known else 0, "of": 3 if known else 0,
            "text": "", "then": "", "seconds": 14, **more}


def looks(link, press, open_, es=False):
    """Shows one state after the other and gives its name each time. `press` presses a button by the name of its text in speech.CALL, `open_` makes
    the large window of the strip."""
    say = lambda *both: both[es]
    drawing = say("Drawing a circle in Paint", "Dibujando un círculo en Paint")
    nothing = say("There is no sheet to draw on.", "No hay una hoja para dibujar.")
    yield "01 opened"
    link.call_state("loading", say("Waking the model", "Despertando el modelo"))
    yield "02 getting ready"
    link.call_ask(1, say("Shall I get the speech recogniser? It understands English and Spanish, also mixed, and is 692 MB from pypi.org and huggingface.co. After that it works "
                         "without the internet.",
                         "¿Descargo el reconocedor de voz? Entiende español e inglés, también mezclados, y son 692 MB de pypi.org y huggingface.co. Después funciona sin internet."),
                  ["no", "yes"], [say("Not now", "Ahora no"), say("Get it", "Descargar")], "no")
    yield "03 something is missing"
    link.call_unask()
    link.call_state("loading", say("Getting the speech recogniser: 58 of 692 MB", "Descargando el reconocedor de voz: 58 de 692 MB"))
    yield "04 getting it"
    link.call_state("ready")
    yield "05 ready"
    link.call_state("trouble", say("There is no microphone. Connect one and try again.", "No hay ningún micrófono. Conectá uno y probá de nuevo."))
    yield "06 trouble before"
    link.call_state("listening", seconds=1)
    yield "07 listening"
    link.call_line(1, "you", say("Open Paint and draw a circle", "Abrí Paint y dibujá un círculo"))
    link.call_line(2, "air", say("Opened Paint", "Abrí Paint"), "done")
    link.call_line(3, "air", say("Drew a circle", "Dibujé un círculo"), "done")
    link.call_state("hearing", say("Now make it blue", "Ahora pintalo de azul"))
    link.call_level(0.7)
    yield "08 hearing"
    link.call_state("hearing", say(*LONG))
    link.call_level(1)
    yield "09 hearing much"
    link.call_level(0)
    link.call_line(4, "you", say("What is the weather like in Lima", "Cómo está el tiempo en Lima"))
    weather = say("What is the weather like in Lima", "Cómo está el tiempo en Lima")
    link.call_state("thinking", work={"request": weather, "phase": "thinking", "seconds": 4})
    yield "10 thinking"
    link.call_line(5, "air", say("the news at eight", "las noticias de las ocho"), "unused")
    link.call_state("thinking", work={"request": weather, "phase": "working", "text": say("Thinking", "Pensando"), "seconds": 12,
                                      "then": say("open Spotify", "abrí Spotify")})
    yield "10a thinking for long, and something was not used"
    link.call_state("speaking", say("Cloudy, 19 degrees. It stays dry today.", "Nublado, 19 grados. Hoy no llueve."))
    link.call_level(0.8)
    yield "11 speaking"
    link.call_level(0)
    ask = say("Send this message to Ana?", "¿Le mando este mensaje a Ana?"), ["no", "yes"], [say("Do not send", "No mandar"), say("Send", "Mandar")]
    link.call_ask(2, *ask, "no", say("Hi Ana, I will be ten minutes late.", "Hola Ana, llego tarde."))
    link.call_state("listening")
    yield "12 a question"
    link.call_ask(3, *ask, "no", say(*MAIL))
    yield "13 a question about much"
    link.call_ask(4, say("Which one do you mean?", "¿Cuál es?"), [f"/home/somebody/Documents/Plans/The report of year {i}.docx" for i in range(9)])
    yield "14 many answers"
    link.call_ask(5, say("What name shall the file get?", "¿Qué nombre le pongo al archivo?"))
    yield "15 a question in free words"
    link.call_unask()
    link.call_state("muted")
    yield "16 muted"
    link.call_state("listening")
    press("write")
    yield "17 writing"
    press("write")
    link.call_state("trouble", say("The model does not answer. Ollama may have been closed; start it, and the call goes on by itself.",
                                   "El modelo no responde. Puede que Ollama esté cerrado; al abrirlo, la llamada sigue sola."))
    yield "18 trouble"
    for i in range(5, 17):
        link.call_line(i, "you" if i % 2 else "air", say("A line of the conversation that needs more than one row in this window",
                                                         "Una línea de la conversación que necesita más de una fila en esta ventana"))
    link.call_state("listening")
    yield "19 a long conversation"
    link.call_line(17, "you", say("open Spotify", "abrí Spotify"))              # who asks for something has read what came before
    link.call_state("working", doing=drawing)
    yield "20 strip, working"
    for name, *how in (("working", "working", 1),
                       ("nobody knows how long", "working", 1, False), ("nearly done", "nearly", 2), ("paused", "paused", 1)):
        link.call_state("working", doing=drawing, work=work(say, *how))
        yield f"20 strip, {name}"
    link.call_state("listening", work=work(say, "done", 3, text=say("Saved it as “house”.", "Lo guardé como “casa”.")))
    yield "20 strip, done"
    link.call_state("listening", work=work(say, "failed", 2, failed=(1,), known=False, text=nothing))
    yield "20 strip, failed"
    link.call_state("hearing", say(*LONG))
    link.call_level(0.8)
    yield "21 strip, hearing"
    link.call_level(0)
    link.call_state("listening")
    yield "22 strip, listening"
    link.call_line(18, "air", say("The library is open until eight today. On Saturdays it closes at one, and on Sundays it stays closed.",
                                  "La biblioteca abre hoy hasta las ocho. Los sábados cierra a la una, y los domingos no abre."))
    yield "2a strip, an answer to read"
    link.call_line(19, "you", say("thank you", "gracias"))
    link.call_ask(6, say("Close Paint without saving?", "¿Cierro Paint sin guardar?"), ["no", "yes"],
                  [say("Keep it open", "Dejarlo abierto"), say("Close without saving", "Cerrar sin guardar")], "no")
    yield "23 strip, a question"
    link.call_ask(7, *ask, "no", say(*MAIL))
    yield "24 strip, a question about much"
    link.call_unask()
    link.call_state("muted")
    link.call_state("working", doing=drawing, work=work(say, "working", 1))
    yield "25 strip, muted"
    open_()
    yield "30 working while muted"
    link.call_state("listening")
    link.call_state("working", doing=drawing, work=work(say, "working", 1, then=say("open the calculator", "abrí la calculadora")))
    yield "31 working"
    link.call_state("working", doing=drawing, work=work(say, "nearly", 2))
    yield "32 nearly done"
    link.call_state("listening", work=work(say, "done", 3, text=say("Saved it as “house”.", "Lo guardé como “casa”.")))
    yield "33 done"
    link.call_state("listening", work=work(say, "failed", 2, failed=(1,), known=False, text=nothing))
    yield "34 failed"
    link.call_state("hearing", say(*LONG), drawing, work=work(say, "working", 1))
    yield "35 hearing while it works"
    link.call_ask(8, say("Still to do: “save as house”. Shall I do it for you?", "Todavía falta: “guardar como casa”. ¿Lo hago yo?"), ["no", "yes"],
                  [say("No", "No"), say("Yes", "Sí")], "no")
    yield "36 a question at work"
    link.call_unask()
    many = {"steps": [f"{i}. {drawing}" for i in range(1, 15)], "marks": ["done"] * 7 + ["now"] + ["next"] * 6, "at": 8, "of": 14}
    link.call_state("working", doing=drawing, work={**work(say, "working"), **many, "request": say(*LONG), "then": say(*LONG)})
    yield "37 many steps"
    link.call_line(20, "air", say("Found no colour called “sky”", "No encontré el color “cielo”"), "failed")
    link.call_line(21, "air", "/home/somebody/Documents/" + say("Letter to the landlord.docx", "Carta al dueño.docx"), "file")
    link.call_state("ended", seconds=252)
    yield "26 ended"
