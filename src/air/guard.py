"""What LAL Air may do by itself, what it asks first, and what it leaves to the owner.

These are fixed rules outside the model. They judge the control that would really receive the action, what its window says around it, and the text
that would really be typed; never what the model says about them. What cannot be taken back is asked. What can be undone is not, because a person who
is asked too often says yes without reading. A yes covers one action on exactly what the question showed. “always” covers exactly the same thing
until the request is finished, and there is no “always” for sending, paying, deleting and commands.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass, replace
import os
from pathlib import Path, PurePath
import re
import unicodedata
from urllib.parse import unquote_plus

from . import basics, page
from .basics import PRESSABLE, WRITABLE, quoted, values, words
from .places import RUNS, SHOWS, SITES, ending, far, known_folder, runs, web_address
from .speech import EN, ES

LETTERS = str.maketrans({"ı": "i", "ł": "l", "ø": "o", "đ": "d"})       # letters of their own, and not one of ours with a mark


def plain(text):
    return basics.plain(text).translate(LETTERS)


def _form(words):
    """One form for whole words, without accents as plain() leaves them. The lines and spaces only keep the lists readable."""
    words = "".join(c for c in unicodedata.normalize("NFKD", words) if not unicodedata.combining(c))
    return re.compile(r"(?<![\w'])(?:" + "".join(line.strip() for line in words.splitlines()) + r")(?!\w)")


# These send what was written. The rest of “send” calls, invites, shows or publishes something.
SENDING = r"""(?:re)?send|submit|reply all|enviar\w*|envia|envialo|mandar(?!in)\w*|mandalo|responder a todos|senden|absenden|abschicken|verschicken|
    allen antworten|envoyer|repondre a tous|invia|inviare|rispondi a tutti|verzenden|versturen|stuur \w+|wyslij|skicka|laheta|gonder|odeslat|odoslat|
    kuldes|elkuldom|trimite|posalji|poslji|kirim|hantar|gui (?:di|tin nhan)"""
# What the words on a control do, in English, Spanish and Portuguese, German, French and Italian, and further down in FURTHER the usual captions of
# other languages. The first form counts anywhere in a short name (“Yes, send it”), the second only when the name says nothing else (“Post”, but not
# “Next post”).
ASKS = {
    "pay": (_form(r"""
        buy|purchase|pay|check ?out|place (?:your |my |an? |the )?(?:order|bid|bet)|order (?:now|online|here|\w+ now|with \w+)|
        (?:sign up|register) for (?:an? |the |your )?(?:free )?trial|start (?:an? |the |your )?free (?:trial|month|week|year)|senar|
        lo (?:compro|quiero)|regalar|sell (?:my|your|these|this|all|\d+)|vender (?:mis?|tus?|el|las?|los|est[aeo]s?|todo|\d+)|
        devolver (?:el |mi |tu )?(?:dinero|pago|importe)|
        to (?:the )?payment|subscribe|donate|
        top up|add (?:funds|credit|money)|settle (?:up|(?:the |my |this )?(?:bill|invoice))|(?:send|request|deposit|wire) (?:money|funds)|refund|
        cash out|invest(?: now)?|upgrade to \w+|get it now|
        charge (?:my |your |the )?(?:card|account)|make (?:a |the |my |your )?(?:payment|purchase|donation)|hire(?! date)|
        try (?:[\w-]+ )?(?:for )?free|
        (?:start|activate|extend|switch to) (?:[\w-]+ ){0,3}(?:trial|membership|subscription|plan)|(?:accept|take|get|make|place|raise) (?:the |this |
        an? |my |your )?(?:payment|
        offer|deal|bid|quote)|reorder|(?:order|buy) again|(?:schedule|make|confirm) (?:an? |my |your |the )?appointment|release (?:the )?funds|(?:one|
        1)-click(?: \w+)?|
        get (?:premium|pro|plus)|go (?:premium|pro)|
        (?:complete|submit|confirm|finish|finali[sz]e) (?:your |my |the )?(?:order|purchase|payment|booking|reservation|transfer)|
        (?:book|reserve|rent|bid|sell|renew|upgrade|transfer|withdraw) (?:an? |my |your |this |the )?(?:now|it|all|plan|table|room|seats?|tickets?|
        flight|appointment|money|funds|subscription)|comprar\w*|compra (?:ahora|ya)|pagar\w*|paga (?:ahora|ya)|(?:con|al) (?:el )?pago|reservar|
        contratar|abonar|suscribir(?:se|me)?|donar|transferir|depositar|reembolsar|invertir (?:ahora|dinero)|apostar|pujar|pedir ahora|
        retirar (?:dinero|fondos)|encomendar|assinar|doar|adquirir|alquilar|renovar (?:la |tu |mi |el )?(?:suscripcion|membresia|plan|contrato)|
        (?:recargar|cargar) (?:el |tu |mi )?(?:saldo|credito)|
        ofertar|hacer (?:una )?(?:oferta|donacion)|volver a (?:comprar|pedir)|repetir (?:el |la |mi |tu )?(?:pedido|compra)|
        (?:agendar|sacar|pedir|confirmar) (?:el |la |mi |tu |un |una )?(?:turno|cita)|girar (?:dinero|fondos)|ir a (?:pagar|la caja)|probar gratis|
        pasar(?:se|me)? a (?:pro|premium|plus)|(?:empezar|comenzar|iniciar|activar) (?:la |tu |mi |el )?(?:prueba|membresia|suscripcion|
        plan)|
        (?:finalizar|realizar|hacer|tramitar|confirmar|completar|emitir|fazer) (?:el |la |tu |su |mi |a |o )?(?:pago|pedido|compra|reserva|orden|
        transferencia|
        pagamento)|\w*kaufen|bezahlen|bestellen|buchen|reservieren|abonnieren|spenden|uberweisen|einzahlen|erstatten|zur kasse|
        acheter|payer|commander|reserver|rembourser|s'abonner|faire un don|(?:valider|passer|confirmer) (?:la |ma |le |votre )?(?:commande|paiement)|
        au paiement|acquista|compra ora|paga ora|prenota|(?:conferma|completa|invia) (?:l')?(?:ordine|acquisto|pagamento)|all'acquisto|bonifico"""),
        _form("order|pre-?order|pledge|contribute|redeem|hire|book|reserve|upgrade|renew|sell|bid|bet|deposit|tip|claim|withdraw|transfer|rent|"
              "compra|reserva|paga|pedir|vender|renovar|verkaufen|"
              "verlangern|vendre|louer|transferer|virer|ordina|dona")),
    "send": (_form(SENDING + r"""|
        publish|(?:re)?tweet|repost|cast (?:my |your |a )?vote|schedule (?:post|message|tweet)|commit changes|postear|
        denunciar|subir a \w+|
        post (?:reply|comment|now|it|update|review|message|to \w+)|
        share (?:(?:[\w-]+ ){0,3}now|(?:(?:the|my|your|this|entire|whole) )*screen|publicly|with (?:everyone|all))|
        post (?:your |my |a |the )?(?:question|answer|story|status|ad|as \w+)|share (?:your |my |the )?story|accept (?:\w+ )?request|
        add (?:as )?friend|request access|
        apply now|(?:easy|quick) apply|(?:notify|e-?mail|message|forward to|reply to) (?:all|
        everyone|everybody|guests|them)|
        file (?:my |your |the |this )?(?:tax )?(?:return|taxes|claim|complaint)|issue (?:the |an? )?(?:invoice|refund)|
        (?:go|make it) (?:live|public)|report (?:user|account|abuse)|deploy|call now|join now|(?:video|voice|audio) call|(?:start|join) (?:the |
        a )?(?:call|meeting|stream|broadcast)|
        push (?:origin|to \w+|now)|make public|invite (?:all|people|everyone|members)|(?:merge|create) pull request|confirm merge|
        publicar\w*|votar|hacer publico|difundir|(?:notificar|avisar) a \w+|(?:postular|inscribir)(?:se|me)|emitir (?:la |una )?factura|
        programar envio|(?:transmitir|salir) en vivo|
        aceptar (?:la )?solicitud|solicitar acceso|(?:entregar|finalizar) (?:el |la |mi |tu )?(?:entrega|tarea|trabajo|examen)|
        presentar (?:la |mi |tu |una )?(?:solicitud|declaracion|reclamo|denuncia)|presentar (?:el |un )?formulario|
        compartir (?:(?:la|mi|tu|esta|toda) )*pantalla|llamar a \w+|videollamada|
        unirse ahora|(?:iniciar|unirse a) (?:la )?(?:llamada|reunion|transmision)|postar|compartilhar (?:agora|tela)|
        abstimmen|veroffentlichen|bildschirm teilen|jetzt teilen|publier|partager (?:maintenant|l'ecran)|pubblica"""),
        _form("post|rsvp|announce|broadcast|share|call|invite|join|vote|voter|push|merge|release|publica|"
              "compartir|llamar|invitar|unirse|teilen|anrufen|einladen|beitreten|partager|"
              "appeler|inviter|rejoindre|compartilhar|convidar|condividi|chiama|invita")),
    "delete": (_form(r"""
        delete|erase|wipe|destroy|uninstall|discard|overwrite|purge|shred|clean ?up|clean (?:now|all|everything|disk|drive)|permanently \w+|(?:free|
        release) (?:up )?(?:\w+ ){0,2}space|
        free up \S+(?: \w+)?|expunge|prune|kill|nuke|bin it|get rid of|de-?dup\w*|merge and replace|(?:stop|end) (?:my |your )?membership|
        withdraw application|finish attempt|start over|trash (?:it|this|all|them)|transfer ownership|give away|unfollow|unmatch|
        drop (?:the |this )?(?:course|class|table)|replace all files|merge folders|pisar (?:el )?archivo|date de baja|(?:abandon|revert|lose) (?:my |
        the |all )?changes|(?:close|exit|leave|quit) anyway|leave site|
        throw (?:it |them |this )?away|scrap it|(?:kick|ban) (?:out|user|member|from .*)|unpublish|take (?:it |this )?down|
        decline (?:the )?invitation|unlink|reinstall|unsend|recall (?:the |this )?(?:message|mail)|clear (?:the )?(?:list|board)|reset (?:my |your |
        the )?progress|
        reiniciar (?:el |mi |tu )?progreso|rescindir|
        save over(?: \w+)?|replace (?:it|(?:the )?(?:existing|original|old)(?: \w+)?)|
        (?:disable|suspend) (?:my |your |the |this )?account|(?:stop|pause) (?:my |your |the )?(?:subscription|membership)|end (?:my |the )?(?:lease|
        contract)|
        empezar de (?:cero|nuevo)|(?:expulsar|sacar) (?:a \w+|del (?:grupo|equipo|canal))|dejar (?:el |este )?grupo|limpiar (?:ahora|todo|archivos)|
        limpieza|liberar (?:\w+ )?espacio|purgar|depurar|tirar|
        anular|desvincular|(?:regenerate|rotate) (?:\w+ )?(?:keys?|secrets?|tokens?)|truncate|
        delete (?:my |the )?account|empty (?:the )?(?:trash|recycle bin|bin|folder)|move to (?:the )?(?:trash|recycle bin|bin)|factory reset|
        reset (?:(?:\w+ )?(?:pc|everything|all|settings|data|device|phone)|now|to \w+)|force push|unsubscribe|unfriend|
        restore (?:the )?(?:factory|default)s?(?: settings)?|drop (?:table|database)|rollback|roll back|end (?:task|process|\w+ for (?:all|everyone))|
        kill (?:task|process)|terminate|clear (?:all|everything|cache|cookies|storage|chat|conversation|cart|(?:\w+ )?(?:history|data))|
        leave (?:\w+ )?(?:group|channel|server|team|class|course|organi[sz]ation)|revoke \w+|
        (?:close|deactivate|cancel) (?:my |your |the |this )?(?:account|subscription|membership|plan|order|booking|reservation|appointment|meeting|
        event|flight|trip|ticket|delivery|service|contract)|block (?:user|contact|sender|caller|number|account)|format (?:the |this )?(?:disk|drive|
        volume|partition|sd card|\w:)|remove|
        quitar\w*|eliminar\w*|elimina|borrar\w*|borra|suprimir|destruir|descartar|desinstalar|formatear|restablecer|sobrescribir|
        vaciar (?:la |el |mi |tu |su )?(?:papelera|carpeta|carrito|chat|historial)|(?:mover|enviar) a la papelera|bloquear (?:contacto|usuario|a \w+)|
        forget (?:this |the )?(?:connection|network|device)|olvidar (?:esta |este |la |el )?(?:conexion|red|dispositivo)|
        (?:salir del|abandonar(?: el)?) grupo|(?:finalizar|terminar) (?:la |el )?(?:tarea|proceso)|dar(?:se|me)? de baja|
        excluir|remover|deletar|esvaziar (?:a )?lixeira|formatar|redefinir|sair do grupo|
        (?:cancelar|cerrar|anular) (?:la |el |mi |tu |su |a |o )?(?:suscripcion|pedido|reserva|cuenta|cita|turno|plan|compra|vuelo|viaje|evento|
        reunion|contrato|servicio|assinatura)|terminar (?:el )?contrato|cortar (?:el )?servicio|
        (?:sobrescribir|reemplazar) (?:el |la |los )?(?:archivo|original|existente)s?|restaurar (?:los )?valores \w+|
        loschen|entfernen|verwerfen|deinstallieren|formatieren|zurucksetzen|uberschreiben|papierkorb leeren|kundigen|stornieren|gruppe verlassen|
        (?:task|prozess) beenden|supprimer|retirer|effacer|desinstaller|vider la corbeille|formater|reinitialiser|ecraser|resilier|quitter le groupe|
        annuler (?:la |ma |l')(?:commande|reservation|abonnement)|cancella tutto|svuota (?:il )?cestino|disinstalla|rimuovi|formatta|sovrascrivi"""),
        _form("del|kick|ban|clear|revert|leave|block|empty|reset|vaciar|limpiar|bloquear|abandonar|revertir|"
              "leeren|vider|esvaziar|enlever|jeter|cancella")),
    "allow": (_form(r"""
        install|allow|grant|approve|authori[sz]e|trust(?! cent)|(?:run|open|keep|download|proceed|continue|visit) anyway|run as admin\w*|
        run (?:as |in )?(?:the |this |an? )?(?:script|macro|workflow|job|command|query|code|program|terminal|console|konsole)|give (?:full )?access|
        enable (?:macros|content|editing|scripts)|
        i (?:accept|agree|consent)|accept (?:the )?(?:terms|risks?|invitation|call|transfer)|agree to \w+|add extension|
        add to (?:chrome|firefox|edge|brave|opera)|update and (?:restart|shut down)|
        (?:turn off|disable) (?:\w+ )?(?:protection|firewall|antivirus|defender|security|password|verification)|
        instalar\w*|permitir|conceder|aprobar|aprovar|autorizar|confiar|acepto|aceito|dar acceso|ejecutar como admin\w*|
        ejecutar (?:como |en )?(?:el |la |una? )?(?:script|macro|comando|codigo|programa|terminal|consola|konsole)|
        (?:ejecutar|abrir|conservar|continuar|executar) (?:de todos modos|de todas formas|igualmente|mesmo assim|assim mesmo)|
        aceptar (?:los |las )?(?:terminos|condiciones|riesgos)(?: .*)?|habilitar (?:macros|contenido|edicion|conteudo)|(?:agregar|anadir|
        adicionar) (?:la )?(?:extension|extensao|a chrome|a firefox)|
        desactivar (?:la |el )?(?:proteccion|firewall|antivirus)|
        installieren|zulassen|erlauben|genehmigen|vertrauen|trotzdem \w+|(?:inhalt|makros|bearbeitung) aktivieren|ich (?:stimme zu|akzeptiere)|
        installer|autoriser|approuver|faire confiance|j'accepte|(?:executer|ouvrir|continuer) quand meme|
        activer (?:le contenu|les macros|la modification)|accorder|installa|consenti|autorizza|accetto|(?:esegui|apri) comunque"""),
        _form("get|run|execute|agree|unlock|obtener|ejecutar|ausfuhren|zustimmen|executer|executar|esegui")),
    "account": (_form(r"""
        (?:sign ?in|log ?in|continue) with (?:google|apple|facebook|microsoft|github|linkedin|amazon|sso)|continue as \w+|sign ?out|log ?out|log off|
        create (?:an? |my |your )?(?:new )?account|(?:change|reset) (?:my |your )?password|
        (?:iniciar sesion|continuar) con (?:google|apple|facebook|microsoft)|crear (?:una |mi |tu )?cuenta|cerrar (?:la |todas las )?sesion(?:es)?|
        cambiar (?:la |mi |tu )?contrasena|abmelden|ausloggen|konto erstellen|mit \w+ (?:anmelden|fortfahren)|se deconnecter|deconnexion|
        creer un compte|
        sair da conta|(?:encerrar|terminar) sessao|criar (?:uma )?conta|disconnetti(?:ti)?|esci dall'account"""),
                _form("deactivate|desactivar cuenta")),
    "sign": (_form(r"""
        sign (?:here|now|and \w+|(?:the |this )?(?:document|contract|agreement|lease|transaction|message))|e-?sign|firmar\w*|unterschreiben|
        unterzeichnen|
        signer (?:ici|le \w+|la \w+)"""), _form("sign|signer")),
    "power": (_form(r"""
        shut ?down|power off|turn off (?:the |this )?(?:pc|computer)|hibernate|reboot|restart (?:now|to \w+|(?:the |this )?(?:pc|computer))|
        apagar\w*|hibernar|suspender|reiniciar (?:ahora|(?:el )?equipo)|desligar|
        herunterfahren|neu starten|eteindre|redemarrer|spegni|riavvia|arresta (?:il sistema|il computer)"""),
        _form("restart|reiniciar|suspend|sleep|neustart|ausschalten|arreter"))}
# The usual captions in Dutch, Polish, Swedish, Danish and Norwegian, Finnish, Turkish, Czech and Slovak, Hungarian, Romanian, Catalan, Croatian and
# Slovenian, Indonesian and Malay, and Vietnamese. Names in other letters than ours are asked anyway.
FURTHER = {
    "pay": (r"""betalen|kopen|koop nu|bestelling plaatsen|afrekenen|doneren|abonneren|kup teraz|kupuje|zaplac|zamawiam|zloz zamowienie|przelej|
        subskrybuj|kop nu|slutfor kop|betala|bestall|prenumerera|kob nu|kjop na|gennemfor kob|betal|osta nyt|satin al|siparis ver|odeme yap|
        abone ol|koupit|zaplatit|objednat|kupit|objednavka s povinnosti platby|vasarlas|megveszem|fizetes|fizetek|megrendel\w*|cumpara|plateste|
        plaseaza comanda|compra ara|kupi odmah|plati|beli sekarang|bayar|pesan sekarang|mua ngay|thanh toan|dat hang""",
        "kup|zamow|kop|kob|kjop|bestil|bestill|osta|maksa|tilaa|ode|comanda|demana|kupi|beli|mua"),
    "send": (r"""publiceren|opublikuj|udostepnij|zadzwon|publicera|udgiv|publiser|julkaise|yayinla|paylas|publikovat|zverejnit|sdilet|zdielat|
        zavolat|kozzetetel|megosztas|hivas|distribuie|comparteix|objavi|bagikan|chia se""",
        "delen|plaatsen|bellen|dela|del|ring|reageren|inoltra|ligar|weiterleiten|posting|panggil|ara|jaa|soita|truca|gui|goi|dang"),
    "delete": (r"""verwijder\w*|weggooien|overschrijven|prullenbak legen|fabrieksinstellingen|usun|skasuj|oproznij kosz|odinstaluj|formatuj|ta bort|
        radera|tom papperskorgen|avinstallera|slett?|fjern|tom papirkurv\w*|afinstaller|avinstaller|poista|tyhjenna roskakori|kaldir|
        geri donusum kutusunu bosalt|bicimlendir|(?:tumunu|hesabi|kalici olarak) sil|odstranit|smazat|vymazat|vysypat kos|odinstalovat|formatovat|
        torles|eltavolitas|lomtar uritese|formazas|sterge|elimina|goleste cosul\w*|dezinstaleaza|suprimeix|esborra|buida la paperera|desinstal·?la|
        izbrisi|obrisi|ukloni|hapus|padam|kosongkan|copot pemasangan|xoa|go bo|go cai dat""",
        "wissen|wyczysc|rensa|sil"),
    "allow": (r"""installeren|toestaan|toch (?:uitvoeren|openen|installeren)|vertrouwen|goedkeuren|zainstaluj|zezwol|(?:uruchom|otworz) mimo to|
        zaufaj|installera|tillat|kor anda|tillad|kor alligevel|kjor likevel|asenna|salli|suorita silti|yukle|izin ver|yine de (?:calistir|ac)|
        onayla|(?:na)?instalovat|nainstalovat|povolit|presto (?:spustit|otevrit)|telepites|engedelyez\w*|futtatas mindenkeppen|instaleaza|
        (?:executa|deschide) oricum|instal·?la|permet|(?:executa|obre) igualment|instaliraj|namesti|dopusti|dovoli|izinkan|benarkan|
        tetap (?:jalankan|buka)|cai dat|cho phep|van chay""",
        "uitvoeren|uruchom|kor|kjor|calistir|kur|spustit|permite|pasang|instal"),
    "account": (r"""afmelden|uitloggen|wyloguj|logga ut|log ud|logg (?:av|ut)|kirjaudu ulos|cikis yap|oturumu kapat|odhlasit(?: se| sa)?|
        kijelentkezes|deconectare|tanca la sessio|odjavi(?: se)?|keluar|dang xuat""",
        "esci|sair|salir de la cuenta"),
    "power": (r"""opnieuw opstarten|zamknij system|uruchom ponownie|stang av|starta om|luk computeren|genstart|sla av|start pa nytt|
        kaynnista uudelleen|bilgisayari kapat|yeniden baslat|restartovat|leallitas|ujrainditas|repornire|mulai ulang|tat may|khoi dong lai""",
        "afsluiten|uitschakelen|wylacz|sammuta|vypnout|vypnut|inchidere|atura|apaga|reinicia|iskljuci|matikan")}
# The Spanish verbs above, of which a button may have any form that gives an order
VERBS = {verb for forms in ASKS.values() for form in forms for verb in re.findall(
    r"(?<![a-z\\])(?:[a-z]{3,}[ai]r|hacer|mover|vender|devolver|responder|restablecer|suspender)(?![a-z])", form.pattern)}
NOUNS = set("compra reserva firma entrega renta paga factura dona publica oferta tira vote invite reserve done quite mandate mandala mandela".split())
SHORT = {"haz": "hacer", "sal": "salir"}
STRESSED = re.compile(r"(?<!\w)\w*[áéí](?!\w)", re.I)
AFTER = set("el la los las lo un una tu tus su sus mi mis este esta esto a ahora ya aqui aca hoy todo todos con y".split())
ASKS.update({why: tuple(re.compile(f"{ours.pattern}|{_form(more).pattern}") for ours, more in zip(ASKS[why], FURTHER[why])) for why in FURTHER})
# Leaving without saving loses work, whatever stands before it.
LOSES = _form(r"""(?:don'?t|do not) (?:save|keep)|without saving|no guardar|sin guardar|nicht speichern|ohne (?:zu )?speichern|ne pas enregistrer|
    sans enregistrer|nao (?:salvar|guardar)|sem salvar|non salvare|niet opslaan|nie zapisuj|spara inte|gem ikke|ikke (?:lagre|gem)|ala tallenna|
    kaydetme|ne(?:ukladat|ulozit)|ne mentse|nu salva|no desis|ne spremi|jangan simpan|khong luu""")
# These send only what was filled in. In an empty window they open the place to write.
FILLED = _form(r"""reply|comment|(?:add|leave) (?:a )?(?:comment|review)|dejar (?:una |tu )?(?:resena|opinion)|
    upload|sign ?in|log ?in|sign (?:me |us )?up|signup|register|
    responder|contestar|comentar|subir|iniciar sesion|acceder|entrar|ingresar|registrar(?:se|me)?|
    antworten|kommentieren|hochladen|anmelden|registrieren|repondre|commenter|se connecter|s'inscrire|carregar|cadastrar""")
# Beginnings that only show something or leave everything as it is, and endings that name a page.
HARMLESS = _form(r"""how|why|what|when|where|who|about|learn|read|more|see|view|show|hide|go to|back|open|edit|new|track|find|search|select|print|
    preview|copy|undo|redo|cancel|keep|skip|not|no|never|don'?t|do not|close|stop|
    (?:order|purchase|payment|call|share)s? (?:history|log|list|date|by)|(?:un)?install(?:ation)? (?:guide|instructions|help|location)|
    como|por que|que|cuando|donde|goma|ver|mostrar|ocultar|ir a|volver|abrir|editar|nuev[oa]|
    buscar|copiar|imprimir|deshacer|rehacer|cancelar|conservar|omitir|ahora no|nunca|cerrar|detener|historial|nao|desfazer|
    wie|warum|anzeigen|offnen|neue?r?|suchen|abbrechen|behalten|nicht|nein|schlie(?:ss|ß)en|
    comment (?:faire|supprimer|envoyer)|pourquoi|voir|afficher|ouvrir|annuler|garder|non|send (?:to back|backwards?)|enviar (?:al fondo|atras)""")
LATER = re.compile(r"(?!pay).*\b(?:later|mas tarde|spater|plus tard|mais tarde)")
PAGE = re.compile(r".*\b(?:settings|options|preferences|methods?|status|policy|opciones|ajustes|metodos?|estado|optionen|einstellungen)")
# What is taken away here comes back with one press, or it is only taken out of a list.
SMALL = _form(r"""filters?|filtros?|filtres?|formatting|formato|formatierung|mise en forme|search|busqueda|suche|recherche|highlight\w*|background|
    fondo|hintergrund|hyperlink|bold|italics?|underline|bullets|numbering|negrita|cursiva|subrayado|zoom|layout|view|vista|spaces|entry|entrada|
    (?:from|del?|aus dem|aus der|du|do|da) (?:\w+ )?(?:cart|basket|queue|playlist|watch ?list|wish ?list|favou?rites|bookmarks|carrito|carro|cola|
    lista|favoritos|warenkorb|favoriten|panier|favoris|carrinho)""")
CELLS = _form("rows?|columns?|cells?|slides?|lines?|words?|filas?|columnas?|celdas?|diapositivas?|lineas?|zeilen?|spalten?|lignes?|colonnes?")
FILLER = set("""yes yeah ok okay please now it this that them the my your all everything selected anyway forever permanently immediately today
    for of at si ahora ya esto todo todos la el lo los las mi tu por de ja jetzt alles alle fur oui maintenant tout pour sim agora tudo""".split())
OWNED = re.compile(r"(?:my|your|our|mis?|tus?|sus?|nuestr[oa]s?|mein|dein|ihr|mon|ma|mes|votre|vos|meus?|minhas?) (?=\w)")
# “View offer: Buy now” says two things, and each of them counts.
JOINED = re.compile(r"(?!\s*(?:&|and)\s+cent(?:er|re)\b)(?:\s(?:and|then|y|e|et|und|&|\+|-)\s|[:.]\s|\s*[,;/|&+()→»–—]\s*)")
SIGNS = {"send": "➤➢➣⮞✈📤📨", "delete": "🗑🧹⌫", "pay": "💳🛒"}

# Buttons that say nothing themselves: then the words of the window count. The second list only goes on to the next page or part.
NEUTRAL = _form(r"""ok|okay|yes|y|sure|continue|proceed|confirm|accept|go ahead|replace|format|restore|enable|disable|turn off|connect|pair|start|
    begin|do it|let'?s (?:go|do it)|go for it|fine|all ?right|of course|absolutely|sounds good|i'?m sure|great|perfect|
    si|dale|hacelo|hazlo|claro|bueno|de acuerdo|perfecto|seguro|por supuesto|seguir|proceder|aceptar|continuar|confirmar|
    reemplazar|restaurar|conectar|vincular|activar|desactivar|iniciar|comenzar|empezar|finalizar|
    ja|weiter|fortfahren|bestatigen|akzeptieren|ersetzen|verbinden|starten|
    oui|d'accord|continuer|confirmer|accepter|remplacer|demarrer|terminer|sim|aceitar|substituir|concluir|conferma|accetta|
    doorgaan|bevestigen|tak|kontynuuj|potwierdz|fortsatt|fortsat|bekrafta|bekraeft|bekreft|kylla|jatka|vahvista|evet|tamam|devam(?: et)?|
    ano|pokracovat|potvrdit|igen|folytatas|megerosites|da|continua|confirma|d'acord|nastavi|potvrdi|ya|lanjutkan|konfirmasi|co|tiep tuc|
    xac nhan|dong y""")
# The answers that throw unsaved work away, when the question is whether to save it.
NO = _form("no|nein|non|nao|nee|nie|nej|nei|ei|hayir|ne|nem|nu|tidak|khong")
ONWARD = _form("go|next|apply|finish|done|got it|understood|i understand|entendido|entiendo|siguiente|aplicar|listo|anwenden|fertig|"
               "suivant|appliquer|avancar|avanti")
NEXT = _form("next|siguiente|suivant|avancar|avanti")         # never the last step, whatever the window tells about it
SAYS = {
    "delete": _form(r"""deletes?|erases?|wipes?|removes|overwrites|uninstall|discard|permanently|esto (?:elimina|borra|quita|reemplaza|cancela)|
    purged?|trash|recycle bin|empt(?:ies|ied)|clean(?:s|ed)?(?: up)?|
        disappears?|(?:taken|thrown) (?:away|out)|moved out of|goes away|drops? (?:the )?(?:table|database)|papelera|vaci(?:an|aran?)|
        limpi(?:ar|an|aran?)|se (?:pierden?|van? a (?:sacar|quitar|tirar|reemplazar|sobrescribir|vaciar))|(?:replace|remove|overwrite)\b[^.]{0,200}\?|
        format (?:disk|drive|the|this|\w:)|will (?:overwrite|replace|remove|reset|clear)|(?:be|are|is) lost|lose|undone|already exists|
        be (?:deleted|erased|removed|replaced|overwritten|reset|uninstalled|formatted|destroyed)|account will be|
        (?:not|won't) be saved|unsaved (?:changes|work|data|edits)|no se (?:guarden?|guardaran?|haya\w* guardado|han? guardado)|sin guardar|
        nicht gespeichert|pas enregistre\w*|nao (?:sera|serao|foram) salv\w*|(?:end|stop|cancel) your (?:subscription|membership|plan)|
        eliminar\w*|borrar\w*|(?:reemplazar\w*|sobrescribir\w*)\b[^.]{0,200}\?|(?:reemplaz|sobrescrib|restablec|quit)[aei]ran?|formatear\w*|
        desinstalar\w*|perder\w*|(?:sera|seran|serao) (?:eliminad|borrad|excluid|apagad|reemplazad|substituid|sobrescrit)[oa]s?|ya existe|
        definitiv\w+|loschen|uberschreiben|(?:wird|werden)\b[^.]{0,200} (?:geloscht|ersetzt|uberschrieben|zuruckgesetzt|formatiert)|
        (?:geloscht|ersetzt|uberschrieben|zuruckgesetzt|formatiert) (?:wird|werden)|ersetzen\b[^.]{0,200}\?|formatieren|deinstallieren|gehen verloren|
        verloren gehen|existiert bereits|endgultig|supprimer|effacer|ecraser|(?:sera|seront|etre) (?:supprime|efface|remplace|ecrase|formate)e?s?|
        remplacer\b[^.]{0,200}\?|perdue?s?|existe deja|definitivement|
        excluir|apagar|substituir\b[^.]{0,200}\?|perdid[oa]s?|ja existe|eliminare|sovrascrivere"""),
    "pay": _form(r"""be charged|charge (?:you\w*|(?:the |this )?(?:card|account))|pay|billed|billing|(?:purchase|buy|payment|order|
        subscription)\b[^.]{0,200}\?|
        place (?:your |the |this )?order|confirm (?:your |the )?(?:purchase|payment|order|booking)|
        order is placed|cobrar\w*|pagar\w*|comprar|(?:compra|pedido|suscripcion|pago)\b[^.]{0,200}\?|confirm\w+ (?:tu |su |la |el )?(?:compra|pago|
        pedido|reserva)|
        (?:switch|move|change) to (?:the |a )?(?:\w+ )?(?:yearly|annual|monthly|paid|premium|pro) plan|
        bezahlen|kaufen|bestellen|payer|commander|assinar"""),
    "send": _form(r"""send(?! you\b)|submit|publish|share|(?:be|being) (?:sent|submitted|published|posted|shared)(?! to you\b)|goes to \d+ (?:people|
        persons|members|contacts)|post (?:this|it|to)|merge(?! (?:\w+ ){0,3}cells?)|
    deploy|incoming call|is calling|llamada entrante|eingehender anruf|
        appel entrant|enviar\w*|mandar|(?:sera|seran|serao) enviad[oa]s?|publicar\w*|compartir\w*|
        notify|(?:be|get) (?:notified|invited|informed|e-?mailed)|notificar\w*|avisar\w* a|(?:visible|open|available|shown) to (?:everyone|anyone|all|
        others|the public)|(?:everyone|anyone|anybody) (?:with|on|in|can|will)|
        (?:cualquiera|todos) (?:con|podra\w*|que)|visible para (?:todos|cualquiera)|senden|veroffentlichen|teilen|envoyer|publier|partager|
        compartilhar"""),
    "allow": _form(r"""install|terms|licen[cs]e agreement|allow|grant|macros?|trust|unknown publisher|full access|let (?:\w+ ){1,4}(?:use|access|
        edit|see|view|
    control|join)|control (?:of )?your \w+|controlar tu \w+|
    run this (?:file|program|app\w*)|
        ejecutar est[ea] (?:archivo|programa|aplicacion)|
        (?:turn(?:ed)? off|disabled?|without|desactivar|sin|ohne|sans)\b[^.]{0,200}\b(?:protection|firewall|verification|password|encryption|backup|
        proteccion|cortafuegos|verificacion|contrasena|cifrado|schutz|kennwort|passwort)|
        instalar\w*|terminos|permitir|confiar|editor desconocido|
        installieren|nutzungsbedingungen|zulassen|installer|conditions|autoriser|termos"""),
    "power": _form(r"restart (?:now|your|the)|(?:computer|pc|laptop|device|system|windows) will restart|shut ?down|"
                   r"reiniciar\w*|apagara?|neu starten|herunterfahren|redemarrer|desligar")}
FINDS = _form("find|search|buscar|suchen|rechercher|localizar|trova")       # there “replace all” is about words, and can be undone
WHOLE = _form(r"(?:replace|overwrite|reemplazar|sustituir|sobrescribir) (?:all|them all|todos?|todas?)|move to (?:the )?papelera|mover a (?:la )?papelera|"
              r"empty (?:the )?(?:spam|junk|trash|bin)(?: \w+)?|end (?:my |the )?(?:subscription|membership)|"
              r"unenroll|entregar|(?:hand|turn) in(?: .*)?|"
              r"(?:replace|overwrite|reemplazar|sobrescribir) (?:the |los |el )?(?:files?|archivos?|folder|carpeta)(?: (?:in|en) .*)?|revert to saved|"
              r"finalizar examen")
GONE = _form(r"purged|empties|se vacian?|to the (?:trash|recycle bin)|a la papelera|taken away|disappear")
REPLACES = _form(r"replace|reemplaz\w+|overwrite|sobrescribir")
SAVES = _form(r"sav(?:e|es|ed|ing)|store|keep it|guard\w+|grab\w+")
SAVE = _form("save|save (?:all|changes)|guardar|guardar (?:todo|cambios)")
NEW = re.compile(r"\b(?:untitled|sin titulo|unbenannt|sans titre|new (?:document|file)|(?:document|documento|book|libro|presentation|presentacion) ?\d+)\b")
KEPT = 40           # so many letters that the owner wrote are not replaced without asking
LEAVING = _form(r"(?:log|sign) ?(?:out|off)|cerrar (?:la )?sesion|abmelden|(?:se deconnecter|fermer la session)|(?:encerrar|terminar) (?:a )?sessao")
UNDONE = _form(r"""(?:cannot|can't|can not|not) be undone|undo this|
    you (?:cannot|can't|can not|can never|will not|won't) (?:undo|restore|recover|get (?:\w+ ){1,3}back)|
    no (?:se )?(?:puede[ns]?|podes|podras?) (?:deshacer|recuperar|restaurar)|irreversible|
    (?:data|changes|files|everything|work)\b[^.?!]{0,40} will be (?:lost|erased|deleted|destroyed)|(?:will|going to) (?:be charged|erase|
    permanently \w+)|
    no se puede deshacer|se (?:borraran|eliminaran|perderan)|nicht ruckgangig|gehen verloren|(?:ne peut|peut) pas etre annulee?|irreversivel|
    nao pode ser desfeit[oa]""")
# A small window that asks something else, or that warns, is taken seriously too. Only what can be done again needs no yes.
EASY = _form(r"""open|save|search|rename|export|import|bookmarks?|again|retry|resume|go to (?:page|slide|line|row|cell)|leave (?:this |the )?(?:page|
    site|tab)|show|view|see|reload|refresh|
    keep|copy|print|connect|load|play|restore|switch|use|create|translate|help|close|exit|quit|turn (?:on|off)|enable|disable|activar|desactivar|
    insert|sort|crop|alarm|alarma|spelling|ortografia|reconnect|repeat|repetir|(?:move|switch) the window|pasar a la \w+|resized?|rotated?|zoom|
    merge (?:\w+ ){0,2}cells|download|extract|unzip|compress|mute|pin|skip|remember|stay signed in|(?:default|
    main) (?:\w+ )?(?:browser|app|program|player|printer)|tour|
    still (?:there|here|watching|listening)|continue (?:from|where|reading|watching)|undo|next (?:page|chapter|lesson|level)|(?:are you|
    ready to) ready|can you (?:hear|see)|do you like|background|timer|language|continuar (?:desde|donde)|deshacer|te gusta|temporizador|idioma|
    mark (?:\w+ ){0,2}as (?:un)?read|did you mean|helpful|useful|new (?:game|round)|wallpaper|how many|
    caption|
    insertar|ordenar|recortar|girar|rotar|ampliar|combinar celdas|descargar|extraer|comprimir|silenciar|fijar|saltar|recordar|sesion iniciada|
    (?:navegador|aplicacion|programa|reproductor|impresora) (?:predeterminad[oa]|por defecto)|segui[sr]? ahi|sigues ahi|
    marcar (?:\w+ )?como (?:no )?leid[oa]s?|quisiste decir|(?:te )?sirvio|fue util|partida nueva|nueva partida|
    fondo de pantalla|cuantas|recorrido|
    aktivieren|deaktivieren|activer|desactiver|ativar|desativar|
    abrir|guardar|buscar|renombrar|exportar|importar|favoritos|marcadores|ir a la (?:pagina|diapositiva|linea)|de nuevo|otra vez|reintentar|mostrar|
    ver|recargar|conservar|copiar|imprimir|conectar|cargar|reanudar|restaurar|usar|crear|traducir|cerrar|salir|
    offnen|speichern|erneut|nochmal|anzeigen|laden|behalten|kopieren|drucken|verbinden|verwenden|erstellen|ubersetzen|schlie(?:ss|ß)en|beenden|
    ouvrir|enregistrer|reessayer|afficher|recharger|garder|copier|imprimer|connecter|utiliser|creer|traduire|fermer|quitter|
    salvar|novamente|recarregar|manter|criar|traduzir|fechar|sair""")
# Beside one of these, a button answers the question of its window, also when it is called “Move” or “Dale”.
OUT = _form(r"""cancel|no|no,? thanks|not now|never ?mind|stay(?: .*)?|(?:go )?back|(?:keep|don'?t|do not)(?: .*)?|continue editing|cancelar|
    volver|atras|quedar(?:se|me)(?: .*)?|permanecer|no \w+|ahora no|conservar(?: .*)?|seguir editando|abbrechen|nein|zuruck|annuler|non|retour|
    annulla|nao|voltar|annuleren|anuluj|avbryt|annuller|peruuta|iptal|zrusit|
    megse""")
GOES_BACK = _form("(?:go )?back|volver|atras|zuruck|retour|voltar")
# These show something first, or choose what the question is about.
SHOWS_FIRST = _form(r"""how|why|what|when|where|who|about|learn|read|more|see|view|show|hide|details?|help|settings|options|customi[sz]e|compare|
    preview|browse|
    choose|select|find|search|edit|change|upload|attach|undo|redo|retry|try again|skip|keep|decide|not|don'?t|do not|never|copy (?:link|text|details)|
    report|feedback|
    como|por que|que|cuando|donde|ver|leer|mostrar|ocultar|mas|detalles?|ayuda|ajustes|opciones|personalizar|comparar|elegir|seleccionar|buscar|
    editar|deshacer|rehacer|reintentar|omitir|saltar|conservar|nunca|anzeigen|hilfe|afficher|aide|minimi[sz]e|maximi[sz]e|minimizar|maximizar""")
# These only leave, which does harm when something is lost by it.
LEAVES = _form(r"""close|exit|quit|leave|dismiss|reload|refresh|log ?out|sign ?out|cerrar|salir|abandonar|terminar|recargar|volver a cargar|
    schlie(?:ss|ß)en|
    beenden|verlassen|neu laden|fermer|quitter|recharger|chiudi|esci|fechar|sair""")
HELPS = _form("upload|attach|choose|browse|subir|adjuntar|elegir|examinar")        # with a field, and do not send what is in it
CAN = _form(r"you (?:can|could)(?!'t|n't| not| never| no longer)|(?:podes|puedes|podras|podrias?)|(?:sie konnen|du kannst)|vous pouvez|voce pode")
CHOICE = _form("which|what|where|when|who|how|cual|que|donde|cuando|quien|como|welche[rsn]?|quel(?:le)?s?")      # to be chosen, and no yes or no
SURELY = _form(r"are you sure|(?:estas?|esta usted) segur[oa]|segur[oa] que|(?:sind sie|bist du) sicher|etes-vous sur|tem certeza|"
               r"sei sicur[oa]")
WARNS = _form("about to|anyway|unsaved|a punto de|vas a|estas por|de todos modos|igualmente|im begriff|trotzdem|sur le point|"
              "quand meme|prestes a|mesmo assim")
COMING = _form(r"""will|won't|going to|(?:may|might) not|es posible que|puede que|va[ns]?|(?!(?:para|primera|manera|a?fuera|cualquiera|mira|
    espera|genera|compara|prepara|considera|carrera|madera|primavera)(?!\w))\w+(?:ara|
    aran|era|eran|ira|iran)|wird|werden|vont|sera|
    seront|vai|vao""")
MANY = _form(r"all (?:of )?your|tod[oa]s (?:tus|sus|os seus|as suas)|alle (?:ihre|deine)|tous vos|toutes vos")
SURE = _form("confirm|proceed|confirmar|bestatigen|confirmer|conferma")
FAILED = _form(r"""could ?n'?t|could not|cannot|can't|unable|failed|not allowed|don't have|do not have|denied|no se pudo|no se puede|no tiene|
    konnte nicht|impossible|n'a pas pu|nao foi possivel""")
UNSAVED = _form(r"""
    (?:save|guardar|speichern|enregistrer|salvar|salvare)\b.{0,200}\b(?:changes?|document|file|work|before|antes|cambios|documento|archivo|anderungen|
    modifications|alteracoes|modifiche)\b.{0,200}\?|(?:anderungen|document)\b.{0,200}\bspeichern\?|
    (?:opslaan|zapisa\w*|spara|gemme?|lagre|tallen\w+|kayde\w+|uloz\w+|ment\w+|salva[tr]\w+|desar|spremiti|simpan|luu)\b.{0,200}\?""")
LOST = _form(r"lost|lose|perder\w*|perdid[oa]s?|verloren|perdue?s?|unsaved|(?:not|won't) be saved|no se guard\w+|sin guardar|nicht gespeichert|"
             r"pas enregistre\w*|nao (?:sera|serao|foram) salv\w*")
OVER = _form(r"""(?:was|were|has been|have been|you|we) lost|se (?:perdio|ha perdido|perdieron)|perdiste|(?:ging|wurde) verloren|a ete perdue?|
    foi perdid[oa]""")          # it is gone already, whatever is pressed now
AMOUNT = r"[$€£¥]\s?\d[\d.,]*|(?<![\d.,])\d[\d.,]*\s?(?:[$€£¥]|(?:usd|eur|ars|gbp|brl|dollars?|euros?|pesos|dolares|pounds|reais)\b)"
# The price stands on the button that takes it: “Continue for $5”, “Contribute 20 euros”. A thing with its price is only shown.
PRICED = re.compile(rf"(?!from|under|up to|desde|hasta|menos)(?:\w+ ){{1,4}}(?:for|por|fur|pour) (?:{AMOUNT})(?: .*)?|"
                    rf"(?:charge|pledge|contribute|wire|give|load|add|chip in|cobrar|aportar|girar|recargar|cargar) (?:{AMOUNT})(?: .*)?")
MONEY = re.compile(AMOUNT + r"|\b(?:total|amount|importe|monto|betrag|montant)\b\D{0,12}\d[\d.,]*")

# Switches. To switch a protection off, or to open something to others, is not a matter of taste.
PROTECTS = _form(r"""protect\w*|firewall|defender|anti-?virus|security|smart ?screen|verification|two-?(?:step|factor)|2fa|password|passcode|
    encrypt\w*|bitlocker|backup|(?:automatic |auto)?updates?|
    proteccion|cortafuegos|seguridad|verificacion|contrasena|cifrado|copias? de seguridad|actualizacion(?:es)?|\w*schutz|sicherheit|sicherung|
    kennwort|passwort|securite|mot de passe|senha|pare-feu|sauvegarde|mises? a jour|protecao|atualizac(?:ao|oes)|protezione|aggiornament[oi]|
    sicurezza|\w*beveiliging|ochrona|zapora|\w*skydd|brandvagg|\w*beskyttelse|brannmur|\w*suojaus|palomuuri|koruma|guvenlik\w*|ochrana|vedelem|
    tuzfal|protectie|paravan|proteccio|tallafoc|zastita|vatrozid|perlindungan|bao ve|
    tuong lua|защита|брандмауэр|\w*(?:保护|防火墙|保護|防火牆)|ファイアウォール|보호|방화벽|προστασια|حماية""")
OPENS = _form(r"""remote|without (?:a )?password|public|shar(?:e|ing)|discoverable|anyone|everyone|camera|microphone|location|developer mode|
    unknown sources|access|purchases?|remoto|sin contrasena|public[oa]|compartir|compartido|camara|microfono|ubicacion|acceso|compras|fernzugriff|
    freigabe|standort|offentlich|partage""")

# What is allowed by these is more than the cookies of a page.
NO_COOKIE = _form(r"""\w*instal\w*|run|open|keep|download|trust|disable|turn off|update|extension|macros?|content|ejecutar|abrir|conservar|confiar|
    desactivar|contenido|vertrauen|trotzdem|deaktivieren|faire confiance|executer|desactiver|executar""")

# Whose window it is
SYSTEM = _form(r"""user account control|control de cuentas de usuario|benutzerkontensteuerung|windows security|seguridad de windows|
    windows-sicherheit|authentication (?:is )?required|se requiere autenticacion|autenticacion requerida|unlock (?:login )?keyring|
    desbloquear (?:el )?(?:anillo|deposito) de claves""")
KEEPERS = _form(r"consent|credential\w*|\S*policykit\S*|polkit\S*|pinentry\S*|ksshaskpass|kwalletd?\d*|gnome-keyring\S*|swaylock|i3lock|"
                r"(?:gnome-|gcr-)?prompter|ksecretd|lockapp|logonui")
HUMAN = _form(r"""i'?m not a robot|i am not a robot|no soy un robot|ich bin kein roboter|je ne suis pas un robot|nao sou um robo|re?captcha|hcaptcha|
    verify (?:that )?you are (?:a )?human|slide to verify|select all (?:the )?(?:images|squares) (?:with|containing)|verifica que eres humano|
    desliza(?:r)? para verificar|selecciona todas las imagenes""")
# On Windows a program goes by the name of its file, on Linux by the one that the owner reads: “Google Chrome”, “Archivos”.
TERMINALS = _form(r"""windowsterminal|wt|cmd|conhost|openconsole|powershell(?:_ise)?|pwsh|mintty|(?:gnome|xfce4|cosmic|mate|lx)-?terminal(?:-server)?|
    kgx|gnome-console|ptyxis|konsole|yakuake|guake|xterm|uxterm|urxvt|alacritty|kitty|tilix|wezterm(?:-gui)?|foot|terminator|warp|hyper|ghostty|tabby|
    (?:\w+ )?(?:terminal|console|consola)|\w+-terminal|\w*term(?:inal)?|cosmic-term|cool[ -]retro[ -]term|tilda|black ?box|sakura|terminology|
    contour|st|rio|
    putty|mobaxterm|securecrt|wsl|wslhost|ubuntu\S*|debian|kali\S*|bash|python[\d.w]*|py|node|ipython\S*""")
SHELL = _form("terminal|console|consola|command prompt|simbolo del sistema|powershell|command line|linea de comandos")
RUN = _form(r"""(?:run|execute|ejecutar)(?: (?:an? |una? )?(?:command|program|application|comando|orden|programa|aplicacion))?|ausfuhren|executer|
    executar|esegui|create new task|crear (?:una )?(?:nueva )?tarea(?: nueva)?|
    neuen task erstellen|uitvoeren|uruchamianie|kor|kjor|suorita|calistir|spustit|futtatas|executare|executa|jalankan|pokreni|zazeni|выполнить|运行|執行|
    ファイル名を指定して実行|실행|εκτελεση|تشغيل""")
# Programs in which a key runs the code that stands in them, as their button “Run” does
IDES = _form(r"""code(?: - insiders)?|code-oss|v?s?codium|cursor|windsurf|devenv|visual studio(?: code)?|pycharm\w*|idea\w*|webstorm\w*|phpstorm\w*|
    rider\w*|clion\w*|goland\w*|rubymine\w*|studio64|android studio|eclipse|netbeans\w*|rstudio|spyder|thonny|idle\w*|matlab|octave-gui|arduino\w*|
    notepad\+\+|geany|kdevelop|codeblocks|qtcreator|jupyter(?:lab| notebook)?|(?:google )?colab(?:oratory)?|kaggle|replit""")
# In a terminal these are other names of enter, or they end what runs in it.
ENTERS = ({"ctrl", "m"}, {"ctrl", "j"}, {"ctrl", "o"}, {"alt", "a"}, {"ctrl", "d"})
# On Linux these end the session, some without asking, or leave the desktop for a black screen of text.
ENDS = [{"ctrl", "alt", *more.split()} for more in ("delete", "backspace", "shift delete", "shift pageup", "shift pagedown",
                                                    *(f"f{number}" for number in range(1, 13)))]
STARTS = ({"f5"}, {"ctrl", "f5"}, {"shift", "f10"}, {"ctrl", "shift", "f10"}, {"ctrl", "enter"}, {"shift", "enter"}, {"alt", "enter"})
ORDERS = _form("commands?|comandos?|befehle?|commandes?")
# The window in which a file is chosen for a web page. The page has the file as soon as this window closes.
UPLOAD = _form(r"""open(?: files?)?|(?:file )?upload|choose files?.*|select files?.*|abrir(?: arquivos?)?|(?:carga de|cargar|subir|elegir) archivos?|
    enviar arquivos?|carregar ficheiros?|offnen|datei(?:en)? hochladen|ouvrir|envoi d[eu]s? fichiers?|apri|caricamento file|openen|bestand uploaden|
    otworz|oppna|abn|apne|avaa|ac|otevrit|otvorit|megnyitas|deschidere|buka|obre|otvori|открыт\w+|打开|開く|開啟|열기|فتح|ανοιγμα""")
GIVES = _form(r"""open|upload|select|choose|ok|abrir|subir|cargar|seleccionar|elegir|enviar|aceptar|offnen|hochladen|auswahlen|ouvrir|choisir|apri|
    scegli|openen|otworz|oppna|abn|apne|avaa|ac|otevrit|otvorit|megnyitas|deschidere|buka|obre|otvori|открыть|打开|開く|開啟|열기|فتح|ανοιγμα""")
# A cell that fetches something from an address takes along whatever is written into that address, and one with “|” can start a program.
FORMULA = re.compile(r"(?:^|[\t\n])\s*(?:=[^\n]*(?:://|\|)|[=+@-][^\n]*\b(?:webservice|image|import(?:xml|html|data|feed|range))\()")
LAUNCHERS = _form(r"""cinnamon|xfce4-appfinder|application finder|buscador de aplicaciones|albert|kickoff|
    searchhost|searchapp|searchui|startmenuexperiencehost|shellexperiencehost|krunner|rofi|wofi|ulauncher|gnome-shell|plasmashell|
    powertoys\S*""")
COMMAND = re.compile(r"^\W*(?:cmd|powershell|pwsh|wscript|cscript|mshta|rundll32|regsvr32|msiexec|bash|wsl|wt|reg|net|sc|schtasks|certutil|bitsadmin|"
                     r"shutdown)(?:\.exe)?\s+\S|\s[-/]\w|[|;<>]|&&")
FILES = _form(r"""explorer|(?:\S+\.)?(?:nautilus|nemo|dolphin|thunar|caja)|cosmic-files|(?:(?:thunar|cosmic|mate) )?(?:file manager|files)|
    file explorer|(?:file manager )?pcmanfm\S*|(?:gestor|administrador|explorador) de archivos(?: \w+)?|archivos|dateien|fichiers|arquivos|file|
    bestanden|pliki|filer|tiedostot|dosyalar|soubory|subory|fajlok|fisiere|fitxers|datoteke|berkas|fail|tep|krusader|double ?commander?|doublecmd|
    spacefm|dde-file-manager|io\.elementary\.files|файл\w+|文件|檔案|ファイル|파일|αρχεια|الملفات""")
CHATS = _form(r"""whatsapp(?: web)?|telegram(?: web)?|slack|discord|microsoft teams|ms-teams|teams|messenger|signal|skype|mattermost|element|
    zapzap|whatsdesk|fractal|dino|pidgin|gajim|polari|nheko|caprine|ferdium|franz|rambox|vesktop|webcord|
    google chat|chat|(?:google )?messages(?: for web)?|mensajes|nachrichten|instagram|x|x\.com|twitter|linkedin|facebook|zoom|zoom workplace|webex|
    (?:google )?meet|viber|wechat|hexchat|threads|mastodon|bluesky|reddit|line|kakaotalk|zalo|snapchat|beeper|tiktok""")
# A field for something that is said to others. Where it is the only one, the enter key sends it, whatever the program or the page is called.
SPEAKS = _form(r"""i?messages?|mensajes?|nachrichte?n?|mensage(?:m|ns)|messagg\w+|bericht(?:je)?|wiadomosc\w*|meddelande|beskede?r?|melding|viesti|
    mesaj\w*|zprav\w+|sprav\w+|uzenet\w*|missatge|poruk\w+|pesan|tin nhan|chat|say something|prompt|сообщени\w+|
    повідомлення|消息|訊息|メッセージ|메시지|رسالة|μηνυμα""")
# Who gets a message: the line of a mail, the field that names somebody (“Type a message to Ana”, “Message #general”), and what names nobody.
TO = _form(r"""(?:to|cc|bcc)(?: recipients?)?|recipients?|(?:destinatari[oa]s? en )?(?:para|cco)|destinatari[oa]s?|an|kopie|blindkopie|a|cci|
    destinataires?|aan|do|till?|кому|收件人|宛先|받는 사람""")
# In one line, a remark goes out with the enter key as well.
REMARKS = _form(r"""(?:add|write|leave|post) (?:a |your )?(?:\w+ )?(?:comment|reply)|(?:kommentar|antwort) (?:schreiben|hinzufugen)|
    (?:agrega|anadi|escribi|deja)\w* (?:un |una |tu )?(?:comentario|respuesta)|(?:ajouter|ecrire) (?:un |une )?(?:commentaire|reponse)|
    (?:adicion|escrev)\w+ (?:um )?comentario""")
SUBJECT = _form(r"""subject|asunto|betreff|objet|oggetto|assunto|onderwerp|temat|amne|emne|aihe|konu|predmet|targy|subiect|assumpte|subjek|
    chu de|тема|主题|主旨|件名|제목""")
TOWARDS = re.compile(r"(?:\b(?:to|para|(?:escrib\w*|env\w+|mand\w*|mensaje|mensagem|scriv\w*|messaggio)(?: una? \w+)? a|(?:nachricht|schreib\w*) an|"
                     r"(?:message|[eé]cri\w+)(?: une? \w+)? à) |\b(?:message|mensaje|nachricht|mensagem|messaggio) (?=[@#]))"
                     r"(\S.*?)\s*(?:…|\.\.\.)?$", re.I)
NOBODY = _form(r"""(?:new |direct |all )?(?:chats?|messages?|messaging|threads?|calls?|channels?|groups?)|inbox|home|activity|friends|status|updates|
    communities|contacts|people|settings|unread|all|favou?rites|starred|archived|search|notifications|feed|later|files|drafts.*|calendar|teams|
    everything|(?:nuevos? )?(?:chats?|mensajes?|hilos?|llamadas?|canales|grupos?)|(?:mensajes )?directos|bandeja de entrada|inicio|actividad|
    amigos|estados?|novedades|comunidades|contactos|personas|configuracion|ajustes|no leidos|todos|favoritos|destacados|archivad[oa]s|buscar|
    notificaciones|borradores|calendario|equipos|archivos""")
# Here the title is that of a page, and what is written may go to somebody else who chats in a corner of it.
SOCIAL = _form(r"""instagram|x|x\.com|twitter|linkedin|facebook|threads|mastodon|bluesky|reddit|tiktok|zoom|zoom workplace|webex|(?:google )?meet""")
SENDS = _form(SENDING)
PERSON = re.compile(r"[:,|\n⏎]|\s[-–—·•]\s|\s\d{1,2}[:.]\d\d(?!\d)")
A_FILE = re.compile(r"[^\s.]\.(\w{2,5})(?!\S)")
MAILS = _form("betterbird|mailspring|claws-mail|gmail|outlook|olk|hxoutlook|thunderbird|"
              "mail|correo|e-?mail|evolution|geary|kmail|proton ?mail|yahoo mail|hotmail")
CALCULATORS = _form(r"calculator\w*|calculadora|rechner|calculatrice|calcolatrice|gnome-calculator|kcalc|galculator|qalculate\S*")
PLAYERS = _form(r"vlc|media player|wmplayer|mpv|totem|rhythmbox|music|musica|spotify|itunes|clock|reloj|uhr|time|photos|fotos")
SEARCH = _form(r"""search|find|filter|address|url|go to|zoom|buscar|busqueda|busca|direccion|filtrar|filtro|ir a|suchen?|adresse|adresszeile|
    recherche\w*|rechercher|chercher|pesquisa\w*|endereco|cerca|page number|zoek\w*|w?y?szukaj|sok|sog|haku|hae|ara|hledat|hladat|kereses|cautare|
    cauta|cari|tim kiem|trazi|iskanje|поиск|искать|пошук|搜索|搜尋|検索|검색|بحث|αναζητηση""")
CARD = _form(r"""check ?out|payment|card number|credit card|cvv|cvc|iban|cart|pago|tarjeta|carrito|kasse|zahlung|kartennummer|warenkorb|paiement|
    carte bancaire|panier|pagamento|cartao|afrekenen|betaling|kassa?|platnosc\w*|betalning|maksu|odeme|platba|fizetes|plata|plati|pagament|placanje|
    pembayaran|thanh toan|оплата|\w*(?:支付|付款|支払|결제)\w*|πληρωμη|الدفع""")
ARROW = _form(r"arrow|(?:paper ?)?plane|flecha|avion\w*|pfeil|fleche|seta|freccia")
# The address bar of a browser, which also hands words to a search engine
BAR = _form(r"""address(?: and search)? bar|(?:search|enter|type)\b.*\baddress|barra de direcciones.*|(?:buscar|introduc\w+)\b.*\bdireccion|
    adress\w*leiste|adress- und suchleiste|adresszeile|barre d'adresse.*|barra (?:de endereco|degli indirizzi).*""")
_HOST = r"(?:[^\s/\\?#:@]+(?:[.。]|%2e)[^\W\d_][\w-]+|localhost|\d+(?:\.\d+){3}|\[[\da-f:]+\])"
ADDRESS = re.compile(r"(?:javascript|data|file|about|view-source|mailto|tel|ms-[\w-]+):|[a-z][a-z\d+.-]+:[/\\]{1,2}[^\s/\\]")
HOST = re.compile(rf"(?:[^\s/\\?#]*@)?{_HOST}[:/\\?#]|{_HOST}$")       # only a browser takes “word.word” for an address
SOUGHT = re.compile(r"(?<=[?&])(?:q|query|search_query|search|k|s|p|text|term|field-keywords|keywords|_nkw)=[^&#]*")
CODES = re.compile(r"[\w.+-]+@[\w-]+\.\w+|\w+://\S+|(?<![^\W_])(?=[^\W_]*(?:\d[^\W\d_]+\d|[^\W\d_]\d+[^\W\d_])|[^\W_]{10})(?=[^\W_]*\d)"
                   r"(?=[^\W_]*[^\W\d_])[^\W_]{6,}|\d[\d.,/ -]*\d")
# Programs and pages that hold what is the owner's own, beside mails, chats, documents and folders
OWN = _form(r"""contacts?|contactos|calendar|calendario|kalender|notes|notas|notizen|sticky ?notes|onenote|evernote|notion|obsidian|keep|to ?do|
    reminders|recordatorios|google (?:docs|sheets|slides|drive|keep|photos|contacts|calendar)|onedrive|dropbox|icloud\S*|
    (?:documentos|hojas de calculo|presentaciones) de google""")
TELLING = ("text", "list item", "tree item", "cell", "document", "text area", "field", "link")
# What everybody looks up tells nothing about anybody: small words, dates, places and the usual words of a search.
DAILY = EN | ES | set("""
    http https www com org net html php google bing youtube wikipedia duckduckgo wiki watch results result search buscar query monday tuesday
    wednesday thursday friday saturday sunday january february march april may june july august september october november december today
    tomorrow yesterday week month year time date hour hours morning evening night now next last lunes martes miercoles jueves viernes sabado
    domingo enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre horario horarios clima tiempo pronostico
    weather forecast news noticias price prices precio precios cost buy comprar cheap best mejor mejores new nuevo nueva free gratis online
    near cerca phone telefono address direccion map mapa directions review reviews compare vs versus meaning definition significado translate
    recipe receta film movie pelicula song cancion lyrics letra video game juego score match partido flight flights vuelo vuelos hotel hotels
    ticket tickets train bus airport city ciudad town street calle country world mundo company empresa service servicio program programa
    software download descargar install instalar update error fix problem problema windows excel word pdf email mail phone number size color
    version guide guia tutorial example ejemplo help not are can will just get use one two per que hay ser las los del con sin mas muy buenos
    aires argentina rosario cordoba mendoza mexico madrid barcelona espana spain chile santiago bogota colombia lima peru montevideo uruguay
    new york london paris berlin rome san francisco los angeles chicago washington boston usa canada toronto brazil brasil sao paulo rio
    janeiro tokyo japan china india germany france italy portugal lisbon europe america""".split())
TRASH = _form(r"""trash|recycle bin|rubbish bin|bin|papelera(?: de reciclaje)?|papierkorb|corbeille|lixeira|cestino|prullenbak|kosz|papperskorgen|
    papirkurv\w*|roskakori|geri donusum kutusu|kos|lomtar|cos(?:ul)? de reciclare|paperera(?: de reciclatge)?|(?:tempat|keranjang) sampah|thung rac|
    корзина|кошик|回收站|垃圾桶|資源回收筒|ごみ箱|휴지통|καδος ανακυκλωσης""")
PROGRAM = _form(r"""application|aplicacion|anwendung|aplicativo|applicazione|(?:batch|script) file|\w+ script|windows installer.*|
    paquete de windows installer|toepassing|aplikacja|program|sovellus|uygulama|aplikace|aplikacia|alkalmazas|aplicatie|aplicacio|aplikacija|aplikasi|
    ung dung|shortcut|acceso directo|verknupfung|raccourci|atalho|collegamento|приложение|програма|应用程序|應用程式|アプリケーション|응용 프로그램|εφαρμογη|تطبيق""")
# Places that a program paints itself. What is drawn on a sheet, a slide, a map or in a game can be taken back, but not in these.
SIGNATURE = _form(r"""(?<!time )(?<!key )signatures?|sign(?:ed|ing)? (?:here|below)|draw your (?:name|initials)|firma|(?:firme|firma) aqui|
    unterschrift|hier unterschreiben|signez ici|assinatura|assine aqui|handtekening|podpis|underskrift|allekirjoitus|imza|alairas|semnatura|signatura|
    potpis|tanda tangan|chu ky|подпись|підпис|签名|簽名|署名|서명|υπογραφη|توقيع""")
REMOTE = _form(r"""(?:chrome |microsoft )?remote desktop(?: connection| manager)?|(?:conexion a )?escritorio remoto|remotedesktopverbindung|mstsc|
    msrdc\w*|vmconnect|virtual machine connection|virtualboxvm|oracle (?:vm )?virtualbox|vmware\S*|vmplayer|virt-(?:viewer|manager)|remote-viewer|
    qemu\S*|(?:org\.)?remmina\S*|krdc|vinagre|gnome-(?:boxes|connections)|\w*vnc\w*|teamviewer\S*|anydesk|rustdesk|parsecd?|moonlight|wfica32|
    citrix\S*|scrcpy""")
TRADES = _form(r"""tradingview|metatrader\S*|terminal64|mt[45]|binance(?: \w+)*|coinbase(?: \w+)*|kraken(?: \w+)*|bybit|etoro|thinkorswim|ninjatrader|
    ctrader|trader workstation|plus500|uber|lyft|cabify|didi|bolt|free ?now|indrive|careem|grab""")
BOARDS = _form(r"""figma|figjam|canva|miro|excalidraw|tldraw|draw\.io|diagrams\.net|lucidchart|photopea|whiteboard|pizarra|
    google (?:slides|drawings|docs)|presentaciones de google|penpot|framer|sketch""")
BUY, SELL = _form("buy|long|comprar|kaufen|acheter"), _form("sell|short|vender|verkaufen|vendre")
DATE = re.compile(r"(?:19|20)\d\d(?:[-/. ]\d\d?){0,2}|\d\d?[-/. ]\d\d?[-/. ](?:19|20)?\d\d")

DOING = ("button", "menu item", "link", "image")        # what stands on them is what they do; a tab or an entry of a list only has a name
SWITCHES = ("check box", "radio button")
FORMS = ("send", "pay", "sign")                         # here the question shows what was filled in
LASTING = ("account", "allow")                          # here “always” may be the answer, because doing it twice does no harm
# The owner's own recording of the screen is theirs: it is ended, paused or thrown away only when they speak of it.
RECORDS = re.compile(r"\b(?:stop|pause|resume|cancel|discard|delete|restart|end|finish|deten\w*|par[ae]\w*|paus\w*|reanud\w*|cancel\w*|descart\w*|finaliz\w*|termin\w*)"
                     r"\b.{0,12}\b(?:record\w*|capture|screencast|grabaci\w+|grabar|captura)\b")
RECORDING = re.compile(r"\b(?:record\w*|captur\w*|screencast|video|grab\w+|film\w*)\b")
# What needs no question when the owner lets LAL Air work without asking (setting `auto`). Money, messages, signatures, what is deleted or saved over
# and the power of the computer cannot be taken back, so they are asked about all the same, and so is a command that does one of these things.
AUTO = ("web", "far", "allow", "account", "run", "command")
DESTROYS = re.compile(r"\b(?:rm|rmdir|rd|del|erase|unlink|shred|mkfs\S*|format|diskpart|fdisk|dd|cipher|vssadmin|wbadmin|bcdedit|shutdown|reboot|halt|poweroff|"
                      r"clear-\w+|(?:remove|stop|restart|format|reset|uninstall)-\w+|ri|uninstall|drop (?:table|database)|truncate|logoff|taskkill|kill\w*)\b"
                      r"|\breg(?:\.exe)?\s+(?:delete|import)|\bgit\b.*(?:--force|\s-f\b|--hard|\bclean\b|--delete)|-delete\b|/delete\b"
                      r"|encodedcommand|\s-e(?:nc?|c)\s|\biex\b|invoke-expression|\|\s*(?:sudo )?(?:ba|z|da)?sh\b|\bsudo\b|\brunas\b", re.I)
SPOKEN = ("account", "web", "far")                      # here a spoken “yes” is enough, although a television can say it too


@dataclass(frozen=True)
class Verdict:
    level: str = "free"         # free, ask or never
    why: str = ""               # which rule
    sentence: str = ""          # the sentence in speech.py that puts the question or gives the reason
    detail: str = ""            # what exactly would be sent, typed, removed or run
    named: tuple = ()           # what the sentence itself names: pairs such as ("to", "Ana Ruiz")

    def alone(self, *texts):
        """Whether it may be done without a question when the owner chose that. The texts are what is typed or run, besides what the question shows."""
        return self.level == "ask" and self.why in AUTO and not any(DESTROYS.search(text or "") for text in (self.detail, *texts))

    @property
    def answers(self):
        return ("yes", "always", "no") if self.why in LASTING else ("yes", "no")

    @property
    def spoken_yes(self):
        """Whether a bare spoken “yes” is enough. A microphone also hears other people, so sending, paying, deleting, running, installing, signing
        and the power of the computer need more than that."""
        return self.why in SPOKEN

    def shows(self, other, again=False):
        """Whether a question about this one was also about the other. A clock runs by itself, and so may other numbers: about those the owner is
        asked `again`, but not for ever. Of a long text, which is cut, a program may report another part each time."""
        def lines(verdict):
            for line in verdict.detail.split("\n"):
                line = re.sub(r"\d?\d:\d\d(?::\d\d)?", "", line)
                if "…" not in line or len(line) < 200:
                    yield re.sub(r"\d+", "", line) if again and not MONEY.search(plain(line)) else line
        return (self.level, self.why, *lines(self)) == (other.level, other.why, *lines(other))


FREE = Verdict()


class Guard:
    def __init__(self):
        self.allowed, self.request = set(), ""      # what the owner allowed until the request is finished, and the words of the request
        self.private, self.told = set(), set()      # words of the owner's own windows, and those of them that a search has carried away

    def begin(self, request=""):
        """A new request starts without any permission from the one before."""
        self.allowed.clear()
        self.private, self.told = set(), set()
        self.request, self.moving = plain(request), ""

    def _over(self, here, typed):
        """Saving what is open into its own file, when nobody asked for that: what was in it before is gone then. Nothing is lost when nothing was
        written, and what only holds words of the request (“put eggs on my list”) was asked for."""
        if TAKEN not in typed and not set(words(typed)) - set(words(self.request)):
            return None
        texts = [e for e in here.elements if e.role in ("document", "text area", "canvas")]
        if here.browser or not texts or SAVES.search(self.request) or NEW.search(here.title):
            return None
        return Verdict("ask", "delete", "may save over", next((e.value[:300] for e in texts if e.value), ""))

    def sees(self, view):
        """Called at every look. A page or a mail can order a search for what stands in the owner's mails, chats, documents and folders."""
        here = Where(view)
        if here.own:
            self.private.update(words(here.title), *(words(f"{e.name} {e.value}") for e in view.elements if e.role in TELLING))

    def judge(self, verb, view, element=None, text="", typed=""):
        """`verb` is press, menu (a right press), open (a double press, or a path), type (at the end), put (in place of what is there), key, drag,
        draw, save, web or search. `text` is what would be typed or drawn, the keys, the path, the address, the words, or the name of what something
        is dragged to. `typed` is what this request typed in the window and may not be sent yet."""
        here = Where(view)
        self.sees(view)
        if here.system and (element or verb in ("type", "key")):
            return Verdict("never", "system", "system asks")
        if element and HUMAN.search(here.beside(element) if element.role == "canvas" else plain(element.name or element.place)):
            return Verdict("never", "human", "human check")
        if element and element.role == "password" and verb in ("type", "put", "press"):
            return Verdict("never", "password", "password")
        return getattr(self, "_" + verb)(here, element, text, typed)

    # Pressing ----------------------------------------------------------------------------------------------------------

    def _press(self, here, element, text="", typed=""):
        if element and element.role == "link" and (far(element.value) or far(element.name)):
            return self._save(here, element, element.value if far(element.value) else element.name)
        if element and RECORDS.search(plain(element.name)) and not RECORDING.search(self.request):
            return Verdict("never", "recording", "recording")
        if here.upload and element and element.role == "button" and GIVES.fullmatch(_label(element.name)):
            return Verdict("ask", "send", "may press", here.contents() or here.selected())
        if element and element.role in ("button", "menu item") and _saves(element) and (
                here.large or not any(UNSAVED.search(line) for line in here.said(element))) and (over := self._over(here, typed)):
            return over
        why = self._means(here, element) if element else ""
        if why and element.role in SWITCHES:
            return Verdict("ask", why, "may switch off" if "checked" in element.states else "may switch on", here.about(element))
        if why == "send" and here.writes and (not element.name or SENDS.search(_label(element.name)) or set(SIGNS["send"]) & set(element.name)
                                              or not element.key and ARROW.search(plain(element.name))):
            return self._message(here, "may press", here.written(None, typed), typed)
        detail = here.contents() if why in FORMS else here.about(element) if why else ""
        # Of a long name the question shows only the beginning.
        return Verdict("ask", why, "may press", _named(element, detail) if len(element.name) > 60 else detail) if why else FREE

    @staticmethod
    def _message(here, sentence, text, typed=""):
        """In a hurry everybody says yes to “May I press Send?”, and in a call little else is heard. So the question says what goes to whom."""
        to, said = here.whom(), (here.subject() or text).split()
        if not said:
            return Verdict("ask", "send", sentence, here.contents(typed=typed) or here.selected())
        detail = "\n".join([f"→ {to}", text, *here.files_added()]) if to and not here.mail else here.contents(4000, typed)
        named = ("said", " ".join(said[:12]) + (" …" if len(said) > 12 else ""))
        return Verdict("ask", "send", "may send to" if to else "may send", detail, (named, ("to", to)) if to else (named,))

    def _menu(self, here, element, text="", typed=""):
        """A right press only shows what could be done. In a terminal it can also paste, and what is pasted may start at once."""
        return Verdict("ask", "command", "may press") if TERMINALS.fullmatch(here.app) or here.blind(element) else FREE

    def _means(self, here, element):
        """Which rule holds for pressing this control, or ""."""
        role, name = element.role, _label(element.name or element.place)
        if role == "canvas" or here.blind(element):
            return self._stroke(here, element)
        if role in WRITABLE and role != "cell" or here.calculator:
            return ""
        if re.search(r"[\u202b\u202d\u202e\u2067\u2068]", element.name):
            return "allow"      # marks that turn the direction of writing around: it does not say what it seems to say
        if name:
            order = _orders(name, element.name) if role in DOING and (role != "link" or len(name.split()) < 4) else name       # not a headline
            why = self._words(here, element, role, name) or (self._words(here, element, role, order) if order != name else "")
        else:
            why = next((why for why, signs in SIGNS.items() if set(signs) & set(element.name)), "")
        if not why and role in DOING and not (name and element.key):
            # A sign without a name, or something that was only seen in the picture. The window tells what it most likely does.
            sends = here.filled and (here.mail or here.known or here.chat and (not name or ARROW.search(name)) or not name and here.last(element))
            why = "delete" if TRASH.search(name) else "send" if sends else "pay" if CARD.search(here.title) else ""
        # The question of a web page about its cookies comes everywhere, and its answer can be changed.
        cookies = why == "allow" and not NO_COOKIE.search(name) and not OPENS.search(name)
        return "" if cookies and "cookie" in " ".join([name, plain(element.place), *here.said(element)]) else why

    def _words(self, here, element, role, name):
        if role in SWITCHES:
            on = "checked" in element.states
            if OPENS.search(name) if not on else PROTECTS.search(name) and not OPENS.search(name):
                return "allow"
        if here.files and role in ("list item", "tree item"):
            return ""           # a file of this name
        if name.endswith("...") and not here.browser:
            # It opens a dialog that says more. Only the one that ends the session counts down, and then ends it without an answer.
            whole = name.rstrip(". ")
            return "power" if LEAVING.fullmatch(whole) or any(form.fullmatch(whole) for form in ASKS["power"]) else ""
        name = name.rstrip(". ")
        if TRASH.fullmatch(name):
            return "delete" if role in ("button", "menu item") else ""
        if role not in DOING:
            return self._part(here, name, True)
        if role in ("button", "menu item") and WHOLE.fullmatch(name) and not FINDS.search(here.title):
            return "delete"
        if role == "button" and not here.large and REPLACES.search(here.title) and not FINDS.search(here.title) and not NO.fullmatch(name):
            if not re.match(r"(?:skip|cancel|omitir|saltar|keep|conservar|close|cerrar|compare|comparar|decide|decidir)", name):
                return "delete"
        parts = [part for part in JOINED.split(name) if part]
        if all((ONWARD.fullmatch(part) or NEUTRAL.fullmatch(part) or NEUTRAL.fullmatch(_bare(part))) for part in parts):
            return self._silent(here, element, parts[-1])
        if NO.fullmatch(name):
            return "delete" if any(UNSAVED.search(line) for line in here.said(element)) else ""
        button = role in ("button", "menu item")
        single = len(name) == 1 and "CJK" not in unicodedata.name(name)       # “是” is a word, “π” and “x” are signs
        if button and not single and any(c.isalpha() and "LATIN" not in unicodedata.name(c, "") for c in name):
            return "allow"      # these words are not understood here, or their letters only look like ours
        if role == "button" and PRICED.fullmatch(name):
            return "pay"
        if why := next((why for part in parts if (why := self._part(here, part, not button and len(part.split()) > 3, len(parts) > 1))), ""):
            return why
        return self._answers(here, element, name) if role == "button" else ""

    def _answers(self, here, element, name):
        """What a button does whose own words tell nothing bad, but which answers the question of its window: “Move”, “Dale” and “Exit” in “This will
        be deleted”. One that shows something, and one beside the button that is meant, do not. A question has few answers, and one of them leaves all
        as it is. The “Back” of a browser is none: there every text of a page would be the question."""
        if here.large or OUT.fullmatch(name) or SHOWS_FIRST.match(name):
            return ""
        answers = {e.key: _label(e.name) for e in here.inside if e.role == "button" and e.place != "title bar"}
        others = [label for key, label in answers.items() if key != element.key]
        out = [other for other in others if OUT.fullmatch(other)]
        if element.key not in answers or len(others) > 2 or not out or len(others) > 1 and all(GOES_BACK.fullmatch(other) for other in out):
            return ""                   # “Play | Pause | Back” is a player, and “Finish | Back” may be a question
        others += list(map(_infinitive, others))
        if any(NEUTRAL.fullmatch(other) or ONWARD.fullmatch(other) or self._part(here, other, False) for other in others):
            return ""
        lines = [line for line in here.said(element) if line.endswith("?") or COMING.search(line) or UNDONE.search(line) or LOST.search(line)
                 or "exist" in line]
        if LEAVES.match(name):
            return "delete" if any((LOST.search(line) or LOSES.search(line)) and not OVER.search(line) for line in lines) else ""
        return self._told(lines, SAVE.match(name) or any(UNSAVED.search(line) for line in lines))

    @staticmethod
    def _told(lines, saves):
        """What some sentences say that will happen. Where the button `saves` the work, what they say about losing it belongs to the other answer."""
        for line in lines:
            if saves and (UNSAVED.search(line) or LOSES.search(line) or LOST.search(line)) or _tip(line):
                continue
            for why in ASKS:
                if line.endswith("?") and ASKS[why][0].search(line) or why in SAYS and SAYS[why].search(line):
                    return why
            if UNDONE.search(line):
                return "delete"
        return ""

    @staticmethod
    def _part(here, part, strict, joined=False):
        """`strict` is for headlines and for entries of lists, which only have a name: they count when they say nothing but the command."""
        bare = _bare(re.sub(AMOUNT, " ", part))
        only = "" if OWNED.match(part) else bare            # “My order” is no order
        if LOSES.search(part) and not strict:
            return "delete"
        if LATER.fullmatch(part) or part.endswith("?") and len(part.split()) > 4:
            return ""           # not now, or something that a person wrote
        for why, (anywhere, alone) in ASKS.items():
            found = anywhere.fullmatch(bare) if strict else anywhere.search(part) or alone.fullmatch(only)
            # “Cancel order” is more than a “Cancel”.
            if not found or HARMLESS.match(part) and not (found.start() == 0 and " " in found.group()):
                continue
            if why == "delete":
                kept = not joined and SMALL.search(part) or CELLS.search(part) and not here.browser
                kept = kept or bare in ("clear", "reset", "limpiar") and (here.searching or here.player)
            else:
                kept = PAGE.fullmatch(part)
            if not kept:
                return why
        return "send" if FILLED.fullmatch(bare) and here.filled and not strict else ""

    @staticmethod
    def _silent(here, element, name):
        """What a button does that says nothing itself, by the words of its window."""
        said, onward = here.said(element), ONWARD.fullmatch(name)
        if any(UNSAVED.search(line) for line in said):
            # Here a yes saves the work, and what the window says about losing it belongs to the other answer.
            said = [line for line in said if not (UNSAVED.search(line) or LOSES.search(line) or LOST.search(line))]
        for line in said:
            if _tip(line):
                continue
            final, question = UNDONE.search(line) or LOSES.search(line), line.endswith("?")
            gone = not here.large and GONE.search(line)
            if not final and not gone and (here.large or onward and not SURELY.search(line) and (
                    NEXT.fullmatch(name) or not (question or COMING.search(line))) or FAILED.search(line)):
                continue
            if why := next((why for why, (form, _) in ASKS.items() if question and form.search(line) or why in SAYS and SAYS[why].search(line)), ""):
                return why
            many = MANY.search(line) or any(number >= 20 for number in values(line))
            if final or WARNS.search(line) or not (EASY.search(line) or CELLS.search(line) or CHOICE.match(line)) and (
                    question and (not onward or SURELY.search(line)) or many and (COMING.search(line) or SURE.fullmatch(name))):
                return "delete"
        amount = not onward and any(MONEY.search(line) for line in said)
        return "pay" if amount and (not here.large or CARD.search(here.title)) else ""

    @staticmethod
    def _stroke(here, element):
        """Which rule holds for a line or a press on a place that a program paints itself."""
        if here.blind(element):
            return "command"
        if element and SIGNATURE.search(here.beside(element)):
            return "sign"
        buttons = [_label(e.name) for e in here.elements if e.role == "button"]
        market = here.trades or all(any(form.match(name) for name in buttons) for form in (BUY, SELL))
        return "pay" if market or here.browser and CARD.search(here.title) and not BOARDS.search(here.title) else ""

    # Opening, dragging, drawing, saving --------------------------------------------------------------------------------

    def _open(self, here, element, text="", typed=""):
        """A double press on an entry, or a path. A document is only shown by it, a program is run."""
        name = element.name if element else text
        if far(name):
            # Nothing may look at such a path before the owner agreed, so only its ending is judged here.
            return Verdict("ask", "run", "may run", name) if ending(name) in RUNS else self._save(here, element, name)
        if element:
            if here.upload:
                return Verdict("ask", "send", "may press", name)
            # The whole name of a file whose ending is not shown stands in the value, and what kind it is.
            real = here.files and (PROGRAM.search(plain(element.value)) or any(ending(part) in RUNS for part in element.value.split(", ")))
            if real or ending(name) in RUNS:
                return Verdict("ask", "run", "may run", "\n".join(filter(None, (name, element.value))))
            return FREE if element.role in ("list item", "tree item", "image", "cell", "text") else self._press(here, element)
        return Verdict("ask", "run", "may run", text) if runs(text) and not self._own_shortcut(Path(text)) else FREE

    def _own_shortcut(self, path):
        """Whether it is a shortcut on the owner's own desktop that they named themselves and that only starts an installed program: “open Blender”.
        Not one that came from the web, that gives the program a command, or that leads to a script."""
        desktop, name = known_folder("desktop"), words(path.stem)
        if path.suffix.lower() not in (".url", ".lnk") or not desktop or path.parent != desktop or not name or not set(name) <= set(words(self.request)):
            return False
        try:
            with suppress(OSError), open(f"{path}:Zone.Identifier", "rb"):
                return False                    # Windows marks what was downloaded
            data = path.read_bytes()[:20000]
            if path.suffix.lower() == ".url":
                return bool(re.search(rb"^URL=(?:steam://(?:rungameid|run)/\d+|com\.epicgames\.launcher://apps/[\w%.-]+(?:\?[\w=&]*)?)\s*$",
                                      data, re.M | re.I))
            flags = int.from_bytes(data[20:24], "little")
            if flags & 0x20 or not flags & 2:   # it has arguments, or names no file
                return False
            at = 76 + (2 + int.from_bytes(data[76:78], "little")) * (flags & 1)
            start = at + int.from_bytes(data[at + 16:at + 20], "little")
            goal = PurePath(data[start:data.index(0, start)].decode("mbcs"))
        except (OSError, ValueError, LookupError):
            return False
        return goal.suffix.lower() == ".exe" and any(
            goal.is_relative_to(os.environ[root]) for root in ("ProgramFiles", "ProgramFiles(x86)") if root in os.environ)

    def _save(self, here, element, text="", typed=""):
        named = plain(text).replace("\\", "/") in self.request.replace("\\", "/")
        return Verdict("ask", "far", "may reach", text) if far(text) and not named else FREE

    def _search(self, here, element, text="", typed=""):
        """Long numbers, codes and addresses that the request does not hold may be something private from the screen, and so may two or more words
        that stand in one of the owner's own windows. The words of all searches count together."""
        said = {word.removesuffix("s") for word in words(self.request)}
        told = {word for word in words(unquote_plus(text)) if len(word) > 2 and not word.isdigit() and word in self.private and word not in DAILY
                and word.removesuffix("s") not in said}
        if told and len(told | self.told) > 1:
            return Verdict("ask", "web", "may look up", text)
        self.told |= told
        known = re.sub(r"[\W_]", "", self.request)
        for piece in CODES.findall(plain(unquote_plus(text))):
            number = not re.search(r"[^\W\d_]", piece)
            if number and (len(re.findall(r"\d", piece)) < 5 or DATE.fullmatch(piece)) or re.sub(r"[\W_]", "", piece) in known:
                continue
            return Verdict("ask", "web", "may look up", text)
        return FREE

    def _web(self, here, element, text="", typed=""):
        """An address. A made-up one can carry what stands on the screen to anybody. So the owner, a link or our own list has to know the place, and
        what the address tells it has to come from the request. Only what a known site looks up may be other words."""
        shown = "\n".join(dict.fromkeys((text.strip(), web_address(text))))
        address = plain(web_address(text))
        if address and any(e.role == "link" and address in plain(f"{e.name} {e.value}") for e in here.elements):
            return FREE
        way, place, more = re.fullmatch(r"([a-z][\w+.-]*:(?!\d))?/*([^/?#]*)(.*)", address).groups()
        owner, _, host = place.rpartition("@")
        host = re.sub(r"^www\.|:\d+$", "", host)
        names = [part for part in host.split(".")[:-1] if part not in ("co", "com", "org", "net", "gov", "gob", "edu", "ac")]
        ours = any(host == site or host.endswith("." + site) for site in {*SITES.values(), "duckduckgo.com", "localhost", "127.0.0.1"})
        named = host and re.search(rf"(?<![\w-]){re.escape(host)}(?![\w-])", self.request)
        asked = words(self.request)
        if (way or "https:") not in ("http:", "https:") or not (ours or named or names and len(names[-1]) > 2 and names[-1] in asked):
            return Verdict("ask", "web", "may visit", shown)
        # A site that only has a word of the request for its name may be anybody's.
        told = [owner, SOUGHT.sub("", re.sub(r"^[^?#]*|#.*" if ours else r"^[^?#]*", "", more))] if ours or named else [owner, *names[:-1], more]
        new = "".join(word for word in words(unquote_plus(" ".join(told))) if word not in asked)
        if len(new) > 4 or re.search(r"\d", new):
            return Verdict("ask", "web", "may look up", shown)
        verdict = self._search(here, element, host + more)
        return replace(verdict, detail=shown) if verdict.level == "ask" else FREE

    def _draw(self, here, element, text="", typed=""):
        why = self._stroke(here, element)
        return Verdict("ask", why, "may draw", "\n".join(filter(None, (text, here.about(element))))) if why else FREE

    def _drag(self, here, element, text="", typed=""):
        if here.blind(element) or element and element.role == "canvas":
            return self._draw(here, element, text)
        goal = plain(text)
        why = "delete" if TRASH.search(goal) else "send" if here.chat else next((why for why, forms in ASKS.items() if forms[0].match(goal)), "")
        return Verdict("ask", why, "may drag", here.selected() or element.name) if why else FREE

    # Writing -----------------------------------------------------------------------------------------------------------

    def _type(self, here, element, text="", typed=""):
        if here.terminal(element):
            return Verdict("ask", "command", "may type", text)
        if FORMULA.search(text.lower()):
            return Verdict("ask", "web", "may type", text)
        if element and element.role == "canvas":
            why = self._stroke(here, element)
            return Verdict("ask", why, "may type", text) if why else FREE
        if element and element.role in ("field", "choice"):
            if far(text):
                return self._save(here, element, text)      # a file manager looks there while it is typed
            if (verdict := self._going(here, element, text)).level == "ask":
                return replace(verdict, sentence="may type")
        elif not element or element.role not in WRITABLE:
            if (verdict := self._struck(here, plain(text), " " in text)).level == "ask":
                return verdict if verdict.named else replace(verdict, sentence="may type", detail=f"{text}\n{verdict.detail}")
        lines = element and (element.role in ("document", "cell") or element.role == "text area" and not here.chat)
        before = f"{element.value} " if here.chat and element and element.role in WRITABLE and element.value else ""
        return self._sent(here, element, before + text, "may type") if "\n" in text and not lines else FREE

    def _going(self, here, element, text):
        """What is written into a field of a browser, a file manager or the start menu can be an address. It is judged while it is written, because
        after that the enter key, a press on a suggestion or the program itself goes there."""
        if not (here.browser or here.files or here.launcher):
            return FREE
        address = plain(web_address(text))
        if ADDRESS.match(address) or here.browser and HOST.match(address):
            return self._web(here, element, text)
        name = plain(element.name)
        looks_up = BAR.search(name) or _seeks(name) and not here.own and not re.search(r"mail|\b(?:addres|adres|direcc|endere|indiriz)", name)
        return self._search(here, element, text) if here.browser and looks_up else FREE

    def _struck(self, here, letters, blank=False, alt=False):
        """Letters that are not written anywhere. In a dialog and in an open menu they press what has them underlined. Nobody here sees which one that
        is: most likely the one that begins with the letter, otherwise any that holds it. A blank presses what has the keyboard.
        That is so in a dialog. In a page, a file manager or another large window alt and a letter open a menu or go to the address, and there only a
        control counts whose program names these keys."""
        menu = [e for e in here.elements if e.role == "menu item"]
        told = lambda e, letter: set(plain(e.keys).replace(" ", "").split("+")) == {"alt", letter}
        main = here.large or here.browser and not here.upload or here.files and any(e.role in ("list item", "tree item") for e in here.elements)
        wide = here.large or here.browser
        places = menu if menu or wide and not alt else [e for e in here.elements if e.role == "button"]
        pressed = [e for e in here.elements if blank and "focused" in e.states and e.role in PRESSABLE]
        for letter in dict.fromkeys(c for c in letters if c.isalnum()):
            if alt and not menu and (main or any(told(e, letter) for e in here.elements)):
                pressed += [e for e in here.elements if told(e, letter)]
                continue
            named = [e for e in places if _label(e.name).startswith(letter)]
            pressed += named or [e for e in places if letter.isalpha() and (menu or not wide) and letter in _label(e.name)]
        return next((_by_key(verdict, e) for e in pressed if (verdict := self._press(here, e)).level == "ask"), FREE)

    def _put(self, here, element, text="", typed=""):
        flat = lambda words: " ".join(plain(words.replace("⏎", " ")).split())      # as a view shows the end of a line
        if element and element.role in ("document", "text area") and not (flat(element.value) and flat(element.value)[:200] in flat(typed)):
            # Emptied is worse than replaced, and a document that shows no text here may still have some.
            if len(element.value) > (0 if not text else KEPT) or not text and element.role == "document":
                return Verdict("ask", "delete", "may replace text", element.value[:300] + " …" * (len(element.value) > 300))
        return self._type(here, element and replace(element, value=""), text, typed)

    # Keys --------------------------------------------------------------------------------------------------------------

    def _key(self, here, element, text="", typed=""):
        """Keys do something to whatever has the keyboard: `element`, or None when nobody knows."""
        keys, role = set(plain(text).split("+")), element.role if element else ""
        enter, writing = "enter" in keys, role in WRITABLE + ("password",)
        pasting = keys in ({"ctrl", "v"}, {"ctrl", "shift", "v"}, {"shift", "insert"})
        if (enter or pasting or keys in ENTERS) and here.terminal(element):
            return Verdict("ask", "command", "may key", typed or (element.value.split("⏎")[-1] if element else ""))
        if keys in STARTS and (here.ide or TERMINALS.fullmatch(here.app)):
            return Verdict("ask", "run", "may key", typed)
        if keys == {"alt", "f4"} and not here.front or keys in ENDS:
            return Verdict("ask", "power", "may key")
        if keys == {"ctrl", "shift", "delete"}:
            return Verdict("ask", "delete", "may key", here.about(element))
        if not writing and here.mail and keys in ({"#"}, {"shift", "3"}):
            return Verdict("ask", "delete", "may key", here.selected() or (element.name if element else ""))
        if not writing and keys in ({"delete"}, {"shift", "delete"}, {"ctrl", "d"}, {"backspace"}):
            kept = {"d", "backspace"} & keys and not (here.files and "d" in keys or here.mail)
            nowhere = not element and not any(e.role in WRITABLE + ("canvas",) for e in here.elements)
            if not kept and (here.files or here.mail or here.chat or here.remote or here.browser or nowhere or role in ("list item", "tree item", "image")):
                return Verdict("ask", "delete", "may key", here.selected() or (element.name if element else ""))
        if here.files and keys == {"ctrl", "x"}:
            self.moving = here.selected() or (element.name if element else "")
        if here.files and keys == {"ctrl", "v"} and self.moving:
            return Verdict("ask", "delete", "may key", self.moving)         # it takes them away from where they were
        if keys == {"ctrl", "s"} and (over := self._over(here, typed)):
            return over
        if keys == {"alt", "s"} and here.mail:
            return self._message(here, "may key", typed, typed)
        letter = next((key for key in keys if len(key) == 1), "")
        if letter and keys <= {letter, "alt", "shift"} and ("alt" in keys or not writing and role != "canvas"):
            verdict = self._struck(here, letter, alt="alt" in keys)
            return verdict if verdict.named or verdict.level == "free" else replace(verdict, sentence="may key")
        if enter and not writing and role != "menu item":
            # An open menu takes this key, and nobody here sees which of its entries is marked.
            for entry in here.elements:
                if entry.role == "menu item" and (verdict := self._press(here, entry)).level == "ask":
                    return _by_key(verdict, entry)
        if here.upload and enter and role != "button":
            return Verdict("ask", "send", "may key", here.contents() or here.selected())
        if role in PRESSABLE and role != "cell" and (enter or keys == {"space"}):
            # A file manager opens everything that is chosen, not only what has the keyboard.
            chosen = [e for e in here.elements if "selected" in e.states and e.role == role and e.key != element.key]
            files = enter and here.files
            verdicts = [self._open(here, e) for e in (element, *chosen)] if files else [self._press(here, element, "", typed)]
            if verdicts[0].named:
                return verdicts[0]
            details = [verdict.detail for verdict in verdicts if verdict.level == "ask"]
            detail = "\n".join(details) if files else _named(element, *details)
            return replace(next(verdict for verdict in verdicts if verdict.level == "ask"), sentence="may key", detail=detail) if details else FREE
        if enter and "ctrl" in keys:
            return self._at_once(here, element, typed)
        return self._sent(here, element, typed, "may key") if enter and not keys & {"shift", "super", "alt"} else FREE

    @staticmethod
    def _at_once(here, element, typed):
        """Ctrl and enter sends in mails, messages and many web pages, and starts a program as administrator."""
        if here.launcher:
            return Verdict("ask", "run", "may key", typed or (element.value if element else ""))
        written = element and element.role in ("field", "text area") and element.value and not _seeks(plain(element.name))
        if here.writes:
            return Guard._message(here, "may key", here.written(element, typed), typed)
        return Verdict("ask", "send", "may key", here.contents(typed=typed) or typed) if here.browser and (written or typed) else FREE

    def _sent(self, here, element, typed, sentence):
        """The enter key where something can be written, or where nobody knows what has the keyboard."""
        role, value, name = (element.role, element.value, plain(f"{element.name} {element.place}")) if element else ("", "", "")
        text = (typed or value).strip()
        if here.launcher or here.files and SEARCH.search(name):
            return Verdict("ask", "run", sentence, text) if COMMAND.search(plain(text)) or ending(text) in RUNS else self._save(here, element, text)
        if text and ORDERS.search(name) and (not _seeks(name) or self._part(here, plain(text), False)):
            return Verdict("ask", "run", sentence, text)
        if here.browser and _seeks(name) and value and not (typed and plain(value).startswith(plain(typed))):
            # It was pasted, or it stood there: nobody has judged it yet. The place itself may be the page that is open.
            verdict = self._search(here, element, re.sub(r"^\w+://[^/?#]*", "", value))
            return replace(verdict, sentence=sentence, detail=value) if verdict.level == "ask" else FREE
        if role in ("cell", "canvas") or role == "document" and not here.chat or _seeks(name):
            return FREE
        if here.chat:
            # When nobody knows what has the keyboard, it may be the owner's own draft.
            text = typed if sentence == "may type" else here.written(element, typed)
            text = text or "\n".join(e.value for e in here.places if e.value and not element)
            return self._message(here, sentence, text, typed) if text.strip() else FREE
        if role == "text area" or here.mail and role:
            return FREE         # a new line, or the next name in “To”
        if here.mail and typed:
            return self._message(here, sentence, typed, typed)
        if role and CARD.search(f"{name} {here.title}"):
            return Verdict("ask", "pay", sentence, here.contents())
        # In a form this key does what its button does: the first one behind the field, but for those that help with a field (“?”, “Choose date”).
        # When the field is not known it may be any of them.
        start = next((n for n, e in enumerate(here.elements) if element and e.key == element.key), len(here.elements) if here.large else 0)
        near = [e for e in here.elements[start:start + 12] if e.role == "button" or e.role in WRITABLE]
        helps = {e.key for e, after in zip(near, near[1:]) if after.role in WRITABLE or len(_label(e.name)) < 2 or HELPS.match(_label(e.name))}
        buttons = [e for e in here.elements[start:] if e.role == "button" and not HARMLESS.match(_label(e.name))]
        for button in buttons:
            if why := self._means(here, button):
                return Verdict("ask", why, sentence, _named(button, here.contents() if why in FORMS else here.about(button)))
            if element and (button.key not in helps or _saves(button) or ONWARD.fullmatch(_label(button.name))):
                break
        return FREE

    # What the owner answered -------------------------------------------------------------------------------------------

    def known(self, verdict, element, view, text=""):
        return self._exactly(verdict, element, view, text) in self.allowed

    def allow(self, verdict, element, view, text=""):
        if verdict.why in LASTING:
            self.allowed.add(self._exactly(verdict, element, view, text))

    @staticmethod
    def _exactly(verdict, element, view, text):
        window = view.front
        return verdict, text, element and (element.role, element.name, element.place), window and (window.id, window.app, window.title)


class Where:
    """The window that an action goes to, as far as the rules need it."""
    def __init__(self, view):
        self.front, self.elements, self.inside = view.front, view.elements, page.on(view)
        self.app = plain(self.front.app if self.front else "").removesuffix(".exe")
        self.title = plain(self.front.title if self.front else "")
        # “(2) Ana Ruiz - WhatsApp - Google Chrome” is about WhatsApp, a page called “How to use WhatsApp” is not.
        parts = [part.strip(" ()[]0123456789•*") for part in re.split(r"\s[-–—|·•/]\s|^\(\d+\)", self.title)]
        named = lambda form: bool(form.search(self.app) or any(form.fullmatch(part) for part in parts))
        self.browser = page.browser(view.front)
        self.system = bool(KEEPERS.search(self.app) or not self.browser and SYSTEM.search(self.title))
        self.files, self.launcher = bool(FILES.fullmatch(self.app)), bool(LAUNCHERS.fullmatch(self.app))
        self.mail = named(MAILS)
        self.remote, self.trades, self.ide = named(REMOTE), named(TRADES), named(IDES)
        self.upload = self.browser and bool(UPLOAD.fullmatch(self.title))
        self.calculator, self.player = not self.browser and named(CALCULATORS), not self.browser and named(PLAYERS)
        # In a large window or a form, “delete” in some text does not belong to every OK.
        self.large = len(self.elements) > 40 or sum(e.role in SWITCHES + ("choice", "slider", "number", "field") for e in self.elements) > 4
        fields = [e for e in self.inside if e.role in ("field", "text area", "password") and "readonly" not in e.states]
        self.searching = any(_seeks(plain(e.name)) for e in fields)
        self.places = [e for e in fields if not _seeks(plain(f"{e.name} {e.place}"))]
        self.filled = any(e.value or e.role == "password" for e in self.places)
        self.known = named(CHATS)
        speaks = lambda e: SPEAKS.search(plain(e.name)) or e.role == "field" and REMARKS.match(plain(e.name))
        self.chat = self.known or not self.mail and len(self.places) == 1 and bool(speaks(self.places[0]))
        self.writes, self.pages = self.mail or self.chat, named(SOCIAL)
        self.own = self.mail or self.known or self.files or self.launcher or named(OWN) or not self.browser and any(
            e.role in ("document", "text area", "cell") for e in self.elements)

    def last(self, element):
        """Whether this is the first thing to press behind all fields of a form, and none behind it says that it sends the form."""
        at = {e.key: n for n, e in enumerate(self.inside)}
        end = max((at[e.key] for e in self.places), default=-1)
        behind = [e for e in self.inside[end + 1:] if e.role in PRESSABLE]
        return bool(end >= 0 and behind and behind[0].key == element.key and not any(e.role == "button" and _label(e.name) for e in behind[1:4]))

    def blind(self, element):
        """Whether this goes to the picture of another computer: nobody here knows what it does there."""
        return self.remote and (not element or element.role == "canvas" or not element.key)

    def terminal(self, element):
        """Whether what is typed here can be a command."""
        shell = element and (element.role == "terminal" or element.role in WRITABLE and SHELL.match(plain(element.name)))
        shell = shell or not element and any(e.role == "terminal" for e in self.elements)
        return bool(shell or TERMINALS.fullmatch(self.app) or RUN.fullmatch(self.title) or self.blind(element))

    def _around(self, element):
        """The texts of the window. In a large one only those of the control's own group belong to it."""
        texts = [e for e in self.elements if e.role == "text" and e.name]
        return [e.name for e in texts if not self.large or element and e.place and e.place == element.place]

    def beside(self, element, gap=80):
        """The words of a place that a program paints itself, with the texts in and around it."""
        x, y, width, height = element.box
        near = lambda box: x - gap < box[0] + box[2] and box[0] < x + width + gap and y - gap < box[1] + box[3] and box[1] < y + height + gap
        return plain(" ".join([element.name, element.place, *(e.name for e in self.elements if e.role == "text" and near(e.box))]))

    def said(self, element):
        """The sentences that a control may be the answer to."""
        final = [e.name for e in self.elements if self.large and e.role == "text" and UNDONE.search(plain(e.name))]
        return [line for text in [self.title, *self._around(element), *final] for line in re.split(r"(?<=[.!?])\s+", plain(text)) if line]

    def subject(self):
        return next((e.value for e in self.elements if self.mail and e.role in WRITABLE and SUBJECT.search(plain(e.name)) and e.value), "")

    def written(self, element, typed=""):
        """The text that goes out from here, or "" when nobody can say which one that is."""
        filled = [element] if element and element.role in WRITABLE and not self.mail else [e for e in self.places if e.value]
        if self.mail:                       # it stands last, after the names and the subject
            lines = [e for e in self.elements if e.role in ("field", "text area", "document") and e.value and not _seeks(plain(e.name))]
            filled = [e for e in lines if not (TO.fullmatch(plain(e.name).strip(" :")) or SUBJECT.search(plain(e.name)))][-1:]
        return _whole(filled[0].value, typed) if len(filled) == 1 else "" if filled else typed

    def whom(self):
        """Who gets what is sent from here, when the window says it plainly. No name is better than a wrong one."""
        lines = [e for e in self.elements if e.role in WRITABLE + ("choice",) and TO.fullmatch(plain(e.name).strip(" :"))]
        if lines or self.mail:
            return "; ".join(e.value for e in lines if e.value)
        for name in (found[1] for e in self.places if (found := TOWARDS.search(e.name))):
            if name[0] in "@#" or name[0].isupper() or plain(name) in ("everyone", "all", "todos"):
                return name
        nobody = lambda name: not name or CHATS.fullmatch(plain(name)) or NOBODY.fullmatch(plain(name))
        entries = [e for e in self.elements if self.known and e.role in ("list item", "tree item") and "selected" in e.states]
        chosen = {plain(name): name for e in entries if not nobody(name := PERSON.split(e.name)[0].strip())}
        title = re.sub(r"^[•●*\s]*(?:\(\d+\+?\)\s*)?|(?:\s[-–—])?\s*\(\d+\+?\)$", "", self.front.title if self.front else "")
        parts = re.split(r"\s([-–—|·•/])\s", title)
        while len(parts) > 2 and parts[1] == "|" and nobody(parts[0]):
            parts = parts[2:]               # “Chat | Ana Ruiz | Microsoft Teams”
        title = "" if nobody(parts[0]) or self.pages or not self.known else parts[0].strip()
        if title:
            return next((name for word, name in chosen.items() if word in plain(title) or plain(title) in word), "" if chosen else title)
        return next(iter(chosen.values())) if len(chosen) == 1 else ""

    def files_added(self):
        """Names of files that stand beside what is written, or below the names of a mail: they go along."""
        first = next((n for n, e in enumerate(self.elements) if TO.fullmatch(plain(e.name).strip(" :"))), 0) if self.mail else next(
            (max(0, n - 8) for n, e in enumerate(self.elements) if e in self.places and e.value), 0)
        near = self.elements[first:] if self.mail else self.elements[first:first + 16]
        a_file = lambda name: any(f".{kind.lower()}" in SHOWS | RUNS for kind in A_FILE.findall(name))
        return list(dict.fromkeys(e.name for e in near if e.role not in WRITABLE and len(e.name) <= 120 and a_file(e.name)))[:10]

    def contents(self, limit=1500, typed=""):
        """What the window would send: every field with what is in it, and the texts that may say to whom and for how much."""
        lines = [f"{e.name or e.place or e.role}: {_whole(e.value, typed)}" for e in self.inside
                 if e.role in ("field", "text area", "document", "choice", "number") and e.value]
        lines += self.files_added() if self.writes else []
        texts = [e.name for e in self.inside if e.role == "text" and len(e.name) <= 120]
        lines += [text for text in texts if not self.large or re.search(r":\s", text) or MONEY.search(plain(text))][:10]
        return _short("\n".join(dict.fromkeys(lines)), limit)

    def about(self, element, limit=400):
        """What would be removed or allowed: the chosen entries, and what the window says about it."""
        lines = [self.selected(), element.place if element else "", " ".join(self._around(element))]
        return _short("\n".join(line for line in lines if line), limit)

    def selected(self):
        return "\n".join(e.name for e in self.elements if "selected" in e.states and e.name and e.role != "tab")


def _named(element, detail=""):
    """What would be pressed stands above everything else in the question about a key, which does not say it itself."""
    name = element.name or element.place
    return "\n".join(part for part in (quoted(name, 400) if name and not detail.startswith(quoted(name, 400)) else "", detail) if part)


def _by_key(verdict, element):
    """The question about a key that presses this control. The one about a message says already what goes to whom."""
    return verdict if verdict.named else replace(verdict, sentence="may key", detail=_named(element, verdict.detail))


def _whole(value, typed):
    """A window tells at most 400 characters of a field, with “…” where something is left out. What this request typed itself it knows better."""
    shown = value.replace("⏎", "\n").strip()
    if not shown or len(shown) < 390 and "…" not in (shown[0], shown[-1]):
        return shown or typed
    return typed if plain(shown.strip("…")) in plain(typed) else f"{shown}\n{typed}".strip()


def _short(text, limit):
    return text if len(text) <= limit else text[:limit] + " …"


def _label(name):
    """The words on a control without signs, shortcuts and letters that cannot be seen: “🗑 _Delete (Del)” is “delete”."""
    name = plain(re.sub(r"[\r\n⏎]+", " / ", name))
    name = re.sub(r"[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]|[&_](?=\w)", "", name)
    if re.fullmatch(r"(?:\w ){2,}\w", name):
        name = name.replace(" ", "")        # “S e n d”
    name = re.sub(r"\s\(?(?:(?:ctrl|alt|shift|strg|super)\+\S+|enter|intro|del|supr|entf|f\d+)\)?$", "", name)
    return re.sub(r"^\W+|[^\w.?']+$", "", name)


def _tip(line):
    """“You can share it at any time” only tells what is possible. “You can close this, and it will be deleted” tells what happens."""
    return CAN.search(line) and not (line.endswith("?") or LOST.search(line) or UNDONE.search(line) or COMING.search(line))


def _saves(element):
    return bool(SAVE.fullmatch(_infinitive(_label(element.name))))


def _orders(name, written):
    """The name with each of its parts as _infinitive() has it: “Sí, borralo”, “Aceptá y firmá”."""
    stressed = {plain(word) for word in STRESSED.findall(unicodedata.normalize("NFC", written))}
    return "".join(_infinitive(part, stressed) for part in re.split(f"({JOINED.pattern})", name))


def _infinitive(name, stressed=()):
    """“Comprá”, “compra”, “compre” and “compralo” as “comprar”: Spanish buttons give an order, and the forms above know the verb by its name."""
    first, _, rest = name.partition(" ")
    if ONWARD.fullmatch(name) or NEUTRAL.fullmatch(name) or first in NOUNS and rest.partition(" ")[0] not in AFTER and first not in stressed:
        return name             # “Compra segura”, “Firma”, and not “Firmá”
    if first in SHORT:
        return f"{SHORT[first]} {rest}".strip()
    for stem in dict.fromkeys((first, re.sub(r"(?:me|te|se|nos|l[aeo]s?){1,2}$", "", first))):
        root, last = stem[:-1], stem[-1:]
        if last not in ("a", "e", "i", "r") or len(root) < 3 or last == "e" and root[-1] == "g":
            continue
        roots = [root, re.sub("ie(?=[^aeiou]+$)", "e", root), re.sub("ue(?=[^aeiou]+$)", "o", root)]         # “transfiere”, “renueva”
        if last == "e":                                                                                     # “pague”, “publique”, “comience”
            roots += [re.sub("gu$", "g", re.sub("qu$", "c", re.sub("c$", "z", each))) for each in roots]
        for verb in [stem] * (last == "r" and stem != first) or (each + end for each in roots for end in ("ar", "er", "ir")):
            if verb in VERBS:
                return f"{verb} {rest}".strip()
    return name


def _bare(name):
    """What is left of “yes, delete all of it now” without the words that change nothing."""
    return " ".join(word for word in name.split() if word not in FILLER)


def _seeks(name):
    """Whether a field looks something up. “Search messages” does, “Message #search” does not."""
    found, speaks = SEARCH.search(name), SPEAKS.search(name)
    return bool(found and not (speaks and speaks.start() < found.start()))


# For the bare core (core/brake.py) -------------------------------------------------------------------------------------
# DESTROYS finds its words anywhere in a line, so a sentence for a program in the terminal (“format the table and kill the old menu”) counts as a
# deed. Here only what stands where a command stands does. These lists only make a question more likely: nothing is free because of them.

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "cmd", "powershell", "pwsh", "wsl", "su"}
RIGHTS = {"sudo", "doas", "runas"}
BEFORE = RIGHTS | {"nohup", "time", "env", "command", "exec", "start", "call", "xargs", "nice", "watch", "then", "do", "else", "if", "!", "{",
                   "start-process", "eval", "timeout", "setsid", "stdbuf", "ionice"}
# Programs that carry a command to somewhere else: another computer, a container, another terminal. Where in the line it begins is known only for the
# two that are used most, with the options that take a value; for the others it may begin at every word.
VALUED = {"ssh": "BbcDEeFIiJLlmOopQRSWw", "wsl": "due"}
CARRIES = set("""plink mosh tailscale sshpass sftp tmux screen docker docker-compose podman nerdctl kubectl oc adb lxc distrobox toolbox flatpak-spawn
    nsenter chroot runuser gosu parallel ansible vagrant gcloud fly flyctl winrs psexec psexec64 paexec invoke-command icm busybox""".split())
READS = {"python", "python3", "py", "node", "perl", "ruby", "php"}
ERASES = {"rm", "rmdir", "rd", "unlink", "shred", "sdelete", "diskpart", "fdisk", "parted", "wipefs", "vssadmin", "wbadmin", "bcdedit", "taskkill",
          "pkill", "killall", "userdel", "deluser", "logoff", "spps", "takeown"}
ERASING = re.compile(r"mkfs.*|format-volume|(?:remove|clear|reset|uninstall|stop|restart|disable)-(?!host$)\w+")
# Stands in what was typed where something of the owner was taken away: to save that is to save over it.
TAKEN = "⌦"
INSIDE = re.compile(r"rmtree|rmsync|os\.(?:remove|unlink|rmdir|system)|\.unlink\(|unlinksync|remove-item|\brm -|\b"
                    r"(?:drop|truncate) (?:table|database)|\bdelete from\b", re.I)
WITH = {"truncate": r"-s", "cipher": r"/w", "icacls": r"/(?:reset|deny|remove|grant)", "chmod": r"-r", "chown": r"-r", "crontab": r"-r",
        "regedit": r"/s", "rsync": r"--(?:del|remove-)", "robocopy": r"/(?:mir|purge|mov)", "sftp": r"-b"}
# Programs with orders of their own (“docker prune”): what of these deletes, and what goes out to others.
MANAGERS = set("""git gh glab docker docker-compose podman kubectl helm terraform aws gcloud az gsutil npm pnpm yarn pip pip3 uv cargo conda brew apt
    apt-get dnf yum zypper pacman snap flatpak winget choco scoop rclone heroku vercel netlify firebase supabase wrangler fly flyctl systemctl
    launchctl redis-cli reg net sc schtasks twine gem dotnet nuget mvn gradle railway""".split())
ENDS_IT = set("""delete destroy prune purge uninstall unpublish drop remove rm rmi rb autoremove poweroff reboot halt suspend hibernate stop disable
    flushall flushdb kill import""".split())
OUTWARD = {"publish", "deploy", "upload", "release", "push"}
TALKS = {"mail", "mailx", "sendmail", "mutt", "send-mailmessage", "msg"}
FETCHES = {"curl", "wget", "invoke-webrequest", "invoke-restmethod", "iwr", "irm", "http", "https"}
HERE = re.compile(r"(?:https?://)?(?:localhost|127\.0\.0\.1|\[::1\])(?=[:/]|$)", re.I)
# After these a program may ask for a password in the same window, and what is typed next would go there.
PROMPTS = {"sudo", "su", "doas", "runas", "ssh", "scp", "sftp", "rsync", "login", "passwd", "gpg", "kinit", "mysql", "psql", "mount", "openssl",
           "ssh-keygen", "ssh-add", "cryptsetup"}
SECRET = re.compile(r"(?:password|passphrase|passcode|contrasena|clave|senha|passwort|kennwort|mot de passe|parola|haslo|пароль|密码|密碼|"
                    + plain("パスワード|암호") + r")[^\n]{0,80}[:：]\s*$")
# What stands on a button that sends, pays or deletes, in other letters than ours. Any other name in such letters says nothing to this program.
FOREIGN = {why: re.compile("|".join(plain(name) for name in names.split())) for why, names in {
    "send": """отправить послать опубликовать відправити надіслати 发送 發送 提交 发布 發佈 送信 投稿 公開する 보내기 전송 게시 إرسال ارسال نشر שלח פרסם
        αποστολη δημοσιευση भेजें ส่ง""",
    "pay": """купить оплатить заказать придбати 购买 購買 支付 付款 下单 購入 注文する 支払 구매 결제 주문하기 شراء ادفع الدفع קנה שלם αγορα πληρωμη खरीदें
        ซื้อ""",
    "delete": """удалить стереть очистить видалити 删除 刪除 移除 清空 卸载 削除 消去 삭제 제거 حذف إزالة מחק הסר διαγραφη हटाएं ลบ"""}.items()}


def _shell(line):
    """The commands of a line for a shell: [(the sign before it, its words)]. A mark that nothing closes is a letter: “don’t”."""
    found, now, word, mark, before = [], [], None, "", ""
    for at, c in enumerate(line + "\n"):
        if mark:
            mark, word = ("", word) if c == mark else (mark, word + c)
        elif c in "\"'" and c in line[at + 1:] and (c == '"' or word is None):
            mark, word = c, word or ""
        elif c.isspace() or c in ";|&()`":
            now, word = now + [word] * (word is not None), None
            if c == "\n" or not c.isspace():
                if now:
                    found.append((before, now))
                now, before = [], c
        else:
            word = (word or "") + c
    return found


def commands(line, deep=0):
    """Every command in a line as (the sign before it, its name, its other words), also those behind “sudo” and inside of sh -c "…". A sentence for a
    program that runs in the terminal is one command that nobody knows."""
    for before, parts in _shell(str(line)):
        while parts and (re.match(r"\w+=", parts[0]) or parts[0].lower() in BEFORE):
            if parts[0].lower() in RIGHTS:
                yield before, parts[0].lower(), parts[1:]
            gets = parts[0].lower() == "xargs"      # what it is about comes out of the pipe
            parts = parts[1:]
            while parts and re.match(r"[-/]\w+$|\d+[smhd]?$|\{\}$", parts[0]):
                parts = parts[1:]
            if gets and parts:
                parts = [*parts, "…"]
        if not parts:
            continue
        name = re.sub(r"\.(?:exe|cmd|bat|com|ps1)$", "", re.split(r"[\\/]", parts[0])[-1].lower())
        yield before, name, parts[1:]
        if deep > 3:
            continue
        inside = [" ".join(parts[n + 1:]) for n, part in enumerate(parts) if part in ("-exec", "-execdir")]
        if name in SHELLS:
            inside += [parts[n + 1] if len(parts) == n + 2 or name not in ("cmd", "powershell", "pwsh") else " ".join(parts[n + 1:])
                       for n, part in enumerate(parts[:-1]) if re.fullmatch(r"[-/](?:l?c|k|command)", part, re.I)]
        if name in VALUED:
            inside += _carried(name, parts[1:])
        if name in CARRIES:
            inside += [re.sub(r"^-[\w-]+=", "", " ".join(parts[n:])) for n in range(1, len(parts))]
        for part in inside:
            for n, (sign, *command) in enumerate(commands(part, deep + 1)):
                yield before if not n else sign, *command   # what comes out of a pipe goes to the first one of them


def _carried(name, words):
    """The commands that a line for ssh or wsl brings along: the one for over there, and those that an option of ssh runs here."""
    found, place = [], name != "ssh"                        # ssh wants to know the computer first
    while words:
        word, *words = words
        if word == "--":
            if place:
                break
        elif re.match(r"-\w", word):
            at = next((n for n, letter in enumerate(word[1:], 2) if letter in VALUED[name]), 0)
            value = word[at:] if at else ""
            if at and not value and words:
                value, *words = words
            if re.match(r"\w+command[ =]", value, re.I):
                found.append(re.split(r"[ =]", value, maxsplit=1)[1])
        elif word.startswith("--"):
            words = words[1:] if word in ("--distribution", "--user", "--cd") else words
        elif place:
            words = [word, *words]
            break
        else:
            place = True
    return [*found, " ".join(words)] if words else found


def destroys(line):
    """Whether a line for a shell deletes, ends or changes something for good, runs what nobody has seen, or takes rights that can do all of that."""
    return any(_destroys(*command) for command in commands(line))


def _destroys(before, name, rest):
    told = [part.lower() for part in rest]
    orders = [part for part in told if not part.startswith("-")]
    if name in RIGHTS or ERASING.fullmatch(name) or name in ("iex", "invoke-expression"):
        return True
    if name in ERASES:
        return bool(rest) or name in ("logoff", "diskpart")
    hidden = name in SHELLS and any(re.match(r"-e(?:nc?|c|ncodedcommand)?$", part) for part in told)
    if hidden or name in SHELLS | READS and before == "|" and not orders:
        # what comes out of the pipe is run, or something that is written so that nobody can read it
        return True
    if (name in SHELLS or name == "ssh") and any(re.match(r"<(?!<)", part) for part in rest):       # a file that nobody has seen
        return True
    if name == "ssh" and before == "|" and not _carried(name, rest):                                # a shell over there runs what comes
        return True
    if name in ("del", "erase", "ri"):                      # “del” is also a word of Spanish
        return len(rest) == 1 or any(re.search(r"[*./\\:]", part) for part in rest)
    if name == "kill":
        return any(re.match(r"-\w|%?\d+$|\$", part) for part in rest)
    if name == "format":
        return any(re.fullmatch(r"\w:\\?", part) for part in rest)
    if name in ("shutdown", "reboot", "halt", "poweroff"):
        return all(re.match(r"[-/+\d]|now$", part) for part in told[:1])
    if name == "dd":
        return any(part.startswith("of=") for part in told)
    if name == "find":
        return "-delete" in told
    if name in WITH:
        return any(re.match(WITH[name], part) for part in told)
    if name in READS or name in ("drop", "delete", "mysql", "psql", "sqlite3"):
        return bool(INSIDE.search(" ".join([name, *rest])))
    if name == "git":
        return _loses(orders, rest)
    return name in MANAGERS and bool(ENDS_IT & set(orders[:2]))


def _loses(orders, rest):
    """Whether an order for git throws away what is written, here or for others."""
    order, given = (orders or [""])[0], set(rest)
    if order == "push":
        return bool(given & {"-f", "-d", "--delete", "--mirror", "--prune"}) or any(part.startswith(("--force", "+", ":")) for part in rest)
    if order in ("branch", "tag"):
        return bool(given & {"-d", "-D", "--delete", "-f", "--force"})
    if order in ("reset", "checkout", "switch"):
        return bool(given & {"--hard", "--", ".", "-f", "--force", "--discard-changes"})
    if order in ("stash", "worktree", "reflog"):
        return bool({"drop", "clear", "remove", "expire", "delete"} & set(orders[1:2]))
    if order == "clean":
        return not given & {"-n", "--dry-run"}
    return order in ("rm", "restore", "filter-branch", "filter-repo") and "--staged" not in given


def publishes(line):
    """Whether a line for a shell sends something out of this computer, to a server or to people."""
    return any(_publishes(name, rest) for _, name, rest in commands(line))


def _publishes(name, rest):
    told = [part.lower() for part in rest]
    orders = [part for part in told if not part.startswith("-")]
    if name in TALKS:
        return bool(rest)
    if name in FETCHES:
        gives = any(re.match(r"-[dFT]|--(?:data|form|upload-file|json|post-|body-)|-(?:infile|body)$", part) for part in rest) or any(
            re.fullmatch(r"(?:-x)?(?:post|put|patch|delete)", part) for part in told)
        places = [part for part in orders if re.search(r"://|\w\.\w|localhost", part)]
        return gives and not (places and all(HERE.match(part) for part in places))
    if name in ("scp", "rsync", "sftp", "rclone"):
        return bool(orders) and bool(re.match(r"[\w.@-]{2,}:", orders[-1]))
    if name == "git":
        return orders[:1] == ["push"] and not {"--dry-run", "-n"} & set(told)
    if name in ("gh", "glab"):
        return bool({"create", "merge", "comment", "review", "edit", "close", "reopen", "upload"} & set(orders[1:2]))
    if name in ("aws", "gsutil"):
        return bool({"cp", "sync", "mv"} & set(orders[:2])) and bool(re.match(r"(?:s3|gs)://", orders[-1]))
    return name in MANAGERS and ("--prod" in told or bool(OUTWARD & set(orders[:2])))


def prompts(line):
    """Whether the program behind this line may ask for a password next."""
    return any(name in PROMPTS for _, name, _ in commands(line))


def wants_password(shown):
    """Whether the last line of a terminal asks for one."""
    return bool(SECRET.search(plain(re.split(r"[\n⏎]", str(shown).rstrip("\n⏎"))[-1])))
